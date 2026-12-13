"""Local activity and provenance derived only from task receipts or an explicit folder."""
from collections import Counter
from datetime import datetime, timedelta
import re
import time
from pathlib import Path

from ..companion.base import Center
from ..assistant.panel import select_one,confirm
from ..assistant.tasks import Journal
from ..disk_space import root_path
from ..file_insights import scan
from ..desktop_forms import Form
from tkinter import filedialog,simpledialog

KINDS = {"安装包":{".exe",".msi",".msix",".deb",".dmg",".apk"},
         "截图":{".png",".jpg",".jpeg",".webp"},"文档":{".docx",".pdf",".doc",".txt",".md"},
         "表格":{".xlsx",".csv",".xls"},"压缩包":{".zip",".rar",".7z"}}
SOURCES = ("本人确认","本机观测","待核对推测")


def period(query,now):
    midnight = now.replace(hour=0,minute=0,second=0,microsecond=0)
    for label,n in [("昨天",1),("前天",2),("今天",0)]:
        if label in query:
            day = midnight-timedelta(days=n)
            return day.timestamp(),(day+timedelta(days=1)).timestamp()
    days = 7 if "上周" in query or "本周" in query else 0
    if days:
        day = midnight-timedelta(days=now.weekday()+(days if "上周" in query else 0))
        return day.timestamp(),(day+timedelta(days=7)).timestamp()
    if "最近" in query or "刚才" in query or "近期" in query:
        return (now-timedelta(days=7)).timestamp(),now.timestamp()+1
    return 0,float("inf")


def search(root,query,check,now=None):
    root = root_path(root)
    errors,rows = [],[]
    start,end = period(query,now or datetime.now())
    exts = set().union(*(value for label,value in KINDS.items() if label in query))
    terms = re.findall(r"[「《“]([^」》”]+)[」》”]",query)
    if not terms:
        clean = re.sub("今天|昨天|前天|晚上|上午|下午|刚才|近期|最近|上周|本周|我|那个|帮忙|帮|写的|下载的?|找一下|查找|找|在哪[里儿]?|文件|那份|那张|的|[？?，。]|"+"|".join(KINDS)," ",query)
        terms = clean.split()
    for path,info in scan(root,errors):
        check()
        if not start<=info.st_mtime<end or exts and path.suffix.lower() not in exts:
            continue
        if all(word.casefold() in str(path.relative_to(root)).casefold() for word in terms):
            rows.append((info.st_mtime,str(path)))
    return sorted(rows,reverse=True)[:100],len(rows),errors


def activity(journal,query="",allowed=None):
    rows = []
    for key,stamp,state,title in journal.recent():
        if allowed is not None and key not in allowed:
            continue
        task = journal.load(key)
        for r in task["results"]:
            src = r["step"]["source"]
            path = r["receipt"].get("root","")
            label = f"{title} · #{r['id']} {r['tool']} · {r['status']}"
            if src:
                label += f" ← #{src} {task['results'][src-1]['tool']}"
            if path:
                label += " · "+path+" · "+", ".join(list(r["receipt"].get("files",{}))[:20])
            if query.casefold() in label.casefold():
                rows.append((r["at"],label))
    return sorted(rows,reverse=True)[:200]


def notes(db,project,*,history=False,now=None):
    now = time.time() if now is None else now
    for key,at,title in db.rows("project_note",project):
        data = db.get("project_note",project,key)
        stale = data["until"] and data["until"]<=now
        if history or not stale and data["source"]!=SOURCES[2]:
            yield key,title,data,"已过期" if stale else data["source"]


def edges(db,project):
    graph = Counter()
    for _,title,data,_ in notes(db,project):
        for tag in data["tags"]:
            graph[(tag,title)] += 1
    return graph


class Desk(Center):
    def __init__(self,owner,host,key,goal,rows):
        from . import TOOLS
        super().__init__(owner,host,TOOLS[key][0])
        self.goal = goal
        self.tasks = Journal(self.data/"assistant-tasks.sqlite3")
        for row in rows:
            self.bar()
            for label,fn in row:
                self.button(label,fn)

    def ask(self,prompt,initial=""):
        return simpledialog.askstring("智能工作台",prompt,parent=self.w,initialvalue=initial)

    def choose(self,title,choices):
        return select_one(self.w,title,choices)

    def view(self,key,goal=""):
        return self.host.open_task_panel(self.w,key,goal)


class Activity(Desk):
    def __init__(self,owner,host,key,goal):
        super().__init__(owner,host,key,goal,[
            [("指定目录查找",self.find),("来源与活动",self.timeline),
             ("正文检索",lambda:self.view("archive_desk")),("记忆版本",lambda:self.view("timeline"))],
            [("选择范围",self.scope),("添加线索",self.new),("关系与偏好",self.graph),
             ("含过期和推测",self.history),("删除线索",self.remove),("清理过期",self.purge)]])
        self.project = "个人"
        self.show("查找只读所选目录的名称与修改时间，最多显示 100 项。支持昨天、前天、上周、最近和「关键词」。\n"
                  "来源与活动仅来自助手任务，未记录其他软件行为。线索按范围隔离，默认个人，可使用项目名。")

    def find(self):
        q = self.ask("按修改时间查找，例如 昨天写的实验报告、最近的安装包",self.goal)
        if not q:
            return
        folder = filedialog.askdirectory(parent=self.w,mustexist=True)
        if folder:
            def done(result):
                rows,n,errors = result
                self.show(f"按修改时间匹配 {n} 项，跳过或受限 {len(errors)} 处，非实际下载时间。\n"+
                          "\n".join(f"{datetime.fromtimestamp(t):%Y-%m-%d %H:%M} · {path}" for t,path in rows))
            self.run(lambda:search(folder,q,self.check),done)

    def timeline(self):
        q = self.ask("筛选本机任务、工具或输出文件，留空列出全部")
        if q is not None:
            self.show("\n".join(f"{at[:16]} UTC · {line}" for at,line in activity(self.tasks,q)) or "暂无匹配记录")

    def scope(self):
        value = self.ask("仅切换本机线索范围，例如项目名或课程名",self.project)
        if value and value.strip():
            self.project = value.strip()[:80]
            self.graph()

    def new(self):
        data = Form(self.w,"保存到 "+self.project,[("title","主题","",1),("body","事实或使用偏好","",4),
            ("tags","关联人、课程、设备等，用空格分开","",1),("days","有效天数，0 长期","30",1)]).result
        if not data:
            return
        n = self.choose("选择依据",list(SOURCES))
        if n is None:
            return
        days = int(data["days"])
        if not 0<=days<=3650 or not data["body"].strip():
            raise ValueError("请填写内容，有效期 0–3650 天。")
        note = dict(body=data["body"][:4000],tags=list(dict.fromkeys(data["tags"].split()))[:20],
                    until=int(time.time())+86400*days if days else 0,source=SOURCES[n])
        if confirm(self.w,"以明文保存在本机 · "+self.project,str(note)):
            self.db.add("project_note",self.project,data["title"],note,confirmed=True)
            self.history()

    def graph(self):
        self.show(self.project+" · 有效关系\n"+"\n".join(f"{tag} → {name}" for tag,name in edges(self.db,self.project))+
                  "\n"+"\n".join(f"{label} · {title} · {d['body']}" for _,title,d,label in notes(self.db,self.project)))

    def history(self):
        self.show(self.project+"\n"+"\n".join(f"#{k} {title} · {label} · {d['source']} · {d['body']}"
                  for k,title,d,label in notes(self.db,self.project,history=True)))

    def remove(self):
        self.delete("project_note",self.project)

    def purge(self):
        ids = [k for k,_,_,label in notes(self.db,self.project,history=True) if label=="已过期"]
        if ids and self.agree(f"永久移除此范围内 {len(ids)} 条过期线索？"):
            for k in ids:
                self.db.remove("project_note",self.project,k)
        self.history()


def open_panel(owner,host,key,goal):
    return Activity(owner,host,key,goal)
