import io
import json
import os
import sqlite3
import sys
import tempfile
import shutil
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

TEMP = tempfile.TemporaryDirectory()
os.environ['CAPTURE_DATA'] = str(Path(TEMP.name) / 'data')
os.environ['CAPTURE_RECORDINGS'] = str(Path(TEMP.name) / 'recordings')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.initialize(seed=False)
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.http.server_port
        cls.url = f'http://127.0.0.1:{cls.port}'
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def setUp(self):
        with server.db() as c:
            for table in ('accounts', 'sessions', 'comments', 'metrics', 'events', 'markers'):
                c.execute('DELETE FROM ' + table)
        server.BUSY.clear()
        server.BROWSER_RETRY.clear()
        server.BROWSER_STARTED.clear()

    def request(self, path, data=None, token=True, headers=None):
        h = dict(headers or {})
        if data is not None:
            h['Content-Type'] = 'application/json'
            if token:
                h['X-Workbench-Token'] = server.TOKEN
        req = urllib.request.Request(self.url + path,
            data=json.dumps(data).encode() if data is not None else None, headers=h)
        return urllib.request.urlopen(req, timeout=5)

    def add(self):
        self.request('/api/accounts', {'name': '示例主播', 'url': 'https://www.kuaishou.com/profile/sampleprincipal001?source=SEARCH'}).close()
        return server.public_state()['accounts'][0]

    def test_link_normalization_and_deduplication(self):
        a = self.add()
        self.assertEqual(a['url'], 'https://live.kuaishou.com/u/sampleprincipal001')
        self.assertEqual(server.normalize_url('https://www.douyin.com/jingxuan/search/test?live_web_rid=123456789012'),
                         ('douyin', 'https://live.douyin.com/123456789012'))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request('/api/accounts', {'url': a['url']})
        self.assertEqual(ctx.exception.code, 400)

    def test_reject_foreign_host_links_and_csrf(self):
        for url in ('http://127.0.0.1/a', 'https://live.kuaishou.com.evil.test/u/a',
                    'https://evil@live.kuaishou.com/u/a', 'file:///etc/passwd'):
            with self.assertRaises(ValueError):
                server.normalize_url(url)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request('/api/accounts', {'url': 'https://live.kuaishou.com/u/a'}, token=False)
        self.assertEqual(ctx.exception.code, 403)

    def test_delete_preserves_history_and_readd_restores_monitor(self):
        a = self.add()
        with server.db() as c:
            c.execute('INSERT INTO sessions(id,account_id,started,status,path) VALUES(?,?,?,?,?)',
                      ('history', a['id'], time.time(), 'completed', 'history'))
            c.execute('INSERT INTO metrics(account_id,observed_at,online) VALUES(?,?,?)',
                      (a['id'], time.time(), 42))
        with patch('server.stop_recording') as stop:
            self.request('/api/account/action', {'id': a['id'], 'action': 'delete'}).close()
            stop.assert_called_once_with(a['id'])
        state = server.public_state()
        self.assertEqual(state['accounts'], [])
        self.assertEqual(state['sessions'][0]['name'], a['name'])
        with server.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM metrics').fetchone()[0], 1)
            deleted = c.execute('SELECT enabled,deleted_at FROM accounts WHERE id=?', (a['id'],)).fetchone()
            self.assertEqual(deleted['enabled'], 0)
            self.assertIsNotNone(deleted['deleted_at'])
        self.request('/api/accounts', {'name': '恢复监控', 'url': a['url']}).close()
        restored = server.public_state()['accounts'][0]
        self.assertEqual(restored['id'], a['id'])
        self.assertEqual(restored['enabled'], 1)

    def test_deleted_account_cannot_resume_or_restart_from_inflight_check(self):
        a = self.add()
        self.request('/api/account/action', {'id': a['id'], 'action': 'delete'}).close()
        with patch('server.subprocess.run') as run, patch('server.start_recording') as start:
            run.return_value.stdout = 'RESULT:{"is_live":true,"stream_url":"https://example.com/live"}'
            server.check_account(a)
            start.assert_not_called()
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request('/api/account/action', {'id': a['id'], 'action': 'resume'})
        self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request('/api/state', headers={'Host': 'evil.test'})
        self.assertEqual(ctx.exception.code, 403)

    def test_settings_secrets_not_exposed_and_validation(self):
        self.request('/api/settings', {'cookie_douyin': 'secret=value', 'interval': 60}).close()
        state = server.public_state()
        self.assertNotIn('cookie_douyin', state['settings'])
        self.assertTrue(state['cookie_set']['douyin'])
        self.assertNotIn('secret=value', json.dumps(state))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request('/api/settings', {'interval': 1})
        self.assertEqual(ctx.exception.code, 400)
        self.assertEqual(server.settings()['interval'], 60)

    def test_offline_wait_and_live_auto_start(self):
        a = self.add()
        with patch('server.subprocess.run') as run, patch('server.start_recording') as start:
            run.return_value.stdout = 'RESULT:{"is_live": false}\n'
            server.check_account(a)
            self.assertEqual(server.public_state()['accounts'][0]['status'], 'offline')
            start.assert_not_called()
            run.return_value.stdout = 'RESULT:{"is_live": true,"stream_url":"https://example.com/live.flv"}\n'
            server.check_account(a)
            start.assert_called_once()
            self.assertEqual(server.public_state()['accounts'][0]['status'], 'live')

    def test_pausing_during_detection_prevents_recording(self):
        a = self.add()
        with patch('server.subprocess.run') as run, patch('server.start_recording') as start:
            def resolve(*args, **kwargs):
                with server.db() as c:
                    c.execute('UPDATE accounts SET enabled=0 WHERE id=?', (a['id'],))
                return type('Result', (), {'stdout': 'RESULT:{"is_live":true,"stream_url":"https://example.com/live"}'})()
            run.side_effect = resolve
            server.check_account(a)
            start.assert_not_called()

    def test_error_does_not_invent_offline_and_backs_off(self):
        a = self.add()
        with patch('server.subprocess.run') as run:
            run.return_value.stdout = 'RESULT:{"error":"login required"}'
            server.check_account(a)
        a = server.public_state()['accounts'][0]
        self.assertEqual(a['status'], 'error')
        self.assertGreaterEqual(a['next_check'] - a['last_check'], 119)

    def test_verification_blocks_automatic_requests_and_reopening_until_manual_check(self):
        a = self.add()
        with patch('server.subprocess.run') as run:
            run.return_value.stdout = 'RESULT:' + json.dumps({'error':'快手安全验证未通过（400002）', 'error_code':'verification_required','retry_after':600})
            server.check_account(a)
        with server.db() as c:
            c.execute('UPDATE accounts SET next_check=0 WHERE id=?', (a['id'],))
        with patch('server.open_browser') as browser, patch('server.threading.Thread') as thread:
            server.monitor_once()
            browser.assert_not_called(); thread.assert_not_called()
        self.assertEqual(server.public_state()['accounts'][0]['verification_required'],1)
        server.initialize(seed=False)  # Service restart must preserve the hold.
        self.assertEqual(server.public_state()['accounts'][0]['verification_required'],1)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.request('/api/account/action',{'id':a['id'],'action':'browser_background'})
        self.assertEqual(cm.exception.code,400)
        self.request('/api/account/action',{'id':a['id'],'action':'check'}).close()
        self.assertEqual(server.public_state()['accounts'][0]['verification_required'],0)
        with patch('server.subprocess.run') as run:
            run.return_value.stdout = 'RESULT:{"is_live":false}'
            server.check_account(a)
        current=server.public_state()['accounts'][0]
        self.assertEqual(current['status'],'offline')
        self.assertEqual(current['verification_required'],0)

    def test_pause_closes_collector_and_stop_waits_for_exit(self):
        from unittest.mock import MagicMock
        a=self.add(); proc=MagicMock(); proc.poll.return_value=None
        server.BROWSERS[a['id']]=proc
        server.BROWSER_VISIBLE[a['id']]=True
        self.request('/api/account/action',{'id':a['id'],'action':'pause'}).close()
        proc.terminate.assert_called_once()
        proc.wait.assert_called_once_with(timeout=10)
        self.assertNotIn(a['id'],server.BROWSERS)
        self.assertFalse(server.public_state()['accounts'][0]['enabled'])

    def test_recording_range_and_path_protection(self):
        folder = server.RECORDINGS / 'fixture'
        folder.mkdir(exist_ok=True)
        (folder / 'part.mp4').write_bytes(b'0123456789')
        with self.request('/media/fixture/part.mp4', headers={'Range': 'bytes=2-5'}) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(r.read(), b'2345')
            self.assertEqual(r.headers['Content-Range'], 'bytes 2-5/10')
        for path in ('/media/../server.py', '/media/fixture/ffmpeg.log', '/../server.py'):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.request(path)
            self.assertEqual(ctx.exception.code, 404)

    def test_comment_deduplication_and_csv_formula_safety(self):
        a = self.add()
        line = json.dumps({'kind': 'comment', 'event_id': 'one', 'user': '=formula', 'text': '+payload', 'observed_at': time.time()})
        proc = type('Proc', (), {'stdout': io.StringIO(line+'\n'+line+'\n'), 'wait': lambda _: 0})()
        server.browser_reader(a, proc)
        self.assertEqual(server.public_state()['total_comments'], 1)
        with self.request('/api/export?kind=comments') as r:
            data = r.read().decode('utf-8-sig')
        self.assertIn("'=formula", data)
        self.assertIn("'+payload", data)
        self.assertIsNone(server.public_state()['comments'][0]['offset'])

    def test_stale_data_and_recording_health_are_distinct(self):
        a = self.add(); now = time.time()
        with server.db() as c:
            c.execute("UPDATE accounts SET status='live',last_check=? WHERE id=?", (now, a['id']))
            c.execute('INSERT INTO metrics(account_id,observed_at,online) VALUES(?,?,?)', (a['id'], now-40, 999))
        state = server.public_state()['accounts'][0]
        self.assertEqual(state['metrics'], {})
        self.assertTrue(state['metrics_stale'])
        with server.db() as c:
            c.execute('UPDATE metrics SET observed_at=?', (now,))
        self.assertEqual(server.public_state()['accounts'][0]['metrics']['online'], 999)
        with server.db() as c:
            c.execute('UPDATE accounts SET last_check=?', (now-180,))
        self.assertTrue(server.public_state()['accounts'][0]['status_stale'])
        self.assertEqual(server.public_state()['accounts'][0]['metrics'], {})

    def test_stalled_recorder_is_interrupted_and_immediately_rechecked(self):
        a = self.add(); aid = a['id']; folder = server.RECORDINGS / 'stall'; folder.mkdir(exist_ok=True)
        with server.db() as c:
            c.execute("UPDATE accounts SET next_check=? WHERE id=?", (time.time()+1000, aid))
            c.execute('INSERT INTO sessions(id,account_id,started,status,path) VALUES(?,?,?,?,?)', ('stall', aid, time.time()-200, 'recording', 'stall'))
        proc = type('Proc', (), {'poll': lambda _: None})()
        server.RECORDERS[aid] = (proc, 'stall', None, time.time()-200)
        server.GROWTH[aid] = {'at': time.time()-200, 'size': 0, 'folder': folder}
        def finish(_):
            server.RECORDERS.pop(aid, None); server.GROWTH.pop(aid, None)
        try:
            with patch('server.stop_recording', side_effect=finish) as stop, patch('server.threading.Thread') as thread, patch('server.open_browser'):
                server.monitor_once()
                stop.assert_called_once_with(aid)
                thread.assert_called_once()
            with server.db() as c:
                row = c.execute("SELECT status,error FROM sessions WHERE id='stall'").fetchone()
                self.assertEqual(row['status'], 'interrupted')
                self.assertIn('重新拉流', row['error'])
                self.assertEqual(c.execute('SELECT next_check FROM accounts WHERE id=?', (aid,)).fetchone()[0], 0)
        finally:
            server.RECORDERS.clear(); server.GROWTH.clear()

    def test_search_notes_markers_comments_and_external_media(self):
        a = self.add(); now = time.time(); external = Path(TEMP.name) / 'external'; external.mkdir(exist_ok=True)
        (external / 'clip').mkdir(exist_ok=True); (external / 'clip' / 'part.mp4').write_bytes(b'0123456789')
        with server.db() as c:
            c.execute('INSERT INTO sessions(id,account_id,started,ended,status,path,storage_root) VALUES(?,?,?,?,?,?,?)', ('asset', a['id'], now-120, now, 'completed', 'clip', str(external)))
            c.execute('INSERT INTO comments(account_id,session_id,event_id,observed_at,offset,user,text) VALUES(?,?,?,?,?,?,?)', (a['id'], 'asset', 'find-me', now-60, 60, '观众', '精彩演唱'))
        self.request('/api/session', {'id':'asset','note':'开场曲','favorite':True,'sync_offset':-3.5,'marker':{'offset':20,'label':'高潮'}}).close()
        from urllib.parse import quote
        for keyword in ('开场曲','精彩演唱','高潮'):
            with self.request('/api/library?q='+quote(keyword)+'&favorite=1') as r:
                data=json.load(r)
                self.assertEqual(data['total'],1)
                self.assertEqual(data['rows'][0]['sync_offset'],-3.5)
                self.assertEqual(data['rows'][0]['markers'][0]['offset'],20)
        with self.request('/api/comments?q='+quote('精彩')) as r:
            self.assertEqual(json.load(r)['total'],1)
        with self.request('/media/asset/part.mp4', headers={'Range':'bytes=1-3'}) as r:
            self.assertEqual(r.read(),b'123')
        for body in ({'sync_offset':700},{'sync_offset':float('nan')},{'marker':{'offset':99999,'label':'bad'}}):
            with self.assertRaises(urllib.error.HTTPError):
                self.request('/api/session',dict(id='asset',**body))

    def test_archive_paging_and_literal_search(self):
        a=self.add()
        with server.db() as c:
            for i in range(35):
                c.execute('INSERT INTO sessions(id,account_id,started,status,path,note) VALUES(?,?,?,?,?,?)',(str(i),a['id'],i,'completed','missing','100%' if i==0 else 'plain'))
        with self.request('/api/library?page=1') as r:
            data=json.load(r);self.assertEqual(data['total'],35);self.assertEqual(len(data['rows']),5)
        with self.request('/api/library?q=%25') as r:
            self.assertEqual(json.load(r)['total'],1)

    def test_recovery_backoff_resets_and_startup_marks_gap(self):
        a=self.add()
        with patch('server.subprocess.run') as run:
            run.return_value.stdout='RESULT:{"error":"unavailable"}'
            server.check_account(a);server.check_account(a)
            row=server.public_state()['accounts'][0]
            self.assertEqual(row['failures'],2)
            self.assertGreater(row['next_check']-row['last_check'],239)
            run.return_value.stdout='RESULT:{"is_live":false}'
            server.check_account(a)
        self.assertEqual(server.public_state()['accounts'][0]['failures'],0)
        with server.db() as c:
            c.execute('INSERT INTO sessions(id,account_id,started,status,path) VALUES(?,?,?,?,?)',('crash',a['id'],time.time()-20,'recording','missing'))
        server.initialize(seed=False)
        state=server.public_state()
        self.assertEqual(state['sessions'][0]['status'],'interrupted')
        self.assertTrue(any('缺口' in e['message'] for e in state['events']))

    def test_unavailable_storage_keeps_state_readable(self):
        old=server.settings()['recordings_path']
        try:
            with server.db() as c:
                c.execute("UPDATE settings SET value=? WHERE key='recordings_path'",(json.dumps(str(Path(TEMP.name)/'not-mounted')),))
            self.assertIsNone(server.public_state()['system']['free_gb'])
        finally:
            with server.db() as c:
                c.execute("UPDATE settings SET value=? WHERE key='recordings_path'",(json.dumps(old),))


    def test_kuaishou_browser_is_restored_before_stream_starts(self):
        a=self.add()
        with server.db() as c:
            c.execute('UPDATE accounts SET next_check=? WHERE id=?',(time.time()+1000,a['id']))
        with patch('server.open_browser') as browser:
            server.monitor_once()
            browser.assert_called_once()
            self.assertEqual(browser.call_args.args[0]['id'],a['id'])

    def add_douyin(self):
        self.request('/api/accounts', {'name':'抖音测试', 'url':'https://live.douyin.com/123456789012'}).close()
        return next(a for a in server.public_state()['accounts'] if a['platform']=='douyin')

    def test_douyin_live_starts_video_and_visible_comment_collector(self):
        from unittest.mock import MagicMock
        a=self.add_douyin(); video=MagicMock(); video.poll.return_value=None
        collector=MagicMock(); collector.poll.return_value=None
        try:
            with patch('server.subprocess.run') as resolve, patch('server.subprocess.Popen',side_effect=[video,collector]), patch('server.threading.Thread'):
                resolve.return_value.stdout='RESULT:{"is_live":true,"stream_url":"https://example.com/live.flv"}'
                server.check_account(a)
            self.assertIn(a['id'],server.RECORDERS)
            self.assertIs(server.BROWSERS[a['id']],collector)
            self.assertTrue(json.loads(collector.stdin.write.call_args.args[0])['visible'])
            self.assertLessEqual(server.BROWSER_RETRY[a['id']]-time.time(),5)
        finally:
            entry=server.RECORDERS.pop(a['id'],None)
            if entry:entry[2].close()
            server.GROWTH.pop(a['id'],None);server.BROWSERS.pop(a['id'],None);server.BROWSER_VISIBLE.pop(a['id'],None)

    def test_douyin_closed_window_recovers_without_interrupting_video_or_paused_kuaishou(self):
        from unittest.mock import MagicMock
        k=self.add(); self.request('/api/account/action',{'id':k['id'],'action':'pause'}).close()
        a=self.add_douyin(); video=MagicMock();video.poll.return_value=None
        old=MagicMock();old.poll.return_value=0
        new=MagicMock();new.poll.return_value=None
        entry=(video,'douyin-session',None,time.time())
        server.RECORDERS[a['id']]=entry;server.BROWSERS[a['id']]=old
        server.BROWSER_RETRY[a['id']]=time.time()-1
        with server.db() as c:c.execute('UPDATE accounts SET next_check=? WHERE id=?',(time.time()+1000,a['id']))
        try:
            with patch('server.subprocess.Popen',return_value=new) as launch,patch('server.threading.Thread'):
                server.monitor_once()
                launch.assert_called_once()
                self.assertIn(a['id'],json.loads(new.stdin.write.call_args.args[0])['profile'])
                self.assertIs(server.RECORDERS[a['id']],entry)
                video.send_signal.assert_not_called()
                self.assertNotIn(k['id'],server.BROWSERS)
                # Fresh launch may have no heartbeat yet; do not restart a loading page.
                server.BROWSER_RETRY[a['id']]=time.time()-1
                server.monitor_once()
                launch.assert_called_once()
            server.RECORDERS.pop(a['id'])  # End the synthetic recorder before testing pause.
            self.request('/api/account/action',{'id':a['id'],'action':'pause'}).close()
            with patch('server.open_browser') as reopen:
                server.monitor_once();reopen.assert_not_called()
        finally:
            server.RECORDERS.pop(a['id'],None);server.BROWSERS.pop(a['id'],None);server.BROWSER_VISIBLE.pop(a['id'],None)

    def test_douyin_failed_comment_launch_retries_while_video_keeps_running(self):
        from unittest.mock import MagicMock
        a=self.add_douyin();video=MagicMock();video.poll.return_value=None
        try:
            with patch('server.subprocess.Popen',return_value=video),patch('server.open_browser',side_effect=OSError('fixture launch failure')):
                server.start_recording(a,'https://example.com/live.flv',server.settings())
            self.assertIn(a['id'],server.RECORDERS)
            self.assertGreater(server.BROWSER_RETRY[a['id']],time.time())
            self.assertLessEqual(server.BROWSER_RETRY[a['id']]-time.time(),5)
            with server.db() as c:c.execute('UPDATE accounts SET next_check=? WHERE id=?',(time.time()+1000,a['id']))
            server.BROWSER_RETRY[a['id']]=time.time()-1
            with patch('server.open_browser') as reopen:
                server.monitor_once();reopen.assert_called_once()
            video.send_signal.assert_not_called()
        finally:
            entry=server.RECORDERS.pop(a['id'],None)
            if entry:entry[2].close()
            server.GROWTH.pop(a['id'],None)

    def test_collector_session_is_used_privately_and_manual_cookie_has_priority(self):
        a=self.add();folder=server.DATA/'browser_sessions';folder.mkdir(exist_ok=True)
        path=folder/(a['id']+'.json');path.write_text(json.dumps({'cookie':'fixture=session-secret','user_agent':'fixture-agent'}))
        self.assertEqual(server.browser_credentials(a,{})['cookie'],'fixture=session-secret')
        self.assertEqual(server.browser_credentials(a,{'cookie_kuaishou':'manual'})['cookie'],'manual')
        public=json.dumps(server.public_state())
        self.assertNotIn('session-secret',public)
        self.assertNotIn('fixture-agent',public)
        self.assertIsNotNone(server.public_state()['accounts'][0]['browser_session_updated'])


    def make_delete_fixture(self, sid='delete-fixture', status='completed'):
        a=self.add()
        folder=server.RECORDINGS/sid
        folder.mkdir(exist_ok=True)
        (folder/'part-0000.mp4').write_bytes(b'fixture-video')
        (folder/'ffmpeg.log').write_text('fixture')
        with server.db() as c:
            c.execute('INSERT INTO sessions(id,account_id,started,ended,status,path,note,favorite) VALUES(?,?,?,?,?,?,?,?)',(sid,a['id'],time.time()-60,time.time(),status,sid,'note',1))
            c.execute('INSERT INTO markers VALUES(?,?,?,?,?)',('delete-marker',sid,3,'marker',time.time()))
            c.execute('INSERT INTO comments(account_id,session_id,event_id,observed_at,offset,user,text) VALUES(?,?,?,?,?,?,?)',(a['id'],sid,'delete-comment',time.time(),3,'user','keep text'))
            c.execute('INSERT INTO metrics(account_id,session_id,observed_at,online) VALUES(?,?,?,?)',(a['id'],sid,time.time(),5))
        return a,folder

    def test_delete_material_removes_files_and_preserves_unlinked_history(self):
        a,folder=self.make_delete_fixture()
        self.request('/api/session/delete',{'id':'delete-fixture','confirm':True}).close()
        self.assertFalse(folder.exists())
        with server.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM markers').fetchone()[0],0)
            comment=c.execute('SELECT * FROM comments').fetchone()
            self.assertEqual(comment['text'],'keep text');self.assertIsNone(comment['session_id']);self.assertIsNone(comment['offset'])
            metric=c.execute('SELECT * FROM metrics').fetchone()
            self.assertEqual(metric['online'],5);self.assertIsNone(metric['session_id'])
            self.assertEqual(c.execute('SELECT enabled FROM accounts').fetchone()[0],1)
        with self.request('/api/library') as r:self.assertEqual(json.load(r)['total'],0)
        with self.assertRaises(urllib.error.HTTPError) as e:self.request('/media/delete-fixture/part-0000.mp4')
        self.assertEqual(e.exception.code,404)

    def test_delete_material_requires_confirmation_and_refuses_active_recording(self):
        a,folder=self.make_delete_fixture(status='recording')
        for body in ({'id':'delete-fixture'},{'id':'delete-fixture','confirm':True}):
            with self.assertRaises(urllib.error.HTTPError) as e:self.request('/api/session/delete',body)
            self.assertEqual(e.exception.code,400)
        with server.db() as c:c.execute("UPDATE sessions SET status='completed'")
        server.RECORDERS[a['id']]=(None,'delete-fixture',None,0)
        try:
            with self.assertRaises(urllib.error.HTTPError):self.request('/api/session/delete',{'id':'delete-fixture','confirm':True})
        finally:server.RECORDERS.pop(a['id'])
        self.assertTrue((folder/'part-0000.mp4').exists())

    def test_delete_material_rejects_unsafe_shared_and_symlink_paths(self):
        a,folder=self.make_delete_fixture()
        outside=Path(TEMP.name)/'outside-delete';outside.mkdir(exist_ok=True)
        sentinel=outside/'keep.txt';sentinel.write_text('keep')
        link=server.RECORDINGS/'delete-link';link.symlink_to(outside,target_is_directory=True)
        try:
            for path in ('','.', '..',str(outside),'delete-link'):
                with server.db() as c:c.execute('UPDATE sessions SET path=?',(path,))
                with self.assertRaises(urllib.error.HTTPError):self.request('/api/session/delete',{'id':'delete-fixture','confirm':True})
            with server.db() as c:
                c.execute("UPDATE sessions SET path='delete-fixture'")
                c.execute("INSERT INTO sessions(id,path,status,account_id) VALUES('other','delete-fixture/child','completed',?)",(a['id'],))
            with self.assertRaises(urllib.error.HTTPError):self.request('/api/session/delete',{'id':'delete-fixture','confirm':True})
            self.assertTrue(sentinel.exists());self.assertTrue(folder.exists())
        finally:link.unlink()

    def test_failed_filesystem_delete_preserves_library_record(self):
        a,folder=self.make_delete_fixture()
        with patch('server.shutil.rmtree',side_effect=PermissionError('fixture')):
            with self.assertRaises(urllib.error.HTTPError) as e:self.request('/api/session/delete',{'id':'delete-fixture','confirm':True})
            self.assertEqual(e.exception.code,500)
        self.assertTrue(folder.exists())
        with self.request('/api/library') as r:self.assertEqual(json.load(r)['total'],1)


    def test_automatic_kuaishou_collector_is_hidden_and_reuses_session(self):
        from unittest.mock import MagicMock
        from browser_collector import launch_options
        a=self.add()
        proc=MagicMock();proc.poll.return_value=None
        try:
            with patch('server.subprocess.Popen',return_value=proc), patch('server.threading.Thread'):
                server.open_browser(a)
                config=json.loads(proc.stdin.write.call_args.args[0])
                self.assertFalse(config['visible'])
                self.assertTrue(launch_options(config)['headless'])
                self.assertTrue(launch_options(config)['chromium_sandbox'])
                self.assertIn('--disable-popup-blocking',launch_options(config)['ignore_default_args'])
                self.assertFalse(server.public_state()['accounts'][0]['browser_visible'])
                with patch('server.subprocess.Popen') as duplicate:
                    server.open_browser(a)
                    duplicate.assert_not_called()
        finally:
            server.BROWSERS.pop(a['id'],None);server.BROWSER_VISIBLE.pop(a['id'],None)

    def test_visible_login_is_explicit_and_can_return_to_background(self):
        from unittest.mock import MagicMock
        from browser_collector import launch_options
        a=self.add();processes=[MagicMock(),MagicMock(),MagicMock()]
        for p in processes:p.poll.return_value=None
        try:
            with patch('server.subprocess.Popen',side_effect=processes) as launch, patch('server.threading.Thread'):
                server.open_browser(a)
                server.open_browser(a,visible=True)
                processes[0].terminate.assert_called_once()
                processes[0].wait.assert_called_once_with(timeout=10)
                config=json.loads(processes[1].stdin.write.call_args.args[0])
                self.assertFalse(launch_options(config)['headless'])
                self.assertTrue(launch_options(config)['chromium_sandbox'])
                server.open_browser(a)  # Auto detection must not replace the login session.
                self.assertEqual(launch.call_count,2)
                server.open_browser(a,visible=False)
                hidden=json.loads(processes[2].stdin.write.call_args.args[0])
                self.assertEqual(hidden['profile'],config['profile'])
                self.assertEqual(hidden['session_path'],config['session_path'])
                self.assertTrue(launch_options(hidden)['headless'])
        finally:
            server.BROWSERS.pop(a['id'],None);server.BROWSER_VISIBLE.pop(a['id'],None)

    def test_browser_mode_actions_select_explicit_visibility(self):
        a=self.add()
        with patch('server.open_browser') as browser:
            self.request('/api/account/action',{'id':a['id'],'action':'browser'}).close()
            self.assertTrue(browser.call_args.kwargs['visible'])
            self.request('/api/account/action',{'id':a['id'],'action':'browser_background'}).close()
            self.assertFalse(browser.call_args.kwargs['visible'])

    def test_offline_to_live_records_real_media_with_background_comments(self):
        """Real HTTP media + FFmpeg; platform replies and browser events are fixtures."""
        import functools
        import subprocess
        from http.server import SimpleHTTPRequestHandler
        from unittest.mock import MagicMock
        a = self.add()
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source.flv'
            subprocess.run([shutil.which('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i',
                'testsrc2=size=160x90:rate=10', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100',
                '-t', '5', '-c:v', 'libx264', '-g', '10', '-c:a', 'aac', '-f', 'flv', str(source)],
                check=True, capture_output=True)
            class QuietHandler(SimpleHTTPRequestHandler):
                def log_message(self, *_): pass
            http = server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=tmp))
            threading.Thread(target=http.serve_forever, daemon=True).start()
            collector = MagicMock(); collector.poll.return_value = None
            server.BROWSERS[a['id']] = collector
            server.BROWSER_VISIBLE[a['id']] = False
            try:
                with patch('server.subprocess.run') as resolve:
                    resolve.return_value.stdout = 'RESULT:{"is_live":false}'
                    server.check_account(a)
                    self.assertNotIn(a['id'], server.RECORDERS)
                    resolve.return_value.stdout = 'RESULT:' + json.dumps({'is_live': True,
                        'stream_url': f'http://127.0.0.1:{http.server_port}/source.flv'})
                    server.check_account(a)
                proc, sid, _, started = server.RECORDERS[a['id']]
                self.assertIs(server.BROWSERS[a['id']], collector)
                self.assertFalse(server.BROWSER_VISIBLE[a['id']])
                self.assertEqual((server.DATA/'browser_controls'/(a['id']+'.txt')).read_text(), sid)
                proc.wait(timeout=15)
                line = json.dumps({'kind': 'comment', 'event_id': 'live-first', 'observed_at': started + 2,
                                   'user': '测试观众', 'text': '开播首条评论'})
                collector.stdout = io.StringIO(line + '\n' + line + '\n')
                server.browser_reader(a, collector)
                with server.db() as c:
                    comments = c.execute('SELECT * FROM comments').fetchall()
                    self.assertEqual(len(comments), 1)
                    self.assertEqual(comments[0]['session_id'], sid)
                    self.assertEqual(comments[0]['offset'], 2)
                server.finish_recording(a['id'])
                with server.db() as c:
                    session = c.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
                self.assertEqual(session['status'], 'completed')
                part = next(server.session_folder(session).glob('*.mp4'))
                probe = subprocess.run([shutil.which('ffprobe'), '-v', 'error', '-show_streams',
                    '-show_format', '-of', 'json', str(part)], check=True, capture_output=True, text=True)
                media = json.loads(probe.stdout)
                self.assertEqual({s['codec_type'] for s in media['streams']}, {'video','audio'})
                self.assertGreater(float(media['format']['duration']), 4)
            finally:
                server.stop_recording(a['id'])
                server.BROWSERS.pop(a['id'], None)
                server.BROWSER_VISIBLE.pop(a['id'], None)
                http.shutdown(); http.server_close()


if __name__ == '__main__':
    unittest.main()
