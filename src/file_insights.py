"""Per-task document index. File bodies and local excerpts stay out of tool results."""
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
from math import fsum
import os
from pathlib import Path
import re
import stat
import unicodedata
from xml.parsers import expat
from zipfile import ZipFile

from .file_agent import _checked_path, _identity
from .memory_workflow import unit_vector

CONTENT_TOOLS = {
    "search_content": {"root_id": "string", "query": "关键词或自然语言", "limit": "optional 1-12",
                       "semantic": "optional boolean, 仅本机向量服务可用时开启"},
    "find_duplicates": {"root_id": "string", "offset": "optional integer, 按重复组分页"},
    "compare_files": {"left": "candidate_id", "right": "candidate_id", "clues": "optional string[]"},
}
TEXT = {".txt", ".md", ".csv", ".docx", ".pptx", ".pdf"}
MIB = 1024 ** 2


def scan(root, errors):
    """Enumerate regular local files without entering links or cloud placeholders."""
    budget = 50_000

    def skip(reason):
        if len(errors) < 10:
            errors.append(str(reason))

    for folder, dirs, files in os.walk(root, followlinks=False, onerror=skip):
        budget -= 1 + len(dirs) + len(files)
        if budget < 0:
            skip("超出 50000 项扫描范围，请缩小目录")
            return
        parent = Path(folder)
        allowed = []
        for name in sorted(dirs):
            try:
                _checked_path(root, parent / name)
                allowed.append(name)
            except OSError as error:
                skip(error)
        dirs[:] = allowed
        for name in sorted(files):
            path = parent / name
            try:
                info = _checked_path(root, path)
                if stat.S_ISREG(info.st_mode):
                    yield path, info
            except OSError as error:
                skip(error)


def modified(info):
    return datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds")


def by_name(root, name, suffix, since, until, errors):
    if (not isinstance(name, str) or not isinstance(suffix, str) or
            any(c in name + suffix for c in "/\\\0") or not (name.strip() or suffix or since or until)):
        raise ValueError("需要名称片段、扩展名或日期范围")
    start = date.fromisoformat(since) if since else date.min
    end = date.fromisoformat(until) if until else date.max
    if start > end:
        raise ValueError("日期顺序错误")
    needle = name.strip().casefold()
    for path, info in scan(root, errors):
        if (needle in path.name.casefold() and (not suffix or path.suffix.casefold() == suffix.casefold())
                and start <= datetime.fromtimestamp(info.st_mtime).date() <= end):
            yield path, info


def read_checked(root, path, info, limit, *, digest=False):
    if info.st_size > limit or _identity(_checked_path(root, path)) != _identity(info):
        raise ValueError("文件过大或已发生变化")
    result = sha256() if digest else BytesIO()
    with path.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != _identity(info):
            raise ValueError("打开时文件已变化")
        for block in iter(lambda: stream.read(MIB), b""):
            limit -= len(block)
            if limit < 0:
                raise ValueError("读取超出上限")
            if digest:
                result.update(block)
            else:
                result.write(block)
        if _identity(os.fstat(stream.fileno())) != _identity(info):
            raise ValueError("读取期间文件已变化")
    return result.hexdigest() if digest else result.getvalue()


def office_text(data, suffix):
    with ZipFile(BytesIO(data)) as z:
        names = ["word/document.xml"] if suffix == ".docx" else sorted(
            (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"\d+", n)[0]))
        if not names or len(names) > 200 or sum(z.getinfo(n).file_size for n in names) > 8 * MIB:
            raise ValueError("文档结构或体积不支持")
        out = []

        def reject(*_):
            raise ValueError("不处理 DTD")

        for n in names:
            parser = expat.ParserCreate()
            parser.StartDoctypeDeclHandler = reject
            parser.CharacterDataHandler = out.append
            parser.EndElementHandler = lambda tag: out.append("\n") if tag.endswith(":p") else None
            parser.Parse(z.read(n), True)
        return "".join(out)


def extract(data, suffix):
    if suffix == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(BytesIO(data))
        if pdf.is_encrypted or len(pdf.pages) > 100:
            raise ValueError("加密或过长 PDF")
        return "\n".join((page.extract_text() or "") for page in pdf.pages)
    if suffix in (".docx", ".pptx"):
        return office_text(data, suffix)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if b"\0" in data:
        raise ValueError("跳过二进制")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def fold(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def terms(text):
    words = re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]+", text)
    return {part for word in words for part in
            ([word] if word.isascii() or len(word) <= 2 else [word[i:i+2] for i in range(len(word)-1)])}


class Insights:
    def __init__(self, agent, embed=None):
        self.agent, self.embed = agent, embed
        self.indexes, self.vectors, self.local = {}, {}, {}
        self.hash_budget = 512 * MIB
        self.hashes = {}

    def index(self, root):
        if root not in self.indexes:
            docs, errors = [], []
            chars, budget, skipped = 4_000_000, 96 * MIB, 0
            for path, info in scan(root, errors):
                suffix = path.suffix.casefold()
                if suffix not in TEXT or path.name.startswith(("~$", ".")):
                    continue
                if len(docs) >= 300 or chars <= 0 or budget <= 0:
                    errors.append("索引已达上限，请缩小目录")
                    break
                if info.st_size > min(8 * MIB, budget):
                    skipped += 1
                    continue
                budget -= info.st_size
                try:
                    body = extract(read_checked(root, path, info, 8 * MIB), suffix)
                    if not body.strip():
                        raise ValueError("无正文")
                except Exception:
                    skipped += 1
                    continue
                truncated = len(body) > min(chars, 120_000)
                text = body[:min(chars, 120_000)]
                chars -= len(text)
                docs.append((path, info, text, truncated))
            if skipped:
                errors.append(f"{skipped} 个文件过大、不可读或无文字层")
            if any(row[3] for row in docs):
                errors.append("部分文档只索引了前段")
            self.indexes[root] = docs, errors
        return self.indexes[root]

    def search_content(self, root_id, query, *, limit=8, semantic=False):
        if (type(limit) is not int or not 1 <= limit <= 12 or type(semantic) is not bool
                or not isinstance(query, str) or not 1 <= len(query.strip()) <= 250):
            raise ValueError("请输入简短检索词")
        root = self.agent.roots[root_id]
        docs, issues = self.index(root)
        errors = list(issues)
        q = fold(query)
        if not q:
            raise ValueError("请输入有内容的检索词")
        keys = terms(q)
        matches = []
        for path, info, text, partial in docs:
            best = (-1, "")
            for offset in range(0, len(text), 400):
                chunk = text[offset:offset+500]
                value = fold(chunk)
                score = 1.0 if q in value else len(keys & terms(value)) / max(1, len(keys))
                if score > best[0]:
                    best = score, chunk
            matches.append([best[0], path, info, best[1], partial, None])
        matches.sort(key=lambda row: -row[0])
        if semantic and matches:
            if not self.embed:
                errors.append("未启用本机语义检索，已使用关键词")
            else:
                try:
                    vector = unit_vector(self.embed(query))
                    if len(matches) > 48:
                        errors.append("语义重排限关键词排序前 48 份文档")
                    for row in matches[:48]:
                        key = (row[1], row[3])
                        if key not in self.vectors:
                            self.vectors[key] = unit_vector(self.embed(row[3]))
                        row[5] = fsum(a*b for a, b in zip(vector, self.vectors[key], strict=True))
                except Exception:
                    errors.append("本机向量服务异常，保留关键词结果")
        results = []
        for lexical, path, info, chunk, partial, cosine in matches:
            if lexical <= 0 and (cosine is None or cosine < 0.35):
                continue
            try:
                if _identity(_checked_path(root, path)) != _identity(info):
                    raise ValueError
            except (OSError, ValueError):
                errors.append("部分候选已变化，请重新搜索")
                continue
            score = lexical if cosine is None else 0.5*lexical + 0.5*cosine
            results.append((score, path, info, chunk, lexical, cosine, partial))
        files = []
        for score, path, info, chunk, lexical, cosine, partial in sorted(results, key=lambda r: -r[0])[:limit]:
            item = self.agent.register(root, path, info)
            item.update(keyword_overlap=round(lexical, 3), cosine=round(cosine, 3) if cosine is not None else None,
                        matched_clues=[w for w in q.split() if w in fold(chunk)], truncated=partial)
            self.local[str(path)] = chunk
            files.append(item)
        return dict(files=files, indexed=len(docs), total_matches=len(results),
                    partial=bool(errors), errors=errors[:12])

    def digest(self, root, path, info):
        key = (path, _identity(info))
        if _identity(_checked_path(root, path)) != key[1]:
            raise ValueError("文件已变化")
        if key not in self.hashes:
            if info.st_size > self.hash_budget:
                raise ValueError("哈希读取达到上限")
            self.hash_budget -= info.st_size
            self.hashes[key] = read_checked(root, path, info, info.st_size, digest=True)
        return self.hashes[key]

    def find_duplicates(self, root_id, *, offset=0):
        if type(offset) is not int or offset < 0:
            raise ValueError("无效页码")
        root = self.agent.roots[root_id]
        sizes, hashes, errors = defaultdict(list), defaultdict(list), []
        seen, skipped = set(), 0
        for path, info in scan(root, errors):
            if info.st_size and (info.st_dev, info.st_ino) not in seen:
                sizes[info.st_size].append((path, info))
                seen.add((info.st_dev, info.st_ino))
        for group in sizes.values():
            if len(group) < 2:
                continue
            for path, info in group:
                try:
                    hashes[self.digest(root, path, info)].append((path, info))
                except (OSError, ValueError):
                    skipped += 1
        groups = sorted((g for g in hashes.values() if len(g) > 1),
                        key=lambda g: -g[0][1].st_size*(len(g)-1))
        page = [dict(copies=len(g), redundant_bytes=g[0][1].st_size*(len(g)-1),
                     files=[self.agent.register(root, p, i) for p, i in g[:8]])
                for g in groups[offset:offset+5]]
        return dict(groups=page, total_groups=len(groups), skipped=skipped, errors=errors,
                    partial=bool(errors or skipped), method="size+SHA256")

    def compare_files(self, left, right, *, clues=None):
        clues = [] if clues is None else clues
        if (left == right or not isinstance(clues, list) or len(clues) > 10
                or any(not isinstance(c, str) or not 0 < len(c.strip()) <= 80 for c in clues)):
            raise ValueError("需要两个不同候选和至多十条线索")
        records, texts, hashes = [], [], []
        for cid in (left, right):
            path, info = self.agent._resolve_candidate(cid)
            root = self.agent.candidates[cid][0]
            hashes.append(self.digest(root, path, info))
            item = self.agent.get_file_details(cid)
            records.append(item)
            try:
                if path.suffix.casefold() not in TEXT:
                    raise ValueError
                text = extract(read_checked(root, path, info, 8*MIB), path.suffix.casefold())
                if not text.strip():
                    raise ValueError
                item.update(truncated=len(text) > 120000, characters=len(text),
                            matched_clues=[c for c in clues if fold(c) in fold(text[:120000])])
                texts.append(text[:120000])
            except Exception:
                item["content_unavailable"] = True
        result = dict(files=records, identical=hashes[0] == hashes[1])
        if len(texts) == 2:
            a, b = [terms(fold(t)) for t in texts]
            result["term_similarity"] = round(len(a & b)/max(1, len(a | b)), 3)
            for i, text in enumerate(texts):
                other = set(texts[1-i].splitlines())
                lines = [line for line in text.splitlines() if line.strip() and line not in other]
                records[i]["unique_lines"] = len(lines)
                self.local["差异 · " + records[i]["path"]] = "\n".join(lines)[:900] or "未发现独有行"
        return result
