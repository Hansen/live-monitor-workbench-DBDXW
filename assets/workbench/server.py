"""Local live capture workbench. SQLite + isolated resolvers + ffmpeg."""
import atexit
import math
import csv
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('CAPTURE_DATA', ROOT / 'data'))
RECORDINGS = Path(os.environ.get('CAPTURE_RECORDINGS', ROOT / 'recordings'))
DATA.mkdir(parents=True, exist_ok=True)
RECORDINGS.mkdir(parents=True, exist_ok=True)
os.chmod(DATA, 0o700)
TOKEN = secrets.token_urlsafe(24)
STOP = threading.Event()
LOCK = threading.RLock()
RECORDERS = {}
BROWSERS = {}
BROWSER_VISIBLE = {}
BUSY = set()
GROWTH = {}
BROWSER_RETRY = {}
BROWSER_STARTED = {}
HEARTBEAT = time.time()
STARTED = time.time()
PORT = int(os.environ.get('PORT', 8765))
ENV = dict(os.environ)
ENV['PATH'] = str(DATA / 'node' / 'bin') + ':/opt/homebrew/bin:' + ENV.get('PATH', '')
for nodebin in (DATA / 'node').glob('*/bin'):
    ENV['PATH'] = str(nodebin) + ':' + ENV['PATH']


@contextmanager
def db():
    con = sqlite3.connect(DATA / 'workbench.sqlite3', timeout=20)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def initialize(seed=True):
    with db() as c:
        c.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS accounts (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
          enabled INTEGER DEFAULT 1, auto_record INTEGER DEFAULT 1, status TEXT DEFAULT 'pending',
          last_check REAL, next_check REAL DEFAULT 0, error TEXT DEFAULT '', browser_status TEXT DEFAULT '未启动', created REAL);
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, account_id TEXT, started REAL, ended REAL, status TEXT, path TEXT,
          error TEXT DEFAULT '', bytes INTEGER DEFAULT 0, segment_seconds INTEGER DEFAULT 1800);
        CREATE TABLE IF NOT EXISTS comments (
          id INTEGER PRIMARY KEY, account_id TEXT, session_id TEXT, event_id TEXT, observed_at REAL,
          offset REAL, user TEXT, text TEXT, source TEXT DEFAULT 'browser_dom', UNIQUE(account_id,event_id));
        CREATE TABLE IF NOT EXISTS metrics (
          id INTEGER PRIMARY KEY, account_id TEXT, session_id TEXT, observed_at REAL, online INTEGER,
          likes INTEGER, viewers INTEGER);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, at REAL, account_id TEXT, level TEXT, message TEXT);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        ''')
        if 'segment_seconds' not in {r[1] for r in c.execute('PRAGMA table_info(sessions)')}:
            c.execute('ALTER TABLE sessions ADD COLUMN segment_seconds INTEGER DEFAULT 1800')
        if 'deleted_at' not in {r[1] for r in c.execute('PRAGMA table_info(accounts)')}:
            c.execute('ALTER TABLE accounts ADD COLUMN deleted_at REAL')
        for table, columns in {
            'accounts': {'failures': 'INTEGER DEFAULT 0', 'last_success': 'REAL', 'browser_seen': 'REAL', 'verification_required': 'INTEGER DEFAULT 0'},
            'sessions': {'storage_root': "TEXT DEFAULT ''", 'note': "TEXT DEFAULT ''", 'favorite': 'INTEGER DEFAULT 0', 'sync_offset': 'REAL DEFAULT 0'},
        }.items():
            existing = {r[1] for r in c.execute('PRAGMA table_info(' + table + ')')}
            for key, declaration in columns.items():
                if key not in existing:
                    c.execute('ALTER TABLE ' + table + ' ADD COLUMN ' + key + ' ' + declaration)
        c.execute('CREATE TABLE IF NOT EXISTS markers(id TEXT PRIMARY KEY, session_id TEXT, offset REAL, label TEXT, created REAL)')
        c.execute("UPDATE accounts SET verification_required=1 WHERE platform='kuaishou' AND error LIKE '快手要求登录或安全验证%'")
        c.execute("UPDATE accounts SET status='pending',next_check=0 WHERE enabled=1 AND deleted_at IS NULL AND verification_required=0")
        for k, v in {'stall_seconds': 90, 'recordings_path': str(RECORDINGS), 'notifications': False, 'interval' : 60, 'quality': 'OD', 'segment_minutes': 30, 'min_free_gb': 3}.items():
            c.execute('INSERT OR IGNORE INTO settings VALUES (?,?)', (k, json.dumps(v)))
        interrupted = c.execute("SELECT id,account_id FROM sessions WHERE status='recording'").fetchall()
        for row in interrupted:
            c.execute('INSERT INTO events(at,account_id,level,message) VALUES(?,?,?,?)', (time.time(), row['account_id'], 'error', '服务意外退出后已恢复监控；前一场录制可能存在缺口'))
        c.execute("UPDATE sessions SET status='interrupted',ended=?,error='服务中断，素材已保留，恢复后重新检测' WHERE status='recording'", (time.time(),))


def settings():
    with db() as c:
        return {r['key']: json.loads(r['value']) for r in c.execute('SELECT * FROM settings')}


def recording_root():
    return Path(settings().get('recordings_path', str(RECORDINGS))).expanduser().resolve()


def session_folder(row):
    return Path(row['storage_root'] or str(RECORDINGS)) / row['path']


def delete_session(sid):
    """Delete only an inactive session's own folder; retain historical analytics."""
    with LOCK, db() as c:
        row = c.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
        if not row:
            raise ValueError('素材不存在或已删除')
        if row['status'] == 'recording' or any(entry[1] == sid for entry in RECORDERS.values()):
            raise ValueError('该素材正在录制，请先暂停对应账号，等待录制结束后再删除')
        root = Path(row['storage_root'] or str(RECORDINGS)).resolve()
        relative = Path(row['path'])
        if not row['path'] or relative.is_absolute() or '..' in relative.parts:
            raise ValueError('素材路径异常，已阻止删除')
        folder = root / relative
        resolved = folder.resolve()
        if root not in resolved.parents or any(p.is_symlink() for p in (folder, *folder.parents) if p != root and root in p.parents):
            raise ValueError('素材路径异常，已阻止删除')
        if not root.is_dir():
            raise ValueError('素材保存目录不可用，请连接存储设备后重试')
        for other in c.execute('SELECT * FROM sessions WHERE id<>?', (sid,)):
            other_folder = session_folder(other).resolve()
            if resolved == other_folder or resolved in other_folder.parents or other_folder in resolved.parents:
                raise ValueError('素材目录与其他场次重叠，已阻止删除')
        if folder.exists():
            if not folder.is_dir():
                raise ValueError('素材路径不是文件夹，已阻止删除')
            shutil.rmtree(folder)
        c.execute('UPDATE comments SET session_id=NULL,offset=NULL WHERE session_id=?', (sid,))
        c.execute('UPDATE metrics SET session_id=NULL WHERE session_id=?', (sid,))
        c.execute('DELETE FROM markers WHERE session_id=?', (sid,))
        c.execute('DELETE FROM sessions WHERE id=?', (sid,))
        c.execute('INSERT INTO events(at,account_id,level,message) VALUES(?,?,?,?)',
                  (time.time(), row['account_id'], 'info', '已删除一场录制素材及其视频分段，历史评论和指标保留'))


def event(account, message, level='info'):
    with db() as c:
        c.execute('INSERT INTO events(at,account_id,level,message) VALUES(?,?,?,?)', (time.time(), account, level, message))


def normalize_url(value):
    value = value.strip()
    p = urlparse(value)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
        raise ValueError('请填写完整的 HTTPS 平台链接')
    host = p.hostname
    if host in ('www.douyin.com', 'douyin.com', 'live.douyin.com'):
        rid = parse_qs(p.query).get('live_web_rid', [''])[0]
        if rid.isdigit():
            return 'douyin', 'https://live.douyin.com/' + rid
        if host == 'live.douyin.com' and re.fullmatch(r'/\d+/?', p.path):
            return 'douyin', 'https://live.douyin.com/' + p.path.strip('/')
        if re.fullmatch(r'/user/[A-Za-z0-9_-]+/?', p.path):
            return 'douyin', 'https://www.douyin.com' + p.path.rstrip('/')
        raise ValueError('请使用抖音直播间链接，或包含 live_web_rid 的分享链接')
    if host in ('www.kuaishou.com', 'live.kuaishou.com', 'kuaishou.com'):
        m = re.fullmatch(r'/(?:u|profile)/([A-Za-z0-9_-]+)/?', p.path)
        if m:
            return 'kuaishou', 'https://live.kuaishou.com/u/' + m[1]
    raise ValueError('仅支持抖音和快手账号主页或直播间链接')


def browser_credentials(a, cfg):
    cookie = cfg.get('cookie_' + a['platform'], '')
    agent = None
    if a['platform'] == 'kuaishou' and not cookie:
        path = DATA / 'browser_sessions' / (a['id'] + '.json')
        try:
            session = json.loads(path.read_text())
            if not isinstance(session, dict):
                return {'cookie': cookie, 'user_agent': agent}
            cookie = session.get('cookie', '')
            agent = session.get('user_agent')
        except (OSError, ValueError, TypeError):
            pass
    return {'cookie': cookie, 'user_agent': agent}


def check_account(a):
    aid = a['id']
    retry_after = 120
    verification_required = False
    try:
        cfg = settings()
        process = subprocess.run([sys.executable, str(ROOT / 'resolver.py')],
            input=json.dumps({**a, **browser_credentials(a, cfg), 'quality': cfg['quality'],
                              'browser_probe_path': str(DATA / 'browser_probes' / aid) if a['platform'] == 'kuaishou' else None}),
            text=True, capture_output=True, timeout=45, env=ENV)
        lines = [x[7:] for x in process.stdout.splitlines() if x.startswith('RESULT:')]
        result = json.loads(lines[-1]) if lines else {'error': '解析进程未返回结果，请检查依赖与网络'}
        if result.get('error'):
            verification_required = a['platform'] == 'kuaishou' and result.get('error_code') in ('verification_required', 'login_or_verification')
            retry_after = min(1800, max(120, int(result.get('retry_after', 120))))
            raise RuntimeError(result['error'])
        now = time.time()
        with LOCK:
            with db() as c:
                fresh = c.execute('SELECT * FROM accounts WHERE id=?', (aid,)).fetchone()
                if not fresh or fresh['deleted_at'] is not None or not fresh['enabled'] or STOP.is_set():
                    return
                c.execute('UPDATE accounts SET status=?,last_check=?,next_check=?,error=? WHERE id=?',
                          ('live' if result['is_live'] else 'offline', now, now + max(cfg['interval'], 60 if a['platform'] == 'kuaishou' else 30), '', aid))
                c.execute('UPDATE accounts SET failures=0,last_success=?,verification_required=0 WHERE id=?', (now, aid))
            if fresh['failures']:
                event(aid, '平台连接已恢复，继续自动监控')
            if result['is_live'] and fresh['auto_record'] and aid not in RECORDERS:
                stream_url = result.get('stream_url')
                if not stream_url:
                    raise RuntimeError('已开播，但平台未返回可录制的视频流')
                start_recording(dict(fresh), stream_url, cfg)
            elif not result['is_live']:
                stop_recording(aid)
    except Exception as exc:
        # Do not persist signed URLs/cookies or raw platform error bodies.
        error = re.sub(r'https?://\S+', '[平台地址]', str(exc))[:350]
        with db() as c:
            previous = c.execute('SELECT error,failures,enabled,deleted_at FROM accounts WHERE id=?', (aid,)).fetchone()
            if not previous or not previous['enabled'] or previous['deleted_at'] is not None:
                return
            failures = previous['failures'] + 1
            c.execute('UPDATE accounts SET failures=?,verification_required=? WHERE id=?', (failures, int(verification_required), aid))
            c.execute("UPDATE accounts SET status='error',last_check=?,next_check=?,error=? WHERE id=?",
                      (time.time(), time.time() + min(1800 if retry_after > 120 else 900, max(settings()['interval'], retry_after) * 2 ** min(failures - 1, 3)), error, aid))
        if previous and previous['error'] != error:
            event(aid, error, 'error')
    finally:
        with LOCK:
            BUSY.discard(aid)


def start_recording(a, url, cfg):
    ffmpeg = shutil.which('ffmpeg', path=ENV['PATH'])
    if not ffmpeg:
        raise RuntimeError('未安装 FFmpeg，无法录制')
    if shutil.disk_usage(recording_root()).free < cfg['min_free_gb'] * 1024 ** 3:
        raise RuntimeError('磁盘剩余空间低于设定阈值，已暂停新录制')
    if urlparse(url).scheme not in ('https', 'http') or any(ch in url for ch in '\r\n'):
        raise RuntimeError('平台返回了无效视频流')
    sid = uuid.uuid4().hex
    root = recording_root()
    safe_name = re.sub(r'[^\w\-]', '_', a['name'])[:50]
    folder = root / (safe_name + '_' + a['id'][:8]) / time.strftime('%Y-%m-%d') / sid
    folder.mkdir(parents=True)
    referer = 'https://live.douyin.com/' if a['platform'] == 'douyin' else 'https://live.kuaishou.com/'
    command = [ffmpeg, '-hide_banner', '-loglevel', 'warning', '-nostdin', '-y',
        '-rw_timeout', '20000000', '-user_agent', 'Mozilla/5.0', '-referer', referer,
        '-i', url, '-map', '0:v:0?', '-map', '0:a:0?', '-c', 'copy', '-bsf:a', 'aac_adtstoasc',
        '-f', 'segment', '-segment_time', str(cfg['segment_minutes'] * 60), '-reset_timestamps', '1',
        '-segment_list', str(folder / 'segments.csv'), '-segment_list_type', 'csv',
        '-segment_format', 'mp4', '-segment_format_options', 'movflags=frag_keyframe+empty_moov+default_base_moof',
        str(folder / 'part-%04d.mp4')]
    log = open(folder / 'ffmpeg.log', 'w')
    try:
        proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=log, env=ENV)
    except Exception:
        log.close()
        raise
    started = time.time()
    with db() as c:
        c.execute('INSERT INTO sessions(id,account_id,started,status,path,segment_seconds) VALUES(?,?,?,?,?,?)',
                  (sid, a['id'], started, 'recording', str(folder.relative_to(root)), cfg['segment_minutes'] * 60))
        c.execute('UPDATE sessions SET storage_root=? WHERE id=?', (str(root), sid))
    RECORDERS[a['id']] = (proc, sid, log, started)
    GROWTH[a['id']] = {'size': 0, 'at': started, 'folder': folder}
    event(a['id'], '已启动录制，视频按设定时长自动分段')
    try:
        open_browser(a)
        # An offline room can remain on its old page after the stream starts.
        # Refresh the existing background page once, without opening a window.
        if a['platform'] == 'kuaishou' and a.get('status') != 'live':
            control = DATA / 'browser_controls' / (a['id'] + '.txt')
            control.parent.mkdir(exist_ok=True, mode=0o700)
            temporary = control.with_suffix('.tmp')
            temporary.write_text(sid)
            temporary.replace(control)
    except Exception:
        BROWSER_RETRY[a['id']] = time.time() + (5 if a['platform'] == 'douyin' else 120)
        event(a['id'], '评论采集浏览器启动失败，将自动重试；视频录制继续', 'error')


def finish_recording(aid, reason=None):
    entry = RECORDERS.pop(aid, None)
    GROWTH.pop(aid, None)
    if not entry:
        return
    proc, sid, log, _ = entry
    log.close()
    with db() as c:
        row = c.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
        files = list(session_folder(row).glob('*.mp4'))
        size = sum(f.stat().st_size for f in files)
        state = 'completed' if size > 1024 and (proc.returncode == 0 or reason) else 'failed'
        msg = reason or ('' if state == 'completed' else 'FFmpeg 未生成有效视频，请检查直播流或录制日志')
        c.execute('UPDATE sessions SET ended=?,status=?,bytes=?,error=? WHERE id=?', (time.time(), state, size, msg, sid))
    event(aid, msg or '本段录制结束', 'error' if state == 'failed' else 'info')


def stop_recording(aid):
    entry = RECORDERS.get(aid)
    if entry:
        proc = entry[0]
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        finish_recording(aid, '已结束录制')


def browser_reader(a, proc):
    aid = a['id']
    try:
        for line in proc.stdout:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            now = item.get('observed_at', time.time())
            with LOCK:
                recording = RECORDERS.get(aid)
                sid = recording[1] if recording else None
                offset = max(0, now - recording[3]) if recording else None
            with LOCK, db() as c:
                if aid in BROWSERS and BROWSERS[aid] is not proc:
                    continue
                active = c.execute('SELECT 1 FROM accounts WHERE id=? AND deleted_at IS NULL AND enabled=1', (aid,)).fetchone()
                if not active:
                    continue
                c.execute('UPDATE accounts SET browser_seen=? WHERE id=?', (time.time(), aid))
                if item['kind'] in ('status', 'error'):
                    c.execute('UPDATE accounts SET browser_status=? WHERE id=?', (item['message'], aid))
                elif item['kind'] == 'comment':
                    c.execute('INSERT OR IGNORE INTO comments(account_id,session_id,event_id,observed_at,offset,user,text) VALUES(?,?,?,?,?,?,?)',
                        (aid, sid, item['event_id'], now, offset, item['user'], item['text']))
                elif item['kind'] == 'metric':
                    c.execute('INSERT INTO metrics(account_id,session_id,observed_at,online,likes,viewers) VALUES(?,?,?,?,?,?)',
                        (aid, sid, now, item.get('online'), item.get('likes'), item.get('viewers')))
    finally:
        proc.wait()
        with LOCK:
            if BROWSERS.get(aid) is proc:
                BROWSERS.pop(aid, None)
                BROWSER_VISIBLE.pop(aid, None)
                BROWSER_STARTED.pop(aid, None)
                with db() as c:
                    c.execute("UPDATE accounts SET browser_status='采集浏览器已关闭' WHERE id=? AND browser_status NOT LIKE '%Executable%'", (aid,))


def stop_browser(aid):
    with LOCK:
        proc = BROWSERS.pop(aid, None)
        BROWSER_VISIBLE.pop(aid, None)
        BROWSER_STARTED.pop(aid, None)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def open_browser(a, visible=None):
    with LOCK:
        existing = BROWSERS.get(a['id'])
        if existing and existing.poll() is None:
            # Automatic checks reuse the collector; only an explicit user action switches mode.
            if visible is None or BROWSER_VISIBLE.get(a['id']) == visible:
                return
            stop_browser(a['id'])
        if visible is None:
            visible = a['platform'] != 'kuaishou'
        control = DATA / 'browser_controls' / (a['id'] + '.txt')
        control.unlink(missing_ok=True)
        proc = subprocess.Popen([sys.executable, str(ROOT / 'browser_collector.py')],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=ENV)
        config = {'profile': str(DATA / 'profiles' / a['id']), 'url': a['url'], 'visible': visible,
                  'control_path': str(control),
                  'probe_path': str(DATA / 'browser_probes' / a['id']) if a['platform'] == 'kuaishou' else None,
                  'user_agent': browser_credentials(a, settings()).get('user_agent'),
                  'session_path': str(DATA / 'browser_sessions' / (a['id'] + '.json')) if a['platform'] == 'kuaishou' else None}
        proc.stdin.write(json.dumps(config))
        proc.stdin.close()
        BROWSERS[a['id']] = proc
        BROWSER_VISIBLE[a['id']] = visible
        BROWSER_STARTED[a['id']] = time.time()
        BROWSER_RETRY[a['id']] = time.time() + (5 if a['platform'] == 'douyin' else 120)
        threading.Thread(target=browser_reader, args=(a, proc), daemon=True).start()
    with db() as c:
        c.execute('UPDATE accounts SET browser_status=? WHERE id=?', ('正在打开登录 / 采集窗口' if visible else '正在连接后台采集', a['id']))


def monitor_once():
    global HEARTBEAT
    HEARTBEAT = time.time()
    with LOCK:
        for aid, entry in list(RECORDERS.items()):
            growth = GROWTH.get(aid)
            if growth:
                size = sum(f.stat().st_size for f in growth['folder'].glob('*.mp4'))
                if size > growth['size']:
                    growth.update(size=size, at=time.time())
                if time.time() - growth['at'] > settings()['stall_seconds']:
                    sid = entry[1]
                    stop_recording(aid)
                    with db() as c:
                        c.execute("UPDATE sessions SET status='interrupted',error='视频停止写入，已中断并重新拉流' WHERE id=?", (sid,))
                        c.execute('UPDATE accounts SET next_check=0 WHERE id=?', (aid,))
                    event(aid, '录制超过阈值未增长，已重新请求视频流；该时段可能缺失', 'error')
                    continue
            if entry[0].poll() is not None:
                finish_recording(aid)
                with db() as c:
                    c.execute('UPDATE accounts SET next_check=? WHERE id=?', (time.time() + 5, aid))
            elif growth and shutil.disk_usage(growth['folder']).free < settings()['min_free_gb'] * 1024 ** 3:
                stop_recording(aid)
                event(aid, '磁盘空间不足，录制已安全停止', 'error')
        with db() as c:
            active_accounts = [dict(r) for r in c.execute('SELECT * FROM accounts WHERE deleted_at IS NULL AND enabled=1')]
        for a in active_accounts:
            aid = a['id']
            if a['verification_required']:
                continue
            needs_browser = aid in RECORDERS or a['platform'] == 'kuaishou'
            if not needs_browser or time.time() < BROWSER_RETRY.get(aid, 0):
                continue
            proc = BROWSERS.get(aid)
            last_activity = max(a['browser_seen'] or 0, BROWSER_STARTED.get(aid, 0))
            if not proc or proc.poll() is not None or time.time() - last_activity > 120:
                BROWSER_RETRY[aid] = time.time() + (5 if a['platform'] == 'douyin' else 120)
                stop_browser(aid)
                open_browser(a)
                event(aid, '后台采集连接恢复中；需要登录时请手动打开采集浏览器' if a['platform'] == 'kuaishou' else '评论采集连接恢复中，请检查浏览器登录状态')
        with db() as c:
            accounts = [dict(r) for r in c.execute('SELECT * FROM accounts WHERE deleted_at IS NULL AND enabled=1 AND verification_required=0 AND next_check<=?', (time.time(),))]
        for a in accounts:
            if a['id'] not in BUSY:
                BUSY.add(a['id'])
                threading.Thread(target=check_account, args=(a,), daemon=True).start()


def monitor():
    while not STOP.wait(2):
        try:
            monitor_once()
        except Exception as exc:
            event(None, '监控循环异常，2 秒后重试：' + type(exc).__name__, 'error')


def decorate_sessions(c, sessions):
    for s in sessions:
        folder = session_folder(s)
        s['markers'] = [dict(r) for r in c.execute('SELECT * FROM markers WHERE session_id=? ORDER BY offset', (s['id'],))]
        segment_times = {}
        if (folder / 'segments.csv').exists():
            try:
                with (folder / 'segments.csv').open() as f:
                    for row in csv.reader(f):
                        if len(row) == 3:
                            segment_times[Path(row[0]).name] = (float(row[1]), float(row[2]))
            except (OSError, ValueError):
                pass
        s['files'] = [{'name': f.name, 'bytes': f.stat().st_size,
                       'url': '/media/' + s['id'] + '/' + f.name,
                       'start': segment_times.get(f.name, (i * s['segment_seconds'], None))[0],
                       'end': segment_times.get(f.name, (None, None))[1]}
                      for i, f in enumerate(sorted(folder.glob('*.mp4')))]
        s['bytes'] = sum(f['bytes'] for f in s['files'])
    return sessions


def public_state():
    with db() as c:
        accounts = [dict(r) for r in c.execute('SELECT * FROM accounts WHERE deleted_at IS NULL ORDER BY created')]
        for a in accounts:
            a['recording'] = a['id'] in RECORDERS
            a['last_write'] = GROWTH.get(a['id'], {}).get('at') if GROWTH.get(a['id'], {}).get('size') else None
            a['browser_visible'] = BROWSER_VISIBLE.get(a['id'])
            a['browser_stale'] = time.time() - (a['browser_seen'] or 0) > 15
            a['checking'] = a['id'] in BUSY
            session_path = DATA / 'browser_sessions' / (a['id'] + '.json')
            a['browser_session_updated'] = session_path.stat().st_mtime if a['platform'] == 'kuaishou' and session_path.exists() else None
            a['recording_health'] = ('starting' if not GROWTH.get(a['id'], {}).get('size') else ('stalled' if time.time() - (a['last_write'] or 0) > 20 else 'writing')) if a['recording'] else 'idle'
            a['status_stale'] = not a['last_check'] or time.time() - a['last_check'] > max(settings()['interval'] * 2, 120)
            a['metrics'] = dict(c.execute('SELECT * FROM metrics WHERE account_id=? ORDER BY id DESC LIMIT 1', (a['id'],)).fetchone() or {})
            a['metrics_updated'] = a['metrics'].get('observed_at')
            a['metrics_stale'] = a['status'] != 'live' or not a['enabled'] or a['status_stale'] or time.time() - (a['metrics_updated'] or 0) > 30
            if a['metrics_stale']:
                a['metrics'] = {}
            a['comments_count'] = c.execute('SELECT COUNT(*) FROM comments WHERE account_id=?', (a['id'],)).fetchone()[0]
            a['last_comment_at'] = c.execute('SELECT MAX(observed_at) FROM comments WHERE account_id=?', (a['id'],)).fetchone()[0]
        sessions = [dict(r) for r in c.execute('SELECT s.*,a.name,a.platform FROM sessions s LEFT JOIN accounts a ON a.id=s.account_id ORDER BY s.started DESC LIMIT 200')]
        decorate_sessions(c, sessions)
        events = [dict(r) for r in c.execute('SELECT e.*,a.name FROM events e LEFT JOIN accounts a ON a.id=e.account_id ORDER BY e.id DESC LIMIT 80')]
        comments = [dict(r) for r in c.execute('SELECT c.*,a.name,a.platform FROM comments c LEFT JOIN accounts a ON a.id=c.account_id ORDER BY c.id DESC LIMIT 300')]
        total_comments = c.execute('SELECT count(*) FROM comments').fetchone()[0]
    cfg = settings()
    try:
        disk = shutil.disk_usage(recording_root())
        free_gb, disk_percent = round(disk.free / 1024 ** 3, 1), round(disk.used / disk.total * 100, 1)
    except OSError:
        free_gb, disk_percent = None, 0
    return {'token': TOKEN, 'accounts': accounts, 'sessions': sessions, 'events': events, 'comments': comments,
            'total_comments': total_comments, 'settings': {k: v for k, v in cfg.items() if not k.startswith('cookie_')},
            'cookie_set': {p: bool(cfg.get('cookie_' + p)) for p in ('douyin', 'kuaishou')},
            'system': {'ffmpeg': bool(shutil.which('ffmpeg', path=ENV['PATH'])),
                       'free_gb': free_gb, 'disk_percent': disk_percent,
                       'recordings_path': str(recording_root()), 'time': time.time(), 'heartbeat': HEARTBEAT, 'started': STARTED, 'supervised': bool(os.environ.get('CAPTURE_SUPERVISED')), 'prevent_idle_sleep': bool(os.environ.get('CAPTURE_CAFFEINATED')), 'autostart': (Path.home() / 'Library/LaunchAgents/local.live-workbench.plist').exists()}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get('Host', '').split(':')[0] in ('localhost', '127.0.0.1')

    def do_GET(self):
        if not self.allowed():
            return self.send({'error': 'Invalid host'}, 403)
        parsed = urlparse(self.path)
        if parsed.path == '/api/health':
            return self.send({'ok': time.time() - HEARTBEAT < 45, 'heartbeat': HEARTBEAT})
        if parsed.path == '/api/state':
            return self.send(public_state())
        if parsed.path in ('/api/library', '/api/comments'):
            query = parse_qs(parsed.query)
            q = query.get('q', [''])[0][:200]
            page = max(0, min(1000000, int(query.get('page', ['0'])[0]) if query.get('page', ['0'])[0].isdigit() else 0))
            clauses, values = ['1=1'], []
            if parsed.path == '/api/library':
                if q:
                    clauses.append('(instr(a.name,?) OR instr(s.note,?) OR EXISTS(SELECT 1 FROM comments c WHERE c.session_id=s.id AND instr(c.text,?)) OR EXISTS(SELECT 1 FROM markers m WHERE m.session_id=s.id AND instr(m.label,?)))')
                    values.extend([q]*4)
                if query.get('day', [''])[0]:
                    clauses.append("date(s.started,'unixepoch','+8 hours')=?")
                    values.append(query['day'][0])
                if query.get('favorite', [''])[0] == '1':
                    clauses.append('s.favorite=1')
                if query.get('id', [''])[0]:
                    clauses.append('s.id=?'); values.append(query['id'][0])
                sql = ' FROM sessions s LEFT JOIN accounts a ON a.id=s.account_id WHERE ' + ' AND '.join(clauses)
                with db() as c:
                    total = c.execute('SELECT count(*)'+sql, values).fetchone()[0]
                    rows = [dict(r) for r in c.execute('SELECT s.*,a.name,a.platform'+sql+' ORDER BY s.started DESC LIMIT 30 OFFSET ?', values+[page*30])]
                    decorate_sessions(c, rows)
            else:
                if q:
                    clauses.append('(instr(c.text,?) OR instr(c.user,?))'); values.extend([q,q])
                if query.get('account', [''])[0]:
                    clauses.append('c.account_id=?'); values.append(query['account'][0])
                sql = ' FROM comments c LEFT JOIN accounts a ON a.id=c.account_id WHERE ' + ' AND '.join(clauses)
                with db() as c:
                    total = c.execute('SELECT count(*)'+sql, values).fetchone()[0]
                    rows = [dict(r) for r in c.execute('SELECT c.*,a.name,a.platform'+sql+' ORDER BY c.id DESC LIMIT 100 OFFSET ?', values+[page*100])]
            return self.send({'rows': rows, 'total': total, 'page': page})
        if parsed.path == '/api/series':
            aid = parse_qs(parsed.query).get('account', [''])[0]
            with db() as c:
                rows = [dict(r) for r in c.execute('SELECT * FROM (SELECT * FROM metrics WHERE account_id=? ORDER BY id DESC LIMIT 240) ORDER BY id', (aid,))]
            return self.send(rows)
        if parsed.path == '/api/export':
            query = parse_qs(parsed.query)
            kind = query.get('kind', ['comments'])[0]
            if kind not in ('comments', 'metrics', 'sessions'):
                return self.send({'error': '无效导出类型'}, 400)
            aid = query.get('account', [''])[0]
            with db() as c:
                rows = [dict(r) for r in c.execute('SELECT * FROM ' + kind + (' WHERE account_id=?' if aid else ''), (aid,) if aid else ())]
            stream = io.StringIO()
            if rows:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                for row in rows:
                    # Prevent spreadsheet formula injection from untrusted chat text.
                    writer.writerow({k: ("'" + v if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')) else v) for k, v in row.items()})
            body = ('\ufeff' + stream.getvalue()).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/csv; charset=utf-8')
            self.send_header('Content-Disposition', 'attachment; filename="' + kind + '.csv"')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path.startswith('/media/'):
            parts = parsed.path[7:].split('/')
            with db() as c:
                row = c.execute('SELECT * FROM sessions WHERE id=?', (parts[0],)).fetchone()
            if row and len(parts) == 2:
                root, relative = session_folder(row), parts[1]
            else:
                root, relative = RECORDINGS, parsed.path[7:]
        else:
            root, relative = ROOT / 'static', parsed.path.lstrip('/') or 'index.html'
        path = (root / relative).resolve()
        if root.resolve() not in path.parents or not path.is_file() or (parsed.path.startswith('/media/') and path.suffix != '.mp4'):
            return self.send({'error': '文件不存在'}, 404)
        size = path.stat().st_size
        start, end, partial = 0, max(0, size - 1), False
        requested = self.headers.get('Range')
        if requested:
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', requested)
            if not m or not size:
                return self.send({'error': '无效范围'}, 416)
            if m[1]:
                start, end = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
            elif m[2]:
                start = max(0, size - int(m[2]))
            if start >= size or end < start:
                return self.send({'error': '范围超出文件'}, 416)
            partial = True
        self.send_response(206 if partial else 200)
        self.send_header('Content-Type', mimetypes.guess_type(path)[0] or 'application/octet-stream')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        length = end - start + 1 if size else 0
        self.send_header('Content-Length', str(length))
        self.end_headers()
        try:
            with path.open('rb') as f:
                f.seek(start)
                remaining = length
                while remaining:
                    block = f.read(min(65536, remaining))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Workbench-Token') != TOKEN:
            return self.send({'error': '请求校验失败，请刷新页面'}, 403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length > 65536:
                raise ValueError('请求内容过大')
            body = json.loads(self.rfile.read(length) or '{}')
            path = urlparse(self.path).path
            if path == '/api/accounts':
                platform, url = normalize_url(body.get('url', ''))
                name = body.get('name', '').strip()[:80] or url.rsplit('/', 1)[-1]
                with LOCK, db() as c:
                    previous = c.execute('SELECT * FROM accounts WHERE url=?', (url,)).fetchone()
                    if previous and previous['deleted_at'] is not None:
                        c.execute("UPDATE accounts SET deleted_at=NULL,enabled=1,auto_record=1,status='pending',next_check=0,last_check=NULL,error='',name=?,browser_status='未启动' WHERE id=?", (name, previous['id']))
                    else:
                        c.execute('INSERT INTO accounts(id,name,platform,url,created) VALUES(?,?,?,?,?)', (uuid.uuid4().hex, name, platform, url, time.time()))
            elif path == '/api/session/delete':
                if body.get('confirm') is not True:
                    raise ValueError('请先确认删除这场素材及全部视频分段')
                delete_session(body.get('id'))
            elif path == '/api/session':
                with db() as c:
                    row = c.execute('SELECT * FROM sessions WHERE id=?', (body.get('id'),)).fetchone()
                    if not row:
                        raise ValueError('素材不存在')
                    if 'note' in body:
                        c.execute('UPDATE sessions SET note=? WHERE id=?', (str(body['note'])[:2000], row['id']))
                    if 'favorite' in body:
                        c.execute('UPDATE sessions SET favorite=? WHERE id=?', (int(bool(body['favorite'])), row['id']))
                    if 'sync_offset' in body:
                        value = float(body['sync_offset'])
                        if not math.isfinite(value) or abs(value) > 600:
                            raise ValueError('校准范围为 -600 到 600 秒')
                        c.execute('UPDATE sessions SET sync_offset=? WHERE id=?', (value, row['id']))
                    if 'marker' in body:
                        offset = float(body['marker']['offset'])
                        if not math.isfinite(offset) or offset < 0 or offset > (row['ended'] or time.time()) - row['started'] + 60:
                            raise ValueError('标记时间超出素材范围')
                        c.execute('INSERT INTO markers VALUES(?,?,?,?,?)', (uuid.uuid4().hex, row['id'], offset, str(body['marker']['label'])[:200], time.time()))
            elif path == '/api/autostart':
                import service_control
                service_control.autostart(bool(body.get('enabled')))
            elif path == '/api/settings':
                valid = {'stall_seconds': (30, 600), 'interval': (30, 3600), 'segment_minutes': (1, 180), 'min_free_gb': (1, 1000)}
                updates = {}
                for k, (low, high) in valid.items():
                    if k in body:
                        n = int(body[k])
                        if not low <= n <= high:
                            raise ValueError(f'{k} 超出允许范围 {low}–{high}')
                        updates[k] = n
                if 'notifications' in body:
                    updates['notifications'] = body['notifications'] in (True, 'true', 'on')
                if body.get('recordings_path'):
                    folder = Path(body['recordings_path']).expanduser()
                    if not folder.is_absolute():
                        raise ValueError('保存目录必须为绝对路径')
                    folder.mkdir(parents=True, exist_ok=True)
                    probe = folder / ('.write-test-' + uuid.uuid4().hex)
                    probe.write_text('')
                    probe.unlink()
                    updates['recordings_path'] = str(folder.resolve())
                if 'quality' in body:
                    if body['quality'] not in ('OD', 'UHD', 'HD', 'SD'):
                        raise ValueError('无效画质')
                    updates['quality'] = body['quality']
                for platform in ('douyin', 'kuaishou'):
                    key = 'cookie_' + platform
                    if key in body:
                        if '\n' in body[key] or '\r' in body[key]:
                            raise ValueError('Cookie 不能包含换行')
                        updates[key] = body[key].strip()
                with db() as c:
                    for k, v in updates.items():
                        c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (k, json.dumps(v)))
            elif path == '/api/account/action':
                with db() as c:
                    row = c.execute('SELECT * FROM accounts WHERE id=? AND deleted_at IS NULL', (body.get('id'),)).fetchone()
                if not row:
                    raise ValueError('账号不存在')
                a = dict(row)
                action = body.get('action')
                with LOCK:
                    if action == 'delete':
                        with db() as c:
                            c.execute('UPDATE accounts SET enabled=0,deleted_at=? WHERE id=?', (time.time(), a['id']))
                        stop_recording(a['id'])
                        browser = BROWSERS.get(a['id'])
                        if browser and browser.poll() is None:
                            browser.terminate()
                        event(a['id'], '已删除监控，历史素材与数据保留；可重新添加同一链接恢复监控')
                    elif action == 'browser':
                        open_browser(a, visible=True)
                    elif action == 'browser_background':
                        if a['verification_required']:
                            raise ValueError('快手验证尚未通过，请先完成验证并手动检测，避免切换浏览器打断验证')
                        open_browser(a, visible=False)
                    elif action == 'browser_stop':
                        stop_browser(a['id'])
                    elif action in ('pause', 'resume', 'check', 'auto_record'):
                        with db() as c:
                            if action in ('pause', 'resume'):
                                c.execute('UPDATE accounts SET enabled=?,next_check=0 WHERE id=?', (int(action == 'resume'), a['id']))
                                if action == 'resume':
                                    c.execute('UPDATE accounts SET verification_required=0 WHERE id=?', (a['id'],))
                            elif action == 'check':
                                if not a['enabled']:
                                    raise ValueError('请先恢复监控')
                                c.execute('UPDATE accounts SET next_check=0,verification_required=0 WHERE id=?', (a['id'],))
                            else:
                                c.execute('UPDATE accounts SET auto_record=? WHERE id=?', (int(not a['auto_record']), a['id']))
                        if action == 'pause' or (action == 'auto_record' and a['auto_record']):
                            stop_recording(a['id'])
                        if action == 'pause':
                            stop_browser(a['id'])
                    else:
                        raise ValueError('未知操作')
            else:
                return self.send({'error': '接口不存在'}, 404)
            self.send({'ok': True})
        except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as exc:
            self.send({'error': '该账号已存在' if isinstance(exc, sqlite3.IntegrityError) else str(exc)}, 400)
        except Exception:
            self.send({'error': '操作失败，请检查后台日志'}, 500)


def shutdown():
    STOP.set()
    with LOCK:
        for aid in list(RECORDERS):
            stop_recording(aid)
        for proc in list(BROWSERS.values()):
            if proc.poll() is None:
                proc.terminate()


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    initialize()
    signal.signal(signal.SIGTERM, lambda *_: (STOP.set(), threading.Thread(target=server.shutdown, daemon=True).start()))
    atexit.register(shutdown)
    threading.Thread(target=monitor, daemon=True).start()
    print(f'直播监控工作台 http://127.0.0.1:{PORT}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        shutdown()
