"""Small, deterministic rules for a single downloads/desktop directory."""
from collections import defaultdict
from pathlib import PurePosixPath as P
import re

TYPES = {
    "文档": "pdf doc docx xls xlsx ppt pptx md txt csv odt rtf",
    "图片": "png jpg jpeg heic webp bmp gif svg raw cr2 dng",
    "视频": "mkv mov mp4 avi webm flv",
    "音频": "mp3 wav m4a flac aac ogg",
    "压缩包": "zip rar 7z tar gz bz2 xz",
}
CATEGORY = {"." + ext: group for group, extensions in TYPES.items() for ext in extensions.split()}
COMPANIONS = {".srt": "视频", ".ass": "视频", ".vtt": "视频", ".xmp": "图片", ".lrc": "音频"}
MARKERS = {".git", "package.json", "pyproject.toml", "cargo.toml", "go.mod", "pom.xml",
           "project.godot", "steam_appid.txt", "manifest.json", "bepinex", "cmakelists.txt"}


def relationships(entries, directory):
    base = P(directory)
    items = [P(e["path"]) for e in entries if P(e["path"]).parent == base]
    groups = defaultdict(list)
    volumes = {p.stem.casefold() for p in items if re.fullmatch(r"\.[rz]\d+", p.suffix.casefold())}
    for path in items:
        name = path.name.casefold()
        if (name in MARKERS or path.suffix.casefold() in {".sln", ".uproject", ".dll"}):
            raise ValueError("发现项目或软件目录标记，跳过自动分类。请单独指定文件。")
        if (name.startswith((".", "~$")) or re.search(r"\.part\d+\.rar$|\.(?:r|z)\d+$|\.\d{3}$", name)):
            continue
        if path.stem.casefold() not in volumes:
            groups[path.stem.casefold()].append(path)
    return groups


def organize(entries, directory):
    groups = relationships(entries, directory)
    files = {e["path"] for e in entries if e["kind"] == "file"}
    taken = {e["path"].casefold() for e in entries}
    moves = []
    for paths in groups.values():
        categories = {CATEGORY.get(p.suffix.casefold()) for p in paths
                      if p.suffix.casefold() not in COMPANIONS}
        if len(categories) != 1 or None in categories or any(str(p) not in files for p in paths):
            continue
        category = categories.pop()
        if any(COMPANIONS.get(p.suffix.casefold(), category) != category for p in paths):
            continue
        dest = P(directory) / category
        # Keep subtitles, lyrics and image metadata with their originals. Never overwrite.
        number = 1
        while True:
            extra = "" if number == 1 else f" ({number})"
            targets = [str(dest / (p.stem + extra + p.suffix)) for p in paths]
            if not any(t.casefold() in taken for t in targets):
                break
            number += 1
        for item, target in zip(paths, targets):
            moves.append({"source": str(item), "target": target})
            taken.add(target.casefold())
    if not moves:
        raise ValueError("没有可自动分类的独立文件。未识别或可能相关的文件保留原位。")
    return moves


def companions(entries, source):
    path = P(source)
    related = []
    for entry in entries:
        other = P(entry["path"])
        if other.parent != path.parent or other == path:
            continue
        if (other.stem.casefold() == path.stem.casefold()
                or other.name.casefold() in MARKERS
                or other.name.casefold() in {path.stem.casefold()+"_files", path.stem.casefold()+".files"}):
            related.append(str(other))
    return {"related": related[:30], "total": len(related),
            "basis": "同目录同主名、配套目录或项目标记。只作关联提示，不能证明依赖或安全移动。"}
