"""Desktop front end for cross-task collaboration and user-controlled reuse."""
from tkinter import simpledialog

from ..assistant.builtin import build
from ..assistant.panel import TaskCenter, confirm, select_one
from ..assistant.tasks import Journal, Session, STATES
from ..system_tools.report import changes
from . import AGENT, environment, workflows
from .base import Center


class AgentPanel(Center):
    def __init__(self,parent,host,key):
        super().__init__(parent,host,AGENT[key][0])
        self.catalog = build()
        self.journal = Journal(self.data/"assistant-tasks.sqlite3")
        self.reverse = []
        self.current = None
        self.key = key
        self.bar()
        entries = {
            "demonstrate":[("打开示范窗口",self.operator)],
            "learn_app":[("打开学习窗口",self.operator)],
            "workspace":[("保存场景",self.scene),("打开应用",self.launch),("恢复窗口布局",self.restore),
                         ("撤回本次移动",self.revert),("移除场景",lambda:self.delete("scene","local"))],
            "tracking":[("采集当前状态",self.collect),("保存状态",self.save_state),
                        ("比较变化",self.diff),("移除记录",lambda:self.delete("system","local"))],
            "compose":[("压缩包到 Word、待办与记忆",self.compose),("自定义任务",self.center),
                       ("复用模板",lambda:self.reuse("template"))],
            "acceptance":[("核验任务输出",self.verify),("查看任务",self.open)],
            "rollback":[("预检并逆序撤回",lambda:self.verify(True)),("查看任务",self.open)],
            "habits":[("分析已结束任务",self.suggest),("使用偏好",lambda:self.reuse("habit")),
                      ("移除偏好",lambda:self.delete("habit","local"))],
            "templates":[("从任务保存",self.save_plan),("复用模板",lambda:self.reuse("template")),
                         ("移除模板",lambda:self.delete("template","local"))],
            "takeover":[("查看进度与卡点",self.progress),("暂停并接管",self.pause),
                        ("补充结果并继续",self.resume),("核对中断步骤",self.open)],
        }
        for label,fn in entries[key]:
            self.button(label,fn)
        self.show({
            "demonstrate":"绑定窗口并写下目标，点「示范一步」。按提示切换窗口，自己完成一步并核对变化。"
                          "最多连续 12 步，保存示范后可在同版本的相同界面勾选「参考已保存的操作经验」。",
            "learn_app":"绑定应用并填写目标，先用本机控件与引导，再点「查软件教程」。可在搜索词中限定官方域名。"
                        "查看带来源的临时手册并亲自试用，或逐步确认助手的操作。试用后可按软件版本保存。",
            "workspace":"保存 1–8 个普通窗口的位置和尺寸。恢复前请先打开对应应用。"
                        "标题仅用于当次选择，遇到同名程序需重新指定窗口。撤回仅在本窗口有效。",
            "tracking":"按需对比软件、驱动、更新、启动登记、磁盘、电源和即时负载。请在相近条件下采样。",
            "compose":"选择关键词后生成四步计划。解压、检索与 Word 输出均需审批，待办及记忆草稿分别交给专项窗口核对。",
            "acceptance":"检查任务输出目录、文件清单、哈希和已记录的启动窗口或位置。人工确认、外部操作、内容正确性需另行核实。",
            "rollback":"只撤回助手生成且未变化的独立输出目录。先统一预检，再按逆序移到同级撤回区。"
                       "无法撤销外部应用、已存记忆和待办。撤回将暂停任务并清空余下计划。",
            "habits":"只在点击时统计最近 200 条任务中，至少两次在不同已完成任务使用的工具与枚举选项。"
                     "选定并确认才记录为快捷偏好，不保存原任务文本。",
            "templates":"保留工具顺序、选项、数字与前序引用。自由文本重新填写，每个输入和操作重新授权。",
            "takeover":"暂停保留队列。正在执行的步骤请先在原窗口停止，交接中断须先核对真实结果。"
                       "继续时只返回待确认界面，不重放上一步。",
        }[key])

    def operator(self):
        from ..operator_panel import OperatorPanel
        panel = OperatorPanel(self.w,self.service)
        panel.log("绑定后使用「示范一步」。" if self.key=="demonstrate" else "绑定后使用「查软件教程」。")

    def ask(self, title):
        return simpledialog.askstring(self.w.title(),title,parent=self.w)

    def read(self,kind):
        key = self.pick(kind,"local","选择本机记录")
        if key:
            return self.db.get(kind,"local",key)

    def save(self,kind,data,text):
        title = self.ask("给这条本机记录取名")
        if title and confirm(self.w,"核对后保存到本机",title+"\n"+text):
            self.db.add(kind,"local",title,data,confirmed=True)
            self.show("已保存 · "+title)

    def select_window(self,rows):
        n = select_one(self.w,"选择普通应用窗口",[f"{w.executable} · {title}" for w,title in rows])
        if n is not None:
            return rows[n]

    def launch(self):
        from ..assistant.machine import packaged,open_package
        from ..assistant.catalog import Context
        from ..windows_diagnostics import probe
        if not self.agree("读取开始菜单中的已安装包应用，手动选择要打开的程序？"):
            return

        def choose(apps):
            n = select_one(self.w,"选择工作空间需要的应用",[name for name,_ in apps])
            if n is not None and confirm(self.w,"仅启动选定的应用","\n".join(apps[n])):
                ctx = Context(self.data,reader=probe,window=apps[n],cancel=self.stop.is_set)
                self.run(lambda:open_package(ctx),lambda out:self.show(out.fact+"\n应用就绪后再恢复布局。"))
        self.run(lambda:packaged(probe),choose)

    def scene(self):
        if not self.agree("读取可用窗口标题和显示器，标题仅用于选择？"):
            return
        rows = environment.devices.windows()
        selected = []
        while rows and len(selected)<8:
            item = self.select_window(rows)
            if not item:
                return
            selected.append(item)
            rows = [row for row in rows if row[0].executable.casefold()!=item[0].executable.casefold()]
            if not rows or len(selected)==8 or not self.agree("继续选择窗口？选否预览当前组合。"):
                break
        data = environment.capture(selected)
        self.save("scene",data,str(data))

    def restore(self, data=None):
        if self.reverse and not self.agree("新的恢复将替换上次窗口撤回记录，继续？"):
            return
        data = data or self.read("scene")
        if not data or not self.agree("在本机匹配当前窗口与屏幕？"):
            return
        moves = environment.plan(data,self.select_window)
        text = "\n".join(f"{w.executable} · {name}  {old} → {new}" for (w,name),old,new in moves)
        if confirm(self.w,"核对窗口移动",text):
            self.reverse = []
            self.screens = data["screens"]
            environment.apply(moves,self.screens,self.reverse,confirmed=True)
            self.show(f"已移动并核对 {len(self.reverse)} 个窗口。")

    def revert(self):
        if not self.reverse:
            raise ValueError("本窗口没有待撤回的移动。")
        if self.agree(f"逆序恢复 {len(self.reverse)} 个窗口原位置？"):
            done = []
            try:
                environment.apply(self.reverse,self.screens,done,confirmed=True)
            finally:
                del self.reverse[:len(done)]
            self.show("已核对原位置。")

    def collect(self):
        if not self.agree("读取本机软件清单、系统状态、历史更新与负载，预览后另行决定是否保存？"):
            return
        self.current = None

        def done(value):
            self.current,notes = value
            self.show("\n".join([*(f"{g} · {len(v)} 项" for g,v in self.current.items()),*notes]))
        self.run(lambda:environment.collect(self.check),done)

    def save_state(self):
        if not self.current:
            raise ValueError("请先采集。")
        lines = [group+" · "+" ".join(item) for group,rows in self.current.items() for item in rows.values()]
        self.save("system",self.current,"\n".join(lines))

    def diff(self):
        old = self.read("system")
        if old:
            new = self.current or self.read("system")
            if new:
                self.show("\n".join(changes(old,new)))

    def center(self,session=None):
        center = TaskCenter(self.w,self.host)
        if session:
            center.load(session)
            center.render()

    def task(self):
        rows = self.journal.recent()
        n = select_one(self.w,"选择任务",[f"{at[:16]} · {STATES[state]} · {goal}" for _,at,state,goal in rows])
        if n is not None:
            return Session(self.journal,self.catalog,self.journal.load(rows[n][0]))

    def open(self):
        session = self.task()
        if session:
            self.center(session)

    def describe(self,steps):
        return "\n".join(f"{n}. {self.catalog.tools[r['tool']].title} · {r['args']}"+
                         (f" ← #{r['source']}" if r["source"] else "") for n,r in enumerate(steps,1))

    def start(self,goal,steps):
        if confirm(self.w,"只创建任务，仍需逐步授权",goal+"\n"+self.describe(steps)):
            session = Session.create(self.journal,self.catalog,goal)
            session.plan(steps,recipe=True)
            self.center(session)

    def compose(self):
        keyword = self.ask("检索关键词，作为本机任务参数保存")
        if keyword:
            self.catalog.require("word_bundle",{"keyword":keyword})
            self.start("整理压缩包中的资料，核对待办与记忆",workflows.recipe(keyword))

    def save_plan(self):
        session = self.task()
        if session:
            steps = workflows.outline(session)
            self.save("template",steps,self.describe(steps)+"\nNone 代表使用时填写。")

    def reuse(self,kind):
        steps = self.read(kind)
        if steps:
            def ask(title,key,spec):
                return self.ask(f"{title} · {key} · {spec}")
            plan = workflows.instantiate(self.catalog,steps,ask)
            goal = self.ask("这次要完成的目标")
            if goal:
                self.start(goal,plan)

    def suggest(self):
        if not self.agree("仅在本机统计已完成任务中的常用工具和枚举选项？"):
            return
        items = workflows.habits(self.journal,self.catalog)
        if not items:
            self.show("至少要有两次分属不同已完成任务的相同操作。")
            return
        n = select_one(self.w,"选择要记住的偏好",[f"{count} 次 · {self.describe([item])}" for item,count in items])
        if n is not None:
            steps = [items[n][0]]
            self.save("habit",steps,self.describe(steps))

    def verify(self,undo=False):
        session = self.task()
        if not session:
            return
        targets = [f"#{r['id']}  {r['receipt']['root']}" for r in session.s["results"]
                   if r["status"]=="ok" and r["receipt"].get("files")]
        windows = any(r["receipt"].get("window") for r in session.s["results"])
        notice = "将枚举可见普通窗口并核对身份或位置。\n" if windows else ""
        if (windows or targets) and not confirm(self.w,"允许只读复核这些任务输出",notice+"\n".join(targets)):
            return

        def done(result):
            text,ids = result
            self.show(text)
            if undo and len(ids)!=len(targets):
                self.show(text+"\n部分文件变化，整批未撤回。")
            elif undo and ids and confirm(self.w,"只逆序移走以下输出，暂停并清空剩余计划",
                                         text+"\n外部操作仍保留。\n"+"\n".join(reversed(targets))):
                self.run(lambda:workflows.rollback(session,ids,self.check,confirmed=True),self.show)
        self.run(lambda:workflows.evidence(session,self.check),done)

    def progress(self):
        session = self.task()
        if session:
            self.show(workflows.status(session))

    def pause(self):
        session = self.task()
        if session and confirm(self.w,"确认暂停并保留队列",workflows.status(session)):
            session.pause()
            self.show(workflows.status(session))

    def resume(self):
        session = self.task()
        if session and confirm(self.w,"核对已暂停任务",workflows.status(session)):
            note = self.ask("补充接管结果，可留空。记录进入任务历史，后续授权规划时模型可见。")
            if note is not None:
                workflows.resume(session,note)
                self.center(session)
