"""Unified desktop launcher. All tools still acquire fresh scope at execution."""
from contextlib import closing
import json
import os
import sqlite3
import tkinter as tk
from tkinter import messagebox,simpledialog,ttk
from tkinter.scrolledtext import ScrolledText

from ..assistant.builtin import build
from ..assistant.catalog import GROUPS
from ..assistant.knowledge import Knowledge
from ..assistant.outputs import inputs
from ..assistant.panel import TaskCenter,RESULT,confirm,select_one
from ..assistant.runtime import Runtime
from ..assistant.tasks import Journal,Session,STATES
from ..companion.base import Center
from ..companion.workflows import instantiate
from ..desktop_forms import Form
from ..screenshot_assistant import Endpoint,OVERRIDES
from . import control
from .rules import Rules


class Dashboard:
    def __init__(self,parent,host):
        self.host = host
        self.root = host.root
        self.data = host.library.path.parent
        self.journal = Journal(self.data/"assistant-tasks.sqlite3")
        self.rules = Rules(self.data/"agenda.sqlite3")
        self.catalog = build()
        pad = ttk.Frame(parent,padding=16)
        pad.pack(fill="both",expand=True)
        header = tk.Frame(pad,bg="#173647",padx=18,pady=14)
        header.pack(fill="x")
        tk.Label(header,text="电脑助手",bg="#173647",fg="#ffffff",
                 font=("Microsoft YaHei UI",17,"bold")).pack(side="left")
        self.summary = tk.Label(header,bg="#173647",fg="#b7e6d8",font=("Microsoft YaHei UI",10))
        self.summary.pack(side="right")
        bar = ttk.Frame(pad,padding=(0,12))
        bar.pack(fill="x")
        self.goal = ttk.Entry(bar,font=("Microsoft YaHei UI",12))
        self.goal.pack(side="left",fill="x",expand=True,ipady=4)
        self.goal.bind("<Return>",lambda _:self.run(self.create))
        self.goal.bind("<Control-Return>",lambda _:self.run(self.launch))
        self.button(bar,"创建任务",self.create)
        self.button(bar,"模型与管理",self.admin)
        links = ttk.Frame(pad)
        links.pack(fill="x")
        for label,key in [("流程","studio"),("项目","projects"),("看屏提问","sight"),("资料检索","archive_desk"),("提醒","agenda"),
                          ("恢复现场","checkpoint"),("操作示范","demonstrate"),("任务验收","acceptance")]:
            self.button(links,label,lambda k=key:self.host.open_task_panel(
                self.root,k,self.goal.get()[:4000] if k in ("projects","studio") else ""))
        self.button(links,"刷新",self.refresh)
        from .awareness import open_observer
        extras = ttk.Frame(pad)
        extras.pack(fill="x",pady=(5,0))
        from . import brief
        self.button(extras,"实际用量",self.usage)
        self.button(extras,"规划费用估算",self.estimate)
        self.button(extras,"今日简报",lambda:brief.show(self))
        self.button(extras,"环境感知",lambda:open_observer(self))
        pane = ttk.Panedwindow(pad,orient="horizontal")
        pane.pack(fill="both",expand=True,pady=(14,0))
        left = ttk.Frame(pane,padding=4)
        right = ttk.Frame(pane,padding=4)
        pane.add(left,weight=2)
        pane.add(right,weight=5)
        self.group = ttk.Combobox(left,state="readonly",values=["所有工具",*GROUPS.values()])
        self.group.current(0)
        self.group.pack(fill="x")
        self.group.bind("<<ComboboxSelected>>",lambda _:self.search())
        self.tools = tk.Listbox(left,exportselection=False,height=15,width=29,relief="flat",
                                font=("Microsoft YaHei UI",10),selectbackground="#126c67")
        self.tools.pack(fill="both",expand=True,pady=6)
        self.tools.bind("<Double-1>",lambda _:self.run(self.launch))
        self.goal.bind("<KeyRelease>",lambda event:self.run(self.search) if event.keysym!="Return" else None)
        self.button(left,"打开所选工具",self.launch)
        self.button(left,"说明",self.manual)
        top = ttk.Frame(right)
        top.pack(fill="x")
        ttk.Label(top,text="任务看板",font=("Microsoft YaHei UI",12,"bold")).pack(side="left")
        self.button(top,"继续所选任务",self.resume)
        self.button(top,"流程详情",self.details)
        self.tasks = ttk.Treeview(right,columns=("state","goal","time"),show="headings",height=7)
        for col,label,width in [("state","状态",96),("goal","目标",290),("time","更新 · UTC",134)]:
            self.tasks.heading(col,text=label)
            self.tasks.column(col,width=width,stretch=col=="goal")
        self.tasks.pack(fill="both",expand=True,pady=6)
        self.tasks.bind("<<TreeviewSelect>>",lambda _:self.run(self.graph))
        self.tasks.bind("<Double-1>",lambda _:self.run(self.resume))
        self.chart = tk.Canvas(right,bg="#eef4f5",height=165,highlightthickness=0)
        self.chart.pack(fill="x")
        self.chart.bind("<MouseWheel>",lambda e:self.chart.yview_scroll(-1 if e.delta>0 else 1,"units"))
        scroller = ttk.Scrollbar(right,orient="vertical",command=self.chart.yview)
        self.chart.configure(yscrollcommand=scroller.set)
        scroller.place(relx=1,y=0,anchor="ne",relheight=1,in_=self.chart)
        self.search()
        self.refresh()
        self.poll()

    def run(self,fn):
        try:
            fn()
        except Exception as exc:
            messagebox.showwarning("工作台",str(exc),parent=self.root)

    def button(self,parent,title,fn):
        ttk.Button(parent,text=title,command=lambda:self.run(fn)).pack(side="left",padx=3)

    def usage(self):
        from ..assistant.meter import ledger
        from tkinter import filedialog
        rows = self.tasks.selection()
        actions = ["本次启动汇总","所选任务的规划用量","导出匿名汇总","清空并暂停统计" if ledger.enabled else "重新启用统计"]
        n = select_one(self.root,"用量与缓存",actions)
        if n is None:
            return
        if n==3:
            ledger.reset(not ledger.enabled)
        elif n==2:
            name = filedialog.asksaveasfilename(parent=self.root,defaultextension=".json")
            if name:
                with open(name,"x",encoding="utf8") as f:
                    json.dump(ledger.summary(),f,ensure_ascii=False,indent=2)
        else:
            if n and not rows:
                raise ValueError("请选择任务。")
            confirm(self.root,actions[n],ledger.report(rows[0] if n else None))

    def estimate(self):
        rates = Form(self.root,"本次估算 · 均价为人民币元 / 次，不保存",[
            ("direct","直连模型每次规划平均费用（免费填 0）","",1),
            ("agentarts","AgentArts 每次规划平均费用（免费填 0）","",1)]).result
        if rates:
            messagebox.showinfo("规划费用估算",control.estimate(self.journal,**rates),parent=self.root)

    def create(self):
        TaskCenter(self.root,self.host,self.goal.get().strip())

    def admin(self):
        Admin(self.root,self.host)

    def search(self):
        query = self.goal.get()[:4000]
        group = ["",*GROUPS][self.group.current()]
        cards = self.catalog.search(query,group,all_cards=True)
        self.keys = []
        self.tools.delete(0,"end")
        for item in cards["cards"]:
            self.keys.append(item["id"])
            self.tools.insert("end","  "+item["name"])
        self.tools.selection_set(0)

    def selected(self):
        if not self.tools.curselection():
            raise ValueError("请选择一个工具。")
        return self.catalog.tools[self.keys[self.tools.curselection()[0]]]

    def manual(self):
        t = self.selected()
        from .capabilities import describe
        messagebox.showinfo(t.title,describe(t)+"\n"+"\n".join(str(x) for x in t.manual().values()),parent=self.root)

    def launch(self):
        t = self.selected()
        if t.mode=="panel":
            self.host.open_task_panel(self.root,t.key,self.goal.get()[:4000])
        else:
            center = TaskCenter(self.root,self.host,self.goal.get().strip() or t.title)
            if center.active:
                center.search.delete(0,"end")
                center.search.insert(0,t.title)
                center.lookup()
                center.items.selection_clear(0,"end")
                center.items.selection_set(center.keys.index(t.key))
                center.run(center.append)

    def refresh(self):
        rows = self.journal.recent()
        count = len(self.rules.alerts())
        self.summary.configure(text=f"{len(self.catalog.tools)} 个工具     {len(rows)} 条近期任务     {count} 条提醒")
        if (rows,count)==getattr(self,"last",None):
            return
        self.last = rows,count
        selected = self.tasks.selection()
        for item in self.tasks.get_children():
            self.tasks.delete(item)
        for key,at,state,goal in rows:
            self.tasks.insert("","end",iid=key,values=(STATES[state],goal,at[:16].replace("T"," ")))
        if rows:
            key = selected[0] if selected and self.tasks.exists(selected[0]) else rows[0][0]
            self.tasks.selection_set(key)
            self.tasks.see(key)
        self.graph()

    def poll(self):
        if self.host.stopping.is_set():
            return
        try:
            if self.chart.winfo_viewable():
                self.refresh()
        except (ValueError,sqlite3.Error):
            self.summary.configure(text="记录已变化，稍后刷新")
        self.root.after(4000,self.poll)

    def state(self):
        key, = self.tasks.selection()
        return self.journal.load(key)

    def resume(self):
        if not self.tasks.selection():
            raise ValueError("请先选择历史任务。")
        center = TaskCenter(self.root,self.host)
        center.load(Session(self.journal,self.catalog,self.state()))
        center.render()

    def graph(self):
        c = self.chart
        c.delete("all")
        rows = control.flow(self.state(),self.catalog) if self.tasks.selection() else []
        if not rows:
            c.create_text(16,28,text="在顶部输入目标，创建任务后选择本机拆解或 AI 规划。",anchor="w",fill="#305361")
        for i,name,ref,status in rows:
            y = 24+(i-1)*42
            color = "#187868" if status in ("ok","confirmed") else "#41617a" if status=="待处理" else "#a2572c"
            if i>1:
                c.create_line(27,y-28,27,y-13,fill="#6d8493",arrow="last")
            c.create_oval(15,y-12,39,y+12,fill=color,outline="")
            c.create_text(27,y,text=i,fill="white")
            c.create_text(52,y,text=name,anchor="w",fill="#173647")
            c.create_text(295,y,text=ref,anchor="w",fill="#476976")
            c.create_text(395,y,text=RESULT.get(status,status),anchor="w",fill=color)
        c.configure(scrollregion=(0,0,500,max(165,len(rows)*42+8)))
        c.yview_moveto(0)

    def details(self):
        if not self.tasks.selection():
            return
        state = self.state()
        top = tk.Toplevel(self.root)
        top.title("任务步骤和事件")
        text = ScrolledText(top,width=85,height=30,wrap="word")
        text.pack(fill="both",expand=True)
        items = [r["step"] for r in state["results"]]+state["queue"]
        for i,name,ref,status in control.flow(state,self.catalog):
            fact = state["results"][i-1]["fact"] if i<=len(state["results"]) else items[i-1]["why"]
            text.insert("end",f"{i} · {name} · {ref} · {RESULT.get(status,status)}\n{fact}\n\n")
        for call in state.get("planner_trace",[]):
            text.insert("end",f"请求 {call['call']} · {call['provider']} · {call['ms']} ms\n")
        text.insert("end","\n"+control.trace(self.journal.path,state["id"]))
        text.configure(state="disabled")


class Admin(Center):
    def __init__(self,owner,host):
        super().__init__(owner,host,"工作台管理")
        self.catalog = build()
        self.bar()
        for title,fn in [("模型连接",self.configure),("规划模式",self.planner),("连接测试",self.probe),
                         ("智果运行时自检",self.runtime_check),("使用评测",self.stats),
                         ("数据与权限",self.privacy),("清除临时连接",self.clear)]:
            self.button(title,fn)
        self.bar()
        self.button("安装扩展",self.install)
        self.button("使用扩展",self.use)
        self.button("移除扩展",lambda:self.delete("extension","local"))
        self.button("管理记忆",lambda:Knowledge(self.w,self.service))
        self.button("管理持续授权",lambda:host.open_task_panel(self.w,"agenda",""))
        self.button("管理资料",lambda:host.open_task_panel(self.w,"materials",""))
        self.button("移除本机记录",self.remove)
        self.status_view()

    def status_view(self):
        lines = ["仅本次启动生效。密钥不写入数据库，不从旧地址继承。"
                 "本机模型可填 http://127.0.0.1:端口/v1 。离线规则拆解无需配置。",
                 "当前规划 · "+os.getenv("ICT_PLANNER","direct")]
        for key,name in control.ROLES.items():
            try:
                model = Runtime.configured() if key=="AGENTARTS_RUNTIME" else Endpoint.configured(key)
                lines.append(f"{name} · {model.model} · {model.base}")
            except ValueError:
                lines.append(name+" · 未就绪")
        self.show("\n".join(lines))

    def configure(self):
        i = select_one(self.w,"选择用途",list(control.ROLES.values()))
        if i is None:
            return
        key = list(control.ROLES)[i]
        fields = [("base","模型 API 基址或 AgentArts 完整调用地址，不附密钥","",2)]
        if key!="AGENTARTS_RUNTIME":
            fields.append(("model","模型名称","",1))
        data = Form(self.w,"设置本次连接",fields).result
        if not data:
            return
        token = simpledialog.askstring("密钥","仅本进程使用，本机端点可留空",show="*",parent=self.w)
        if token is None:
            return
        model = (Runtime.checked(data["base"],token) if key=="AGENTARTS_RUNTIME"
                 else Endpoint.checked(data["base"],data["model"],token))
        if confirm(self.w,"确认连接配置，此处不发请求",model.base+"\n"+model.model):
            OVERRIDES[key] = model
            self.status_view()

    def clear(self):
        if self.agree("清除本次会话设置，恢复启动时的连接？已发送的请求不会中断。"):
            OVERRIDES.clear()
            os.environ["ICT_PLANNER"] = self.host.initial_planner
            self.status_view()

    def planner(self):
        value = select_one(self.w,"后续 AI 规划使用",["直接连接对话模型","AgentArts 运行时"])
        if value is not None:
            if value:
                Runtime.configured()
            os.environ["ICT_PLANNER"] = ["direct","agentarts"][value]
            self.status_view()

    def runtime_check(self):
        endpoint = Runtime.configured()
        if confirm(self.w,"允许一次 AgentArts 运行时自检",endpoint.base+
                   "\n仅发送协议版本和随机标识，无任务数据。运行时请求可能计费。"):
            self.run(endpoint.probe,self.show)

    def probe(self):
        if os.getenv("ICT_PLANNER")=="agentarts":
            endpoint = Runtime.configured()
            work = lambda:control.probe(endpoint,self.catalog)
            detail = "发送无用户数据的示例硬件任务与工具卡片。运行时及模型调用可能计费。"
        else:
            from ..desktop_forms import chat_endpoint
            endpoint = chat_endpoint()
            work = lambda:endpoint.chat_text([dict(role="user",content="连接测试，请回答 OK")])[:200]
            detail = "仅发送「连接测试，请回答 OK」。"
        if confirm(self.w,"允许一次测试请求",endpoint.base+"\n"+detail):
            self.run(work,self.show)

    def stats(self):
        self.show(control.metrics(Journal(self.data/"assistant-tasks.sqlite3")))

    def groups(self):
        with closing(sqlite3.connect(self.db.path)) as db:
            return db.execute("SELECT kind,scope,count(*) FROM companion GROUP BY kind,scope").fetchall()

    def privacy(self):
        rows = self.groups()
        rules = Rules(self.data/"agenda.sqlite3").rows()
        self.show("\n".join(["本机数据目录 · "+str(self.data),"记忆 · "+str(self.service.memory_path),
                             "任务中心可删除历史。移除记录不会删除来源文件。"
                             "窗口与文件权限按次获取。长期观察规则在提醒中心暂停或删除。",
                             f"已启用 {sum(r['enabled'] for r in rules)} 条观察规则",
                             *[f"{k} · {s} · {n} 条" for k,s,n in rows]]))

    def remove(self):
        rows = self.groups()
        i = select_one(self.w,"选择数据类别",[f"{k} · {s} · {n}" for k,s,n in rows])
        if i is not None:
            self.delete(*rows[i][:2])

    def install(self):
        ctx = self.files({".json"})
        if ctx:
            raw = next(iter(inputs(ctx,{".json"},1,64*1024).values()))
            spec = json.loads(raw)
            control.validate_extension(spec,self.catalog)
            if confirm(self.w,"只保存声明，禁止导入脚本",json.dumps(spec,ensure_ascii=False,indent=2)):
                self.db.add("extension","local",spec["name"],spec,confirmed=True)
                self.show("已安装 · "+spec["name"])

    def use(self):
        key = self.pick("extension","local","选择扩展")
        if not key:
            return
        spec = self.db.get("extension","local",key)
        steps = control.validate_extension(spec,self.catalog)
        def ask(title,name,detail):
            return simpledialog.askstring(title,name+" · "+detail,parent=self.w)
        plan = instantiate(self.catalog,steps,ask)
        detail = "\n".join(self.catalog.tools[s["tool"]].title+" "+str(s["args"]) for s in plan)
        if confirm(self.w,"创建计划，每步重新核对",detail):
            session = Session.create(Journal(self.data/"assistant-tasks.sqlite3"),self.catalog,spec["name"])
            session.plan(plan,recipe=True)
            center = TaskCenter(self.w,self.host)
            center.load(session)
            center.render()
