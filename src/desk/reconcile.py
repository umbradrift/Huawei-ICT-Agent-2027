"""Offline cross-check of one exported HTML table, two tables and a local notice."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import json

from .ports import Node,compile_plan
from ..assistant.exchange import TABLE,WEB,page,table,workbook
from ..assistant.outputs import inputs,publish,verified_files
from ..file_insights import MIB,read_checked
from ..file_agent import _checked_path
from ..study.office import read_text


def digest(raw):
    return sha256(raw).hexdigest()


def sources(ctx,*,tables_only=False):
    docs = {}
    original = ctx.inputs
    if tables_only and len(original)!=3:
        raise ValueError("预核对仅选择一份网页和两份数据表。")
    if not tables_only and len(original)!=4:
        raise ValueError("请选择一份 HTML、两份 CSV 或 XLSX 和一份 TXT 通知。")
    left = 32*MIB
    try:
        for p in sorted(map(Path,original),key=lambda p:str(p.absolute()).casefold()):
            ctx.inputs = (p,)
            data, = inputs(ctx,TABLE|WEB|{".txt"},limit=left).values()
            docs[p.absolute()] = data
            left -= len(data)
    finally:
        ctx.inputs = original
    labels = [("网页",WEB),("数据",TABLE),("通知",{".txt"})]
    if tables_only:
        labels.pop()
    result = {}
    for label,extensions in labels:
        matches = [(path,body) for path,body in docs.items() if path.suffix.lower() in extensions]
        if len(matches)!=(2 if label=="数据" else 1):
            raise ValueError("输入类型或数量不符，请检查是否重复选择。")
        for i,(path,body) in enumerate(matches,1):
            result[label+str(i)] = (path.name,body)
    return result


def verify(detail,summary,raw):
    parsed = table("明细.xlsx",detail)
    expected = set(raw)
    if len(parsed)-1!=len(expected) or set(r[:-1] for r in parsed[1:])!=expected:
        raise ValueError("明细与来源行不一致")
    for row in parsed[1:]:
        if row[-1]!="、".join(sorted(raw[row[:-1]])):
            raise ValueError("行来源不一致")
    grouped = table("分组.xlsx",summary)
    counts = Counter(row[0] for row in expected)
    if len(grouped)!=len(counts)+1 or set(grouped[1:])!={(k,str(v)) for k,v in counts.items()}:
        raise ValueError("分组数量与明细不符")


def prepare(ctx,docs):
    nodes,rows,manifest = [],defaultdict(set),{}
    header = text = None
    for label,(name,data) in docs.items():
        ctx.check()
        notice = label=="通知1"
        nodes.append(Node(label,"text" if notice else "table",version=Path(name).suffix.lower()+":"+digest(data)))
        manifest[label] = dict(name=name,sha256=digest(data))
        if notice:
            text = read_text(name,data).strip()
            if not text or len(text)>24000:
                raise ValueError("通知需有正文且不超过 24000 字")
            continue

        def parse():
            body = page("page_tables",data) if label=="网页1" else data
            values = table("网页.xlsx" if label=="网页1" else name,body)
            return json.dumps(values,ensure_ascii=False).encode()

        cache = getattr(ctx,"derived",None)
        encoded = cache.get(ctx.scope,("table-v1",Path(name).suffix.lower(),digest(data)),
                            parse,lambda:not ctx.cancel()) if cache else parse()
        values = json.loads(encoded)
        if header is None:
            header = values[0]
        if header!=values[0] or "来源编号" in header:
            raise ValueError("三份表头及顺序必须一致，且不得占用来源编号列")
        manifest[label]["rows"] = len(values)-1
        for row in values[1:]:
            if not row[0]:
                raise ValueError("首列分组不能为空")
            rows[tuple(row)].add(label)
    if len(rows)>4999:
        raise ValueError("去重后最多 4999 行")
    nodes += [Node("明细","table",tuple((n.key,n.kind) for n in nodes if n.kind=="table"),"exact-v1","明细.xlsx"),
              Node("分组","table",(("明细","table"),),"count-v1","分组.xlsx")]
    if text is not None:
        nodes.append(Node("简报","text",(("分组","table"),("通知1","text")),"brief-v1","简报.txt"))
    versions = compile_plan(nodes,["明细","分组"]+(["简报"] if text is not None else []))
    prior,old = {},{}
    if getattr(ctx,"previous",None):
        prior,old = verify_receipt(ctx.previous,tables_only=ctx.previous_partial)
    ctx.check()
    counts = Counter(r[0] for r in rows)
    reused = []
    def derive(node,build):
        name = node+".xlsx"
        if prior.get(node)==versions[node]:
            reused.append(node)
            return old[name]
        return workbook(build())
    detail = derive("明细",lambda:[header+["来源编号"]]+[list(r)+["、".join(sorted(ids))] for r,ids in rows.items()])
    summary = derive("分组",lambda:[["组别","数量"],*sorted(counts.items())])
    verify(detail,summary,rows)
    total = sum(x.get("rows",0) for x in manifest.values())
    brief = (f"三份表共 {total} 行，按去除首尾空格后的整行去重，保留 {len(rows)} 行。"
             f"按首列分为 {len(counts)} 组。\n请人工核对分组含义、同名记录和以下通知要求。\n\n{text}")
    files = {"明细.xlsx":detail,"分组.xlsx":summary}
    if text is not None:
        files["简报.txt"] = brief.encode()
    evidence = dict(pending=["通知","简报"] if text is None else [],inputs=manifest,versions=versions,reused=reused,outputs={k:digest(v) for k,v in files.items()})
    files["来源清单.json"] = json.dumps(evidence,ensure_ascii=False,indent=2).encode()
    return files,rows


def verify_receipt(receipt,*,tables_only=False):
    paths = verified_files(receipt)
    expected = {"明细.xlsx","分组.xlsx","简报.txt","来源清单.json"}
    if tables_only:
        expected.remove("简报.txt")
    if {p.name for p in paths}!=expected or len(paths)!=len(expected):
        raise ValueError("多源核对文件不完整")
    files = {p.name:read_checked(p.parent,p,_checked_path(p.parent,p),32*MIB) for p in paths}
    metadata = json.loads(files.pop("来源清单.json"))
    if metadata["outputs"]!={k:digest(v) for k,v in files.items()}:
        raise ValueError("清单与文件不符")
    data = table("明细.xlsx",files["明细.xlsx"])
    if data[0][-1]!="来源编号":
        raise ValueError("缺少来源列")
    raw = {r[:-1]:set(r[-1].split("、")) for r in data[1:]}
    if any(not ids<={"网页1","数据1","数据2"} for ids in raw.values()):
        raise ValueError("行来源未知")
    verify(files["明细.xlsx"],files["分组.xlsx"],raw)
    return metadata["versions"],files


def run(ctx,*,tables_only=False):
    docs = sources(ctx,tables_only=tables_only)
    files,rows = prepare(ctx,docs)
    if sources(ctx,tables_only=tables_only)!=docs:
        raise ValueError("输入已变化，请重新核对")
    result = publish(ctx,files,"三表预核对" if tables_only else "多源核对")
    if result.status=="ok":
        try:
            saved = {p.name:read_checked(p.parent,p,_checked_path(p.parent,p),len(files[p.name]))
                     for p in verified_files(result.receipt)}
            verify(saved["明细.xlsx"],saved["分组.xlsx"],rows)
            if saved!=files:
                raise ValueError("副本内容有变")
        except Exception:
            result.status = "unconfirmed"
            result.fact = "已生成副本，复核未通过，请检查文件后再继续。"
            return result
        reused = json.loads(files["来源清单.json"])["reused"]
        result.metrics.update(rows=len(rows),reused=len(reused))
        if reused:
            result.fact += " 已核验并沿用上版的"+"、".join(reused)+"。"
        elif getattr(ctx,"previous",None):
            result.fact += " 输入版本不同，已重新生成表格。"
        result.fact += f" 去重后 {len(rows)} 行。"
        if tables_only:
            result.fact += "仅完成三表预核对，缺少通知，尚未生成简报。收到通知后请添加多源核对。"
        else:
            result.fact += "请人工核对简报和通知要求。"
    return result
