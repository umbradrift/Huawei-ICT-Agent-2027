"""Local office, exported browser pages and file interchange. All outputs are new copies."""
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from .catalog import Tool, Output
from .outputs import inputs, publish
from .documents import PICTURES, picture
from ..file_insights import MIB
from ..study import office

TABLE = {".csv",".xlsx"}
WEB = {".html",".htm"}
PDF = {".pdf"}
# The first phrase doubles as an unambiguous local planning cue.
CARDS = {
    "cross_tables":("三表预核对","先核对三表","无通知时先交付明细、分组和来源清单",TABLE|WEB),
    "key_align":("按键对齐","两表对齐 按列匹配","左右列并列显示，标注缺失与差异",TABLE),
    "cross_check":("多源核对","多表与网页核对","明细、分组、简报与来源清单",TABLE|WEB|{".txt"}),
    "word_layout":("报告自动排版","Word排版 文档加目录","Word 课程报告、目录和页码",office.DOCS),
    "sheet_clean":("清洗表格","表格去重 清洗Excel","清洗结果和统计图表",TABLE),
    "slides_build":("生成演示文稿","制作PPT 生成幻灯片","从材料提纲生成带讲稿的 PPTX",office.DOCS),
    "slides_notes":("提取讲稿","导出备注 PPT讲稿","每页讲稿 TXT",{".pptx"}),
    "slides_style":("统一幻灯片样式","PPT换肤 统一PPT字体","保留布局和讲稿的 PPTX 副本",{".pptx"}),
    "doc_outline":("提取文档大纲","提取标题 文档目录","标题层级及段落位置",{".md",".docx"}),
    "sheet_join":("合并表格","合并Excel 表格合并","同表头追加并记录来源",TABLE),
    "sheet_diff":("对比表格","表格差异 Excel对比","首列唯一键对比增删及修改",TABLE),
    "sheet_summary":("分组汇总","分类统计 频数汇总","按首列计数的工作簿",TABLE),
    "sheet_audit":("表格体检","检查空值 表格质量","本机缺失与重复行报告",TABLE),
    "page_text":("提取网页正文","网页转文本 HTML正文","离线网页纯文本",WEB),
    "page_links":("整理网页链接","提取网页链接 网址清单","仅绝对 HTTP(S) 地址，去查询与片段",WEB),
    "page_fields":("网页表单清单","查看表单字段 提取表单","普通输入字段名称和必填标记，不取值",WEB),
    "page_tables":("提取网页表格","网页表格转Excel HTML表格","简单表格转工作簿，不支持跨行列",WEB),
    "todo_extract":("提取待办","行动项清单 待办摘录","带来源行号的待办候选",office.DOCS),
    "doc_terms":("统计术语","高频词汇 术语频次","英文术语和中文引号短语频次",office.DOCS),
    "doc_stats":("统计字数","文档字数 字符统计","本机分文档字数、行数、英文词数",office.DOCS),
    "pdf_audit":("检查PDF页面","PDF体检 页面尺寸","页数、旋转角度和尺寸（点）",PDF),
    "pdf_split":("逐页拆分PDF","拆分PDF PDF拆页","每页一个 PDF",PDF),
    "pdf_rotate":("顺时针旋转PDF","旋转PDF PDF转向","全页顺时针旋转 90 度",PDF),
    "photo_grid":("制作照片索引","图片联系表 缩略图墙","按输入顺序生成带编号预览图",PICTURES),
    "photo_clean":("清除图片元数据","清除EXIF 去除定位","重新编码静态 PNG，不保留原始元数据",PICTURES),
    "manifest":("生成校验清单","校验清单 文件哈希","逐文件 SHA-256 和字节数",None),
    "same_files":("检查重复文件","文件查重 完全相同","按内容摘要分组，保留所有文件",None),
}
READ_ONLY = {"sheet_audit","doc_stats","pdf_audit","same_files"}


def workbook(rows):
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.freeze_panes = "A2"
    for i,row in enumerate(rows,1):
        if i>10001 or len(row)>105:
            raise ValueError("合并结果过大。")
        for j,value in enumerate(row,1):
            if isinstance(value,str) and len(value)>32767:
                raise ValueError("单元格文本超限。")
            cell = sheet.cell(i,j,value)
            if isinstance(value,str):
                cell.data_type = "s"
    sheet.auto_filter.ref = sheet.dimensions
    return office.saved(book)


def table(name,data):
    result = []
    for row in office.rows_of(name,data):
        if len(result)>=5000 or len(row)>100:
            raise ValueError("单表最多 5000 行 100 列。")
        result.append(tuple("" if v is None else str(v).strip() for v in row))
    if len(result)<2 or not all(result[0]) or not result[0] or len(set(result[0]))!=len(result[0]):
        raise ValueError("需要非空且唯一的表头和数据。")
    if any(len(row)!=len(result[0]) for row in result):
        raise ValueError("各行列数不一致。")
    return result


def sheets(key,docs):
    tables = []
    total = 0
    for name,data in docs.items():
        rows = table(name,data)
        total += len(rows)*len(rows[0])
        if total>200000:
            raise ValueError("累计超过 20 万个单元格。")
        tables.append((name,rows))
    if key=="sheet_audit":
        return "\n".join(f"{name} · {len(rows)-1} 行数据，空值 {sum(r.count('') for r in rows[1:])}，"
                         f"重复行 {len(rows)-1-len(set(rows[1:]))}" for name,rows in tables)
    header = tables[0][1][0]
    if any(rows[0]!=header for _,rows in tables):
        raise ValueError("表头或列顺序不一致。")
    if key=="sheet_join":
        if len(tables)<2:
            raise ValueError("至少两份表格。")
        return workbook([("来源文件",*header)]+[(name,*row) for name,rows in tables for row in rows[1:]])
    if key=="sheet_summary":
        counts = Counter(row[0] for _,rows in tables for row in rows[1:])
        return workbook([(header[0],"数量"),*counts.most_common()])
    if len(tables)!=2:
        raise ValueError("按旧版、新版顺序提供两份表格。")
    def by_id(rows):
        pairs = {r[0]:r for r in rows[1:]}
        if "" in pairs or len(pairs)!=len(rows)-1:
            raise ValueError("首列必须是非空唯一键。")
        return pairs
    before,after = [by_id(rows) for _,rows in tables]
    result = [("差异","版本",*header)]
    for k in sorted(before.keys()|after.keys()):
        if k not in before:
            result.append(("新增","新",*after[k]))
        elif k not in after:
            result.append(("移除","旧",*before[k]))
        elif before[k]!=after[k]:
            result.extend([("修改","旧",*before[k]),("修改","新",*after[k])])
    return workbook(result)


class Page(HTMLParser):
    """Static offline extraction, no browser, no resources, no form values."""
    def __init__(self, tables=False):
        super().__init__()
        self.hidden = []
        self.links,self.lines,self.fields,self.rows = [],[],[],[]
        self.row = self.cell = None
        self.tables = tables
        self.inside = False

    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","template","noscript","textarea","select","button","svg","iframe","title"}:
            self.hidden.append(tag)
        if self.hidden:
            return
        a = dict(attrs)
        if tag=="a":
            value = a.get("href") or ""
            try:
                p = urlsplit(value)
                if (p.scheme in {"https","http"} and p.hostname and "@" not in p.netloc and
                        "\\" not in value and value.isprintable() and not re.search(r"\s",value)):
                    self.links.append(urlunsplit((p.scheme,p.netloc,p.path,"","")))
            except ValueError:
                pass
        if tag=="input" and (a.get("type") or "text").lower() in {"text","date","email","number","tel","checkbox","radio"}:
            field = a.get("name") or a.get("id") or ""
            if field and field.isprintable() and not re.search(r"pass|token|secret|验证码|密码|密钥|凭据|otp",field,re.I):
                self.fields.append(field[:100]+(" · 必填" if "required" in a else " · 可选"))
        if not self.tables:
            return
        if tag=="table":
            if self.inside:
                raise ValueError("暂不处理嵌套表格。")
            self.inside = True
        if self.inside and tag=="tr":
            self.row = []
        if self.row is not None and tag in {"td","th"}:
            if a.get("rowspan","1")!="1" or a.get("colspan","1")!="1":
                raise ValueError("暂不处理合并单元格。")
            self.cell = []

    def handle_data(self,data):
        if not self.hidden and data.strip():
            self.lines.append(data.strip())
            if self.cell is not None:
                self.cell.append(data.strip())

    def handle_endtag(self,tag):
        if self.hidden:
            if tag==self.hidden[-1]:
                self.hidden.pop()
            return
        if tag in {"td","th"} and self.cell is not None:
            self.row.append(" ".join(self.cell))
            self.cell = None
        if tag=="tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = self.cell = None
        if tag=="table":
            self.inside = False
            self.row = self.cell = None


def page(key,data):
    if len(data)>2*MIB:
        raise ValueError("单个 UTF-8 HTML 最多 2 MiB。")
    parsed = Page(key=="page_tables")
    parsed.feed(data.decode("utf-8-sig"))
    parsed.close()
    if key=="page_tables":
        if not parsed.rows or sum(map(len,parsed.rows))>100000:
            raise ValueError("没有可提取表格或超过 10 万个单元格。")
        return workbook(parsed.rows)
    values = {"page_text":parsed.lines,"page_links":parsed.links,"page_fields":parsed.fields}[key]
    if not values:
        raise ValueError("没有匹配的网页内容。")
    return "\n".join(values if key=="page_text" else dict.fromkeys(values)).encode()


def documents(key,docs):
    lines = []
    counts = Counter()
    for name,data in docs.items():
        if key=="doc_outline" and name.lower().endswith(".docx"):
            from docx import Document
            office.guard(data)
            for i,p in enumerate(Document(BytesIO(data)).paragraphs,1):
                if p.style and p.style.name.startswith("Heading ") and p.text.strip():
                    lines.append(f"{name} · 段 {i} · {p.style.name}  {p.text}")
            continue
        text = office.read_text(name,data)
        if key=="doc_stats":
            han = len(re.findall("[一-鿿]",text))
            words = len(re.findall("[A-Za-z]+(?:[-'][A-Za-z]+)*",text))
            lines.append(f"{name} · 汉字 {han} · 英文词 {words} · {len(text.splitlines())} 行")
        elif key=="doc_terms":
            counts.update(re.findall(r"\b[a-zA-Z][a-zA-Z0-9_-]{2,}\b|[“「《][^”」》\n]{2,32}[”」》]",text.casefold()))
        else:
            pattern = (r"^\s*#{1,6}\s+" if key=="doc_outline" else
                       r"待办|截止|请于|务必|需要提交|\[\s\]|\bTODO\b|deadline")
            for i,line in enumerate(text.splitlines(),1):
                if re.search(pattern,line,re.I):
                    lines.append(f"{name} · 行 {i}   {line}")
    if counts:
        lines = [f"{n}   {phrase}" for phrase,n in counts.most_common(100)]
    if not lines:
        raise ValueError("未匹配到内容。")
    return "\n".join(lines)


def pdf(ctx,key,docs):
    from pypdf import PdfReader,PdfWriter
    output,lines = {},[]
    total = 0
    for i,data in enumerate(docs.values(),1):
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted or not 1<=len(reader.pages)<=100-total:
            raise ValueError("不支持加密、空白或累计超过百页的 PDF。")
        total += len(reader.pages)
        writer = PdfWriter()
        for j,p in enumerate(reader.pages,1):
            ctx.check()
            if key=="pdf_audit":
                lines.append(f"文档 {i} · 页 {j} · {float(p.mediabox.width):g} × {float(p.mediabox.height):g} 点 · {p.rotation}°")
            elif key=="pdf_split":
                writer = PdfWriter()
                writer.add_page(p)
                buf = BytesIO()
                writer.write(buf)
                output[f"文档{i}-页{j}.pdf"] = buf.getvalue()
                if sum(map(len,output.values()))>128*MIB:
                    raise ValueError("拆分输出过大。")
            else:
                writer.add_page(p.rotate(90))
        if key=="pdf_rotate":
            buf = BytesIO()
            writer.write(buf)
            output[f"文档{i}-旋转.pdf"] = buf.getvalue()
    return "\n".join(lines) if lines else output


def photos(ctx,key,docs):
    from PIL import Image,ImageDraw
    grid = Image.new("RGB",(1000,210*((len(docs)+3)//4)),"white")
    out = {}
    for i,data in enumerate(docs.values()):
        ctx.check()
        pic = picture(data)
        if key=="photo_grid":
            pic.thumbnail((236,172))
            x,y = 250*(i%4),210*(i//4)
            grid.paste(pic,(x+(250-pic.width)//2,y+(180-pic.height)//2))
            ImageDraw.Draw(grid).text((x+115,y+183),str(i+1),fill="black")
        else:
            clean = pic.convert("RGBA")
            clean.info.clear()
            buf = BytesIO()
            clean.save(buf,format="PNG")
            out[f"图片{i+1}.png"] = buf.getvalue()
            if sum(map(len,out.values()))>128*MIB:
                raise ValueError("图片输出过大。")
    if key=="photo_grid":
        buf = BytesIO()
        grid.save(buf,format="PNG")
        out["照片索引.png"] = buf.getvalue()
    return out


def transform(ctx,key,docs):
    if key.startswith("pdf_"):
        return pdf(ctx,key,docs)
    if key.startswith("photo_"):
        return photos(ctx,key,docs)
    if key.startswith("sheet_") and key!="sheet_clean":
        result = sheets(key,docs)
        return result if key=="sheet_audit" else {"表格.xlsx":result}
    if key=="slides_build":
        return {"简报.pptx":office.deck(docs,Path(next(iter(docs))).stem[:50],"简洁汇报")}
    if key in {"doc_outline","doc_stats","todo_extract","doc_terms"}:
        text = documents(key,docs)
        return text if key=="doc_stats" else {CARDS[key][0]+".txt":text.encode()}
    if key in {"manifest","same_files"}:
        hashes = {name:sha256(data).hexdigest() for name,data in docs.items()}
        if key=="manifest":
            return {"清单.txt":"\n".join(f"{digest}  {len(docs[name])}  {name}" for name,digest in hashes.items()).encode()}
        counts = Counter(hashes.values())
        return "\n".join(" / ".join(n for n,h in hashes.items() if h==digest)
                         for digest,num in counts.items() if num>1) or "没有发现内容完全相同的文件。"
    out = {}
    for i,(name,data) in enumerate(docs.items(),1):
        ctx.check()
        if key=="word_layout":
            ext,body = "docx",office.word(name,data,"课程报告")
        elif key=="sheet_clean":
            ext,body = "xlsx",office.clean_table(name,data)
        elif key=="slides_notes":
            ext,body = "txt",office.notes(data).encode()
        elif key=="slides_style":
            ext,body = "pptx",office.restyle(data,"简洁汇报")
        else:
            ext,body = "xlsx" if key=="page_tables" else "txt",page(key,data)
        out[f"{i}-{Path(name).stem[:95]}.{ext}"] = body
        if sum(map(len,out.values()))>128*MIB:
            raise ValueError("输出超过 128 MiB。")
    return out


def run(ctx,key):
    if key=="key_align":
        from ..desk.alignment import align
        return align(ctx)
    if key in ("cross_check","cross_tables"):
        from ..desk.reconcile import run as reconcile
        return reconcile(ctx,tables_only=key=="cross_tables")
    title,_,_,allowed = CARDS[key]
    docs = inputs(ctx,allowed,maximum=12,limit=32*MIB)
    from ..desk import revisions
    if key in revisions.TRANSFORMS:
        files,versions,used = revisions.independent(ctx,key,docs,transform)
        if getattr(ctx,"previous",None) and inputs(ctx,allowed,maximum=12,limit=32*MIB)!=docs:
            raise ValueError("复用期间输入发生变化。")
        return revisions.annotate(publish(ctx,files,title,versions=versions),used)
    result = transform(ctx,key,docs)
    if key in READ_ONLY:
        return Output(f"{title}完成，共检查 {len(docs)} 个输入，详情仅在本机显示。",result,{"count":len(docs)})
    return publish(ctx,result,title)


def register(catalog):
    for key,(title,aliases,detail,allowed) in CARDS.items():
        read = key in READ_ONLY
        extensions = "、".join(sorted(allowed)) if allowed else "普通文件"
        help_text = f"本机处理 1–12 个输入，共计不超过 32 MiB。{extensions}。"
        if key=="cross_tables":
            help_text = "仅选 UTF-8 单表 HTML 和两份 CSV/XLSX，合计 32 MiB。缺通知时先核对表格，不生成简报。"
        if key=="cross_check":
            help_text = "本机读取一份单表 HTML、两份 CSV/XLSX 和一份 TXT 通知，共 32 MiB。整行去重，首列分组，通知原文和文件名写入副本，需人工核对。"
        if allowed==WEB:
            help_text += "仅用户导出的 UTF-8 HTML，每份 2 MiB，静态解析，不访问链接。"
        if allowed==TABLE:
            help_text += "仅活动工作表或 CSV，公式需先另存为值。"
        if key=="key_align":
            help_text = "按左右顺序选两份 CSV/XLSX 共 32 MiB。活动表须无公式，键列去除首尾空格后按文本精确匹配。仅比较同名非键字段。"
        catalog.add(Tool(key,"files" if not allowed else "work",title,aliases,
                         "read" if read else "create","files" if read else "convert",detail,help=help_text),
                    lambda ctx,k=key:run(ctx,k))


OUTPUT_TYPE = {
    "key_align":".xlsx",
    "webdesk":".txt",
    "word_layout":".docx","sheet_join":".xlsx","sheet_clean":".xlsx","sheet_summary":".xlsx",
    "sheet_diff":".xlsx","page_tables":".xlsx","slides_build":".pptx","slides_style":".pptx",
    "photo_grid":".png","photo_clean":".png","pdf_rotate":".pdf","pdf_split":".pdf",
    **{k:".txt" for k in ("slides_notes","doc_outline","page_text","page_links","page_fields",
                         "todo_extract","doc_terms","manifest")},
}
CUES = {key:"(?i:"+"|".join(re.escape(x) for x in [title,*aliases.split()])+")"
        for key,(title,aliases,_,_) in CARDS.items()}


# Keep each expression within one clause so a negation or connector remains visible.
_PAGE = r"(?:网页|页面|报名页|表单页|申请页|离线页)"
_GAP = r"[^不别禁无，。；,;\n]{0,10}?"
CUES["page_text"] += rf"|(?:把|将)?{_PAGE}{_GAP}(?:文字|正文|文本)(?:抄|导出|另存|提取|转存|保存)"
CUES["page_fields"] += rf"|(?:查清|列出|看看|核对)?{_PAGE}{_GAP}哪些(?:格子|字段|项目|信息)(?:需要|必须|要|必)填"
CUES["page_tables"] += rf"|(?:把|将)?{_PAGE}(?:里|中|上)?的?表(?:格)?(?:保存|导出|另存|转)(?:成|为)?(?:工作簿|[Ee]xcel|电子表格)"
CUES["manifest"] += (r"|(?:给|为)?(?:副本|文件|结果|清单|附件)(?:生成|计算|做个?|算出?)"
                     r"(?:校验值|指纹|哈希)|(?:给|为)?(?:副本|文件|结果|清单|附件)(?:计算|算出?)摘要|(?:生成|计算|算出)(?:文件)?(?:校验值|哈希)")
CUES["webdesk"] = r"公开网页摘录|多标签摘录|摘录公开网页"


def compatible(upstream,downstream):
    ext = OUTPUT_TYPE.get(upstream)
    return bool(ext and downstream not in ("cross_check","cross_tables") and downstream in CARDS and (not CARDS[downstream][-1] or ext in CARDS[downstream][-1]))


def requests(state,goal):
    from .tasks import step
    from ..desk.intent import blocked
    matched = sorted((m.start(),key,m.end()) for key,pattern in CUES.items()
                     if (m:=re.search(pattern,goal)))
    result = []
    previous = None
    for start,key,end in matched:
        title = CARDS[key][0] if key in CARDS else "公开网页摘录，核对后手动导出 TXT"
        item = step(key,why=title+" · 请核对输入")
        if blocked(state,item):
            previous = None
            continue
        if (previous and re.search(r"再|接着|然后|之后|用结果|接下来|并将其",goal[previous:start])
                and compatible(result[-1]["tool"],key)):
            item["source"] = len(result)
            item["why"] = title+" · 接收已校验的上一步副本"
        result.append(item)
        previous = end
    return result


def suggest(session,goal):
    from ..desk.objectives import Goals, remaining
    return remaining(session,Goals(nodes=requests(session.s,goal)))
