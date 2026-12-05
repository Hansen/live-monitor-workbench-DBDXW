"""Local request/reply channel for fresh checks in the collector's browser session."""
import asyncio
import json
import os
import time
import uuid
from pathlib import Path

from kuaishou_resolver import KuaishouAccessError, parse_page


def write_private(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as output:
        json.dump(value, output)
    temporary.replace(path)


async def request_probe(folder, url, timeout=28):
    folder = Path(folder)
    request = {'id': uuid.uuid4().hex, 'url': url, 'requested_at': time.time()}
    write_private(folder / 'request.json', request)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            reply = json.loads((folder / 'response.json').read_text())
            if reply.get('id') == request['id'] and reply.get('url') == url:
                if reply.get('error'):
                    raise KuaishouAccessError(reply['error'], reply.get('error_code', 'browser_error'), reply.get('retry_after', 120))
                return reply['data']
        except (OSError, ValueError, KeyError):
            pass
        await asyncio.sleep(.2)
    raise KuaishouAccessError('采集浏览器未及时返回开播状态，正在自动恢复；不能据此判断未开播', 'browser_timeout')


async def serve_probe(page, folder, url):
    folder = Path(folder)
    handled = None
    probe_page = None
    while True:
        try:
            request = json.loads((folder / 'request.json').read_text())
        except (OSError, ValueError):
            await asyncio.sleep(.25)
            continue
        if request.get('id') == handled or request.get('url') != url or time.time() - request.get('requested_at', 0) > 30:
            await asyncio.sleep(.25)
            continue
        handled = request['id']
        reply = {'id': handled, 'url': url}
        try:
            # A normal document navigation keeps Chrome's same-context session.
            # A separate reusable tab avoids reloading the live comment page.
            if probe_page is None or probe_page.is_closed():
                probe_page = await page.context.new_page()
            response = await probe_page.goto(url, wait_until='domcontentloaded', timeout=20000)
            if response is None or not response.ok:
                raise RuntimeError('No successful room response')
            html = await asyncio.wait_for(response.text(), timeout=2)
            reply['data'] = parse_page(html, url)
        except KuaishouAccessError as exc:
            reply.update(error=str(exc), error_code=exc.code, retry_after=exc.retry_after)
        except Exception:
            reply.update(error='浏览器内直播状态请求失败，将自动重试', error_code='browser_request_failed', retry_after=120)
        reply['observed_at'] = time.time()
        write_private(folder / 'response.json', reply)
