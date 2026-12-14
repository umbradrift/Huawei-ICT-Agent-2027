# 上下文排列的离线对照

[缓存设计](cache.md) · [总设计](README.md)

**结论**　先试 G 组。按需发送工具说明，固定前面的分组和任务信息，把增长中的结果放在末尾。它在两种轨迹中都降低了需变化的字节数。F 组在检索上略好，但在连续追加结果时明显退步。全量追加工具目录可以让比例漂亮，却大幅增加输入。

## 本次实际测了什么

基线为 [05db380](https://github.com/umbradrift/Huawei-ICT-Agent-2027/commit/05db380285399189e71788444d68612ab94bbae1)。从 [125 条固定中文请求](../../scripts/check_workbench.py)创建临时任务。每条先获取当前状态，再按参考答案中的工具键依次发出本地 search 和 expand，合计 433 个状态快照。另一条轨迹用模拟的只读结果连续追加 12 次，连同初始状态共 13 个快照。每条轨迹分别冷启动。

统计对象是当前系统提示和序列化状态正文拼接后的 UTF-8 字节。未包含模型聊天模板、角色分隔、实际分词、服务商缓存块、HTTP 头或外层 JSON 转义。脚本已知目标工具，未运行模型、设备工具、联网访问或计费请求。结果衡量请求排列，无法推出模型命中率、正确性、延迟或账单。

每条轨迹的第一个快照计入总输入，后续快照只与本轨迹的前一个快照比较。记相邻两段的最长相同开头为 LCP。

- 公共前缀占比 = 所有相邻 LCP 字节之和 / 所有非首帧字节之和。
- 首帧与变化部分合计 = 总输入字节 − 所有相邻 LCP 字节之和。仅用于比较结构，既不假设供应商全部命中，也不估算跨任务共享。

| 组 | 唯一改变或对照方式 | 检索总字节 | 检索公共占比 | 检索首帧与变化部分 | 追加结果公共占比 | 追加结果首帧与变化部分 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A | 现有 payload 顺序和默认 JSON | 1,334,402 | 70.16% | 645,033 | 95.44% | 5,012 |
| B | 提前分组、结果、说明，把查询靠后 | 1,334,402 | 65.93% | 686,641 | 73.10% | 15,716 |
| C | B 加紧凑 JSON | 1,286,647 | 67.29% | 649,274 | 74.14% | 14,514 |
| D | C 前额外放全量 145 份说明，保留原字段，作为负对照 | 31,227,731 | 98.61% | 9,292,774 | 98.65% | 83,662 |
| E | 结果在查询前，说明在最后 | 1,334,402 | 76.86% | 579,275 | 73.10% | 15,716 |
| F | E 加紧凑 JSON | 1,286,647 | 77.55% | 552,181 | 74.14% | 14,514 |
| **G** | **查询后放卡片、说明，结果最后，紧凑 JSON** | **1,286,647** | **77.12%** | **556,185** | **95.59%** | **4,734** |

G 相对 A，检索总输入减少 3.58%，首帧与变化部分减少 13.77%。在追加结果的轨迹，首帧与变化部分减少 5.55%。D 的检索输入是 A 的 23.4 倍。**D 是故意增加冗余的压力对照**，没有比较只发全量清单、取消后续检索的模型决策质量。G 在同一批数据上选出，后续要用未见场景确认。

## 可复现片段

在上述基线的仓库根目录运行以下 Python。脚本在临时目录创建合成数据，不使用用户记录。输出依次为组别、总字节、公共字节、非首帧字节、公共占比、首帧与变化部分、首帧总量、最大帧。

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from os.path import commonprefix
from scripts.check_workbench import cases
from src.assistant.tasks import Journal,Session,PROMPT
from src.assistant.builtin import build

catalog = build()
tools = [catalog.tools[k].manual() for k in sorted(catalog.tools)]
keys = "groups goal notes hints denied results manuals cards more query group page error".split()

def encode(data,mode):
    assert set(keys)==set(data)
    ordered = {k:data[k] for k in keys}
    if mode in "EF":
        ordered = {k:data[k] for k in "groups goal notes hints denied results error group page query cards more manuals".split()}
    if mode=="G":
        ordered = {k:data[k] for k in "groups goal notes hints denied error group page query cards more manuals results".split()}
    if mode=="D":
        ordered = {"inventory":tools,**ordered}
    opts = {"separators":(",",":")} if mode in "CDFG" else {}
    return (PROMPT + json.dumps(data if mode=="A" else ordered,ensure_ascii=False,**opts)).encode()

with TemporaryDirectory() as tmp:
    journal = Journal(Path(tmp)/"test.db")
    traces = []
    for goal,steps in cases():
        s = Session.create(journal,catalog,goal)
        frames = [s.payload()]
        for key in steps:
            s.decide(dict(action="search",query=key,group="",page=0))
            frames.append(s.payload())
            s.decide(dict(action="expand",ids=[key]))
            frames.append(s.payload())
        traces.append(frames)
    from src.assistant.tasks import step
    from src.assistant.catalog import Output
    s = Session.create(journal,catalog,"对照本机健康检查记录，观察趋势")
    results = [s.payload()]
    for i in range(12):
        s.plan([step("health")])
        s.record(Output("检查完成，当前负载见本机记录。",metrics={"sample":i}))
        frame = s.payload()
        for n,row in enumerate(frame["results"]):
            row["at"] = f"2026-12-14T00:{n:02}:00+00:00"
        results.append(frame)
    for traces in (traces,[results]):
        print(len(traces),sum(map(len,traces)))
        for mode in "ABCDEFG":
            total,shared,base,cold,largest = 0,0,0,0,0
            for frames in traces:
                texts = [encode(x,mode) for x in frames]
                total += sum(map(len,texts))
                cold += len(texts[0])
                largest = max(largest,*map(len,texts))
                for a,b in zip(texts,texts[1:]):
                    shared += len(commonprefix([a,b]))
                    base += len(b)
            print(mode,total,shared,base,round(100*shared/base,2),total-shared,cold,largest)
```

后续保留 A 作为固定基线。模型端新增长查询、改口、跨页、拒绝、重启、过期记忆、多领域建议等分桶。重放同一轨迹用于比较请求布局，单独运行端到端任务用于比较完成度，避免把参考答案暴露给规划器。
