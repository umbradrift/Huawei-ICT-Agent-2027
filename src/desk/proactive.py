"""App-lifetime observation and local review of schedule and memory suggestions."""
from collections import Counter
from datetime import datetime, timedelta
from queue import SimpleQueue
from threading import Thread
import re
import time
import tkinter as tk
from tkinter import filedialog, simpledialog, ttk

from .. import memory_history as memory
from ..assistant.knowledge import Knowledge
from ..assistant.tasks import Journal
from ..assistant.panel import TaskCenter, confirm, select_one
from ..companion.base import Center
from ..desktop_forms import Form
from ..study.library import Library
from .rules import Rules, LABELS, ACTIONS


def start(host,bar):
    rules = Rules(host.library.path.parent/"agenda.sqlite3")
    notices = SimpleQueue()
    button = ttk.Button(bar,text="提醒",command=lambda:open_panel(host.root,host,"agenda"))
    button.pack(side="left",padx=4)

    def watch():
        while not host.stopping.is_set():
            try:
                rules.tick()
                now = datetime.now()
                notices.put((rules.alerts(),rules.muted(now.hour*60+now.minute)))
            except Exception:
                notices.put((None,True))
            host.stopping.wait(20)

    previous = set()

    def poll():
        nonlocal previous
        while not notices.empty():
            rows,muted = notices.get()
            count = len(rows) if rows is not None else -1
            current = {(r["id"],r["stamp"]) for r in rows or []}
            button.configure(text=f"提醒 · {count}" if count>=0 else "提醒服务异常")
            if not muted and current-previous:
                top = tk.Toplevel(host.root)
                top.overrideredirect(True)
                top.attributes("-topmost",True)
                def inspect(window=top):
                    window.destroy()
                    open_panel(host.root,host,"agenda")
                ttk.Button(top,text=f"电脑助手 · {count} 条待处理提醒  ›",padding=14,command=inspect).pack()
                top.update_idletasks()
                x = max(0,top.winfo_screenwidth()-top.winfo_reqwidth()-30)
                y = max(0,top.winfo_screenheight()-top.winfo_reqheight()-70)
                top.geometry(f"+{x}+{y}")
                top.after(8000,top.destroy)
            if count>=0:
                previous = previous & current if muted else current
        if not host.stopping.is_set():
            host.root.after(2000,poll)
    Thread(target=watch,daemon=True).start()
    poll()


def stamp(seconds):
    return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")


def candidates(state):
    for line in [state["goal"],*state["notes"]]:
        for part in re.split(r"[\n。！？]",line):
            if re.search("以后|记住|总是|习惯|通常|默认|每次|不要再",part) and len(part.strip())>=4:
                yield part.strip()[:300]


def topic_links(state,rows):
    ids = set(state["hints"])
    text = " ".join([state["goal"],*state["notes"]])
    return [r for r in rows if r["id"] in ids or memory.score(text,r)>.22]


class Agenda(Center):
    def __init__(self,parent,host,goal):
        super().__init__(parent,host,"提醒与自动任务")
        self.store = Rules(self.data/"agenda.sqlite3")
        self.goal = goal
        self.bar()
        for title,fn in [("添加规则",self.new),("导入课程待办",self.course),("查看规则",self.refresh),
                         ("暂停或恢复",self.toggle),("删除",lambda:self.toggle(True)),("收件箱",self.inbox),("免打扰",self.quiet)]:
            self.button(title,fn)
        self.refresh()

    def quiet(self):
        start,stop = self.store.quiet()
        values = Form(self.w,"本地免打扰 · 仅关闭弹窗，时间相同则停用",[
            ("start","开始 HH:MM",f"{start//60:02}:{start%60:02}",1),
            ("stop","结束 HH:MM",f"{stop//60:02}:{stop%60:02}",1)]).result
        if values:
            def minute(text):
                t = datetime.strptime(text,"%H:%M")
                return t.hour*60+t.minute
            self.store.set_quiet(minute(values["start"]),minute(values["stop"]))
            self.refresh()

    def refresh(self):
        start,stop = self.store.quiet()
        period = f"{start//60:02}:{start%60:02}–{stop//60:02}:{stop%60:02}" if start!=stop else "未开启"
        self.show(f"免打扰 {period}（仅关闭弹窗）\n助手运行期间每 20 秒检查一次。错过的周期合并一次。目录仅观察第一层元数据。"
                  f"\n待处理 {len(self.store.alerts())} 条\n\n"+"\n".join(
                      f"#{r['id']} · {'启用' if r['enabled'] else '暂停'} · {LABELS[r['kind']]} · "
                      f"{r['target']} · {stamp(r['due'])} · 间隔 {r['period']//60} 分钟 · {r['action']} · {r['label']}"
                      for r in self.store.rows()))

    def course(self):
        rows = [r for r in Library(self.data/"study.sqlite3").tasks() if not r[-1]]
        i = select_one(self.w,"选择未完成的事项",[f"{r[2]} {r[1]} {r[3]}" for r in rows])
        if i is not None:
            _,course,due,title,_ = rows[i]
            self.new("time",course+" "+title,datetime.fromisoformat(due)-timedelta(hours=1))

    def new(self,kind="",label="",due=None):
        if not kind:
            i = select_one(self.w,"选择触发方式",list(LABELS.values()))
            if i is None:
                return
            kind = list(LABELS)[i]
        target = ""
        if kind in ("folder","disk"):
            target = filedialog.askdirectory(parent=self.w,mustexist=True)
            if not target:
                return
        j = select_one(self.w,"到期动作，任务需再审批",ACTIONS)
        if j is None:
            return
        fields = [("label","提醒或任务目标",label or self.goal,2),
                  ("start","首次检查，本机时间 YYYY-MM-DD HH:MM",
                   (due or datetime.now()+timedelta(minutes=2 if kind=="time" else 0)).strftime("%Y-%m-%d %H:%M"),1)]
        if kind=="time":
            fields.append(("period","每隔几分钟，0 为一次","0",1))
        elif kind!="folder":
            fields.append(("value",LABELS[kind]+" · 进程名或数值","notepad.exe" if kind in ("start","exit") else "10",1))
        data = Form(self.w,LABELS[kind],fields).result
        if data:
            when = int(datetime.strptime(data["start"],"%Y-%m-%d %H:%M").timestamp())
            target += ("|" if kind=="disk" else "")+data.get("value","")
            if confirm(self.w,"授权保存并观察此规则，持续到暂停或移除",
                       f"{LABELS[kind]} {target}\n{data}\n{ACTIONS[j]} · 仅本机"):
                self.store.add(kind,target,data["label"],ACTIONS[j],when,int(data.get("period",0))*60,confirmed=True)
                self.refresh()

    def toggle(self,remove=False):
        rows = self.store.rows()
        i = select_one(self.w,"选择规则",[f"#{r['id']} · {r['label']}" for r in rows])
        if i is not None and self.agree("删除规则和对应提醒？" if remove else "切换启用状态？一次性过期规则将重新提醒。"):
            self.store.change(rows[i],remove)
            self.refresh()

    def inbox(self):
        rows = self.store.alerts()
        i = select_one(self.w,"待处理",[f"{stamp(r['stamp'])} · {r['action']} · {r['label']}" for r in rows])
        if i is not None:
            row = rows[i]
            action = select_one(self.w,row["label"],["标为已读","转到任务中心并标为已读",
                                                       "生成本机计划并标为已读","稍后提醒"])
            if action==3:
                minutes = simpledialog.askinteger("稍后提醒","延后分钟数",initialvalue=30,
                                                  minvalue=1,maxvalue=10080,parent=self.w)
                if minutes:
                    self.store.snooze(row,minutes)
                    self.refresh()
                return
            if action is not None:
                if action:
                    from ..assistant.tasks import Session
                    center = TaskCenter(self.w,self.host)
                    center.load(Session.create(center.db,center.catalog,row["label"]))
                    center.render()
                    if action==2:
                        center.run(center.local_plan)
                self.store.accept(row["id"],row["stamp"])
                self.refresh()


class Timeline(Center):
    def __init__(self,parent,host):
        super().__init__(parent,host,"时间线与记忆建议")
        self.tasks = Journal(self.data/"assistant-tasks.sqlite3")
        self.path = self.service.memory_path
        self.bar()
        for title,fn in [("按日回顾",self.daily),("关联任务与记忆",self.links),("提取偏好",self.extract),
                         ("核对冲突",self.conflict),("使用画像",self.profile),("管理记忆",self.manage)]:
            self.button(title,fn)
        self.show("按需汇总最近 200 个任务及本机记忆。仅在核对内容和向量端点后保存。")

    def manage(self):
        return Knowledge(self.w,self.service)

    def daily(self):
        day = simpledialog.askstring("本机日期","YYYY-MM-DD",initialvalue=stamp(time.time())[:10],parent=self.w)
        if not day:
            return
        lines = [(datetime.fromisoformat(at).timestamp(),"任务更新 · "+title)
                 for _,at,_,title in self.tasks.recent()]
        lines.extend((r["created"],"记忆 · "+r["title"]+" · "+r["state"])
                     for r in memory.entries(self.path,True) if r["created"])
        self.show("\n".join(stamp(t)+"  "+text for t,text in sorted(lines) if stamp(t).startswith(day)) or "没有记录。")

    def links(self):
        rows = self.tasks.recent()
        i = select_one(self.w,"选择任务",[r[3] for r in rows])
        if i is None:
            return
        state = self.tasks.load(rows[i][0])
        linked = topic_links(state,memory.entries(self.path))
        self.show("\n".join([state["goal"],*[r["tool"]+" · "+r["status"]+" "+r["receipt"].get("root","")
                         for r in state["results"]],"引用与相关候选",*[r["title"] for r in linked]]))

    def extract(self):
        choices = list(dict.fromkeys(text for key,_,_,_ in self.tasks.recent()
                                      for text in candidates(self.tasks.load(key))))
        i = select_one(self.w,"仅从目标和用户补充提取，选择后核对",choices)
        if i is not None:
            self.manage().write(kind="preference",title=choices[i][:80],detail=choices[i])

    def conflict(self):
        rows = [r for r in memory.entries(self.path) if r["kind"] in ("preference","fact")]
        groups = {}
        for row in rows:
            title = re.sub(r"[\d\s]+|以前|现在|默认|改为","",row["title"])
            groups.setdefault((row["kind"],row["topic"] or title[:6]),[]).append(row)
        choices = [rs for rs in groups.values() if len(rs)>1]
        n = select_one(self.w,"同主题或标题相近，请核实",[" / ".join(r["title"] for r in rs) for rs in choices])
        if n is not None:
            selected = choices[n]
            self.show("\n\n".join(r["title"]+"\n"+r["detail"] for r in selected))
            if confirm(self.w,"核对后打开合并编辑器，旧版本保留","\n".join(r["detail"] for r in selected)):
                self.manage().write(kind=selected[0]["kind"],topic=selected[0]["topic"],
                                    title=selected[0]["title"],detail="\n".join(r["detail"] for r in selected),
                                    previous=tuple(r["id"] for r in selected))

    def profile(self):
        counts = Counter()
        for key,_,state,_ in self.tasks.recent():
            if state=="done":
                counts.update({r["tool"] for r in self.tasks.load(key)["results"] if r["status"] in ("ok","confirmed")})
        prefs = [r for r in memory.entries(self.path) if r["kind"]=="preference"]
        self.show("\n".join(["已确认偏好",*[r["title"]+f" · 正反馈 {r['wins']}/{r['ratings']}" for r in prefs],
                            "常用工具 · 按完成任务去重",*[f"{k} · {n} 次" for k,n in counts.most_common(15)]]))


def open_panel(owner,host,key,goal=""):
    return Agenda(owner,host,goal) if key=="agenda" else Timeline(owner,host)
