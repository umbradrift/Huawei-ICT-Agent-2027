"""User-managed browser collections, document library and portable work sessions."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
from tkinter import filedialog, simpledialog
from urllib.parse import urlsplit

from ..assistant.panel import TaskCenter,select_one,confirm
from ..assistant.tasks import Session,Journal,step
from ..assistant.builtin import build
from ..assistant.outputs import inputs
from ..browser_task import BrowserScope
from ..companion.base import Center
from ..desktop_forms import Form,chat_endpoint
from ..disk_space import root_path
from ..file_agent import _checked_path,_identity
from ..file_insights import MIB
from ..study import communication,office
from ..study.library import Library,deadlines
from . import bridge,TOOLS
from .rules import Rules,ACTIONS


class Hub(Center):
    def __init__(self,owner,host,key,goal):
        super().__init__(owner,host,TOOLS[key][0])
        self.bar()
        self.pages = []
        self.tabs = []
        self.body = ""
        self.plan = Journal(self.data/"assistant-tasks.sqlite3")
        controls = {
            "webdesk":[("添加标签",self.add_url),("关闭标签",self.remove_url),("读取全部",self.fetch),
                       ("查看摘录",self.inspect_tab),("表单预填",self.form),("导出摘录",self.export),
                       ("网页交互",lambda:host.open_task_panel(self.w,"browser",goal))],
            "archive_desk":[("添加目录索引",self.index),("跨目录搜索",self.search),("文档版本差异",self.compare),
                            ("索引管理",lambda:host.open_task_panel(self.w,"materials","")),
                            ("分类下载",lambda:host.open_task_panel(self.w,"queue",""))],
            "calendar":[("添加日程",self.event),("日历",self.calendar),("提醒",self.remind),("导出 ICS",self.export_calendar),
                        ("删除日程",lambda:self.delete("event","local")),("导入消息",self.message),
                        ("提取日期",self.dates),("起草答复",self.reply)],
            "portable":[("旧机准备",self.pack),("新机接收",self.unpack),("迁移进度",self.progress),
                        ("导出手机页",self.mobile),("导入任务单",self.receive),("导出回执",self.result)],
            "checkpoint":[("保存工作现场",self.checkpoint),("恢复工作现场",self.resume),
                          ("删除记录",lambda:self.delete("checkpoint","local")),
                          ("窗口布局",lambda:host.open_task_panel(self.w,"workspace",""))],
        }
        for name,fn in controls[key]:
            self.button(name,fn)
        self.show({
            "webdesk":"每次最多 8 个公开 HTTPS 标签。读取后的快照只在此窗口留存。表单仅生成本地对照表。网页交互使用独立会话。",
            "archive_desk":"多目录文档与可选 OCR 索引保存在本机课程库。分类下载沿用队列，文件保留 .download 后缀。",
            "calendar":"本地日历可导入授权粘贴的通知、聊天或邮件片段，核对时间后添加日程。答复只生成草稿。",
            "portable":"旧机导出软件清单并备份文档与选定配置，新机逐项核对与恢复副本。手机页和 JSON 通过你选择的文件传输方式交换，不开放远程执行。",
            "checkpoint":"保存现有任务编号、文件位置、公开网址和工作空间引用。恢复时分别确认，文件只定位到资源管理器。"
        }[key])

    def choose(self,rows,title):
        i = select_one(self.w,title,[str(r) for r in rows])
        return rows[i] if i is not None else None

    def add_url(self):
        url = simpledialog.askstring("添加标签","公开 HTTPS 地址，不含私人查询或令牌",parent=self.w)
        if url:
            BrowserScope(url)
            if len(self.tabs)>=8 or url in self.tabs or urlsplit(url).query:
                raise ValueError("标签已存在、含查询参数或已达到 8 个。")
            self.tabs.append(url)
            self.show("\n".join(self.tabs))

    def remove_url(self):
        url = self.choose(self.tabs,"关闭标签并清除已读快照")
        if url:
            self.tabs.remove(url)
            self.pages = []
            self.show("\n".join(self.tabs))

    def fetch(self):
        if self.tabs and confirm(self.w,"临时浏览器访问这些网站并读取首屏文字与控件，站点可互相加载资源",
                                 "\n".join(self.tabs)):
            self.pages = []
            def done(pages):
                self.pages = pages
                self.show(self.summary())
            self.run(lambda:bridge.pages(self.tabs,self.check),done)

    def summary(self):
        return "\n\n".join(p["title"]+"\n"+p["url"]+"\n"+p["text"] for p in self.pages)

    def tab(self):
        n = select_one(self.w,"选择已读快照",[p["title"]+" "+p["url"] for p in self.pages])
        if n is not None:
            return self.pages[n]

    def inspect_tab(self):
        page = self.tab()
        if page:
            self.show(page["url"]+"\n"+page["text"])

    def form(self):
        page = self.tab()
        if not page:
            return
        names = "\n".join(f"{n} = " for n,_ in page["fields"])
        data = Form(self.w,"核对可见字段，不输入密码、验证码、证件或支付信息",
                    [("source","可粘贴已有的 字段 = 值，每行一项",names,10)]).result
        if data:
            values = {}
            for line in data["source"].splitlines():
                name,sep,value = line.partition("=")
                if sep:
                    values[re.sub(r"[\s*：:]","",name.casefold())] = value.strip()
            self.show("本地预填 · 未提交\n"+bridge.fill(page["fields"],values))

    def export(self):
        if self.pages:
            self.save_output("保存摘录","\n".join(p["url"] for p in self.pages),
                             lambda:{"web-notes.txt":self.summary().encode()})

    def index(self):
        roots = []
        for _ in range(5):
            path = filedialog.askdirectory(parent=self.w,mustexist=True,title="选择目录，取消结束选择")
            if not path:
                break
            roots.append(path)
            if not self.agree("继续选择其他目录？"):
                break
        if not roots:
            return
        n = select_one(self.w,"索引内容",["仅文档","文档与中英文图片 OCR","文档与英文图片 OCR"])
        if n is not None and confirm(self.w,"本机长期保存正文与路径，可从资料库删除","\n".join(roots)):
            lib = Library(self.data/"study.sqlite3")
            self.run(lambda:bridge.index(lib,roots,["","chi_sim+eng","eng"][n],self.check),self.show)

    def search(self):
        q = simpledialog.askstring("在资料与历史任务中搜索","关键词",parent=self.w)
        if not q:
            return
        def work():
            docs = Library(self.data/"study.sqlite3").search(q)
            tasks = [f"{at[:16]} · {title}" for _,at,_,title in self.plan.recent() if q.casefold() in title.casefold()]
            return "\n\n".join([*(f"{r[3]} · {r[4]}\n{r[5]}" for r in docs[:60]),*tasks]) or "没有匹配记录。"
        self.run(work,self.show)

    def compare(self):
        ctx = self.files(office.DOCS,True)
        if ctx:
            self.run(lambda:bridge.versions(ctx),self.show)

    def event(self,title="",date=""):
        data = Form(self.w,"添加本地日程",[
            ("kind","类型","课程",1),("title","标题",title[:160],1),
            ("date","本地时间 YYYY-MM-DD HH:MM",date or datetime.now().strftime("%Y-%m-%d %H:%M"),1),
            ("minutes","持续分钟","45",1)]).result
        if not data or not data["kind"].isprintable() or not 1<=len(data["kind"])<=20:
            return
        item = bridge.event(data["title"],data["date"],int(data["minutes"]),data["kind"])
        if confirm(self.w,"保存此日程",str(data)):
            self.db.add("event","local",item["title"],item,confirmed=True)
            self.calendar()

    def events(self):
        return sorted([self.db.get("event","local",n) for n,_,_ in self.db.rows("event","local")],
                      key=lambda r:r["start"])

    def calendar(self):
        lines,latest = [],""
        for r in self.events():
            lines.append(("时间重叠 · " if r["start"]<latest else "")+
                         f"{r['start']} — {r['end']} · {r['kind']} · {r['title']}")
            latest = max(latest,r["end"])
        self.show("\n".join(lines) or "没有记录。")

    def remind(self):
        items = self.events()
        n = select_one(self.w,"选择需要提前 15 分钟提醒的日程",[r["start"]+" · "+r["title"] for r in items])
        if n is not None:
            item = items[n]
            when = int(datetime.fromisoformat(item["start"]).timestamp())-900
            if self.agree("创建独立提醒？删除日程时请在提醒中心单独移除。"):
                Rules(self.data/"agenda.sqlite3").add("time","",item["title"],ACTIONS[0],when,confirmed=True)
                self.show("已加入提醒中心。")

    def export_calendar(self):
        items = self.events()
        if items:
            self.save_output("全部日程",f"{len(items)} 条本地时间记录",lambda:{"agenda.ics":bridge.ical(items)})

    def message(self):
        data = Form(self.w,"本机整理", [("message","粘贴授权消息，删除敏感信息","",10)]).result
        if data:
            self.body = data["message"]
            self.show(communication.digest(self.body))

    def dates(self):
        suggestions = list(deadlines(self.body))
        i = select_one(self.w,"核对日期与年份",[f"{d} · {t}" for d,t,_ in suggestions])
        if i is not None:
            d,t,_ = suggestions[i]
            self.event(t,d+" 09:00" if len(d)==10 else d)

    def reply(self):
        data = Form(self.w,"起草消息，不发送给联系人",[("excerpt","允许发给模型的片段",self.body[:1000],5),
                                                      ("intent","回复意图","",2)]).result
        if data:
            endpoint = chat_endpoint()
            if confirm(self.w,"发送给 "+endpoint.base,"\n".join(data.values())):
                self.run(lambda:communication.suggest_reply(endpoint,**data),self.show)

    def make(self,goal,steps=None):
        if confirm(self.w,"创建任务，具体操作另行审批",goal+"\n"+str(steps or "")):
            session = Session.create(self.plan,build(),goal)
            if steps:
                session.plan(steps)
            self.open_session(session)

    def open_session(self,session):
        center = TaskCenter(self.w,self.host)
        center.load(session)
        center.render()

    def pack(self):
        self.make("换机 · 旧机导出清单与备份",[step("migration"),step("backup"),step("saves")])

    def unpack(self):
        self.make("换机 · 新机核对清单与恢复文档和配置副本",
                  [step("compare_inventory"),step("restore"),step("restore")])

    def progress(self):
        lines = []
        for key,_,_,title in self.plan.recent():
            if title.startswith("换机 · "):
                state = self.plan.load(key)
                lines.append(title+" · "+state["state"]+"\n"+"\n".join(
                    f"{r['tool']} · {r['status']} · {r['receipt'].get('root','')}" for r in state["results"]))
        self.show("\n\n".join(lines) or "还没有换机任务。")

    def mobile(self):
        self.save_output("生成离线手机页","在手机浏览器打开 HTML 后填目标，传回 JSON。",
                         lambda:{"mobile.html":bridge.PHONE.encode()})

    def receive(self):
        ctx = self.files({".json"})
        if not ctx:
            return
        data = bridge.card(next(iter(inputs(ctx,{".json"},1,16384).values())))
        if not confirm(self.w,"外部目标不含授权，核对后仅创建本机任务",data["id"]+"\n"+data["goal"]):
            return
        scope = data["id"]
        if self.db.rows("mobile",scope):
            raise ValueError("已导入过该编号。")
        session = Session.create(self.plan,build(),data["goal"])
        self.db.add("mobile",scope,"任务关联",session.s["id"],confirmed=True)
        session.change("mobile",mobile=scope)
        self.open_session(session)

    def result(self):
        rows = [self.plan.load(k) for k,_,_,_ in self.plan.recent()]
        rows = [s for s in rows if s.get("mobile")]
        i = select_one(self.w,"选择随行任务",[r["goal"] for r in rows])
        if i is None:
            return
        s = rows[i]
        lines = [s["state"],s["answer"],*[r["tool"]+" · "+r["status"] for r in s["results"]]]
        data = Form(self.w,"回执预览", [("summary","删去不希望带出的内容","\n".join(lines),7)]).result
        if data and 0<len(data["summary"])<=8000:
            packet = dict(version="ICT-result1",id=s["mobile"],summary=data["summary"])
            self.save_output("导出回执",data["summary"],lambda:{"response.json":json.dumps(packet,ensure_ascii=False).encode()})

    def checkpoint(self):
        rows = self.plan.recent()
        n = select_one(self.w,"选择关联任务",[r[3] for r in rows])
        if n is None:
            return
        paths = filedialog.askopenfilenames(parent=self.w,title="可选工作文件，恢复时仅定位")
        if len(paths)>12:
            raise ValueError("一次最多 12 份文件。")
        data = Form(self.w,"工作现场",[("title","名称",rows[n][3],1),
                                  ("urls","公开 HTTPS 地址，每行一个，不含查询或令牌","",4)]).result
        if not data:
            return
        urls = data["urls"].splitlines()
        if len(urls)>8:
            raise ValueError("最多八个网页。")
        for url in urls:
            BrowserScope(url)
            if urlsplit(url).query:
                raise ValueError("不能保存查询参数。")
        files = {p:list(_identity(_checked_path(root_path(Path(p).parent),Path(p)))) for p in paths}
        scenes = self.db.rows("scene","local")
        layout = select_one(self.w,"可选窗口布局，取消跳过",[r[2] for r in scenes]) if scenes else None
        point = dict(task=rows[n][0],files=files,urls=urls,scene=scenes[layout][0] if layout is not None else None)
        if confirm(self.w,"保存工作现场",str(point)):
            self.db.add("checkpoint","local",data["title"],point,confirmed=True)

    def resume(self,n=None):
        if n is None:
            n = self.pick("checkpoint","local","选择工作现场")
        if not n:
            return
        point = self.db.get("checkpoint","local",n)
        task = Session(self.plan,build(),self.plan.load(point["task"]))
        if not confirm(self.w,"恢复预览，已有操作不会重放",task.s["goal"]+"\n"+str(point)):
            return
        self.open_session(task)
        if point["urls"] and self.agree("打开公开网页工作台并核对读取？"):
            web = Hub(self.w,self.host,"webdesk","")
            web.tabs = point["urls"]
            web.fetch()
        for name,stamp in point["files"].items():
            path = Path(name)
            if not path.is_absolute() or not self.agree("在资源管理器定位？\n"+name):
                continue
            if list(_identity(_checked_path(root_path(path.parent),path)))!=stamp:
                self.show("文件已变化，跳过 · "+name)
                continue
            subprocess.Popen([str(Path(os.environ["SystemRoot"])/"explorer.exe"),"/select,",name],shell=False)
        if point.get("scene") and self.agree("预览原窗口布局？"):
            panel = self.host.open_task_panel(self.w,"workspace","")
            panel.restore(self.db.get("scene","local",point["scene"]))


def open_panel(owner,host,key,goal):
    return Hub(owner,host,key,goal)
