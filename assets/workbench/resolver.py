"""Isolated platform resolver: a hung platform request cannot stop monitoring."""
import asyncio
import json
import sys


async def resolve(config):
    from streamget import DouyinLiveStream, KwaiLiveStream
    cls = DouyinLiveStream if config['platform'] == 'douyin' else KwaiLiveStream
    live = cls(cookies=config.get('cookie', ''))
    if config['platform'] == 'kuaishou':
        from browser_probe import request_probe
        if not config.get('browser_probe_path'):
            raise RuntimeError('快手检测需要专用采集浏览器连接')
        data = await request_probe(config['browser_probe_path'], config['url'])
    elif config['platform'] == 'douyin' and '/user/' in config['url']:
        data = await live.fetch_app_stream_data(config['url'])
    else:
        data = await live.fetch_web_stream_data(config['url'])
    if not isinstance(data, dict) or not ('is_live' in data or 'status' in data):
        raise RuntimeError('平台未返回有效直播状态')
    if not data.get('is_live', data.get('status') == 2):
        return {'is_live': False, 'name': data.get('anchor_name')}
    stream = await live.fetch_stream_url(data, config.get('quality', 'OD'))
    result = json.loads(stream.to_json())
    return {'is_live': True, 'name': result.get('anchor_name'),
            'stream_url': result.get('flv_url') or result.get('record_url') or result.get('m3u8_url'),
            'title': data.get('title', '')}


if __name__ == '__main__':
    try:
        result = asyncio.run(asyncio.wait_for(resolve(json.load(sys.stdin)), timeout=35))
        print('RESULT:' + json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        print('RESULT:' + json.dumps({'error': (str(exc) or '平台检测超时，请稍后重试')[:400], 'error_code': getattr(exc, 'code', 'resolver_error'), 'retry_after': getattr(exc, 'retry_after', 120)}))
        sys.exit(1)
