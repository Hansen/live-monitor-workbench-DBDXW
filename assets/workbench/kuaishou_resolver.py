"""Parse Kuaishou's complete page state, preserving platform error semantics."""
import json
import re


class KuaishouAccessError(RuntimeError):
    def __init__(self, message, code='platform_error', retry_after=120):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def parse_page(html, url):
    match = re.search(r'window\.__INITIAL_STATE__\s*=\s*', html)
    if not match:
        raise KuaishouAccessError('快手页面未返回直播状态，请在采集浏览器检查登录或验证', 'login_or_verification', 600)
    try:
        payload = html[match.end():]
        # SSR embeds JavaScript undefined values; normalize only tokens outside strings.
        payload = re.sub(r'"(?:\\.|[^"\\])*"|\bundefined\b', lambda m: 'null' if m[0] == 'undefined' else m[0], payload)
        state, _ = json.JSONDecoder().raw_decode(payload)
        items = state['liveroom']['playList']
        # A room response must identify one room; never fall back to recommended streams.
        if not isinstance(items, list) or len(items) != 1:
            raise ValueError('ambiguous room')
        item = items[0]
        stream = item.get('liveStream') or {}
        author = item.get('author') or {}
        error = item.get('errorType') or {}
        message = str(error.get('title') or '') + ' ' + str(error.get('content') or '')
    except (ValueError, KeyError, TypeError, AttributeError):
        raise KuaishouAccessError('快手直播页面结构已变化，暂无法确认开播状态', 'parse_error') from None
    if any(word in message for word in ('请求过快', '频繁', '稍后重试', '访问受限')):
        raise KuaishouAccessError('快手提示请求过快，已降低请求频率；请在采集浏览器完成登录或验证后再检测', 'rate_limited', 600)
    if str(error.get('type')) == '400002' or '滑块验证' in message:
        raise KuaishouAccessError('快手安全验证未通过（400002），已停止自动请求和重开窗口；完成验证后请手动检测', 'verification_required', 600)
    if any(word in message for word in ('登录', '验证', '风控', '安全检查')):
        raise KuaishouAccessError('快手要求登录或安全验证，请在采集浏览器中完成后点击检测', 'login_or_verification', 600)
    target = url.rstrip('/').rsplit('/', 1)[-1]
    # `id` can be a public vanity handle (e.g. samplehandle), not the /u/ principal ID.
    # Only compare the same identity namespace when the server explicitly returns it.
    author_id = author.get('principalId') or author.get('id')
    if author.get('principalId') and str(author['principalId']) != target:
        raise KuaishouAccessError('快手返回了其他账号的数据，已停止解析以防误录', 'wrong_account')
    base = {'type': 2, 'is_live': False, 'anchor_name': author.get('name', ''), 'live_url': url}
    if any(word in message for word in ('未开播', '直播已结束', '直播结束', '暂未直播')):
        return base
    if error.get('title'):
        raise KuaishouAccessError('快手页面拒绝返回直播内容，请检查采集浏览器中的提示', 'platform_error', 600)
    if item.get('isLiving') is False and author.get('name') and author_id:
        return base
    urls = stream.get('playUrls')
    if urls:
        try:
            adaptation = urls['h264']['adaptationSet'] if isinstance(urls, dict) else urls[0]['adaptationSet']
            representations = adaptation['representation']
            if not representations or not all(isinstance(x.get('url'), str) for x in representations):
                raise ValueError('missing urls')
        except (KeyError, TypeError, IndexError, ValueError, AttributeError):
            raise KuaishouAccessError('快手已开播，但未返回可用视频流，请检查登录状态', 'stream_unavailable') from None
        return dict(base, is_live=True, flv_url_list=representations)
    if item.get('isLiving') is False and author.get('name') and author_id:
        return base
    # Empty liveStream alone also occurs for blocks and invalid rooms.
    raise KuaishouAccessError('快手未返回明确开播状态，已保留为待处理；请检查采集浏览器', 'unknown_state', 300)


async def fetch_page(live, url, user_agent=None):
    from streamget.requests.async_http import async_req
    headers = dict(live.pc_headers, referer=url)
    if live.cookies:
        headers['cookie'] = live.cookies
    if user_agent:
        headers['user-agent'] = user_agent
    html = await async_req(url=url, proxy_addr=live.proxy_addr, headers=headers)
    return parse_page(html, url)
