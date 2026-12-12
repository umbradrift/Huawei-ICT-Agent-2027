"""Pure transformations. Source packages never become executable templates."""
from io import BytesIO, StringIO
from pathlib import Path
import csv
import math
import re
from statistics import mean
from zipfile import ZipFile

from ..assistant.documents import xlsx
from ..file_insights import MIB, TEXT, extract

DOCS = TEXT | {".xlsx"}
STYLES = {
    "课程报告": ("宋体", "黑体", 12, 1.5, "183552", "007C83"),
    "简洁汇报": ("微软雅黑", "微软雅黑", 11, 1.3, "202845", "5854BA"),
}


def guard(data):
    with ZipFile(BytesIO(data)) as z:
        parts = z.infolist()
        if len(parts) > 2500 or sum(p.file_size for p in parts) > 40*MIB:
            raise ValueError("Office 包过大。")
        if len(set(z.namelist())) != len(parts):
            raise ValueError("Office 包存在重复项目。")
        for p in parts:
            name = p.filename.lower()
            if name.endswith((".xml", ".rels")):
                xml = z.read(p).replace(b"\x00", b"").lower()
                if b"<!doctype" in xml or b"<!entity" in xml:
                    raise ValueError("不处理含 DTD 的文件。")


def read_text(name, data):
    ext = Path(name).suffix.lower()
    if ext not in DOCS:
        raise ValueError("不支持该文档类型。")
    if ext in {".docx", ".pptx", ".xlsx"}:
        guard(data)
    body = xlsx(data) if ext == ".xlsx" else extract(data, ext)
    if not body.strip() or len(body) > 400_000:
        raise ValueError(f"{name} 无文本层或超过 40 万字，请分段或先做 OCR。")
    return body.strip()


def saved(obj):
    stream = BytesIO()
    obj.save(stream)
    return stream.getvalue()


def field(p, code, prompt):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for phase in ("begin", "separate", "end"):
        tag = OxmlElement("w:fldChar")
        tag.set(qn("w:fldCharType"), phase)
        p.add_run()._r.append(tag)
        if phase == "begin":
            tag = OxmlElement("w:instrText")
            tag.text = code
            p.add_run()._r.append(tag)
        if phase == "separate":
            p.add_run(prompt)


def word(name, data, style, toc=True, numbers=True):
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    body, heading, size, spacing, ink, accent = STYLES[style]
    if Path(name).suffix.lower() == ".docx":
        guard(data)
        doc = Document(BytesIO(data))
    else:
        doc = Document()
        for line in read_text(name, data).splitlines():
            match = re.match(r"^(#{1,3})\s+(.+)", line)
            if match:
                doc.add_heading(match[2], len(match[1]))
            else:
                doc.add_paragraph(line)
    paragraphs = list(doc.paragraphs)
    if len(paragraphs) > 12000 or not paragraphs:
        raise ValueError("文档为空或超过 12000 段。")
    for p in paragraphs:
        match = re.fullmatch(r"Heading ([123])", p.style.name if p.style else "")
        if not p.style or (not match and p.style.name not in ("Normal", "Body Text")):
            continue
        level = int(match[1]) if match else 0
        p.paragraph_format.line_spacing = spacing
        p.paragraph_format.space_after = Pt(8 if level else 5)
        for run in p.runs:
            font = heading if level else body
            run.font.name = font
            run._r.rPr.rFonts.set(qn("w:eastAsia"), font)
            run.font.size = Pt([size, 18, 15, 13][level])
            if level:
                run.bold = True
                run.font.color.rgb = RGBColor.from_string(ink if level == 1 else accent)
    if toc:
        if "TOC " in doc._element.xml:
            raise ValueError("已有目录，请关闭添加目录选项。")
        paragraphs[0].insert_paragraph_before("目录", style="Title")
        p = paragraphs[0].insert_paragraph_before()
        entries = []
        for para in paragraphs:
            if para.style and para.style.name in ("Heading 1", "Heading 2", "Heading 3"):
                entries.append("    " * (int(para.style.name[-1])-1) + para.text.strip())
        fallback = "\n".join(entries + ["请在 Word 中更新目录域以核对页码。"])
        field(p, r' TOC \o "1-3" \h \z \u ', fallback)
        p.add_run().add_break(WD_BREAK.PAGE)
    if numbers:
        for i, section in enumerate(doc.sections):
            if i and section.footer.is_linked_to_previous:
                continue
            footer = section.footer
            if "PAGE" not in footer._element.xml:
                p = footer.add_paragraph()
                p.alignment = 1
                field(p, " PAGE ", "1")
    return saved(doc)


def rows_of(name, data, sheet=""):
    if name.lower().endswith(".csv"):
        yield from csv.reader(StringIO(read_text(name, data)))
        return
    from openpyxl import load_workbook
    guard(data)
    book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        ws = book[sheet] if sheet else book.active
        if (ws.max_row or 0) > 5000 or (ws.max_column or 0) > 100:
            raise ValueError("工作表最多 5000 行和 100 列。")
        for row in ws:
            if any(c.data_type == "f" for c in row):
                raise ValueError("源表含公式，请先另存为值，避免重排行后引用失效。")
            yield [c.value for c in row]
    finally:
        book.close()


def clean_table(name, data, sheet="", dedup=True):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    book = Workbook()
    clean = book.active
    clean.title = "清洗结果"
    stats = book.create_sheet("统计")
    seen, rows, removed = set(), [], 0
    for i, row in enumerate(rows_of(name, data, sheet)):
        if i >= 5000 or len(row) > 100:
            raise ValueError("最多 5000 行和 100 列。")
        row = tuple(v.strip() if isinstance(v, str) else v for v in row)
        signature = tuple((type(v), v) for v in row)
        if all(v is None or v == "" for v in row) or (dedup and signature in seen):
            removed += 1
            continue
        if rows:
            seen.add(signature)
        rows.append(row)
    if len(rows) < 2:
        raise ValueError("至少需要表头和一行数据。")
    numeric = []
    for j in range(max(map(len, rows))):
        values = [r[j] for r in rows[1:] if j < len(r) and r[j] not in ("", None)]
        label = str(rows[0][j]).strip() if j < len(rows[0]) else ""
        if re.search(r"(?:编号|学号|证件号|手机号|邮编|序号|工号|^id$|^phone$)", label, re.I):
            continue
        if values and all(type(v) in (int, float) or isinstance(v, str) and
                          re.fullmatch(r"-?(?:0|[1-9]\d{0,12})(?:\.\d+)?", v) for v in values):
            if all(math.isfinite(float(v)) for v in values):
                numeric.append(j)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            if i and j in numeric and value not in (None, ""):
                value = float(value)
            if isinstance(value, str) and len(value) > 32767:
                raise ValueError("单元格内容过长。")
            c = clean.cell(i+1, j+1, value)
            if isinstance(value, str):
                c.data_type = "s"
    clean.auto_filter.ref = clean.dimensions
    stats.append(["字段", "数量", "求和", "平均值", "最小值", "最大值", "平均值快照"])
    for j in numeric:
        col = get_column_letter(j+1)
        region = f"'清洗结果'!{col}2:{col}{len(rows)}"
        values = [c.value for c in clean[col][1:] if c.value not in ("", None)]
        stats.append([str(clean.cell(1, j+1).value or col),
                      *(f"={fn}({region})" for fn in ("COUNT", "SUM", "AVERAGE", "MIN", "MAX")),
                      mean(values)])
        stats.cell(stats.max_row, 1).data_type = "s"
    if numeric:
        chart = BarChart()
        chart.title = "数值列均值"
        if all(stats.cell(i, 7).value >= 0 for i in range(2, stats.max_row+1)):
            chart.y_axis.scaling.min = 0
        chart.add_data(Reference(stats, min_col=4, min_row=1, max_row=stats.max_row), titles_from_data=True)
        chart.set_categories(Reference(stats, min_col=1, min_row=2, max_row=stats.max_row))
        chart.width, chart.height = 15, 8
        stats.add_chart(chart, "A" + str(stats.max_row+4))
        for row in stats.iter_rows(min_row=2):
            for cell in row[2:]:
                cell.number_format = "0.00"
    stats.cell(stats.max_row+2, 1).value = f"移除空行及重复行共 {removed} 行。数值列 {len(numeric)} 个。"
    for ws in book:
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:1"
        ws.freeze_panes = "A2"
        for c in ws[1]:
            c.fill = PatternFill("solid", fgColor="183552")
            c.font = Font(color="FFFFFF", bold=True)
            ws.column_dimensions[c.column_letter].width = 15 if ws is stats else 20
    return saved(book)


def outline(text, default):
    """Heading-led layout. Each item is excerpted on screen, retained in full in notes."""
    title, lines = default, []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^#{1,3}\s+(.+)", line)
        if match:
            if lines:
                yield title, lines
            title, lines = match[1], []
            continue
        for sentence in re.split(r"(?<=[。！？])|(?<=[.!?])\s+", line):
            if sentence.strip():
                lines.append(sentence.strip())
                if len(lines) == 4:
                    yield title, lines
                    lines = []
    if lines:
        yield title, lines


def notes(data):
    from pptx import Presentation
    guard(data)
    prs = Presentation(BytesIO(data))
    if len(prs.slides) > 200:
        raise ValueError("最多读取 200 页讲稿。")
    parts = []
    for i, page in enumerate(prs.slides, 1):
        frame = page.notes_slide.notes_text_frame if page.has_notes_slide else None
        parts.append(f"第 {i} 页\n" + (frame.text if frame and frame.text else "无讲稿"))
    return "\n\n".join(parts)


def deck(materials, title, style):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    face, _, _, _, ink, accent = STYLES[style]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    def label(x, y, width, height, text, size, color, bold=False):
        frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height)).text_frame
        frame.word_wrap = True
        p = frame.paragraphs[0]
        p.text = text
        p.font.name, p.font.size, p.font.bold = face, Pt(size), bold
        p.font.color.rgb = RGBColor.from_string(color)

    if not title.strip() or len(title) > 50:
        raise ValueError("请提供 1 至 50 字的演示标题。")
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(ink)
    label(.9, 1.15, 11, .55, style, 18, "ACE7DD")
    label(.9, 2.35, 11.5, 3, title, 38, "FFFFFF", True)
    label(.9, 6.2, 10, .6, f"资料汇编   /   {len(materials):02} 份", 16, "DBE6F1")
    for name, data in materials.items():
        for section, points in outline(read_text(name, data), Path(name).stem):
            if len(prs.slides) > 60:
                raise ValueError("超过 60 页内容，请拆分资料。")
            slide = prs.slides.add_slide(prs.slide_layouts[6])
            label(.75, .38, 10, .45, name[:45], 13, accent)
            label(11.65, .38, 1.2, .45, f"{len(prs.slides)-1:02}", 14, accent, True)
            label(.75, .95, 12, .9, section[:24], 29, ink, True)
            for i, point in enumerate(points):
                excerpt = point[:58] + "…" if len(point) > 58 else point
                label(.8, 2.05+i*1.25, 1, .55, f"{i+1:02}", 17, accent, True)
                label(1.65, 2+i*1.25, 10.9, 1.22, excerpt, 18, ink)
            slide.notes_slide.notes_text_frame.text = section + "\n" + "\n".join(points)
    if len(prs.slides) == 1:
        raise ValueError("未找到可制作幻灯片的正文。")
    return saved(prs)



def restyle(data, style):
    """Keep slides, pictures, paragraph levels and speaker notes in place."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    guard(data)
    prs = Presentation(BytesIO(data))
    if not 1 <= len(prs.slides) <= 200:
        raise ValueError("选择 1 至 200 页的演示文稿。")
    face, heading, _, _, ink, accent = STYLES[style]
    for slide in prs.slides:
        title = slide.shapes.title
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            is_title = title is not None and title.shape_id == shape.shape_id
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.name = heading if is_title else face
                    if is_title:
                        run.font.bold = True
                        run.font.color.rgb = RGBColor.from_string(accent if style == "简洁汇报" else ink)
    return saved(prs)
