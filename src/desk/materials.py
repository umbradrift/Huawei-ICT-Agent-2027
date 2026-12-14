"""Bounded transformations operating exclusively on the selected input bytes."""
from io import BytesIO
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile,ZIP_DEFLATED

from ..assistant.documents import picture,program
from ..assistant.outputs import safe_name
from ..file_insights import MIB

REQUIRED = {"报告":r"报告|report","源码":r"\.(py|java|cpp|c|js|ts|go|rs|cs)$|源码|source",
            "截图":r"\.(png|jpg|jpeg|webp|bmp)$","PDF":r"\.pdf$","演示":r"\.pptx$",
            "表格":r"\.(csv|xlsx)$","文档":r"\.docx$","视频":r"\.(mp4|mov|webm)$"}


def requirements(text):
    text = re.sub("源代码|代码","源码",text)
    present = [k for k in REQUIRED if k in text or k=="演示" and re.search("PPT",text,re.I)
               or k=="文档" and re.search("word",text,re.I) or k=="PDF" and "pdf" in text.lower()]
    size = re.search(r"(\d+(?:\.\d+)?)\s*(?:Mi?B|兆)",text,re.I)
    return " ".join(present),size[1] if size else "20"


def require_materials(files,required):
    missing = []
    for term in required.replace("，"," ").replace(","," ").split():
        pattern = REQUIRED.get(term,re.escape(term))
        if not any(data and re.search(pattern,f,re.I) for f,data in files.items()):
            missing.append(term)
    if missing:
        raise ValueError("缺少非空文件或名称不匹配 · "+"、".join(missing))


def pack(files,required,title,mb):
    if not 0<float(mb)<=128 or not files:
        raise ValueError("目标体积应在 0–128 MiB 之间，请选择材料。")
    if not title.strip() or "/" in title or "\\" in title:
        raise ValueError("请提供单个压缩包名。")
    name = safe_name(title.removesuffix(".zip")+".zip")
    require_materials(files,required)
    stream = BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED,compresslevel=7) as out:
        for f,data in files.items():
            if "/" in f or "\\" in f:
                raise ValueError("材料只允许文件名。")
            out.writestr(safe_name(f),data)
    if stream.tell()>float(mb)*MIB:
        raise ValueError(f"压缩后仍有 {stream.tell()/MIB:.2f} MiB，请调整材料。")
    with ZipFile(stream) as z:
        if z.testzip() or set(z.namelist())!=set(files):
            raise ValueError("材料校验未通过。")
    return {name:stream.getvalue()}


def tidy(parts,table=False):
    lines = [line.strip() for value in parts for line in value.splitlines() if line.strip()]
    if table:
        def cell(s):
            return "'"+s if s.startswith(("=","+","-","@")) else s
        return "\n".join("\t".join(cell(s) for s in re.split(r"\s{2,}|\t",line)) for line in lines)
    return "\n".join(dict.fromkeys(lines))


def rename(files,rule,date):
    from ..study.office import DOCS,read_text
    result = {}
    for i,(name,data) in enumerate(files.items(),1):
        p = Path(name)
        title = p.stem
        if "{标题}" in rule and p.suffix.lower() in DOCS:
            title = read_text(name,data).strip().splitlines()[0][:40]
        title = re.sub(r"[^\w .-]","_",title)
        new = rule.replace("{序号}",f"{i:03d}").replace("{日期}",date).replace("{原名}",p.stem).replace("{标题}",title)
        if "/" in new or "\\" in new or not new.strip():
            raise ValueError("名称中不能有路径。")
        new = safe_name(new+p.suffix)
        if new.casefold() in {k.casefold() for k in result}:
            raise ValueError("产生同名文件，请加入 {序号}。")
        result[new] = data
    return result


def diagnose(name,data,encoding=None):
    signatures = [(b"\x89PNG\r\n\x1a\n",".png"),(b"\xff\xd8\xff",".jpg"),(b"%PDF-",".pdf"),(b"PK\x03\x04",".zip")]
    ext = Path(name).suffix.lower()
    for sig,typ in signatures:
        if data.startswith(sig):
            if typ==".zip" and ext in (".docx",".pptx",".xlsx"):
                return "Office ZIP 容器，内部完整性待核查",{}
            return "头部特征 "+typ+" · 当前后缀 "+ext,{}
    if ext not in (".txt",".md",".csv",".log",".srt"):
        return "未识别或格式不受支持",{}
    codec = encoding or ("utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    try:
        text = data.decode(codec)
    except UnicodeError:
        if encoding:
            raise ValueError("所选编码不匹配。")
        return "无法按 UTF 解码，可尝试 GB18030",{}
    if "\x00" in text:
        raise ValueError("疑似二进制，停止转码。")
    return codec+" · "+text[:320],{Path(name).stem+"-UTF8.txt":text.encode("utf8")}


def photo_report(files,check):
    from PIL import ImageStat,ImageFilter
    seen,rows = [],[]
    for name,data in files.items():
        check()
        img = picture(data).convert("L")
        img.thumbnail((480,480))
        sharp = ImageStat.Stat(img.filter(ImageFilter.FIND_EDGES)).stddev[0]
        tiny = img.resize((9,8))
        code = sum(1<<(y*8+x) for y in range(8) for x in range(8) if tiny.getpixel((x,y))>tiny.getpixel((x+1,y)))
        matches = [n for n,v in seen if (v^code).bit_count()<=5]
        rows.append(f"{name} · 边缘对比度 {sharp:.1f}"+(" · 可能模糊" if sharp<15 else "")+
                    (" · 近似 "+", ".join(matches[:4]) if matches else ""))
        seen.append((name,code))
    return "\n".join(rows)


def jpeg(data,kb):
    if not 1<=kb<=30000:
        raise ValueError("目标范围为 1–30000 KiB。")
    img = picture(data).convert("RGB")
    for _ in range(14):
        for quality in (92,80,65,45):
            stream = BytesIO()
            img.save(stream,format="JPEG",quality=quality,optimize=True)
            if stream.tell()<=kb*1024:
                return {"compressed.jpg":stream.getvalue()}
        if min(img.size)<64:
            break
        img.thumbnail(tuple(max(1,int(n*.75)) for n in img.size))
    raise ValueError("无法满足目标大小。")


VIDEO = {".mp4",".mkv",".mov",".avi",".webm"}


def compress(ctx,name,data,kb):
    from ..assistant.documents import encode_media
    from ..study.pdf import process
    if not 1<=kb<=128*1024:
        raise ValueError("目标大小须在 1 KiB 至 128 MiB 之间。")
    limit = kb*1024
    ext = Path(name).suffix.lower()
    if len(data)<=limit:
        raise ValueError("原文件已经满足目标体积，无需压缩。")
    if ext in VIDEO:
        for quality in (28,34,40):
            ctx.check()
            out,body = encode_media(ctx,name,data,"video",compact=quality)
            if len(body)<=limit:
                return {out:body}
    elif ext==".pdf":
        outputs = process(data,"压缩",check=ctx.check)
        if sum(map(len,outputs.values()))<=limit:
            return outputs
    else:
        return jpeg(data,min(kb,30000))
    raise ValueError("未达到目标体积，未写入文件。可缩小页码范围或先剪辑视频。")


def printing(data,pages):
    from pypdf import PdfReader
    from ..study.pdf import selection
    pdf = PdfReader(BytesIO(data))
    if pdf.is_encrypted or not 1<=len(pdf.pages)<=200:
        raise ValueError("仅支持 1–200 页无密码 PDF。")
    chosen = selection(pages,len(pdf.pages)) if pages else list(range(len(pdf.pages)))
    rows = []
    for i in chosen:
        page = pdf.pages[i]
        w,h = (float(n)*page.user_unit*25.4/72 for n in (page.mediabox.width,page.mediabox.height))
        if page.rotation%180:
            w,h = h,w
        rows.append(f"第 {i+1} 页 · {w:.0f} × {h:.0f} mm · "+("横向" if w>h else "纵向"))
    return f"单面 {len(rows)} 张 · 双面 {(len(rows)+1)//2} 张\n"+"\n".join(rows)


def skew(gray):
    """Estimate small text skew from row projections. Keep weak detections unchanged."""
    from PIL import Image
    small = gray.copy()
    small.thumbnail((640,640))
    mask = small.point(lambda p:255 if p<145 else 0)
    def score(angle):
        img = mask.rotate(angle)
        profile = img.resize((1,img.height),resample=Image.Resampling.BOX).tobytes()
        return sum((a-b)**2 for a,b in zip(profile,profile[1:]))
    base = score(0)
    best,angle = max((score(n/2),n/2) for n in range(-8,9))
    return angle if best>base*1.25 and best>500 else 0


def enhance(data,turn,lang,check):
    from PIL import ImageOps,ImageFilter,ImageChops
    from ..study.pdf import raster
    from pypdf import PdfReader,PdfWriter
    pdf = data.startswith(b"%PDF-")
    total = len(PdfReader(BytesIO(data)).pages) if pdf else 1
    if not 1<=total<=12 or turn not in (0,90,180,270) or lang not in ("eng","chi_sim+eng"):
        raise ValueError("一次最多 12 页，请核对语言和旋转角度。")
    writer = PdfWriter()
    for i in range(total):
        check()
        img = picture(raster(data,i) if pdf else data).convert("L").rotate(turn,expand=True,fillcolor=255)
        small = img.copy()
        small.thumbnail((320,320))
        bg = small.filter(ImageFilter.GaussianBlur(9)).resize(img.size)
        clean = ImageOps.autocontrast(ImageChops.subtract(img,bg,scale=1,offset=220),cutoff=1)
        angle = skew(clean)
        if angle:
            clean = clean.rotate(angle,expand=True,fillcolor=255)
        buf = BytesIO()
        clean.save(buf,format="PNG")
        proc = subprocess.run([program("tesseract"),"stdin","stdout","-l",lang,"--dpi","200","pdf"],
                              input=buf.getvalue(),capture_output=True,timeout=60)
        if proc.returncode or len(proc.stdout)>24*MIB:
            raise ValueError("请检查 Tesseract 语言包和页面大小。")
        writer.add_page(PdfReader(BytesIO(proc.stdout)).pages[0])
    out = BytesIO()
    writer.write(out)
    return {"searchable.pdf":out.getvalue()}
