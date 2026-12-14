"""Offline UTF-8 prefix comparison only. No provider or tokenizer."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from os.path import commonprefix
from scripts.check_workbench import cases
from src.assistant.tasks import Journal,Session,PROMPT
from src.assistant.builtin import build

catalog = build()
from collections import Counter
from src.assistant.meter import encode,FIELDS


def compare(traces,mode):
    total = shared = warm = cold = 0
    changes = Counter()
    for frames in traces:
        texts = []
        for x in frames:
            encoded = encode(x,mode)
            if json.loads(encoded)!=json.loads(encode(x,"A")):
                raise ValueError("字段丢失")
            texts.append((PROMPT+encoded).encode())
        total += sum(map(len,texts))
        cold += len(texts[0])
        for i,(left,right) in enumerate(zip(texts,texts[1:])):
            shared += len(commonprefix([left,right]))
            warm += len(right)
            keys = frames[i] if mode=="A" else FIELDS
            first = next((k for k in keys if frames[i][k]!=frames[i+1][k]),"unchanged")
            changes[first] += 1
    return dict(layout=mode,frames=sum(map(len,traces)),total=total,cold=cold,
                changed=total-shared,shared_percent=round(100*shared/warm,2),first_difference=changes)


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
    for label,paths in (("lookup",traces),("append",[results])):
        baseline,candidate = (compare(paths,x) for x in ("A","G"))
        print(label,json.dumps([baseline,candidate]))
        if candidate["changed"]>baseline["changed"]:
            raise AssertionError("changed byte count regressed")
