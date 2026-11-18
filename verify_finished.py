# -*- coding: utf-8 -*-
"""全量核实课程完成情况（权威口径）。

用法:
    python verify_finished.py            # 全部课程
    python verify_finished.py 266145454  # 指定 courseId

判定依据是章节列表 API 返回的 has_finished 字段（与网页打勾同源），
不是 get_job_list —— 后者会跳过没有 job 字段的文档/作业卡片，会漏判。

注意: 输出里 `und_jobs` 只代表视频/音频任务点，`work` 只代表作业卡片，
两者都不能单独作为"刷完"的结论，只有 `bad_ch`（未完成章节数）为 0 才算完成。
"""
import sys

argv = sys.argv[1:]
sys.argv = ['x']

from api.base import Chaoxing, Account, SessionManager  # noqa: E402


def main():
    c = Chaoxing(Account('', ''))
    c.login(login_with_cookies=True)
    print(f'当前登录: {c.get_uid()}', flush=True)
    s = SessionManager.get_session()
    want = set(argv)
    rows = []
    for co in c.get_course_list():
        if want and str(co.get('courseId')) not in want:
            continue
        try:
            pts = c.get_course_point(co['courseId'], co['clazzId'], co['cpi'])['points']
        except Exception as e:
            print(f"ERR {co.get('title')}: {e}", flush=True)
            continue
        bad = [p for p in pts if not p.get('has_finished')]
        rows.append((co.get('title'), len(pts), len(bad), [p.get('title') for p in bad[:8]]))

    print(f"\n{'课程':<24}{'章节':>6}{'未完成':>7}")
    total_bad = 0
    for t, ch, n, names in rows:
        print(f"{(t or '')[:22]:<24}{ch:>6}{n:>7}")
        total_bad += n
        for nm in names:
            print(f'    - {nm}')
    print(f'\n未完成章节合计: {total_bad}')
    return 0 if total_bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
