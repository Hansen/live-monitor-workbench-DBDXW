import asyncio
import json
import unittest
from unittest.mock import patch
from kuaishou_resolver import parse_page, fetch_page, KuaishouAccessError

URL = 'https://live.kuaishou.com/u/sampleprincipal001'

def page(item):
    return '<script>window.__INITIAL_STATE__=' + json.dumps({'liveroom': {'playList': [item]}}) + ';(function(){var s;})();</script>'

def room(**updates):
    return dict({'author': {'id': 'sampleprincipal001', 'name': '示例主播'}, 'liveStream': {}, 'isLiving': False, 'errorType': {}}, **updates)

class KuaishouTests(unittest.TestCase):
    def test_rate_limit_after_game_info_is_not_lost_or_marked_offline(self):
        item={'liveStream':{},'author':{},'gameInfo':{},'isLiving':False,'errorType':{'type':2,'title':'请求过快，请稍后重试','content':'浏览其他内容'}}
        with self.assertRaises(KuaishouAccessError) as e:parse_page(page(item),URL)
        self.assertEqual(e.exception.code,'rate_limited')
        self.assertEqual(e.exception.retry_after,600)
        self.assertNotIn('IP banned',str(e.exception))

    def test_verified_offline_requires_author_identity(self):
        self.assertFalse(parse_page(page(room()),URL)['is_live'])
        with self.assertRaises(KuaishouAccessError):parse_page(page(room(author={})),URL)

    def test_javascript_undefined_is_normalized_without_changing_strings(self):
        html=page(room(extra=None, text='undefined')).replace('"extra": null','"extra": undefined')
        self.assertFalse(parse_page(html,URL)['is_live'])

    def test_vanity_handle_is_not_confused_with_profile_principal_id(self):
        data=parse_page(page(room(author={'id':'samplehandle','name':'示例主播'},liveStream={'playUrls':{'h264':{}}})),URL)
        self.assertFalse(data['is_live']);self.assertEqual(data['anchor_name'],'示例主播')

    def test_explicit_offline_is_recognized(self):
        self.assertFalse(parse_page(page(room(author={},errorType={'title':'主播暂未开播'})),URL)['is_live'])

    def test_login_and_unknown_error_are_not_offline(self):
        for title,code in [('请登录后观看','login_or_verification'),('请完成安全验证','login_or_verification'),('房间无法访问','platform_error')]:
            with self.assertRaises(KuaishouAccessError) as e:parse_page(page(room(errorType={'title':title})),URL)
            self.assertEqual(e.exception.code,code)

    def test_live_stream_preserves_urls_for_existing_quality_selection(self):
        representations=[{'bitrate':2000,'url':'https://example.com/live.flv'}]
        for urls in ({'h264':{'adaptationSet':{'representation':representations}}},[{'adaptationSet':{'representation':representations}}]):
            data=parse_page(page(room(isLiving=True,liveStream={'playUrls':urls})),URL)
            self.assertTrue(data['is_live']);self.assertEqual(data['flv_url_list'],representations)

    def test_missing_stream_mismatched_account_and_bad_page_fail_closed(self):
        for html in (page(room(isLiving=True)),page(room(author={'principalId':'wrong','name':'other'})),page(room(isLiving=True,liveStream={'playUrls':{'bad':True}})), '<html>verification</html>', '<script>window.__INITIAL_STATE__={bad}'): 
            with self.assertRaises(KuaishouAccessError):parse_page(html,URL)

    def test_cookie_and_browser_user_agent_are_used_without_userinfo_probe(self):
        live=type('Live',(),{'pc_headers':{'user-agent':'default'},'cookies':'session=fixture','proxy_addr':None})()
        async def request(**kwargs):
            self.assertEqual(kwargs['url'],URL)
            self.assertEqual(kwargs['headers']['cookie'],'session=fixture')
            self.assertEqual(kwargs['headers']['user-agent'],'browser-agent')
            self.assertEqual(kwargs['headers']['referer'],URL)
            return page(room())
        with patch('streamget.requests.async_http.async_req',side_effect=request) as req:
            self.assertFalse(asyncio.run(fetch_page(live,URL,'browser-agent'))['is_live'])
            self.assertEqual(req.call_count,1)

if __name__=='__main__':unittest.main()
