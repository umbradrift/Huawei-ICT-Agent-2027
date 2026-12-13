"""Opt-in installed desktop acceptance. Temporary fixtures only. No live account or model."""
import argparse
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import sys

from ..assistant.builtin import build
from ..assistant.catalog import Context
from ..assistant.outputs import verified_files
from ..assistant.tasks import Session,Journal
from .planning import propose


def check_ui(path):
    import tkinter as tk
    from ..assistant.panel import TaskCenter
    from .awareness import open_observer
    from .dashboard import Dashboard
    from .proactive import Agenda
    from .studio import Studio
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda kind,error,tb: errors.append(str(error))
    try:
        service = SimpleNamespace(library=SimpleNamespace(path=path/"fake.db"),memory_path=path/"memory.db")
        host = SimpleNamespace(root=root,stopping=Event(),library=service.library,screenshot_panel=service)
        dash = Dashboard(root,host)
        TaskCenter(root,host)
        Studio(root,host,"studio","")
        Agenda(root,host,"")
        open_observer(dash)
        root.update_idletasks()
        root.update()
        if errors:
            raise RuntimeError(errors[0])
        host.stopping.set()
    finally:
        root.destroy()


def check(ui=False):
    catalog = build()
    for tool in catalog.tools.values():
        tool.manual()
    missing = [name for name in ("docx","pptx","openpyxl","PIL","pypdf","reportlab","psutil")
               if not find_spec(name)]
    if missing:
        raise RuntimeError("Missing desktop dependencies: "+", ".join(missing))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        page = root/"sample.html"
        page.write_text("<table><tr><th>班级</th></tr><tr><td>A</td></tr><tr><td>B</td></tr></table>",
                        encoding="utf-8")
        task = Session.create(Journal(root/"tasks.db"),catalog,"提取网页表格，再清洗表格，然后分组汇总")
        items = propose(task)
        if [(p["tool"],p["source"]) for p in items]!=[("page_tables",0),("sheet_clean",1),("sheet_summary",2)]:
            raise RuntimeError("Unexpected local plan")
        task.plan(items)
        for i in range(3):
            task.perform(Context(root,inputs=(page,) if not i else (),destination=root))
            row = task.s["results"][-1]
            if row["status"]!="ok":
                raise RuntimeError("Fixture failed: "+row["tool"])
            output, = verified_files(row["receipt"])
            task = Session(task.db,catalog,task.db.load(task.s["id"]))
        from openpyxl import load_workbook
        book = load_workbook(output,read_only=True)
        try:
            if list(book.active.values)[1:]!=[("A",1),("B",1)]:
                raise RuntimeError("Unexpected workbook content")
        finally:
            book.close()
        if ui:
            check_ui(root)
    return dict(platform=sys.platform,tools=len(catalog.tools),direct=sum(
        t.mode!="panel" for t in catalog.tools.values()),fixture="passed",ui="passed" if ui else "not run")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ui",action="store_true")
    print(check(parser.parse_args().ui))
