"""Replay scripted planning, manual preloading and local routing. No model or network."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.meter import encode
from src.assistant.outputs import verified_files
from src.assistant.protocol import PROMPT, validate
from src.assistant.runtime import check_summary
from src.assistant.tasks import Journal, Session, step
from src.desk.flows import first_manuals, propose, route
from src.desk.objectives import local_evidence


CASES = [
    ("提取网页正文", "page_text", "<p>演练</p><script>private</script>", "演练"),
    ("查看表单字段", "page_fields", '<input name="group" required value="private">', "group · 必填"),
    ("提取网页链接", "page_links", '<a href="https://example.org/item?code=private">网页</a>',
     "https://example.org/item"),
]


def replay(root,catalog,mode,case):
    goal,key,markup,expected = case
    page = root/"sample.html"
    page.write_bytes(markup.encode())
    db = Journal(root/"tasks.db")
    task = Session.create(db,catalog,goal+"再生成校验清单")
    task.change("mode",route="auto" if mode=="local" else "direct")
    sizes = []

    def scripted(state):
        check_summary(state)
        sizes.append(len((PROMPT+encode(state,"A")).encode()))
        if state["results"]:
            answer = dict(action="finish",answer="模拟确认",evidence=[1,2])
        elif not state["manuals"]:
            answer = dict(action="expand",ids=[key,"manifest"])
        else:
            answer = dict(action="plan",steps=[step(key),step("manifest",source=1)])
        validate(answer,state)
        return answer

    if route(task)=="offline":
        task.plan(propose(task))
    else:
        if mode=="preload":
            task.change("preview_manuals",expanded=first_manuals(task))
        task.think(scripted,provider="script")
    if [(p["tool"],p["source"]) for p in task.s["queue"]]!=[(key,0),("manifest",1)]:
        raise ValueError("规划链不一致")
    outputs = []
    for i in range(2):
        task = Session(db,catalog,db.load(task.s["id"]))
        task.perform(Context(root,inputs=(page,) if not i else (),destination=root))
        row = task.s["results"][-1]
        if row["status"]!="ok":
            raise ValueError(row["fact"])
        path, = verified_files(row["receipt"])
        outputs.append(path)
    first,listing = outputs
    digest = sha256(first.read_bytes()).hexdigest()
    if (first.read_bytes()!=expected.encode() or page.read_bytes()!=markup.encode()
            or listing.read_bytes()!=f"{digest}  {len(expected.encode())}  {first.name}".encode()):
        raise ValueError("正文、清单或原件不一致")
    if route(task)=="offline":
        task.decide(dict(action="finish",answer="模拟人工验收",evidence=local_evidence(task.s)))
    else:
        task.think(scripted,provider="script")
    if task.s["state"]!="done" or task.s["refs"]!=[1,2] or task.s.get("decisions",0)!=len(sizes):
        raise ValueError("结案或请求计数不符")
    return sizes


def check():
    report = {}
    catalog = build()
    with TemporaryDirectory() as tmp:
        for mode in ("baseline","preload","local"):
            sizes = [size for case in CASES for size in replay(Path(tmp),catalog,mode,case)]
            report[mode] = dict(tasks=len(CASES),requests=len(sizes),prompt_state_bytes=sum(sizes))
    return report


if __name__=="__main__":
    print(json.dumps(check()))
