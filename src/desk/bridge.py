"""Local snapshots, calendar exchange and portable task cards."""
from datetime import datetime, timezone, timedelta
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4

from ..assistant.documents import PICTURES,ocr
from ..assistant.catalog import Context
from ..assistant.outputs import inputs
from ..browser_task import BrowserScope
from ..playwright_browser import launch_browser, PlaywrightBrowser
from ..disk_space import root_path
from ..file_insights import scan, read_checked, MIB
from ..study.office import DOCS,read_text


def pages(urls,check):
    if not 1<=len(urls)<=8:
        raise ValueError("一次选择 1–8 个公开页面。")
    scope = BrowserScope(urls[0],tuple(urls[1:]))
    result = []
    with launch_browser(scope) as first:
        for i,url in enumerate(urls):
            check()
            tab = PlaywrightBrowser(first.context,scope) if i else first
            tab.open(url)
            view = tab.snapshot(0)
            if not scope.allows(view["url"]):
                raise ValueError("页面超出授权范围。")
            fields = [(c["label"],c.get("options",[])) for c in view["controls"]
                      if any(x in c["actions"] for x in ("fill","select"))]
            result.append(dict(title=view["title"],url=view["url"],text=view["text"],fields=fields))
    return result


def fill(fields,values):
    out = []
    for name,options in fields:
        key = re.sub(r"[\s*：:]","",name.casefold())
        if not key or re.search(r"密码|口令|验证码|身份|银行卡|cvv|token|password|otp|secret|pin码",key):
            continue
        value = values.get(key,"")
        if options and value not in options:
            value = ""
        out.append(f"{name}  {value or '待填写'}")
    return "\n".join(out) or "没有可预填的普通字段。"


def index(library,roots,language,check):
    rows,errors = [],[]
    size = chars = 0
    visited = set()
    for folder in roots:
        root = root_path(folder)
        for path,info in scan(root,errors):
            check()
            ext = path.suffix.lower()
            if path in visited or ext not in DOCS and not (language and ext in PICTURES):
                continue
            visited.add(path)
            size += info.st_size
            if len(visited)>100 or size>96*MIB:
                raise ValueError("超过 100 项或 96 MiB，请分批索引。")
            data = read_checked(root,path,info,16*MIB)
            digest = sha256(data).hexdigest()
            if ext in PICTURES:
                ctx = Context(root,inputs=(path,),hashes={path:digest})
                res = ocr(ctx,language)
                if res.status!="ok":
                    errors.append("图片无文字")
                    continue
                body = res.local
            else:
                body = read_text(path.name,data)
            chars += len(body)
            if chars>2000000:
                raise ValueError("单批正文超过 200 万字。")
            rows.append(("跨目录",str(path),digest,body))
    with library.db() as db:
        db.executemany("""INSERT INTO documents(course,path,digest,body) VALUES(?,?,?,?)
            ON CONFLICT(course,path) DO UPDATE SET digest=excluded.digest,body=excluded.body,
            added=CURRENT_TIMESTAMP""",rows)
        n,total = db.execute("SELECT COUNT(*),sum(length(body)) FROM documents").fetchone()
        if n>500 or (total or 0)>12000000:
            raise ValueError("超出资料库上限，请移除旧索引。")
        check()
    return f"已索引 {len(rows)} 项。"+("部分项目不可读或已跳过。" if errors else "")


def versions(ctx, *, sections=False):
    if not 2<=len(ctx.inputs)<=10:
        raise ValueError("请选 2–10 份同类文档。")
    docs = []
    for p in ctx.inputs:
        ctx.check()
        path = Path(p)
        stat = path.stat()
        data, = inputs(Context(ctx.data,inputs=(path,), identities=ctx.identities, hashes=ctx.hashes, cancel=ctx.cancel),DOCS,1,12*MIB).values()
        text = read_text(path.name,data)
        if path.stat().st_mtime_ns!=stat.st_mtime_ns or len(text)>80000:
            raise ValueError("文件已改变或正文超过 8 万字。")
        docs.append((stat.st_mtime_ns,str(path),sha256(data).hexdigest(),text.splitlines()))
    docs.sort()
    lines = ["最近修改候选 · "+docs[-1][1]+"（请核对内容，时间不能证明定稿）"]
    if sections:
        import re
        fields = ("实验目的","实验原理","实验步骤","实验结果","实验分析","实验总结","实验结论")
        lines.append("以下只检查章节关键词。缺少标题不代表缺少内容，请结合实际要求判断。")
        scores = []
        for _, path, _, body in docs:
            content = "\n".join(body)
            found = [k for k in fields if k in content]
            draft = bool(re.search(r"待补充|待完成|待填写|TODO|占位符", content, re.I))
            lines.append(f"{path} · {len(content)} 字 · " + ("、".join(found) or "未命中章节词")
                         + (" · 有待补充标记" if draft else ""))
            scores.append((not draft,len(found),path))
        scores.sort(reverse=True)
        if scores[0][:2] > scores[1][:2] and scores[0][0] and scores[0][1]:
            lines.append("建议优先检查 " + scores[0][2] + "。依据为草稿标记及章节命中数，需本人确认。")
        else:
            lines.append("缺少足够区分信息，请直接核对差异。")
    for old,new in zip(docs,docs[1:]):
        ctx.check()
        lines.append(f"{old[1]} → {new[1]}")
        if old[2]==new[2]:
            lines.append("文件完全相同")
        elif old[3]==new[3]:
            lines.append("正文相同，其他内容存在变化")
        else:
            delta = unified_diff(old[3],new[3],n=2,lineterm="")
            from itertools import islice
            lines.extend(line[:500] for line in islice(delta,120))
    return "\n".join(lines)


def event(title,start,minutes,kind):
    start = datetime.strptime(start,"%Y-%m-%d %H:%M")
    if not title.strip() or not title.isprintable() or len(title)>160 or not 1<=minutes<=10080:
        raise ValueError("请核对日程标题和持续分钟数。")
    return dict(id=uuid4().hex,title=title,start=start.isoformat(),end=(start+timedelta(minutes=minutes)).isoformat(),kind=kind)


def ical(items):
    def escape(s):
        return s.replace("\\","\\\\").replace(";","\\;").replace(",","\\,")
    def fold(line):
        value = ""
        for char in line:
            if len((value+char).encode())>75:
                yield value
                value = " "
            value += char
        yield value
    lines = ["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//ICT//Schedule//ZH"]
    for r in items:
        lines.extend(["BEGIN:VEVENT","UID:"+r["id"]+"@ict.local",
                      "DTSTAMP:"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                      "DTSTART:"+datetime.fromisoformat(r["start"]).strftime("%Y%m%dT%H%M%S"),
                      "DTEND:"+datetime.fromisoformat(r["end"]).strftime("%Y%m%dT%H%M%S"),
                      "SUMMARY:"+escape(r["kind"]+" "+r["title"]),"END:VEVENT"])
    lines.append("END:VCALENDAR")
    return ("".join(s+"\r\n" for line in lines for s in fold(line))).encode()


def card(data):
    if len(data)>16384:
        raise ValueError("任务单过大。")
    obj = json.loads(data)
    if (not isinstance(obj,dict) or set(obj)!={"version","id","goal"} or obj["version"]!="ICT1"
            or not isinstance(obj["id"],str) or not re.fullmatch("[0-9a-f]{32}",obj["id"])
            or not isinstance(obj["goal"],str) or not 1<=len(obj["goal"].strip())<=1000
            or not obj["goal"].isprintable()):
        raise ValueError("仅接受含纯文字目标的 ICT1 任务单。")
    return obj


PHONE = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>电脑助手 · 随行任务单</title><style>
body{background:#f0f6f5;color:#103d3c;max-width:32rem;margin:8vh auto;padding:1.5rem;font:17px/1.6 system-ui}
textarea,button{display:block;font:inherit;width:100%;padding:14px;border-radius:12px;box-sizing:border-box}
textarea{border:1px solid #a0bebb}button{margin:14px 0;background:#006961;color:white;border:none}
pre{white-space:pre-wrap;background:white;padding:14px;border-radius:12px}</style>
<h1>随行任务单</h1><p>把目标交给电脑。页面离线运行，生成文件后自行传到电脑核对。</p>
<textarea id="goal" rows="4" maxlength="1000" placeholder="例如，帮我整理今天下载的资料"></textarea>
<button id="save">生成任务单</button><small id="code"></small>
<h2>查看电脑回执</h2><input type="file" id="load" accept=".json"><pre id="result">等待选择回执</pre>
<script>
const byId=id=>document.getElementById(id);
byId('save').onclick=()=>{
const goal=byId('goal').value.trim().replace(/\\s+/g,' ');if(!goal)return;
const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([JSON.stringify({version:'ICT1',id,goal})],{type:'application/json'}));
a.download='task-'+id+'.json';a.click();byId('code').textContent='任务编号 '+id;
setTimeout(()=>URL.revokeObjectURL(a.href),5000);};
byId('load').onchange=async e=>{try{const file=e.target.files[0];if(file.size>65536)throw Error();
const x=JSON.parse(await file.text());if(x.version!=='ICT-result1'||typeof x.summary!=='string')throw Error();
byId('result').textContent=x.id+'\\n'+x.summary;}catch{byId('result').textContent='无效回执';}};
</script></html>"""
