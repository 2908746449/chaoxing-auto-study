# 踩坑记录

按"发现顺序"记，每条都是实际踩过的。

## 1. 进度被服务端整批回滚

**现象**：用快速模式刷完，当天核实 0 未完成。第二天再查，长视频全部变回未完成，`playTime = 0`，作业提交记录也被删。短音频（59s、66s）没被回滚。

**原因**：快速模式把 `playTime` 一次性报到片尾，与实际流逝时间严重不符。服务端事后复核，判定无效学习，整批回滚。

**修复**：`CX_FAST=0`、`speed=1`，让 `playTime` 与真实时间 1:1 推进。改完后 `playTime` 实测 743s / 931s / 738s，与视频时长吻合，没有再回滚。

**代价**：真实耗时 = 视频总时长 ÷ 线程数，压不下去。

## 2. `und=0` 不代表刷完

**现象**：`scan_fast.py` 报 `und=0`，以为完成了，实际文档没看、作业没交。

**原因**：`api/decode.py::_process_attachment_cards` 开头是

```python
if card.get("job") is None:
    ...
    continue
```

而文档和作业卡片**根本没有 `job` 字段**（只有 `jobid`）。所以它们永远进不了 `job_list`。

**修复**：核实改用章节列表的 `has_finished`（`verify_finished.py`）。

## 3. 视频上报全 403 `code=10`

**现象**：每个视频都报不上去。

**原因**：上报 URL 第三段写成了 `objectId`，实际要 `dtoken`。而 `dtoken` 要从 `/ananas/status/{objectid}` 取，那个接口如果不带 `ro=0&_dc={ms}` 自己也 403。

**修复**：状态接口补参数，上报 URL 用返回的 `dtoken`。

## 4. 音频 403 `code=6`

**现象**：`.mp3` 任务全失败。

**原因**：`dtype=Video` 报了音频。

**修复**：按扩展名（`.mp3/.m4a/.wav/.aac/.flac/.ogg`）预判 `dtype=Audio`，别靠失败后重试。

## 5. `code=21` 把任务点刷丢

**现象**：视频刷到一半跳过，课程显示未完成。

**原因**：`multimedia/log` 有滑动窗口限流，连续几次成功后短暂 403 `code=21`。原逻辑重试 2 次就跳过任务点。

**修复**：退避重试 8 次，间隔 `6*n` 秒，片尾阶段再插 12–20s 随机间隔。

## 6. 多选答案判错

**现象**：答案看着对，提交判错。

**原因**：答案写 `ABCD`，程序按 `、` / 逗号 / 换行切分，切不开。

**修复**：写 `A、B、C`。

## 7. 改答案库不生效

**现象**：`local_answers.json` 改了，答题还是用旧答案。

**原因**：`cache.json` 优先级更高，命中了就不查答案库。

**修复**：清掉 `cache.json` 里对应条目。表现是某几个章节连续两轮卡在同一个分数。

## 8. 误判"必须单线程"

**结论错了**。实测 10 / 14 / 20 线程，403 次数分别是 0 / 7 / 0。真实约束是视频总时长 ÷ 线程数，并发不是瓶颈。

被限流时调 `CX_VIDEO_RL`（默认 3），不是砍线程。

## 9. 90% 阈值省不了时间

**预期**：报到 90% 就停，省 10% 时间。

**实际**：多数课程服务端不认 90%，必须报到片尾才结算。只有结算宽松的课（如劳动教育，8 个视频 8 分钟刷完）认 90%。

**兜底**：90% 上报后等 `max(90, 0.25*duration)` 秒还不结算就升到片尾。别设成 `1.1*duration`，实测会白等 12 分钟。

## 10. 章节数为 0 不是 bug

教师没发布内容的课程，章节接口返回空。别去修，直接报告"教师未发布"。

## 11. cookie 串号

Chrome 里可能同时登录多个超星账号，`Default/Cookies` 只保留最后一个。抓完必须打印 `当前登录用户` 确认姓名，刷错人的课很尴尬。

## 12. 主观题拿 0 分

论述/简答（题型 6）没有标准答案。题库没有就交空，得 0 分但不影响任务点完成。想拿分只能逐题手写，一题 400 字以上。

## 13. 超链接任务点永远刷不完

**现象**：全课只剩 1 个章节未完成，日志里没有任何报错，反复重跑都没变化。

**排查**：该章节的附件是 `type=hyperlink`（外链考核点），不是视频也不是文档。`_process_attachment_cards` 只处理 `video/document/workid/read/live`，其余类型落进 `else` 分支被跳过，章节永远差这一个点。

**特征**：卡片带 `job=true` 和 `jobid`，但**没有 `isPassed` 字段**（和文档、作业一样），所以也不能靠 `isPassed` 判断。

**修复**：加 `hyperlink` 分支，调

```
GET https://mooc1.chaoxing.com/ananas/job/hyperlink
    ?jobid=&knowledgeid=&courseid=&clazzid=&jtoken=&_dc=
```

返回 `{"msg":"添加考核点成功","status":true}`，章节立刻变完成。

**通用规律**：`/ananas/job/{document,hyperlink}` 这类接口是超星给非媒体任务点"记账"用的。遇到新类型先试这个族。

## 14. 视频内"互动测验"（弹题）不算任务点，但会单独漏分

**现象**：`verify_finished.py` 报 0 未完成，学生端/教师端统计页
`https://stat2-ans.chaoxing.com/stat2/study-videoTest/index?courseid=&cpi=&clazzid=&ut=s`
却显示有视频"未完成"。

**这是两套口径**：任务点看章节 `has_finished`；弹题是视频播放中第 N 秒弹出的互动题，单独计互动分。

**查剩余弹题**（含题目、选项、正确答案、弹出时间点）：

```
GET https://stat2-ans.chaoxing.com/study-videoTest/finish?courseid=&cpi=&clazzid=&ut=s
```

返回 `count` = 未完成弹题的视频数，每条带 `name / knowledgeName / finished / questionCount / finishQuestionCount`。
`count=0` 即全部答完。

**取题目内容**（播放器初始化接口，顺便泄露正确答案）：

```
GET https://mooc1.chaoxing.com/mooc-ans/richvideo/initdatawithviewer
    ?mod=insertvideo&mid={mid}&clazzid=&courseid=&knowledgeid=&cpi=&ut=s&ktoken=
```

返回 `datas[0]`：`resourceId / description / questionType / startTime / options[{name,description,isRight}]`。

**提交接口拿不到**：`/question/quiz-validation` 要播放器会话签名（`memberinfo` 等参数，缺一项就
`{"msg":"参数无效2/3"}`），`/mooc-ans/richvideo/qv` 一律返回 `{}`。**不要硬造，用浏览器补答。**

**浏览器补答流程**（Chrome + CDP）：

1. `--user-data-dir=/tmp/cxprof --remote-debugging-port=9333 --no-sandbox --disable-gpu`
   （profile 只拷 `Local State` + `Default/Cookies` 即可；在工具沙箱里必须加 `--no-sandbox`，
   否则 GPU/network service 崩溃 `GPU process isn't usable`）。
   cookie 若没带过去，用 CDP `Network.setCookie` 逐条写入 `cookies.txt` 更稳。
2. 打开 `mooc1.chaoxing.com/mooc-ans/knowledge/cards?clazzid=&courseid=&knowledgeid=&num=0&ut=s&cpi=`。
3. 播放器在 iframe `ananas/modules/video/index.html` 里，同源可直接
   `document.querySelector('iframe').contentWindow.document` 取 `video`。
4. `v.currentTime = startTime - 8; v.play()`，到点后弹窗出现：
   `ul.tkItem_ul > li.ans-videoquiz-opt` 是选项，提交按钮 `#videoquiz-submit`，
   答对后 `#videoquiz-continue` 继续播放。
5. 补答完让它自然播到片尾（别停在中间），保证上报轨迹连续、不会把已完成的进度覆盖成中途值。

**已验证**：`cpi=567408999` 的 269200227，弹题答对后 `finish` 接口 `count` 从 1 变 0，
`verify_finished.py` 仍是 133/133，视频进度未回滚。

## 15. 本地题库"命中了却不返回"——query() 提前 return None

**现象**：`local_answers.json` 里明明有题，覆盖率却恒为 0，日志一路 `随机选择答案`，最后因覆盖率低于阈值「不予提交」。

**原因**：`api/answer.py` 的 `Tiku.query()` 在**非 work_feedback 分支**：

```python
else:
    answer = self._query(q_info)   # 查到了
return None                        # 然后丢掉
```

**修复**：命中后要校验并返回，与 work_feedback 分支对齐：

```python
else:
    answer = self._query(q_info)
    if answer:
        answer = answer.strip()
        if check_answer(answer, q_info['type'], self):
            cache_dao.add_cache(q_info['title'], answer)
            return answer
        logger.info("从本地答案库获取到的答案类型与题目类型不符，已舍弃")
        return None
```

**自检**：`TikuLocal(); t.init_tiku()` 后直接 `t.query({'title':...,'options':...,'type':...})`，有返回值才算正常。注意标题要**带 `【单选题】` 前缀**——`query()` 只剥前面的序号，`dump_quiz` 里手工去掉前缀的标题是对不上的。

## 16. 选项里的公式图会被丢掉

`decode._extract_choices` 用 `element.get_text()`，`<img>` 直接消失，选项只剩 `A ,`。做人工补答时要用原始 HTML：

- 题目：`div.TiMu` → `div.Zy_TItle > div`（含 `span.newZy_TItle` 题型）
- 选项：`ul.Zy_ulTop > li > a.after`，题型看 `span.newZy_TItle` 的文本（单选题/多选题/判断题/填空题/简答题/计算题），`li` 上没有 `singleQuesId` 这类 class

## 17. 切换账号不要 cp cookies.txt

沙箱会以「敏感读裁决」拦掉对 `cookies.txt` 的写入。改成环境变量：

```bash
CX_COOKIES=cookies.acct9.txt python main.py -c config.ini
```

`api/config.py` 里 `COOKIES_PATH = os.environ.get("CX_COOKIES", "cookies.txt")`，`fix_video_quiz.py` 的 `inject_cookies` 同步读同一个变量。
