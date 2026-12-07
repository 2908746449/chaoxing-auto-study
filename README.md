# chaoxing-auto-study

超星/泛雅（学习通）网课批量刷课工具，封装成 WorkBuddy / Claude Code Skill。

刷完视频、音频、文档、章节测验、作业，并给出**可信的**完成度核实结果。

## 为什么有这个东西

网上同类脚本一堆，能跑通的不多。这个版本踩完了主要的坑：

- **进度会被服务端回滚**。瞬时报到片尾 = 无效学习，服务端事后复核整批清零。必须真实节奏（`playTime` 与真实时间 1:1）。
- **`und=0` 是假完成**。解析库会跳过没有 `job` 字段的卡片，而文档和作业卡片正好没有。必须用章节级 `has_finished` 判定。
- **视频上报全 403**。URL 第三段是 `dtoken` 不是 `objectId`，而 `dtoken` 所在的状态接口漏一个 `ro=0` 也 403。
- **音频要 `dtype=Audio`**，用 `Video` 报 403 `code=6`。
- **`code=21` 是限流不是失败**，直接跳过任务点会导致课程永远刷不完。

细节见 [`references/pitfalls.md`](references/pitfalls.md)。

## 安装

作为 WorkBuddy Skill：

```bash
git clone <this-repo> ~/.workbuddy-ai/skills/chaoxing-auto-study
cd ~/.workbuddy-ai/skills/chaoxing-auto-study
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

也可以当普通命令行工具用，不依赖 WorkBuddy。

## 用法

```bash
# 1. Chrome 登录超星后抓 cookie
cp "$HOME/Library/Application Support/Google/Chrome/Default/Cookies" /tmp/ck.db
cp "$HOME/Library/Application Support/Google/Chrome/Local State" /tmp/ls.json
.venv/bin/python extract_cookies.py cookies.txt

# 2. 确认账号、列课程
.venv/bin/python scan_fast.py <courseId> 20
.venv/bin/python verify_finished.py

# 3. 刷课（真实节奏）
./run_real.sh <courseId> [courseId...]

# 4. 核实
.venv/bin/python verify_finished.py   # 未完成章节合计: 0 才算完

# 5. 章节学习次数（可选，看老师要求）：视频播放不计次，需单独刷
#    可与刷课并行，计次是 I/O 等待，不抢资源
.venv/bin/python add_count.py <courseId> --target 200

# 6. 视频内互动测验（弹题）— 和任务点是两套口径，必须单独查
.venv/bin/python check_video_quiz.py <courseId>
.venv/bin/python fix_video_quiz.py <courseId>   # 起 Chrome 自动补答
```

## 性能

真实节奏下，20 线程，耗时 ≈ 视频总时长 ÷ 20。

实测：451 个任务点 / 7 门课 / 约 2500 分钟视频，2 小时 50 分跑完，403 共 13 次，全部通过，无回滚。

## 目录

```
api/                 核心引擎
main.py              入口
config.ini           配置（jobs / speed / cover_rate 等）
extract_cookies.py   Chrome cookie 解密（Keychain + PBKDF2 + AES-CBC）
scan_fast.py         并发扫描视频/音频任务点
verify_finished.py   章节级权威核实
check_video_quiz.py  列出未完成的视频弹题
fix_video_quiz.py    弹题自动补答（Chrome + CDP）
add_count.py         单独刷章节学习次数（可与刷课并行）
run_real.sh          真实节奏顺序刷课
references/api.md    接口细节（URL、参数、enc 算法、返回码）
references/pitfalls.md  踩坑记录
```

## 注意

- `cookies*.txt`、`cache.json`、`local_answers.json` 已在 `.gitignore` 里，别提交凭证。
- 主观题（论述/简答）没有标准答案，题库没有就交空，得 0 分但不影响任务点完成。
- 章节数为 0 的课程是教师没发布内容，不是 bug。
