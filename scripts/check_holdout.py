"""Evaluate the local planner before exposing labels. No remote calls or supplied files executed."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.check_workbench import cases
from src.assistant.builtin import build
from src.assistant.catalog import Context,normalize
from src.assistant.exchange import table
from src.assistant.outputs import verified_files
from src.assistant.tasks import Journal,Session
from src.desk.planning import propose


DEMO = {
    "提取网页正文再生成校验清单，供小组留档":"page_text",
    "网页表单清单做好后，再给结果生成校验清单":"page_fields",
    "提取网页表格，然后生成校验清单":"page_tables",
    "把页面里能读的文字抄出来，再给副本做个指纹":"page_text",
    "查清报名页上哪些格子要填，再给清单算摘要":"page_fields",
    "网页里的表另存成工作簿，接着算出文件哈希":"page_tables",
}
HELD_OUT = {"doc_outline","doc_terms","todo_extract"}


def fixture(root,kind,marker):
    if kind in HELD_OUT:
        path = root/"资料.md"
        path.write_text(f"# {marker}\n待办 {marker}\n{marker}\n",encoding="utf8")
        expected = {"doc_outline":f"资料.md · 行 1   # {marker}",
                    "todo_extract":f"资料.md · 行 2   待办 {marker}",
                    "doc_terms":f"3   {marker}"}[kind]
    else:
        path = root/"导出.html"
        examples = {
            "page_fields":(f'<input name="{marker}" value="private" required>',marker+" · 必填"),
            "page_text":(f"<p>{marker}</p><script>private</script>",marker),
            "page_tables":(f"<table><tr><th>项</th></tr><tr><td>{marker}</td></tr></table>",None),
        }
        body,expected = examples[kind]
        path.write_text(body,encoding="utf8")
    return path,expected


def check_files(session,root,kind,marker):
    path,expected = fixture(root,kind,marker)
    original = path.read_bytes()
    artifacts = []
    for i in range(2):
        session = Session(session.db,session.catalog,session.db.load(session.s["id"]))
        session.perform(Context(root,inputs=() if i else (path,),destination=root))
        row = session.s["results"][-1]
        if row["status"]!="ok":
            return False
        output, = verified_files(row["receipt"])
        artifacts.append(output)
    first,listing = artifacts
    body = first.read_bytes()
    correct = (table(first.name,body)==[("项",),(marker,)] if expected is None
               else body.decode().strip()==expected)
    line = f"{sha256(body).hexdigest()}  {len(body)}  {first.name}"
    return correct and listing.read_text(encoding="utf8")==line and path.read_bytes()==original


def unpack(raw,digest):
    if sha256(raw).hexdigest()!=digest:
        raise ValueError("题包摘要不符。")
    records = json.loads(raw)
    if type(records)!=list or not 1<=len(records)<=500:
        raise ValueError("题包需含 1 至 500 条记录。")
    known = list(cases())
    seen = {normalize(g) for g in DEMO}
    seen.update(normalize(q) for g,_ in known for q in (g,"麻烦你，"+g,"请帮忙处理一下："+g+"。"))
    result = {}
    for row in records:
        if type(row)!=dict or set(row)!={"goal","family"}:
            raise ValueError("只接受目标与任务族。")
        goal,key = row["goal"],row["family"]
        if (type(goal)!=str or not 1<=len(goal)<=4000 or not normalize(goal)
                or normalize(goal) in seen or type(key)!=str or key not in HELD_OUT
                or any(keys==[key,"manifest"] for _,keys in known)):
            raise ValueError("重复问题、无效任务族或与公开流程重合。")
        seen.add(normalize(goal))
        result[goal] = key
    return result


def evaluate(dataset,planner=propose):
    counts = Counter(total=len(dataset),planned=0,delivered=0,needs_review=0)
    failures = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        db,catalog = Journal(root/"check.db"),build()
        predictions = []
        for goal in dataset:
            t = Session.create(db,catalog,goal)
            try:
                t.plan(planner(t),recipe=True)
            except (ValueError,KeyError):
                pass
            predictions.append(t)
        for i,(t,key) in enumerate(zip(predictions,dataset.values()),1):
            # Strict allowlist: no mismatched tool, extra action, argument or source runs.
            plan = [(p["tool"],p["args"],p["source"]) for p in t.s["queue"]]
            if plan!=[(key,{},0),("manifest",{},1)]:
                failures.append([i,"plan"])
                continue
            counts["planned"] += 1
            folder = root/str(i)
            folder.mkdir()
            try:
                passed = check_files(t,folder,key,"sample"+str(i))
            except (ValueError,OSError,KeyError,ImportError):
                passed = False
            if passed:
                counts["delivered"] += 1
            else:
                failures.append([i,"delivery"])
    counts["needs_review"] = len(failures)
    return dict(counts,failures=failures)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack",type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if bool(args.pack)!=bool(args.sha256):
        parser.error("请同时提供题包和预先登记的 SHA-256。")
    dataset = unpack(args.pack.read_bytes(),args.sha256) if args.pack else DEMO
    print(json.dumps(dict(source=args.sha256 or "public-demo",**evaluate(dataset))))
