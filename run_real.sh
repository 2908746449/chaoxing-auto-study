#!/bin/bash
# 真实节奏刷课: 关闭快速模式(speed=1, playTime 与真实时间 1:1), 避免服务端事后回滚
cd "/Users/wsh/WorkBuddy AI/2026-10-13-22-23-41/chaoxing" || exit 1
for CID in "$@"; do
  echo "===== $(date '+%H:%M:%S') 开始课程 $CID ====="
  ./.venv/bin/python - "$CID" <<'PY'
import re, sys
cid = sys.argv[1]
s = open('config.ini').read()
s = re.sub(r'course_list = .*', 'course_list = ' + cid, s)
open('config.ini','w').write(s)
PY
  CX_FAST=0 CX_VIDEO_RL=3 PYTHONPATH=. ./.venv/bin/python -u main.py -c config.ini > "real-$CID.log" 2>&1
  echo "===== $(date '+%H:%M:%S') 课程 $CID 结束 ====="
  tr '\r' '\n' < "real-$CID.log" | grep -c "403" | sed 's/^/  403次数: /'
done
echo "===== 全部课程跑完 ====="
