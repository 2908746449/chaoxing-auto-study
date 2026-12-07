# -*- coding: utf-8 -*-
"""单独刷"章节学习次数"，可与刷课并行跑。

用法:
    python add_count.py 269200227 --target 200
    python add_count.py 269200227 --target 200 --interval 30
    python add_count.py 269200227 --dry-run        # 只列章节, 不计次

为什么单独成脚本：main.py 里的 add_learning_count 是串行的（刷完课才计次），
而计次本质是 I/O 等待（每次访问后停 30 秒），和视频播放互不抢资源。
起两个进程并行，整段等待时间就省掉了。

学习次数（pv）只认"打开章节页面"，由 fystat setlog 记录；视频 playTime 上报不产生 pv。
"""
import argparse
import time

_ARGV = __import__('sys').argv[1:]
import sys  # noqa: E402
sys.argv = ['x']

from api.base import Chaoxing, Account, SessionManager  # noqa: E402
from api.logger import logger  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('course_id')
    ap.add_argument('--target', type=int, default=100)
    ap.add_argument('--interval', type=float, default=30.0,
                    help='每次访问后停留秒数, 默认 30(模拟前端心跳间隔), 调小更快但更像脚本')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(_ARGV)

    c = Chaoxing(Account('', ''))
    c.login(login_with_cookies=True)
    print(f'当前登录: {c.get_uid()}', flush=True)
    course = [x for x in c.get_course_list() if str(x.get('courseId')) == args.course_id][0]
    points = c.get_course_point(course['courseId'], course['clazzId'], course['cpi'])['points']
    print(f'课程: {course.get("title")}  章节数: {len(points)}  目标: +{args.target} 次')
    if args.dry_run:
        for p in points[:5]:
            print('  -', p.get('title'))
        print(f'  ... 共 {len(points)} 章')
        return

    total = 0
    fails = 0
    while total < args.target:
        for p in points:
            if total >= args.target:
                break
            html_text = c._access_chapter_for_count(course, p)
            if not html_text:
                fails += 1
                if fails >= 10:
                    print('连续失败 10 次, 终止')
                    return
                continue
            fails = 0
            c._extract_and_send_setlog(html_text)
            c._send_monitor_heartbeat(course, p)
            time.sleep(args.interval)
            c._send_monitor_heartbeat(course, p)
            total += 1
            print(f'章节学习次数进度: {total}/{args.target}', flush=True)
    print(f'完成, 本次增加 {total} 次')


if __name__ == '__main__':
    main()
