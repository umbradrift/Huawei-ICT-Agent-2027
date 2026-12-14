"""Produce and verify repository documentation against the actual offline planner contract."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.package_planner import package,ROOT,SOURCES
from src.assistant.builtin import build
from src.assistant.catalog import GROUPS,MODES,INPUTS
from src.assistant.runtime import check_summary,decide,envelope
from src.assistant.tasks import Journal,Session,step
from src.desk.flows import first_manuals


def catalog_md(catalog):
    def cell(value):
        return str(value).replace("|","&#124;").replace("\n"," ")

    rows = ["# 桌面工具目录","",
            "由 `python -m scripts.check_handoff --write` 从当前注册表生成。每项均须用户核对。专项窗口独立确认权限。",
            "模型只接收本轮可见的卡片和已展开说明。完整目录用于查阅，不应作为每轮提示词。",
            "参数列中字符串表示文字提示，字符串列表为枚举，整数对为闭区间。文件选择、路径、目录和批准由桌面保管。"]
    for group,title in GROUPS.items():
        tools = sorted((t for t in catalog.tools.values() if t.group==group),key=lambda t:t.key)
        rows += ["",f"## {title}（{len(tools)}）","",
                 "| 编号 | 工具 | 执行方式 | 输入 | 参数 | 结果 | 限制 |",
                 "| --- | --- | --- | --- | --- | --- | --- |"]
        for t in tools:
            args = json.dumps(t.args,ensure_ascii=False) if t.args else "无"
            row = [f"`{t.key}`",t.title,MODES[t.mode],INPUTS[t.source],args,t.result,t.help or "见执行时提示"]
            rows.append("| "+" | ".join(map(cell,row))+" |")
    return "\n".join(rows)+"\n"


def examples(root,catalog):
    t = Session.create(Journal(root/"example.db"),catalog,"提取网页正文再生成校验清单")
    t.change("preview_manuals",expanded=first_manuals(t))
    state = t.payload()
    check_summary(state)
    action = dict(action="plan",steps=[step("page_text",why="读取本机选定的离线网页"),
                                      step("manifest",source=1,why="核验上一步的文本副本")])

    class Script:
        def chat_text(self,messages):
            if json.loads(messages[-1]["content"])!=state:
                raise ValueError("规划摘要发生变化")
            return json.dumps(action,ensure_ascii=False)

    cases = []
    for request in [envelope(state),dict(version=2,state=state,layout="G",revision=t.s["rev"],call_id="a"*32)]:
        wire = json.loads(json.dumps(request))
        response = decide(wire,Script())
        t.validate_plan(response["decision"]["steps"],model=True,recipe=False)
        cases.append(dict(request=wire,response=response))
    return json.dumps(cases,ensure_ascii=False,indent=2)+"\n"


def verify_package(root):
    archive = root/"planner.zip"
    digest = package(archive)
    if digest!=package(root/"copy.zip"):
        raise ValueError("重复生成的源包不一致")
    unpacked = root/"unpacked"
    with ZipFile(archive) as z:
        allowed = set(SOURCES)|{"check_planner.py","requirements.txt","Dockerfile"}
        if len(z.namelist())!=len(allowed) or set(z.namelist())!=allowed or z.testzip():
            raise ValueError("规划包内容不符")
        z.extractall(unpacked)
    script = """
import sys,json
sys.path.insert(0,'.')
from src.assistant.runtime import decide
class Script:
    def chat_text(self,messages):
        return json.dumps(case['response']['decision'])
for case in json.loads(sys.stdin.buffer.read()):
    if decide(case['request'],Script())!=case['response']:
        raise ValueError('Planner wire mismatch')
"""
    subprocess.run([sys.executable,"-I","-S","-c",script],cwd=unpacked,check=True,
                   input=(root/"fixture.json").read_bytes())
    return digest


def check(write=False):
    catalog = build()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        wire = examples(root,catalog)
        (root/"fixture.json").write_bytes(wire.encode())
        digest = verify_package(root)
        for name,body in [("catalog.md",catalog_md(catalog)),("planner-examples.json",wire)]:
            path = ROOT/"docs"/"submission"/name
            if write:
                path.write_bytes(body.encode())
            if path.read_text(encoding="utf8")!=body:
                raise ValueError(f"请重新生成 {name}")
    return dict(tools=len(catalog.tools),contracts=[1,2],sha256=digest)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    print(json.dumps(check(parser.parse_args().write)))
