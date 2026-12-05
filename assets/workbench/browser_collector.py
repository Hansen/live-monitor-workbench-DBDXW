"""Background browser companion with an explicit visible login mode. Only collects DOM-visible comments; no completeness claim."""
import asyncio
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

SCRIPT = r'''() => {
  const text = document.body.innerText;
  const parseNumber = value => {
    const m = String(value || '').match(/([0-9]+(?:[.,][0-9]+)?\s*[万亿wW]?)/);
    if (!m) return null;
    return Math.round(parseFloat(m[1].replaceAll(',', '')) * (/[万wW]/.test(m[1]) ? 10000 : /亿/.test(m[1]) ? 100000000 : 1));
  };
  const number = label => {
    const m = text.match(new RegExp('([0-9]+(?:[.,][0-9]+)?\\s*[万亿wW]?)\\s*' + '(?:' + label + ')')) || text.match(new RegExp('(?:' + label + ')' + '\\s*[:：]?\\s*([0-9]+(?:[.,][0-9]+)?\\s*[万亿wW]?)'));
    if (!m) return null;
    const n = parseFloat(m[1].replaceAll(',', ''));
    return Math.round(n * (/[万wW]/.test(m[1]) ? 10000 : /亿/.test(m[1]) ? 100000000 : 1));
  };
  const selectors = ['[data-e2e="chat-message"]', '[data-e2e="webcast-chatroom-message"]', '.webcast-chatroom___item', '.chat-item', '.live-chat-item', '.comment-item', '.comment-cell'];
  const nodes = [...new Set(selectors.flatMap(s => [...document.querySelectorAll(s)]))];
  window.__captureNodes ||= new WeakMap();
  window.__captureSeq ||= 0;
  window.__captureDoc ||= String(Date.now()) + '-' + Math.random().toString(36).slice(2);
  const comments = nodes.map(n => {
    const fingerprint = n.innerText.trim();
    let entry = window.__captureNodes.get(n);
    if (!entry || entry.text !== fingerprint) {entry = {text:fingerprint, id:++window.__captureSeq};window.__captureNodes.set(n,entry);}
    const full = n.innerText.trim();
    const user = n.querySelector('[data-e2e="chat-message-user"], .nickname, .user-name, [class*="nickname"]');
    const content = n.querySelector('[data-e2e="chat-message-text"], .content, .comment-content, .comment');
    const split = full.match(/^([^：:\n]{1,50})[：:]\s*([\s\S]+)/);
    return {id: n.getAttribute('data-id') || n.getAttribute('data-message-id') || 'dom-' + window.__captureDoc + '-' + entry.id, user: (user?.innerText?.trim() || split?.[1])?.replace(/[：:]$/, ''), text: content?.innerText?.trim() || split?.[2]};
  }).filter(x => x.user && x.text);
  const audience = document.querySelector('[data-e2e="live-room-audience"]');
  const likes = document.querySelector('.like-group');
  return {comments, online: audience ? parseNumber(audience.innerText) : number('人在线|在线人数|当前在线'), likes: likes ? parseNumber(likes.innerText) : number('本场点赞|点赞'), viewers: number('累计观看|人看过'), title: document.title, login: /扫码登录|验证码|需先\s*登录|立即登录|请完成安全验证/.test(text) || [...document.querySelectorAll('iframe')].some(e => /captcha/.test(e.src)), matched: nodes.length};
}'''


def launch_options(config):
    options = {'headless': not bool(config.get('visible', False)), 'channel': 'chrome',
               'chromium_sandbox': True,
               'viewport': {'width': 1280, 'height': 860},
               'ignore_default_args': ['--disable-popup-blocking']}
    if config.get('user_agent'):
        options['user_agent'] = config['user_agent']
    return options


class CommentTracker:
    """Ignore immediate page history, but retain first comments after an offline wait."""
    def __init__(self, now):
        self.history_until = now + 5
        self.primed = False
        self.seen = set()
        self.boot_id = str(time.time_ns())

    def collect(self, items, now):
        fresh = []
        for item in items:
            key = self.boot_id + ':' + (item['id'] or hashlib.sha256((item['user'] + '\0' + item['text']).encode()).hexdigest())
            if key not in self.seen and (self.primed or now >= self.history_until):
                fresh.append({'kind': 'comment', 'event_id': key, 'observed_at': now, **item})
            self.seen.add(key)
        if items:
            self.primed = True
        if len(self.seen) > 50000:
            self.seen = set(list(self.seen)[-25000:])
        return fresh


async def main():
    from playwright.async_api import async_playwright
    config = json.load(sys.stdin)
    profile = Path(config['profile'])
    profile.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(str(profile), **launch_options(config))
        probe_task = None
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            response = await page.goto(config['url'], wait_until='domcontentloaded', timeout=60000)
            if config.get('probe_path'):
                from browser_probe import serve_probe, write_private
                from kuaishou_resolver import parse_page, KuaishouAccessError
                # Record this initial navigation for a single manual check. Reading
                # the response does not reload the page or make another request.
                initial = {'url': config['url'], 'observed_at': time.time()}
                try:
                    if response is None or not response.ok:
                        raise RuntimeError('No successful room response')
                    initial['data'] = parse_page(await response.text(), config['url'])
                except KuaishouAccessError as exc:
                    initial.update(error=str(exc), error_code=exc.code)
                except Exception:
                    initial.update(error='打开直播间未能取得有效状态', error_code='browser_request_failed')
                write_private(Path(config['probe_path']) / 'startup.json', initial)
                probe_task = asyncio.create_task(serve_probe(page, config['probe_path'], config['url']))
            tracker = CommentTracker(time.time())
            last_refresh = None
            last_status = ''
            last_metric = 0
            last_session = 0
            while context.pages:
                try:
                    control = Path(config['control_path']) if config.get('control_path') else None
                    if control and control.exists():
                        refresh = control.read_text()
                        if refresh != last_refresh:
                            await page.reload(wait_until='domcontentloaded', timeout=60000)
                            tracker.primed = True
                            last_refresh = refresh
                    data = await page.evaluate(SCRIPT)
                    observed = time.time()
                    if config.get('session_path') and observed - last_session >= 15:
                        # Only export the dedicated collector's same-site session to the local resolver.
                        cookies = await context.cookies(['https://live.kuaishou.com/'])
                        cookie = '; '.join(x['name'] + '=' + x['value'] for x in cookies if x.get('expires', -1) < 0 or x['expires'] > observed)
                        session = {'cookie': cookie, 'user_agent': await page.evaluate('navigator.userAgent'), 'updated_at': observed}
                        path = Path(config['session_path'])
                        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                        temporary = path.with_suffix('.tmp')
                        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                        with os.fdopen(fd, 'w') as output:
                            json.dump(session, output)
                        temporary.replace(path)
                        last_session = observed
                    status = ('页面可见评论采集中' + (' · 可在浏览器完成登录或验证' if data['login'] else '')) if data['comments'] else ('等待新评论 · 请在采集浏览器中检查登录或验证' if data['login'] else '浏览器已连接，等待页面可见评论')
                    print(json.dumps({'kind': 'heartbeat', 'observed_at': observed}), flush=True)
                    if status != last_status:
                        print(json.dumps({'kind': 'status', 'message': status}, ensure_ascii=False), flush=True)
                        last_status = status
                    if observed - last_metric >= 5 and any(data[k] is not None for k in ('online', 'likes', 'viewers')):
                        last_metric = observed
                        print(json.dumps({'kind': 'metric', 'observed_at': observed, **{k: data[k] for k in ('online', 'likes', 'viewers')}}), flush=True)
                    for item in tracker.collect(data['comments'], observed):
                        print(json.dumps(item, ensure_ascii=False), flush=True)
                    await asyncio.sleep(0.5)
                except Exception:
                    if page.is_closed():
                        break
                    await asyncio.sleep(0.5)
        finally:
            if probe_task:
                probe_task.cancel()
                await asyncio.gather(probe_task, return_exceptions=True)
            await context.close()


async def run_until_stopped():
    task = asyncio.create_task(main())
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, task.cancel)
    try:
        await task
    except asyncio.CancelledError:
        pass


if __name__ == '__main__':
    try:
        asyncio.run(run_until_stopped())
    except Exception as exc:
        print(json.dumps({'kind': 'error', 'message': str(exc)[:500]}, ensure_ascii=False), flush=True)
        sys.exit(1)
