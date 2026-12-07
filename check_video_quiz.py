# -*- coding: utf-8 -*-
"""列出课程里未完成的"视频内互动测验"（弹题）。

用法:
    python check_video_quiz.py            # 全部课程
    python check_video_quiz.py 269200227  # 指定 courseId

弹题和章节任务点是两套口径：verify_finished.py 报 0 未完成，这里仍可能有遗留。
判定依据是 stat2 的 /study-videoTest/finish 接口, count 即未答完弹题的视频数。
"""
import sys

argv = sys.argv[1:]
sys.argv = ['x']

from api.base import Chaoxing, Account, SessionManager  # noqa: E402

STAT2 = 'https://stat2-ans.chaoxing.com/study-videoTest/finish'


def main():
    c = Chaoxing(Account('', ''))
    c.login(login_with_cookies=True)
    print(f'当前登录: {c.get_uid()}', flush=True)
    s = SessionManager.get_session()
    want = set(argv)
    total = 0
    for co in c.get_course_list():
        cid = str(co.get('courseId'))
        if want and cid not in want:
            continue
        try:
            r = s.get(STAT2, params={
                'courseid': cid, 'clazzid': co['clazzId'], 'cpi': co['cpi'], 'ut': 's',
            }, timeout=20)
            data = (r.json() or {}).get('data') or {}
        except Exception as e:
            print(f'{cid} {co.get("title")} 查询失败: {e}')
            continue
        items = data.get('data') or []
        cnt = int(data.get('count') or 0)
        if cnt == 0:
            print(f'[OK] {cid} {co.get("title")}  弹题全部完成')
            continue
        total += cnt
        print(f'[!!] {cid} {co.get("title")}  未完成弹题视频 {cnt} 个')
        for it in items:
            print('   -', it.get('name'), '|', it.get('knowledgeName'),
                  f'| 题数 {it.get("questionCount")} 已答 {it.get("finishQuestionCount")}',
                  '| knowledgeid', it.get('knowledgeId'), '| mid', it.get('mid'))
    print(f'\n未完成弹题合计: {total}')
    print('补答: python fix_video_quiz.py <courseId>' if total else '')


if __name__ == '__main__':
    main()
