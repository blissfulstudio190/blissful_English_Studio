"""The sign-in child with a made-up provider. No network, credentials or real page."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import studio_payssam_browser as provider
import studio_payssam_connect as connect
from scripts.payssam_browser_login import DASHBOARD, MERCHANT, ORIGIN

LOGIN = """<!doctype html><meta charset="utf-8"><title>로그인</title>
<body style="margin:0;font:18px sans-serif"><div style="margin:120px 0 0 620px;width:320px">
<h1>매니저 로그인</h1><p>이메일 또는 아이디</p><input id="who"><p>비밀번호</p><input id="pw" type="password">
<p><button onclick="if(pw.value==='right')location='/auth/kakao';else alert('비밀번호가 올바르지 않습니다.')">로그인</button></p>
</div>"""
CODE = """<!doctype html><meta charset="utf-8"><title>인증</title>
<body style="margin:0;font:18px sans-serif"><div style="margin:120px 0 0 620px;width:320px">
<h1>카카오톡 인증</h1><p>카카오톡으로 받은 인증번호</p><input id="code" maxlength="6">
<p><button id="ok" style="width:320px;height:60px" onclick="if(code.value==='123456'){document.cookie='s=signed-in;path=/';location='/dashboard'}else alert('인증번호를 확인해 주세요.')">확인</button></p>
</div>"""
HOME = '<!doctype html><meta charset="utf-8"><p>%s</p>'


def prepare(context, merchant=MERCHANT):
    def answer(route):
        url = route.request.url.split('?')[0].rstrip('/')
        signed_in = 's=signed-in' in (route.request.all_headers().get('cookie') or '')
        page = {ORIGIN: LOGIN, ORIGIN + '/auth/kakao': CODE}.get(url)
        if url == DASHBOARD:
            page = HOME % merchant if signed_in else '<script>location="/"</script>'
        if page is None:
            return route.fulfill(status=404, body='')
        return route.fulfill(content_type='text/html; charset=utf-8', body=page)
    context.route('**/*', answer)


if __name__ == '__main__':
    provider.STATE_FILE = Path(os.environ['PAYSSAM_TEST_SEED'])
    connect._child(prepare)
