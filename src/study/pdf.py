"""One-based page selection, text-layer search and explicit local OCR."""
from io import BytesIO
import re
import subprocess
from threading import Lock

from ..assistant.documents import picture, program
from ..assistant.outputs import LIMIT
from ..file_insights import fold

PDFIUM = Lock()


def selection(value, total):
    if not value.strip():
        return list(range(total))
    result = []
    for token in value.replace("，", ",").split(","):
        m = re.fullmatch(r"(\d{1,3})(?:\s*-\s*(\d{1,3}))?", token.strip())
        if not m:
            raise ValueError("页码示例 3,1,5-7。")
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= total:
            raise ValueError("页码越界或区间顺序错误。")
        result.extend(range(a-1, b))
        if len(result) > total or len(result) != len(set(result)):
            raise ValueError("页码不能重复。")
    return result


def recognize(data, language="chi_sim+eng"):
    if language not in {"chi_sim", "eng", "chi_sim+eng"}:
        raise ValueError("不支持的识别语言。")
    image = picture(data)
    stream = BytesIO()
    image.save(stream, format="PNG")
    proc = subprocess.run([program("tesseract"), "stdin", "stdout", "-l", language],
                          input=stream.getvalue(), capture_output=True, timeout=45)
    if proc.returncode:
        raise ValueError("请检查 Tesseract 和所选语言包。")
    return proc.stdout.decode("utf-8").strip()


def raster(data, index):
    import pypdfium2 as pdfium
    with PDFIUM:
        pdf = pdfium.PdfDocument(data)
        try:
            page = pdf[index]
            try:
                w, h = page.get_size()
                if not (0 < w <= 5000 and 0 < h <= 5000 and w*h*4 <= 18000000):
                    raise ValueError("单页尺寸超过识别上限。")
                bitmap = page.render(scale=2)
                try:
                    stream = BytesIO()
                    bitmap.to_pil().save(stream, format="PNG")
                    return stream.getvalue()
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            pdf.close()


def process(data, mode, pages="", query="", language="chi_sim+eng", check=lambda: None):
    from pypdf import PdfReader, PdfWriter
    pdf = PdfReader(BytesIO(data))
    if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 200:
        raise ValueError("仅支持无密码的 1 至 200 页 PDF。")
    order = selection(pages, len(pdf.pages))
    if mode in ("检索", "OCR"):
        if mode == "OCR" and len(order) > 20:
            raise ValueError("一次 OCR 最多 20 页，请指定页码。")
        key = fold(query)
        if mode == "检索" and not key:
            raise ValueError("请输入检索词。")
        lines = []
        for index in order:
            check()
            if mode == "OCR":
                body = recognize(raster(data, index), language) or "（未识别到文字）"
            else:
                text = fold(pdf.pages[index].extract_text() or "")
                if not text:
                    body = "（无文本层，建议 OCR）"
                else:
                    offset = text.find(key)
                    if offset < 0:
                        continue
                    body = f"{text.count(key)} 处 · " + text[max(offset-55, 0):offset+len(key)+90]
            lines.append(f"第 {index+1} 页\n{body}")
        return {"pages.txt": ("\n\n".join(lines) or "未找到匹配内容。").encode()}
    if mode not in ("拆分", "提取重排", "压缩"):
        raise ValueError("未知 PDF 操作。")
    out = {}
    for group in ([[n] for n in order] if mode == "拆分" else [order]):
        writer = PdfWriter()
        for index in group:
            check()
            page = writer.add_page(pdf.pages[index])
            if mode == "压缩":
                page.compress_content_streams()
        if mode == "压缩":
            writer.compress_identical_objects()
        stream = BytesIO()
        writer.write(stream)
        result = stream.getvalue()
        if mode == "压缩" and order == list(range(len(pdf.pages))) and len(result) >= len(data):
            raise ValueError("无损压缩后没有变小，原文件已保留。")
        name = f"page-{group[0]+1:03}.pdf" if mode == "拆分" else "result.pdf"
        out[name] = result
        if sum(map(len, out.values())) > LIMIT:
            raise ValueError("PDF 输出超过 128 MiB。")
    return out
