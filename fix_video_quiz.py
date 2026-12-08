# -*- coding: utf-8 -*-
"""自动补答"视频内互动测验"（弹题）。

用法:
    python fix_video_quiz.py 269200227
    python fix_video_quiz.py 269200227 --no-tail    # 答完不补播到片尾
    python fix_video_quiz.py 269200227 --port 9333  # 复用已开的调试端口

为什么必须用浏览器：弹题的提交接口 /question/quiz-validation 需要播放器会话签名
（memberinfo 等），缺参数直接回 {"msg":"参数无效2"}，/mooc-ans/richvideo/qv 一律返回 {}。
所以这里走 Chrome + CDP：跳转到弹题时间点 -> 点正确选项 -> 提交 -> 继续播放。

依赖: pip install websocket-client
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

_ARGV = sys.argv[1:]
sys.argv = ['x']

from api.base import Chaoxing, Account, SessionManager  # noqa: E402

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
CHROME_PROFILE = os.path.expanduser('~/Library/Application Support/Google/Chrome')
TMP_PROFILE = '/tmp/cx_quiz_profile'
STAT2 = 'https://stat2-ans.chaoxing.com/study-videoTest/finish'
INITDATA = 'https://mooc1.chaoxing.com/mooc-ans/richvideo/initdatawithviewer'
CARDS = 'https://mooc1.chaoxing.com/mooc-ans/knowledge/cards'
_op = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ---------- CDP ----------

class Tab:
    def __init__(self, port, url=None):
        import websocket
        base = f'http://127.0.0.1:{port}'
        if url:
            req = urllib.request.Request(
                base + '/json/new?' + urllib.parse.quote(url, safe=''), method='PUT')
            with _op.open(req, timeout=10) as r:
                self.info = json.loads(r.read().decode())
        else:
            with _op.open(base + '/json/list', timeout=10) as r:
                pages = [t for t in json.loads(r.read().decode()) if t.get('type') == 'page']
            self.info = pages[0]
        self.ws = websocket.create_connection(self.info['webSocketDebuggerUrl'], timeout=60)
        self.mid = 0
        self.send('Page.enable')
        self.send('Runtime.enable')
        self.send('Network.enable')

    def send(self, method, params=None):
        self.mid += 1
        self.ws.send(json.dumps({'id': self.mid, 'method': method, 'params': params or {}}))
        return self.mid

    def call(self, method, params=None, timeout=30):
        mid = self.send(method, params)
        end = time.time() + timeout
        self.ws.settimeout(2)
        while time.time() < end:
            try:
                msg = json.loads(self.ws.recv())
            except Exception:
                continue
            if msg.get('id') == mid:
                return msg
        return None

    def js(self, expr, timeout=30):
        r = self.call('Runtime.evaluate', {
            'expression': expr, 'returnByValue': True, 'awaitPromise': True,
            'userGesture': True,
        }, timeout=timeout)
        if not r:
            return None
        res = r.get('result', {})
        if 'exceptionDetails' in res:
            return {'__error__': str(res['exceptionDetails'])[:300]}
        return res.get('result', {}).get('value')

    def goto(self, url, wait=8):
        self.call('Page.navigate', {'url': url})
        time.sleep(wait)

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def port_alive(port):
    try:
        with _op.open(f'http://127.0.0.1:{port}/json/version', timeout=2) as r:
            r.read()
        return True
    except Exception:
        return False


def launch_chrome(port):
    """复制最小 profile 起一个带调试端口的 Chrome。"""
    shutil.rmtree(TMP_PROFILE, ignore_errors=True)
    os.makedirs(os.path.join(TMP_PROFILE, 'Default'), exist_ok=True)
    for rel, dst in (('Local State', ''), ('Default/Cookies', 'Default/'),
                     ('Default/Preferences', 'Default/')):
        src = os.path.join(CHROME_PROFILE, rel)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(TMP_PROFILE, dst))
    log = open('/tmp/cx_quiz_chrome.log', 'w')
    proc = subprocess.Popen([
        CHROME, f'--user-data-dir={TMP_PROFILE}', f'--remote-debugging-port={port}',
        '--no-first-run', '--no-default-browser-check', '--no-sandbox',
        '--disable-gpu', '--disable-dev-shm-usage', '--window-size=1280,900',
        'about:blank',
    ], stdout=log, stderr=log)
    for _ in range(30):
        time.sleep(1)
        if port_alive(port):
            return proc
    proc.kill()
    raise RuntimeError('Chrome 调试端口没起来, 看 /tmp/cx_quiz_chrome.log')


def inject_cookies(tab, cookie_file=None):
    if cookie_file is None:
        cookie_file = os.environ.get('CX_COOKIES', 'cookies.txt')
    raw = open(cookie_file, encoding='utf-8').read()
    n = 0
    for part in raw.split(';'):
        if '=' not in part:
            continue
        k, v = part.split('=', 1)
        tab.call('Network.setCookie', {
            'name': k.strip(), 'value': v.strip(),
            'domain': '.chaoxing.com', 'path': '/', 'secure': True,
        })
        n += 1
    return n


# ---------- 数据 ----------

def list_pending(session, course):
    r = session.get(STAT2, params={
        'courseid': course['courseId'], 'clazzid': course['clazzId'],
        'cpi': course['cpi'], 'ut': 's'}, timeout=20)
    data = (r.json() or {}).get('data') or {}
    return int(data.get('count') or 0), data.get('data') or []


def get_ktoken(session, course, knowledgeid):
    try:
        r = session.get(CARDS, params={
            'clazzid': course['clazzId'], 'courseid': course['courseId'],
            'knowledgeid': knowledgeid, 'ut': 's', 'cpi': course['cpi'],
            'v': '2025-0424-1038-3', 'mooc2': 1, 'num': '0'}, timeout=20)
        m = re.search(r'mArg=\{(.*?)\};', r.text.replace(' ', ''), re.S)
        if not m:
            return ''
        d = json.loads('{' + m.group(1) + '}')
        return (d.get('defaults') or {}).get('ktoken', '')
    except Exception:
        return ''


def get_question(session, course, item):
    params = {
        'mod': 'insertvideo', 'mid': item['mid'], 'clazzid': course['clazzId'],
        'courseid': course['courseId'], 'knowledgeid': item['knowledgeId'],
        'cpi': course['cpi'], 'ut': 's',
    }
    for ktoken in ('', get_ktoken(session, course, item['knowledgeId'])):
        p = dict(params)
        if ktoken:
            p['ktoken'] = ktoken
        try:
            r = session.get(INITDATA, params=p, timeout=20)
            arr = r.json()
            if isinstance(arr, list) and arr:
                datas = arr[0].get('datas') or []
                if datas:
                    return datas[0]
        except Exception:
            continue
    return None


# ---------- 播放器操作 ----------

VIDEO_STATE = """(function(){
  var f=document.querySelector('iframe'); var w=f&&f.contentWindow;
  if(!w) return JSON.stringify({err:'no iframe'});
  var d=w.document, v=d.querySelector('video');
  if(!v) return JSON.stringify({err:'no video'});
  return JSON.stringify({cur:v.currentTime, dur:v.duration, paused:v.paused,
                         ready:v.readyState, url:w.location.href});
})()"""

QUIZ_STATE = """(function(){
  var f=document.querySelector('iframe'); var w=f&&f.contentWindow;
  if(!w) return JSON.stringify({err:'no iframe'});
  var d=w.document;
  var lis=d.querySelectorAll('.ans-videoquiz-opt');
  var txt=(d.body.innerText||'').replace(/\\s+/g,' ');
  var right=d.querySelector('#rightNum');
  return JSON.stringify({n:lis.length,
    labels:Array.prototype.map.call(lis,function(l){return l.innerText.trim();}),
    right: right? right.innerText : null,
    answered: txt.indexOf('恭喜')>=0 || txt.indexOf('答对')>=0,
    hasContinue: !!d.querySelector('#videoquiz-continue')});
})()"""


def answer_one(tab, url, q, no_tail=False):
    tab.goto(url, wait=8)
    st = json.loads(tab.js(VIDEO_STATE) or '{}')
    if st.get('err'):
        print('   ! 播放器未就绪:', st['err'])
        return False
    dur = st.get('dur') or 0
    start = float(q.get('startTime') or 0)
    seek = max(0.0, start - 8)
    print(f'   时长 {dur:.0f}s, 弹题在 {start:.0f}s, 跳到 {seek:.0f}s')
    tab.js(f"""(function(){{
      var w=document.querySelector('iframe').contentWindow;
      var v=w.document.querySelector('video');
      v.muted=true; v.currentTime={seek}; v.play(); return v.currentTime;
    }})()""")

    # 等弹窗
    for _ in range(60):
        time.sleep(2)
        s = json.loads(tab.js(QUIZ_STATE) or '{}')
        if s.get('n'):
            break
    else:
        print('   ! 弹窗没出现')
        return False

    rights = [i for i, o in enumerate(q.get('options') or []) if o.get('isRight')]
    if not rights:
        print('   ! 接口没给出正确答案, 跳过')
        return False
    labels = s.get('labels') or []
    print('   选项:', labels, '正确:', rights)
    for i in rights:
        tab.js(f"""(function(){{
          var d=document.querySelector('iframe').contentWindow.document;
          var li=d.querySelectorAll('.ans-videoquiz-opt')[{i}];
          li.click(); var inp=li.querySelector('input');
          if(inp){{inp.checked=true; inp.dispatchEvent(new Event('change',{{bubbles:true}}));}}
        }})()""")
        time.sleep(0.3)
    tab.js("""(function(){var d=document.querySelector('iframe').contentWindow.document;
      var b=d.querySelector('#videoquiz-submit'); if(b) b.click();})()""")

    ok = False
    for _ in range(15):
        time.sleep(1)
        s2 = json.loads(tab.js(QUIZ_STATE) or '{}')
        if s2.get('answered') or str(s2.get('right')) not in ('0', 'None', 'null', ''):
            ok = True
            break
    print('   提交结果:', '答对' if ok else '未确认(检查页面)')

    # 继续播放, 保持上报轨迹连续
    tab.js("""(function(){var d=document.querySelector('iframe').contentWindow.document;
      var c=d.querySelector('#videoquiz-continue'); if(c) c.click();
      var v=d.querySelector('video'); v.muted=true; v.play();})()""")
    if no_tail:
        return ok
    st = json.loads(tab.js(VIDEO_STATE) or '{}')
    remain = (st.get('dur') or 0) - (st.get('cur') or 0)
    if remain > 300:
        print(f'   剩余 {remain:.0f}s 太长, 直接定位片尾补播 3s')
        tab.js("""(function(){var v=document.querySelector('iframe').contentWindow.document.querySelector('video');
          v.currentTime=Math.max(0,v.duration-3); v.play();})()""")
        time.sleep(5)
    else:
        for _ in range(int(remain / 5) + 6):
            time.sleep(5)
            st = json.loads(tab.js(VIDEO_STATE) or '{}')
            if st.get('paused'):
                break
    print('   已播到片尾')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('course_id')
    ap.add_argument('--port', type=int, default=9333)
    ap.add_argument('--no-tail', action='store_true')
    args = ap.parse_args(_ARGV)

    c = Chaoxing(Account('', ''))
    c.login(login_with_cookies=True)
    print(f'当前登录: {c.get_uid()}', flush=True)
    session = SessionManager.get_session()
    course = [x for x in c.get_course_list() if str(x.get('courseId')) == args.course_id][0]
    print('课程:', course.get('title'))

    cnt, items = list_pending(session, course)
    print(f'未完成弹题视频: {cnt}')
    if not cnt:
        return

    proc = None
    if not port_alive(args.port):
        print('启动 Chrome...')
        proc = launch_chrome(args.port)
    tab = Tab(args.port)
    try:
        print('注入 cookie:', inject_cookies(tab))
        for it in items:
            print(f'- {it.get("name")} / {it.get("knowledgeName")}')
            q = get_question(session, course, it)
            if not q:
                print('   ! 取不到题目')
                continue
            print('  题目:', q.get('questionType'), q.get('description'))
            url = (f'https://mooc1.chaoxing.com/mooc-ans/knowledge/cards'
                   f'?clazzid={course["clazzId"]}&courseid={course["courseId"]}'
                   f'&knowledgeid={it["knowledgeId"]}&num=0&ut=s&cpi={course["cpi"]}')
            answer_one(tab, url, q, args.no_tail)
    finally:
        tab.close()
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
            shutil.rmtree(TMP_PROFILE, ignore_errors=True)

    cnt2, _ = list_pending(session, course)
    print(f'\n复核: 未完成弹题视频 {cnt2}')
    sys.exit(0 if cnt2 == 0 else 1)


if __name__ == '__main__':
    main()
