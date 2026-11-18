#!/bin/bash
# 顺序刷多门课：视频/文档先跑完，测验题目收集后统一作答再提交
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
  CX_FAST=1 CX_VIDEO_RL=3 PYTHONPATH=. ./.venv/bin/python -u main.py -c config.ini > "run-$CID.log" 2>&1
  echo "===== $(date '+%H:%M:%S') 课程 $CID 结束 exit=$? ====="
  tr '\r' '\n' < "run-$CID.log" | grep -c "403" | sed 's/^/  403次数: /'
  tr '\r' '\n' < "run-$CID.log" | grep -c "跳过当前任务" | sed 's/^/  跳过任务: /'
done
echo "===== 全部课程跑完 ====="
