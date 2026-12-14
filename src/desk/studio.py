"""Interactive workflow drafts, reusable corrections and local measurements."""
from tempfile import TemporaryDirectory
from pathlib import Path
from tkinter import simpledialog

from ..assistant.builtin import build
from ..assistant.catalog import MODES
from ..assistant.panel import confirm,TaskCenter
from ..assistant.tasks import step,Session,Journal
from ..companion.workflows import instantiate,outline
from . import flows,control,patterns
from .context import Desk


class Studio(Desk):
    def __init__(self,owner,host,key,goal):
        self.catalog = build()
        self.items = []
        self.rule = {}
        self.route = "default"
        self.parent_id = None
        self.simple = True
        self.anchor = None
        super().__init__(owner,host,key,goal,[
            [("描述目标",self.generate),("加入工具",self.add),("删除节点",self.remove),("引用输入",self.source),
             ("重复检查",self.repeat),("条件",self.condition),("规划服务",self.provider)],
            [("从任务学习",self.learn),("保存修订",self.save),("套用修订",self.reuse),
             ("移除修订",lambda:self.delete("flow","local")),("创建待审任务",self.start)],
            [("发现重复流程",self.discover),("追加修订",self.combine),("版本对比",self.compare),
             ("模拟回放",self.simulate),("退回上一版",self.rollback)],
            [("简明 / 专业",self.toggle),("示范操作",lambda:self.view("demonstrate")),
             ("学习软件",lambda:self.view("learn_app")),("评测",self.evaluate),
             ("离线演练",self.rehearse),("使用统计",self.stats)]])
        self.w.geometry("960x720")
        self.text.configure(height=9)
        self.list.configure(height=12)
        self.list.pack(fill="both",expand=True,padx=10,pady=4)
        self.list.bind("<ButtonPress-1>",self.down)
        self.list.bind("<ButtonRelease-1>",self.up)
        self.status.set("拖动步骤改变次序。依赖冲突会阻止移动，创建任务后还须逐步确认。")
        self.render()

    def render(self):
        self.list.delete(0,"end")
        for n,item in enumerate(self.items,1):
            t = self.catalog.tools[item["tool"]]
            dep = f" ← #{item['source']}" if item["source"] else ""
            extra = "" if self.simple else f" · {t.key} · {item['args']}"
            self.list.insert("end",f"{n:02d}  {t.title}  ·  {MODES[t.mode]}{dep}{extra}")
        rule = self.rule
        condition = ("完整查找无结果" if rule.get("when")=="empty" else "失败或缺少证据")
        self.show("目标 · "+(self.goal or "请先描述目标，或直接添加工具")+
                  "\n规划 · "+flows.ROUTES[self.route]+
                  ("\n"+condition+" → 停止后续步骤，申请 "+self.catalog.tools[rule["tool"]].title if rule else "")+
                  "\n模板只保留工具、选项、数量和引用。套用时重新填写文字及选择文件。")

    def index(self):
        selection = self.list.curselection()
        if not selection:
            raise ValueError("先选择一个节点。")
        return selection[0]

    def down(self,event):
        self.anchor = self.list.nearest(event.y) if self.items else None

    def up(self,event):
        if self.anchor is not None:
            a,b = self.anchor,self.list.nearest(event.y)
            self.anchor = None
            if a!=b:
                order = list(range(len(self.items)))
                order.insert(b,order.pop(a))
                self.call(lambda:self.reorder(order))

    def reorder(self,order):
        items = flows.edit(self.items,order)
        if items:
            flows.verify(self.catalog,items,self.goal or "自定义计划")
        self.items = items
        self.render()

    def generate(self):
        value = self.ask("描述目标和限制，会替换当前草稿",self.goal)
        if not value:
            return
        with TemporaryDirectory() as temp:
            session = Session.create(Journal(Path(temp)/"draft.db"),self.catalog,value)
            self.items = flows.propose(session)
        self.parent_id = None
        self.goal,self.rule = value,{}
        self.render()
        if not self.items:
            self.show("未匹配具体步骤。可以加入工具，或创建空白任务再请求规划。")

    def add(self):
        q = self.ask("搜索工具")
        if q is None:
            return
        rows = self.catalog.search(q,all_cards=True)["cards"]
        i = self.choose("添加一个节点",[r["name"] for r in rows])
        if i is None:
            return
        t = self.catalog.tools[rows[i]["id"]]
        args = {}
        for k,spec in t.args.items():
            if isinstance(spec,tuple):
                choice = self.choose(k,list(spec))
                if choice is None:
                    return
                args[k] = spec[choice]
            elif isinstance(spec,list):
                number = simpledialog.askinteger(t.title,k,minvalue=spec[0],maxvalue=spec[1],parent=self.w)
                if number is None:
                    return
                args[k] = number
            else:
                args[k] = None
        if len(self.items)>=40:
            raise ValueError("最多 40 个节点。")
        self.items.append(step(t.key,args))
        self.render()

    def remove(self):
        order = list(range(len(self.items)))
        order.pop(self.index())
        self.reorder(order)

    def source(self):
        i = self.index()
        opts = ["独立输入"]+[self.catalog.tools[r["tool"]].title for r in self.items[:i]]
        n = self.choose("从哪个节点接收文件？",opts)
        if n is not None:
            updated = self.items.copy()
            updated[i] = dict(updated[i],source=n)
            flows.verify(self.catalog,updated,self.goal or "自定义流程")
            self.items = updated
            self.render()

    def repeat(self):
        i = self.index()
        n = self.choose("将此独立检查展开，每次仍需批准",["共两次","共三次","共四次"])
        if n is not None:
            self.items = flows.repeat(self.catalog,self.items,i,n+2)
            self.render()

    def condition(self):
        n = self.choose("本流程的单次替代分支",["清除","查找为空","步骤失败或缺证据"])
        if n is None:
            return
        if n:
            choices = [t for t in self.catalog.tools.values() if t.mode in ("read","panel") and not t.args]
            i = self.choose("停止原队列，改为申请",[t.title for t in choices])
            if i is None:
                return
            self.rule = dict(when="empty" if n==1 else "error",tool=choices[i].key)
        else:
            self.rule = {}
        self.render()

    def provider(self):
        n = self.choose("本任务规划服务，专项工具仍需单独确认联网",list(flows.ROUTES.values()))
        if n is not None:
            self.route = list(flows.ROUTES)[n]
            self.render()

    def learn(self):
        rows = self.tasks.recent()
        n = self.choose("从成功记录或待审队列提取步骤",[r[3] for r in rows])
        if n is not None:
            task = Session(self.tasks,self.catalog,self.tasks.load(rows[n][0]))
            self.parent_id = None
            self.items = outline(task)
            self.goal,self.rule = "",{}
            self.render()

    def draft(self):
        return dict(items=flows.generic(self.catalog,self.items),rule=self.rule,route=self.route,
                    parent=self.parent_id)

    def discover(self):
        choices = patterns.ranked_history(self.tasks,self.catalog)
        if not choices:
            return self.show("尚未在至少两项已完成任务中找到相同的连续成功步骤。")
        n = self.choose("仅提取结构，替换草稿",[f"{label} · {hits}/{total} 次成功 · "+" → ".join(
            self.catalog.tools[p["tool"]].title for p in items) for label,hits,total,items in choices])
        if n is not None:
            self.parent_id = None
            self.items,self.goal,self.rule,self.route = choices[n][3],"",{},"default"
            self.render()

    def revision(self):
        rows = self.db.rows("flow","local")
        if not rows:
            raise ValueError("请先保存一个修订。")
        n = self.choose("选择修订",[f"#{k} · {t}" for k,_,t in rows])
        if n is not None:
            return self.db.get("flow","local",rows[n][0])

    def compare(self):
        old = self.revision()
        if old:
            self.show(patterns.compare(self.catalog,old,self.draft()))

    def combine(self):
        old = self.revision()
        if not old:
            return
        if old["rule"] or self.rule:
            raise ValueError("请先去掉条件分支，避免组合后改变分支范围。")
        items = patterns.combine(self.catalog,self.items,old["items"],self.goal)
        if confirm(self.w,"仅追加步骤，沿用当前规划服务。新增首步独立选取输入。",self.view_steps(items)):
            self.items = items
            self.render()

    def simulate(self):
        self.show(patterns.dry_run(self.catalog,self.draft(),self.goal))

    def save(self):
        items = flows.generic(self.catalog,self.items)
        flows.verify(self.catalog,items,self.goal or "自定义流程")
        name = self.ask("修订名称，建议用下次会提到的关键词，如 整理桌面")
        if name and confirm(self.w,"保存在本机，复用时重新核对",str(items)+"\n"+str(self.rule)):
            self.parent_id = self.db.add("flow","local",name,self.draft(),confirmed=True)

    def rollback(self):
        if not self.parent_id:
            raise ValueError("请先套用一个有源修订的流程。")
        current = self.db.get("flow","local",self.parent_id)
        parent = current.get("parent")
        if not parent or parent==self.parent_id:
            raise ValueError("没有可用的上一版。")
        prior = self.db.get("flow","local",parent)
        draft = patterns.portable(self.catalog,prior)
        preview = patterns.compare(self.catalog,self.draft(),draft)
        report = patterns.dry_run(self.catalog,draft,self.goal)
        if confirm(self.w,"载入上版到草稿，放弃未保存的改动。保留已存版本，规划服务重置为默认。",
                   preview+"\n"+report):
            self.parent_id = parent
            self.items,self.rule,self.route = draft["items"],draft["rule"],draft["route"]
            self.render()

    def reuse(self):
        rows = self.db.rows("flow","local")
        rows.sort(key=lambda r:r[2] not in self.goal)
        n = self.choose("选择修订，已匹配名称优先",[f"#{r[0]} · {r[2]}" for r in rows])
        if n is not None:
            data = self.db.get("flow","local",rows[n][0])
            flows.verify(self.catalog,data["items"],self.goal or "自定义流程")
            self.parent_id = rows[n][0]
            draft = patterns.portable(self.catalog,data)
            self.items,self.rule,self.route = draft["items"],draft["rule"],draft["route"]
            self.render()
            if data.get("parent"):
                self.show(f"已载入 #{self.parent_id}，源修订 #{data['parent']}。可编辑后另存或模拟回放。")

    def start(self):
        goal = self.ask("核对本次目标，已生成的节点也请重新检查",self.goal)
        if not goal:
            return
        def ask(title,key,hint):
            return self.ask(title+" · "+hint)
        items = instantiate(self.catalog,self.items,ask)
        if items:
            flows.verify(self.catalog,items,goal)
        detail = goal+"\n"+flows.ROUTES[self.route]+"\n"+str(self.rule)+"\n"+self.view_steps(items)
        if not confirm(self.w,"仅创建本地任务，后续另行批准",detail):
            return
        task = Session.create(self.tasks,self.catalog,goal)
        if items:
            task.plan(items,recipe=True)
        rule = flows.branch(task,self.rule["when"],self.rule["tool"]) if self.rule and items else {}
        task.change("studio",route=self.route,branch=rule)
        center = TaskCenter(self.w,self.host)
        center.load(task)
        center.render()

    def view_steps(self,items):
        return "\n".join(f"#{n} {self.catalog.tools[p['tool']].title} · {p['args']} · 来源 {p['source']}"
                         for n,p in enumerate(items,1))

    def toggle(self):
        self.simple = not self.simple
        self.render()

    def evaluate(self):
        self.run(lambda:flows.benchmark(self.catalog),self.show)

    def rehearse(self):
        from . import rehearsal
        if confirm(self.w, "运行离线演练",
                   "在临时目录生成样本、备份和恢复副本，结束后清理。使用脚本模拟规划，不访问账号或联网。"):
            self.run(lambda: rehearsal.run(self.stop.is_set), lambda report: self.show(rehearsal.render(report)))

    def stats(self):
        from ..memory_history import entries
        rows = entries(self.service.memory_path)
        count = sum(row["ratings"] for row in rows)
        hits = sum(row["wins"] for row in rows)
        saved = sum(row["saved"] for row in rows)
        memory = (f"有效记忆中获正向评价 {hits}/{count} · 相对基线少用 {saved} 次规划请求"
                  if count else "暂无已评价的有效记忆。")
        self.show(control.metrics(self.tasks)+"\n\n"+memory+"\n人工评价不能代表检索召回率。")


def open_panel(owner,host,key,goal):
    return Studio(owner,host,key,goal)
