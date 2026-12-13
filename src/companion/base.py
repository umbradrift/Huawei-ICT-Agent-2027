"""Explicit local inputs, publication and history selectors shared by desktop tools."""
from tkinter import filedialog, ttk
from uuid import uuid4

from ..assistant.catalog import Context
from ..assistant.outputs import publish
from ..assistant.panel import confirm, select_one
from ..everyday.panels import Panel
from .records import Records


class Center(Panel):
    def __init__(self, parent, host, title):
        super().__init__(parent,host.screenshot_panel,title)
        self.host = host
        self.publish_callback = None
        self.db = Records(self.data/"companion.sqlite3")
        self.list.pack_forget()
        ttk.Button(self.line,text="停止处理",command=self.stop.set).pack(side="right")

    def check(self):
        if self.stop.is_set():
            raise InterruptedError("已停止。")

    def files(self, allowed, many=False):
        choose = filedialog.askopenfilenames if many else filedialog.askopenfilename
        paths = choose(parent=self.w,filetypes=[("支持的文件"," ".join("*"+v for v in sorted(allowed)) if allowed else "*")])
        if paths:
            return Context(self.data,inputs=tuple(paths) if many else (paths,),cancel=self.stop.is_set)

    def pick(self, kind, scope, title):
        rows = self.db.rows(kind,scope)
        n = select_one(self.w,title,[f"#{k}  {stamp}  {label}" for k,stamp,label in rows])
        if n is not None:
            return rows[n][0]

    def delete(self, kind, scope):
        key = self.pick(kind,scope,"选择要移除的本机记录")
        if key and self.agree(f"移除本机记录 #{key}？不会删除来源文件。"):
            self.db.remove(kind,scope,key)
            self.show("已移除。")

    def save_output(self, title, detail, work):
        dest = filedialog.askdirectory(parent=self.w,mustexist=True)
        if not dest or not confirm(self.w,"预览新副本",f"{title}\n{detail}\n保存到 {dest} 的独立子目录。"):
            return
        ctx = Context(self.data,destination=dest,token=uuid4().hex,cancel=self.stop.is_set)
        def done(out):
            self.show(out.fact+"\n"+out.local)
            if self.publish_callback:
                self.publish_callback(out)
        self.run(lambda:publish(ctx,work(),title),done)
