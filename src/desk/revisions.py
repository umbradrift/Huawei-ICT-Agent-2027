"""Per-output versions. Only a user-selected result in this task may supply bytes."""
from hashlib import sha256
from pathlib import Path
import json
import stat

from ..assistant.outputs import LIMIT, receipt_root, safe_name
from ..file_agent import _checked_path
from ..file_insights import read_checked

# Bump when the corresponding transform or options change.
TRANSFORMS = dict.fromkeys(("word_layout","sheet_clean","slides_notes","slides_style",
                           "page_text","page_tables","page_fields","page_links","checked_zip"),1)


def supports(key,old):
    if old["status"]!="ok" or not old["receipt"].get("files"):
        return False
    if key=="cross_check":
        return old["tool"] in ("cross_check","cross_tables")
    return key in TRANSFORMS and old["tool"]==key and bool(old["receipt"].get("versions"))


def version(key,files):
    # Source names affect headings and archive entries. Display order is irrelevant.
    rows = [(name,sha256(data).hexdigest()) for name,data in sorted(files.items())]
    return sha256(json.dumps([key,TRANSFORMS[key],rows]).encode()).hexdigest()


def prior(ctx,stamp):
    receipt = getattr(ctx,"previous",None)
    if not receipt:
        return
    for name,old in receipt.get("versions",{}).items():
        if old!=stamp:
            continue
        ctx.check()
        root = receipt_root(receipt)
        path = root / safe_name(name)
        info = _checked_path(root,path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
            raise ValueError("旧副本身份异常，请重新生成。")
        data = read_checked(root,path,info,LIMIT)
        if sha256(data).hexdigest()!=receipt["files"].get(name):
            raise ValueError("旧副本内容发生变化，请重新生成。")
        return data


def independent(ctx,key,docs,transform):
    output,versions,used = {},{},[]
    size = 0
    for i,(name,data) in enumerate(docs.items(),1):
        ctx.check()
        source = {name:data}
        stamp = version(key,source)
        body = prior(ctx,stamp)
        if body is None:
            (filename,body), = transform(ctx,key,source).items()
            target = f"{i}-"+filename.partition("-")[2]
        else:
            old = next(k for k,v in ctx.previous["versions"].items() if v==stamp)
            target = f"{i}-"+old.partition("-")[2]
            used.append(target)
        size += len(body)
        if size>LIMIT:
            raise ValueError("副本总量超出限制")
        versions[target] = stamp
        output[target] = body
    return output,versions,used


def annotate(result,used):
    if result.status=="ok":
        result.metrics["reused"] = len(used)
        result.fact += f" 已复用 {len(used)} 项，重新生成 {len(result.receipt['files'])-len(used)} 项。"
        if used:
            result.local += "\n沿用上版 · "+"、".join(used)
    return result
