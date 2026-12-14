"""Local availability diagnostics. No network checks or auto-installation."""
from importlib.util import find_spec
import os

from ..assistant.catalog import INPUTS,MODES
from ..assistant.exchange import CARDS,OUTPUT_TYPE

DEPENDS = {
    **dict.fromkeys("key_align cross_tables cross_check sheet_clean sheet_join sheet_diff sheet_summary page_tables".split(),("openpyxl",)),
    **dict.fromkeys("slides_build slides_style".split(),("pptx",)),
    **dict.fromkeys("photo_grid photo_clean images".split(),("PIL",)),
    **dict.fromkeys("pdf_split pdf_rotate pdf_audit".split(),("pypdf",)),
    "word_layout":("docx",),"compact_pdf":("reportlab","pypdf"),"report_pdf":("reportlab","pypdf"),
}
WINDOWS = {"package","window","inspect_settings"}
EFFECTS = {
    "find":"文件查找","dated_find":"文件查找",
    "word_layout":"文档排版","word":"文档排版",
    "checked_zip":"打包","submit_pack":"打包",
    "fit_copy":"压缩副本","compact_pdf":"压缩副本",
}


def effect(item):
    key = item["tool"]
    if key=="archives" and item["args"].get("action")=="pack":
        return "打包"
    return EFFECTS.get(key,key)


def card(tool):
    key = tool.key
    modules = DEPENDS.get(key,())
    missing = [x for x in modules if find_spec(x) is None]
    if key in WINDOWS and os.name!="nt":
        status = "当前平台不支持"
    elif missing:
        status = "缺少组件 "+"、".join(missing)
    elif tool.mode=="panel":
        status = "人工交接，进入后另行核对"
    else:
        status = "运行时核对环境与输入"
    types = CARDS[key][-1] if key in CARDS else None
    verification = ("文件、来源与统计复核，通知人工核对" if key in ("cross_check","cross_tables") else
                    "文件摘要，实际内容请人工核对" if tool.mode=="create" or key=="download"
                    else "人工核对效果")
    return dict(state=status,platform="Windows" if key in WINDOWS else "按运行环境检查",
                dependencies="、".join(modules) or "按输入检查",mode=MODES[tool.mode],
                source="、".join(sorted(types)) if types else INPUTS[tool.source],
                output=OUTPUT_TYPE.get(key,tool.result),verification=verification,undo=tool.manual()["undo"])


def describe(tool):
    info = card(tool)
    return " · ".join([info["state"],info["platform"],info["dependencies"]])+"\n"+info["verification"]
