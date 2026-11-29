# 超星接口细节

所有请求走 `mooc1.chaoxing.com`，鉴权靠 cookie（`_uid` / `UID` / `fid` / `uf` / `_d` / `vc3`）。

## 课程列表

```
GET https://mooc1-api.chaoxing.com/mycourse/backclazzdata?view=json&rss=1
```

返回 `channelList[].content.course.data[]`，每项含 `courseid` / `clazzid` / `cpi` / `title`。
同一个 `courseid` 可能出现多条（不同 clazzId），两条都要处理。

## 章节列表

```
GET https://mooc1.chaoxing.com/mooc-ans/mycourse/studentcourse
    ?courseId=&clazzid=&enc=
```

解析出的每个章节含 `id`（knowledgeid）、`title`、`jobCount`、`has_finished`。

`has_finished` 是完成度的**权威字段**，与网页上的勾选同源，覆盖视频/文档/作业全部类型。核实就用它。

## 章节任务点

```
GET https://mooc1.chaoxing.com/mooc-ans/knowledge/cards
    ?clazzid=&courseid=&knowledgeid=&ut=s&cpi=&v=2025-0424-1038-3&mooc2=1&num=N
```

`num` 从 0 递增到 6，直到返回的卡片不再新增。页面里 `mArg={...};` 是 JSON，`attachments[]` 就是任务点。

附件字段：

| 字段 | 说明 |
|---|---|
| `type` | `video` / `document` / `workid` / `read` / `live` / `hyperlink` |
| `jobid` | 任务点 ID。**没有 `jobid` 的是纯资源附件，不算任务点** |
| `isPassed` | 是否通过。**文档和作业卡片没有这个字段** |
| `playTime` | 已观看毫秒数 |
| `objectId` | 媒体对象 ID，视频上报用 |
| `property` | 名称、大小、module 等 |

判断是否任务点：看有没有 `jobid`，别看 `isPassed`。

## 视频状态（拿 dtoken）

```
GET https://mooc1.chaoxing.com/ananas/status/{objectid}
    ?k={fid}&flag=normal&ro=0&_dc={毫秒时间戳}
```

返回 JSON，含 `dtoken` / `duration` / `httphosturl`。

`ro=0` 和 `_dc=` 都不能少，少了这个接口自己就返 403。

## 视频上报

```
POST https://mooc1.chaoxing.com/mooc-ans/multimedia/log/a/{cpi}/{dtoken}
```

**路径第三段是 `dtoken`，不是 `objectId`。** 这是最容易错的地方，错了全部 403 `code=10`。

参数：

```
clazzId, playingTime, duration, clipTime=0_{duration}, objectId,
otherInfo, courseId, jobid, userid, isdrag, view=pc, enc, dtype,
courseEngineInfo=false, attDuration, attDurationEnc
```

`enc`：

```python
md5(f"[{clazzId}][{userid}][{jobid}][{objectId}]"
    f"[{playingTime*1000}][d_yHJ!$pdA~5][{duration*1000}][0_{duration}]")
```

`dtype`：视频 `Video`，音频 `Audio`。音频用 `Video` 会 403 `code=6`。

`isdrag`：3 正常播放，4 拖到片尾。用 4 会被事后复核判无效。

返回码：

| code | 含义 | 处理 |
|---|---|---|
| 0 | 成功 | — |
| 6 | dtype 与真实媒体类型不符 | 换成 Audio/Video 重试 |
| 10 | 无权限 | 检查 dtoken、cookie、URL 第三段 |
| 21 | 滑动窗口限流 | 退避重试，`6*n` 秒 |

## 非媒体任务点记账

文档和超链接这类任务点没有视频流，靠一个 GET 记账：

```
GET https://mooc1.chaoxing.com/ananas/job/document|hyperlink
    ?jobid=&knowledgeid=&courseid=&clazzid=&jtoken=&_dc=
```

`knowledgeid` 从卡片的 `otherInfo` 里取：`nodeId_{knowledgeid}-cpi_{cpi}`。

超链接返回 `{"msg":"添加考核点成功","status":true}`。不调这个接口，章节会永远停在未完成，而且卡片里没有 `isPassed` 字段提示你。

超链接卡片特征：`type=hyperlink`、`job=true`、`jobid` 存在、`property.href` 是目标地址。

## 作业/测验

```
GET https://mooc1.chaoxing.com/mooc-ans/api/work
    ?api=1&workId={去掉 work- 前缀}&jobid=&originJobId=&needRedirect=true
    &skipHeader=true&knowledgeid=&ktoken=&cpi=&ut=s&clazzId=&type=&enc=&mooc2=1&courseid=
```

返回 HTML，题目在 `Zy_TItle` / `Zy_ulTop` 结构里，`api/decode.py::decode_questions_info` 负责解析。

题目类型：0 单选、1 多选、3 判断、4 填空、6 简答/论述。

提交：

```
POST https://mooc1.chaoxing.com/mooc-ans/work/addStudentWorkNew
```

参数含 `questions[]`（JSON 串）、`pyFlag`、`mooc2` 等。判断/多选的答案格式见 `api/base.py::study_work`。

## 作业提交状态

作业卡片提交后仍留在 `attachments` 里，抓 `/mooc-ans/api/work` 看页面有没有「待批阅」「得分」。

章节测验（`worktype=workA`）通过后会从 `attachments` 消失。看不到 = 已提交。
