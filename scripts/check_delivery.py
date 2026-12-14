"""Deterministic synthetic variations, not an independent blind evaluation."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import json

from scripts.check_workbench import cases
from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.exchange import table
from src.assistant.outputs import verified_files
from src.assistant.recall import Index
from src.assistant.tasks import Session,Journal,step
from src.desk.dependencies import graph
from src.desk.planning import propose
from src.memory_history import local_store,store_version,invalidate


def routing(db,catalog):
    seen,issues = set(),[]
    for i,(goal,expected) in enumerate(cases()):
        for j,phrase in enumerate((goal,"麻烦你，"+goal,"请帮忙处理一下："+goal+"。")):
            if phrase in seen:
                raise ValueError("重复目标")
            seen.add(phrase)
            s = Session.create(db,catalog,phrase)
            try:
                plan = propose(s)
                graph(s,plan)
                actual = [r["tool"] for r in plan]
                if actual!=expected:
                    issues.append((i,j,goal,expected,actual))
            except ValueError as exc:
                issues.append((i,j,goal,str(exc)))
    return dict(total=len(seen),failures=issues)


def check(ok,message):
    if not ok:
        raise ValueError(message)


def execute(root,db,catalog,n,family):
    def file(name,body):
        p = root/name
        p.write_text(body,encoding="utf8")
        return p

    tag = f"项目{n:02}"
    body = "".join(f"<tr><td>{tag}</td><td>{i}</td></tr>" for i in range(n))
    html = file("导出.html",f"<table><tr><th>组</th><th>值</th></tr>{body}</table>")
    csv = file("登记.csv",f"组,值\n{tag},0\n其他,1")
    extra = file("补件.csv",f"组,值\n{tag},0\n其他,2")
    notice = file("通知.txt","请人工检查"+tag)
    links = file("站点.html",f'<a href="https://example.org/{n}?secret=test">公开</a>')
    jobs = {
        "网页汇总":(("page_tables","sheet_summary"),(html,),"提取网页表格再分组汇总"),
        "清单":(("page_links","manifest"),(links,),"整理网页链接再生成校验清单"),
        "两表":(("sheet_join","manifest"),(csv,extra),"合并表格再生成校验清单"),
        "按键":(("key_align","manifest"),(csv,extra),"按键对齐再生成校验清单"),
        "三源":(("cross_check",),(html,csv,extra,notice),"多源核对"),
    }
    keys,files,goal = jobs[family]
    before = [p.read_bytes() for p in files]
    s = Session.create(db,catalog,goal)
    s.plan([step(k,source=i) for i,k in enumerate(keys)],recipe=True)
    paths = []
    for i,k in enumerate(keys):
        s = Session(db,catalog,db.load(s.s["id"]))
        check(s.s["state"]=="review","重开后状态错误")
        ctx = Context(root,inputs=() if i else files,destination=root,
                      text=("组","组") if k=="key_align" else "")
        s.perform(ctx)
        row = s.s["results"][-1]
        check(row["status"]=="ok",row["fact"])
        paths.append(verified_files(row["receipt"]))
    check([p.read_bytes() for p in files]==before,"原件发生变化")
    if family=="网页汇总":
        p, = paths[-1]
        check(table(p.name,p.read_bytes())[1:]==[(tag,str(n))],"分组计数错误")
    elif family=="三源":
        outputs = {p.name:p.read_bytes() for p in paths[0]}
        check(dict(table("分组.xlsx",outputs["分组.xlsx"])[1:])=={tag:str(n),"其他":"2"},"去重数量错误")
        check(tag in outputs["简报.txt"].decode(),"缺少通知")
    else:
        source, = paths[0]
        manifest, = paths[1]
        data = source.read_bytes()
        check(sha256(data).hexdigest() in manifest.read_text(encoding="utf8"),"清单摘要错误")
        if family=="清单":
            check(b"secret" not in data and f"/{n}".encode() in data,"链接处理错误")
        elif family=="两表":
            check(len(table(source.name,data))==5,"合并行数错误")
        else:
            check({r[0]:r[2] for r in table(source.name,data)[1:]}=={tag:"","其他":"值"},"差异字段错误")
    s.decide(dict(action="finish",answer="仅核对本机副本",evidence=list(range(1,len(keys)+1))))
    check(s.s["state"]=="done",s.s.get("question","未结案"))


def memory(root):
    path = root/"versions.db"
    store = local_store(path)
    idx = Index(path)
    idx.embed = Mock(wraps=idx.embed)
    for n in range(20):
        query = f"设备=实验机{n:03}"
        key = store_version(store,"event","设备",query,query+" 配置复核")
        check(idx.search(query)[0]["id"]==key,"新记录未命中")
        calls = idx.embed.call_count
        idx.search(query,seen={key})
        check(idx.embed.call_count==calls,"翻页重复向量化")
        invalidate(path,[key])
        check(not idx.search(query),"撤销后仍命中")
    return 20


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        db = Journal(root/"cases.db")
        catalog = build()
        routes = routing(db,catalog)
        print(json.dumps(routes,ensure_ascii=False),flush=True)
        good,failures = Counter(),[]
        for family in ("网页汇总","清单","两表","按键","三源"):
            for n in range(1,16):
                folder = root/(family+str(n))
                folder.mkdir()
                try:
                    execute(folder,db,catalog,n,family)
                    good[family]+=1
                except Exception as exc:
                    failures.append((family,n,type(exc).__name__,str(exc)))
        print(json.dumps(dict(deliveries=good,failures=failures,memory=memory(root)),ensure_ascii=False))
        return int(bool(failures or routes["failures"]))


if __name__=="__main__":
    raise SystemExit(main())
