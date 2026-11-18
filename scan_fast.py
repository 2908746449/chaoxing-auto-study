# -*- coding: utf-8 -*-
"""并发扫描课程任务点。用法: scan_fast.py <courseId> [workers]"""
import sys, json
cid_want = sys.argv[1]
workers = int(sys.argv[2]) if len(sys.argv) > 2 else 10
sys.argv = ['x']
from concurrent.futures import ThreadPoolExecutor
from api.base import Chaoxing, Account

c = Chaoxing(Account('', ''))
c.login(login_with_cookies=True)
courses = [x for x in c.get_course_list() if str(x.get('courseId')) == cid_want]
if not courses:
    print('course not found', flush=True); sys.exit(1)
co = courses[0]
pts = c.get_course_point(co['courseId'], co['clazzId'], co['cpi'])['points']
print(f"{co.get('title')} clazz={co.get('clazzId')} chapters={len(pts)}", flush=True)

def work(p):
    try:
        jobs, _ = c.get_job_list(co, p)
        return [(j.get('type'), j.get('name', '')) for j in (jobs or [])]
    except Exception:
        return []

und = 0
types = {}
with ThreadPoolExecutor(max_workers=workers) as ex:
    for js in ex.map(work, pts):
        if js:
            und += len(js)
            for t, _n in js:
                types[t] = types.get(t, 0) + 1

print(f"RESULT {co.get('title')} ch={len(pts)} und={und} {types}", flush=True)
json.dump([{'cid': cid_want, 'clazz': co.get('clazzId'), 'name': co.get('title'),
            'ch': len(pts), 'und': und, 'types': types}],
          open(f'/tmp/scan_{cid_want}.json', 'w'), ensure_ascii=False)
print("DONE", flush=True)
