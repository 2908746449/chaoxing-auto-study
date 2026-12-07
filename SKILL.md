---
name: chaoxing-auto-study
description: 超星/泛雅（学习通）网课批量刷课与测验答题。适用于"刷课""把某账号的课刷完""章节测验提交""核实刷完没有""视频弹题没做"这类请求。含 Chrome cookie 自动提取、真实节奏播放防回滚、并发任务点处理、答案库匹配、权威完成度核实、视频内互动测验（弹题）自动补答。
---

# 超星刷课

把超星（mooc1.chaoxing.com / mooc1-api.chaoxing.com）的课程任务点刷完：视频、音频、文档、章节测验、作业。

## 什么时候用

用户说"刷这个账号""把课刷完""帮我提交测验""查一下刷完没有"并且是超星/学习通平台。

## 环境

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

依赖里有 `ddddocr`（验证码）、`fonttools`（超星自定义字体解码）。macOS 上 `ddddocr` 可能要额外装 onnxruntime。

## 流程

### 1. 抓 cookie

用户在本机 Chrome 登录超星后：

```bash
cp "$HOME/Library/Application Support/Google/Chrome/Default/Cookies" /tmp/ck.db
cp "$HOME/Library/Application Support/Google/Chrome/Local State" /tmp/ls.json
.venv/bin/python extract_cookies.py cookies.txt
```

解密链路：Keychain `Chrome Safe Storage` → PBKDF2-HMAC-SHA1(salt=`saltysalt`, iter=1003, dklen=16) → AES-128-CBC(IV=16 个空格) → 去掉明文前 32 字节 SHA256 校验值。

`Local State` 必须一起拷，否则新 profile 解不开 cookie。Chrome 在跑也能拷（SQLite 有 WAL，拷主文件通常够用）。

不要问用户要 cookie。用户说"登录了"就直接抓。

### 2. 确认账号 + 列课程

```bash
.venv/bin/python -c "
import sys; sys.argv=['x']
from api.base import Chaoxing, Account
c=Chaoxing(Account('','')); c.login(login_with_cookies=True)
print('uid', c.get_uid())
for co in c.get_course_list():
    n=len(c.get_course_point(co['courseId'],co['clazzId'],co['cpi'])['points'])
    print(co.get('courseId'), co.get('clazzId'), 'ch=',n, co.get('title'))
"
```

务必先打印真实姓名（日志里的 `当前登录用户`），确认刷的是对的人。cookie 文件串号很常见。

`ch=0` 的课程是教师没发布章节，跳过，别当 bug 修。

### 3. 扫描未完成

```bash
.venv/bin/python scan_fast.py <courseId> 20   # 视频/音频任务点
.venv/bin/python verify_finished.py           # 章节级权威口径
```

`scan_fast.py` 只覆盖视频和音频，因为 `get_job_list` 会跳过 `job` 字段为空的卡片，而文档和作业卡片正好都没有这个字段。**别用 `und=0` 下"刷完了"的结论。**

### 4. 刷课

```bash
./run_real.sh <courseId> [courseId...]
```

脚本做的事：把 `course_list` 改成单课 → `CX_FAST=0 CX_VIDEO_RL=3` 启动 `main.py` → 日志写 `real-<courseId>.log`。

**必须 `CX_FAST=0` + `speed=1`**，原因见下面的坑。

### 5. 核实

```bash
.venv/bin/python verify_finished.py
```

`未完成章节合计: 0` 才算刷完。这个数字来自章节列表 API 的 `has_finished`，和网页上打勾是同一个数据源，覆盖视频/文档/作业全部类型。

### 6. 核查并补答视频弹题

**这一步不能省。** 章节任务点和弹题是两套口径：`verify_finished.py` 报 0 未完成，视频里的互动测验仍可能有遗留，学生端/教师端统计页会显示"未完成"。

```bash
.venv/bin/python check_video_quiz.py <courseId>    # 列出未完成的弹题
.venv/bin/python fix_video_quiz.py <courseId>      # 自动补答（起 Chrome + CDP）
```

`check_video_quiz.py` 打 `stat2-ans.chaoxing.com/study-videoTest/finish`，`count` 就是未答完弹题的视频数。

`fix_video_quiz.py` 做的事：查弹题 → 用 `richvideo/initdatawithviewer` 取题干和正确选项（接口直接给 `isRight`）→ 起带调试端口的 Chrome（`--no-sandbox`，否则沙箱内 GPU 进程崩）→ 注入 cookie → 打开章节页 → 跳到弹题时间点 → 点正确选项 → 提交 → 继续播到片尾。

提交接口拿不到（`/question/quiz-validation` 要播放器签名，缺参数报"参数无效2/3"；`/richvideo/qv` 恒返回 `{}`），**不要试图伪造请求**，只能走浏览器。

补答完让视频自然播到片尾（`--no-tail` 可跳过），避免上报轨迹断在中途覆盖已完成的进度。实测补答后 `finish` 的 `count` 归 0，`verify_finished.py` 仍 133/133，进度未回滚。

### 7. 章节学习次数（看老师要求，可选）

**视频播放不产生学习次数。** 统计页的"章节学习次数"（`pv`）只统计打开章节页面的行为，由 `fystat-ans.chaoxing.com/log/setlog` 记录；刷课上报的是视频 `playTime`，两者互不相干。所以课刷完 pv 可能还是个位数。

查真实数据（`pv` = 章节学习次数，`jobFinish` = 任务点完成数）：

```
GET https://stat2-ans.chaoxing.com/study-rank/data?courseid=&cpi=&clazzid=&ut=s
```

两种跑法：

```bash
# A. 串行: main.py 刷完课再计次(默认关闭, 需 add_learning_count=true + target_count)
#    慢, 但一条命令搞定

# B. 并行: 刷课的同时另起一个进程刷次数 —— 推荐
./run_real.sh 269200227 &
.venv/bin/python add_count.py 269200227 --target 200
```

计次是纯 I/O 等待（每次访问后停 30 秒），和视频播放不抢资源，并行不会拖慢刷课。对 133 章 + 200 次的课，并行能省掉一整段约 1.5 小时的等待。

`--interval` 可调小提速，但 30 秒是模拟前端心跳间隔的下限，再小就明显不像人了。**纯访问页面刷次数是超星判定刷课的典型特征，别把 target 设得离谱。**



## 关键坑

| 坑 | 现象 | 处理 |
|---|---|---|
| **快速模式被回滚** | 当天全绿，第二天长视频 `playTime` 归零、作业提交记录被删 | `CX_FAST=0`、`speed=1`，`playTime` 与真实流逝时间 1:1。服务端按真实时间复核，瞬时报到片尾会被判无效并整批回滚 |
| **`und=0` 是假完成** | 视频全过但文档没看、作业没交 | 用 `has_finished` 判定，别用 `get_job_list` |
| **视频上报 403 `code=10`** | 所有视频都报不上去 | 上报 URL 第三段是 `dtoken`，不是 `objectId`。`dtoken` 从 `/ananas/status/{objectid}?k={fid}&flag=normal&ro=0&_dc={ms}` 取，漏 `ro=0&_dc=` 这个接口自己就 403 |
| **音频 403 `code=6`** | `.mp3/.m4a` 任务全失败 | `dtype` 必须是 `Audio`，不能沿用 `Video` |
| **`code=21`** | 偶发 403 | 滑动窗口限流。退避重试 8 次（`6*n` 秒），别直接跳过任务点 |
| **多选题答不对** | 明明答案对，判错 | 多选答案用顿号分隔 `A、C`，写成 `AC` 切不开 |
| **答案库不生效** | 改了 `local_answers.json` 没用 | `cache.json` 优先级更高，清掉对应条目 |
| **线程数** | 以为必须单线程 | 实测 20 线程 403 为 0。真实约束是"视频总时长 ÷ 线程数"，不是并发上限 |
| **90% 阈值** | 以为报 90% 能省时间 | 多数课程服务端不认 90%，要报到片尾才结算。只有结算宽松的课（如劳动教育）认 90%。别指望这个省时间 |
| **超链接任务点** | 全课只剩 1 章死活不完成，日志无报错 | `type=hyperlink` 的卡片要走 `/ananas/job/hyperlink` 记账，否则永远差一个点。同族接口还有 `/ananas/job/document` |
| **视频弹题遗留** | 章节全绿，统计页仍显示"未完成" | 弹题单独计分，跑 `check_video_quiz.py` 查、`fix_video_quiz.py` 补答，别只看 `has_finished` |

## 参数速查

`config.ini`：

- `jobs` — 并发章节数，20 实测稳定
- `speed` — 必须 1
- `study_ratio` — 1.0 全部，<1 只刷前 N 比例
- `work_redo_enabled` — 测验答错是否自动重做
- `cover_rate` — 题库覆盖率阈值，到 0.9 才提交

环境变量：

- `CX_FAST=0` — 关闭快速模式（**必须**）
- `CX_VIDEO_RL` — 上报间隔基数，默认 3，被限流就调大
- `CX_VIDEO_JITTER` — 额外随机延时，默认 0.3

## 答案库

`local_answers.json`，格式 `{"题干": "答案"}`，程序按 `os.getcwd()` 找。题干预处理会剥首字母、去空格，多选题答案写 `A、C`。

覆盖率不够时程序会跳过该测验（不提交），把缺的题导出到 `local_questions.json`，补完再跑。

主观题（论述/简答）没有标准答案，题库里没有就交空，会得 0 分但不影响任务点完成。

## 目录

```
api/                 核心：base.py 学习逻辑、decode.py 页面解析、answer.py 答题
main.py              入口
config.ini           配置
extract_cookies.py   Chrome cookie 解密
scan_fast.py         并发扫描视频/音频任务点
verify_finished.py   章节级完成度核实
check_video_quiz.py  列出未完成的视频弹题
fix_video_quiz.py    弹题自动补答（Chrome + CDP）
add_count.py         单独刷章节学习次数（可与刷课并行）
run_real.sh          真实节奏顺序刷课
run_courses.sh       快速模式批量刷课（会回滚，仅用于试跑）
references/api.md    超星接口细节
references/pitfalls.md  踩坑记录
```
