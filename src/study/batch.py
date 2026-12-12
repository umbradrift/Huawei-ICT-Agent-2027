"""Same-format batches are staged in memory and published as a single verified set."""
from io import BytesIO
from pathlib import Path

from ..assistant.documents import PICTURES, picture, encode_media
from ..assistant.outputs import LIMIT
from .office import DOCS, read_text, word

VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
AUDIO = {".wav", ".mp3", ".flac", ".m4a"}
TARGETS = {"txt": DOCS, "docx": DOCS, "png": PICTURES, "jpeg": PICTURES,
           "webp": PICTURES, "mp3": AUDIO | VIDEO, "mp4": VIDEO}


def convert(ctx, docs, target):
    results = {}
    for name, data in docs.items():
        ctx.check()
        if Path(name).suffix.lower() not in TARGETS[target]:
            raise ValueError(f"{name} 不能转为 {target}。")
        if target == "txt":
            result = read_text(name, data).encode()
        elif target == "docx":
            result = word(name, data, "课程报告", False, False)
        elif target in ("mp3", "mp4"):
            _, result = encode_media(ctx, name, data, "audio" if target == "mp3" else "video")
        else:
            im = picture(data)
            if target == "jpeg":
                im = im.convert("RGB")
            stream = BytesIO()
            im.save(stream, format=target.upper(), quality=90)
            result = stream.getvalue()
        results[name+"."+target] = result
        if sum(map(len, results.values())) > LIMIT:
            raise ValueError("本批输出超过 128 MiB，请减少文件。")
    return results
