"""Local adapters for candidate search, version comparison and copy-only delivery."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

from ..assistant.catalog import Tool, Output
from ..assistant.outputs import inputs, publish, safe_name, LIMIT
from ..disk_space import root_path
from ..file_agent import _identity
from ..file_insights import MIB, scan
from ..study.office import read_text
from . import materials

COPY_TOOLS = {"compact_pdf", "report_pdf", "fit_copy", "named_copy", "checked_zip"}
MEDIA = {".pdf", ".png", ".jpg", ".jpeg", ".webp"} | materials.VIDEO


def dated_find(ctx, keyword, period):
    from .context import period as bounds
    root = root_path(ctx.root)
    start, end = bounds(period, datetime.now())
    errors, hits = [], []
    count = 0
    for path, info in scan(root, errors):
        ctx.check()
        if keyword.casefold() in path.name.casefold() and start <= info.st_mtime < end:
            count += 1
            hits.append((info.st_mtime_ns, path, _identity(info)))
            if len(hits) > 40:
                hits = sorted(hits, reverse=True)[:20]
    top = sorted(hits, reverse=True)[:20]
    return Output(f"按修改时间找到 {count} 份，展示最近 {len(top)} 份。" +
                  ("未查完全部目录。" if errors else ""),
                  "\n".join(str(p) for _,p,_ in top), {"count":count, "partial":bool(errors)},
                  candidates=tuple((p, ident) for _,p,ident in top))


def versions(ctx):
    from .bridge import versions as compare
    detail = compare(ctx, sections=True)
    return Output("已比较所选版本，正文差异仅本机可见。定稿需本人核对。", detail,
                  {"compared":len(ctx.inputs)})


def one(ctx, allowed, limit=LIMIT):
    return next(iter(inputs(ctx, allowed, maximum=1, limit=limit).items()))


def render_pdf(ctx):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen.canvas import Canvas
    from pypdf import PdfReader
    from unicodedata import east_asian_width

    name, data = one(ctx, {".docx", ".txt", ".md"}, 12*MIB)
    body = read_text(name, data).expandtabs(4)
    if len(body) > 100000:
        raise ValueError("正文超过 10 万字，请拆分。")
    stream = BytesIO()
    font = "STSong-Light"
    pdfmetrics.registerFont(UnicodeCIDFont(font))
    page = Canvas(stream, pagesize=(595,842), pageCompression=1)
    y = 0
    pages = 0

    def line(value):
        nonlocal y, pages
        if y < 48:
            if pages:
                page.showPage()
            pages += 1
            if pages > 200:
                raise ValueError("排版后超过 200 页，请拆分。")
            ctx.check()
            page.setFont(font, 11)
            y = 790
        page.drawString(48, y, value)
        y -= 17

    for paragraph in body.splitlines():
        part = ""
        width = 0
        for char in paragraph:
            size = max(pdfmetrics.stringWidth(char, font, 11),
                       11 if east_asian_width(char) in ("F","W") else 3)
            if width + size > 495:
                line(part)
                part, width = "", 0
            part += char
            width += size
        line(part)
    page.save()
    if len(PdfReader(BytesIO(stream.getvalue())).pages) != pages:
        raise ValueError("生成的 PDF 页数不符。")
    return stream.getvalue(), pages


def report_pdf(ctx):
    data, pages = render_pdf(ctx)
    out = publish(ctx, {"report.pdf":data}, "已重排正文，需核对排版、图表和字体")
    out.metrics.update(pages=pages)
    return out


def compact_pdf(ctx, maximum):
    from pypdf import PdfReader
    data, pages = render_pdf(ctx)
    if len(data) > maximum:
        data, = materials.compress(ctx, "report.pdf", data, maximum//1024).values()
    if len(data) > maximum or len(PdfReader(BytesIO(data)).pages) != pages:
        raise ValueError("未满足体积限制或页数校验失败。")
    out = publish(ctx, {"report.pdf":data}, "正文重排和体积核验完成，请复核排版")
    out.metrics.update(pages=pages)
    return out


def fit_copy(ctx, maximum):
    name, data = one(ctx, MEDIA)
    if not data:
        raise ValueError("不能压缩空文件。")
    if len(data) <= maximum:
        copies = {name:data}
    else:
        copies = materials.compress(ctx, name, data, maximum//1024)
    if len(copies) != 1 or not 0 < sum(map(len,copies.values())) <= maximum:
        raise ValueError("输出超过上限，请调整压缩目标。")
    return publish(ctx, copies, f"已检查副本不超过 {maximum} 字节")


def validate_stem(value, rule):
    stem = value.strip()
    if (not stem or "/" in stem or "\\" in stem or "." in stem or
            rule == "学号" and not re.fullmatch(r"[a-zA-Z0-9_-]{2,48}", stem)):
        raise ValueError("请输入有效的新名称，不含路径或扩展名。学号限字母、数字、下划线及短横线。")
    return safe_name(stem)


def named_copy(ctx, rule):
    stem = validate_stem(ctx.text,rule)
    name, data = one(ctx, MEDIA | {".zip",".txt",".md",".docx",".xlsx",".pptx"})
    return publish(ctx, {safe_name(stem + Path(name).suffix):data}, "已按本次本机输入另存副本")


def checked_zip(ctx, maximum):
    files = inputs(ctx, maximum=60)
    required = ctx.text.strip()
    if not required.replace("，"," ").replace(","," ").strip() or len(required) > 300:
        raise ValueError("请先核对并填写必交材料类别或文件名关键词。")
    from . import revisions
    stamp = revisions.version("checked_zip",files)
    body = revisions.prior(ctx,stamp)
    reused = body is not None
    if reused:
        materials.require_materials(files,required)
        if len(body)>maximum:
            raise ValueError("旧包超过当前上限，请调整材料。")
        copies = {"submission.zip":body}
    else:
        copies = materials.pack(files, required, "submission", maximum/MIB)
        body = copies["submission.zip"]
    with ZipFile(BytesIO(body)) as z:
        if len(z.infolist())!=len(files) or set(z.namelist())!=set(files):
            raise ValueError("压缩包清单与材料不一致。")
        for name, data in files.items():
            ctx.check()
            if z.read(name) != data:
                raise ValueError("压缩包与来源文件内容不一致。")
    if reused and inputs(ctx,maximum=60)!=files:
        raise ValueError("核验期间输入已改变。")
    out = publish(ctx,copies,f"已核对 {len(files)} 个条目和体积，需本人确认内容",
                  versions={"submission.zip":stamp})
    return revisions.annotate(out,list(copies) if reused else [])


def register(catalog):
    catalog.add(Tool("dated_find","files","按时间查找候选","找出昨天 最近两份 文件版本",
                     "read","folder","按文件名及修改时间返回最多 20 份候选",
                     {"keyword":"文件名片段","period":("今天","昨天","前天","最近","不限")},
                     "最近指过去七天。时间仅作线索。"), dated_find)
    catalog.add(Tool("versions_diff","files","比较文档正文","对比正文 同名文档 比较版本",
                     "read","files","本机展示正文差异，定稿由本人选择",{},
                     "选 2–10 份文档，每份最多 12 MiB。"), versions)
    for key, title, args, handler, help_text in (
        ("compact_pdf","正文转限体积 PDF",{"maximum":[1024,LIMIT]},compact_pdf,
         "单位为字节。重排 TXT、MD 或 DOCX 正文，不保留原版式和图表。仅发布符合上限的副本。"),
        ("report_pdf","正文转 PDF",{},report_pdf,
         "选一份 TXT、MD 或 DOCX。仅重排正文，丢失原格式、图片和图表。交付前请检查。"),
        ("fit_copy","生成限体积副本",{"maximum":[1024,LIMIT]},fit_copy,
         "上限单位为字节。图片可能转 JPEG，视频可能丢失额外音轨，PDF 尝试无损压缩。"),
        ("named_copy","按指定名称创建副本",{"rule":("学号","自定")},named_copy,
         "运行时本机填写名称，不改变扩展名，不改原文件。"),
        ("checked_zip","核对材料并生成 ZIP",{"maximum":[1024,LIMIT]},checked_zip,
         "上限单位为字节。本机确认必交项，按文件名和扩展名检查，核对包内字节，不上传。"),
    ):
        catalog.add(Tool(key,"files",title,title,"create","convert","经校验的新副本",
                         args,help_text),handler)
