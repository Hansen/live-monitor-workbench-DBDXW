import asyncio
import json
import tempfile
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from browser_probe import request_probe, serve_probe, write_private
from kuaishou_resolver import KuaishouAccessError
from resolver import resolve

URL='https://live.kuaishou.com/u/sampleprincipal001'
def html(live=False, error=None):
    item={'author':{'name':'示例主播','principalId':'sampleprincipal001'}, 'isLiving':live,
          'liveStream':{'playUrls':{'h264':{'adaptationSet':{'representation':[{'bitrate':2000,'url':'https://example.com/live.flv'}]}}}} if live else {},
          'errorType':error or {}}
    return 'window.__INITIAL_STATE__='+json.dumps({'liveroom':{'playList':[item]}})

class ProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_browser_offline_then_live_uses_new_reply_and_quality_selection(self):
        class Page:
            body=html()
            calls=0
            @property
            def context(self): return self
            async def new_page(self): return self
            def is_closed(self): return False
            async def goto(self, url, **kwargs):
                self.calls+=1
                assert url==URL
                return self
            ok=True
            async def text(self): return self.body
        with tempfile.TemporaryDirectory() as folder:
            page=Page(); task=asyncio.create_task(serve_probe(page, folder, URL))
            try:
                with patch('streamget.requests.async_http.async_req', side_effect=AssertionError('Independent HTTP forbidden')):
                    config={'platform':'kuaishou','url':URL,'browser_probe_path':folder}
                    self.assertFalse((await resolve(config))['is_live'])
                    page.body=html(True)
                    result=await resolve(config)
                    self.assertTrue(result['is_live'])
                    self.assertEqual(result['stream_url'],'https://example.com/live.flv')
                    self.assertEqual(page.calls,2)
                self.assertEqual((Path(folder)/'response.json').stat().st_mode & 0o777, 0o600)
            finally:
                task.cancel(); await asyncio.gather(task,return_exceptions=True)

    async def test_verification_stays_error_and_never_becomes_offline(self):
        class Page:
            @property
            def context(self): return self
            async def new_page(self): return self
            def is_closed(self): return False
            async def goto(self, *args, **kwargs): return self
            ok=True
            async def text(self): return html(error={'type':400002,'title':'请完成滑块验证','content':'浏览其他内容'})
        with tempfile.TemporaryDirectory() as folder:
            task=asyncio.create_task(serve_probe(Page(),folder,URL))
            try:
                with self.assertRaises(KuaishouAccessError) as cm:
                    await request_probe(folder,URL,timeout=2)
                self.assertEqual(cm.exception.code,'verification_required')
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True)

    async def test_stale_reply_is_not_accepted_when_collector_disconnected(self):
        with tempfile.TemporaryDirectory() as folder:
            write_private(Path(folder)/'response.json',{'id':'old','url':URL,'data':{'is_live':False}})
            with self.assertRaises(KuaishouAccessError) as cm:
                await request_probe(folder,URL,timeout=.1)
            self.assertEqual(cm.exception.code,'browser_timeout')
