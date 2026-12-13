"""Workspaces store references, never copies of memory, task bodies or desktop authority."""
from contextlib import closing
import sqlite3

from ..assistant.panel import TaskCenter,confirm
from ..assistant.tasks import Session,STATES
from ..assistant.builtin import build
from ..desktop_forms import Form
from ..memory_history import entries
from .context import Desk,notes,activity


def rank(projects,query):
    def weight(pair):
        name,tags = pair
        hits = [w for w in [name,*tags] if len(w)>1 and w.casefold() in query.casefold()]
        return sum(map(len,hits))
    return sorted([(weight(p),i) for i,p in enumerate(projects) if weight(p)],reverse=True)


def scope(key):
    return "workspace-"+str(key)


def drop(db,key):
    with closing(sqlite3.connect(db.path)) as conn,conn:
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("DELETE FROM companion WHERE kind='project' AND scope='local' AND id=?",(key,))
        conn.execute("DELETE FROM companion WHERE kind IN ('binding','project_note','milestone') AND scope=?",
                     (scope(key),))


class Projects(Desk):
    def __init__(self,owner,host,key,goal):
        super().__init__(owner,host,key,goal,[
            [("新项目",self.create),("切换项目",self.pick_project),("项目概况",self.overview),
             ("记进度",self.progress),("项目线索",self.clues),("移除项目",self.delete_project)],
            [("新任务",self.new_task),("关联任务",lambda:self.link("task")),
             ("关联记忆",lambda:self.link("memory")),("关联现场",lambda:self.link("checkpoint")),
             ("移除关联",self.unlink),("恢复",self.resume),("项目活动",self.timeline)]])
        self.key = None
        self.show("新建项目，关联历史任务和有效记忆。先在「恢复工作现场」保存文件、网页和窗口布局，再关联现场。")
        if self.db.rows("project","local"):
            self.pick_project()

    def select(self,key):
        info = self.db.get("project","local",key)
        self.key,self.project,self.name,self.tags = key,scope(key),info["title"],info["tags"]
        self.w.title("智能工作空间 · "+self.name)
        self.overview()

    def ready(self):
        if not self.key:
            raise ValueError("请先选择项目。")
        self.db.get("project","local",self.key)

    def pick_project(self):
        items = self.db.rows("project","local")
        pairs = [(name,self.db.get("project","local",k)["tags"]) for k,_,name in items]
        scores = {i:score for score,i in rank(pairs,self.goal)}
        order = sorted(range(len(items)),key=lambda i:-scores.get(i,0))
        n = self.choose("选择项目，名称或标签命中优先",
                        [("匹配 · " if i in scores else "")+items[i][2] for i in order])
        if n is not None:
            self.select(items[order[n]][0])

    def create(self):
        data = Form(self.w,"创建本地项目",[("title","名称","",1),("tags","匹配词，用空格分开","",1)]).result
        if not data:
            return
        name = data["title"].strip()
        if any(r[2].casefold()==name.casefold() for r in self.db.rows("project","local")):
            raise ValueError("项目名称已存在。")
        self.select(self.db.add("project","local",name,dict(title=name,tags=data["tags"].split()[:16]),confirmed=True))

    def attached(self):
        self.ready()
        return [(i,self.db.get("binding",self.project,i)) for i,_,_ in self.db.rows("binding",self.project)]

    def candidates(self,kind):
        if kind=="memory":
            return [(r["id"],r["title"]) for r in entries(self.service.memory_path)]
        if kind=="task":
            return [(k,name) for k,_,_,name in self.tasks.recent()]
        return [(k,name) for k,_,name in self.db.rows("checkpoint","local")]

    def link(self,kind):
        self.ready()
        choices = self.candidates(kind)
        existing = [r for _,r in self.attached()]
        choices = [(key,title) for key,title in choices if dict(kind=kind,key=key) not in existing]
        def match(row):
            return bool(rank([(self.name,self.tags)],row[1]))
        choices.sort(key=lambda row:not match(row))
        i = self.choose("关联到 "+self.name,[("推荐 · " if match(row) else "")+row[1] for row in choices])
        if i is not None:
            self.bind(kind,choices[i][0])

    def bind(self,kind,key):
        self.db.add("binding",self.project,kind+" #"+str(key),dict(kind=kind,key=key),confirmed=True)
        self.overview()

    def overview(self):
        rows = self.attached()
        lines = [self.name+" · "+" ".join(self.tags)]
        memory = {r["id"]:r for r in entries(self.service.memory_path)} if any(
                  r["kind"]=="memory" for _,r in rows) else {}
        scenes = dict(self.candidates("checkpoint"))
        for i,r in rows:
            k = r["key"]
            if r["kind"]=="task":
                try:
                    s = self.tasks.load(k)
                    title = STATES[s["state"]]+" · "+s["goal"][:120]+f" · 结果 {len(s['results'])} · 待办 {len(s['queue'])}"
                except ValueError:
                    title = "任务已移除"
            elif r["kind"]=="memory":
                title = memory[k]["title"]+" · "+memory[k]["detail"][:300] if k in memory else "记忆失效"
            else:
                title = scenes.get(k,"现场已移除")
            lines.append(f"#{i} {r['kind']} · {title}")
        lines.append("\n近期进度")
        for i,at,_ in self.db.rows("milestone",self.project)[:10]:
            point = self.db.get("milestone",self.project,i)
            lines.append(f"{at[:16]} UTC · {point['done']} → {point['next']}")
        lines.extend(f"{label} · {title} · {data['body']}" for _,title,data,label in notes(self.db,self.project))
        self.show("\n".join(lines))

    def progress(self):
        self.ready()
        data = Form(self.w,"本机进度记录",[("done","结果与决策","",4),("next","下次继续","",3)]).result
        if data and any(data.values()):
            self.db.add("milestone",self.project,"进度",data,confirmed=True)
            self.overview()

    def clues(self):
        self.ready()
        panel = self.view("project_search")
        panel.project = self.project
        panel.graph()

    def new_task(self):
        self.ready()
        latest = self.db.rows("milestone",self.project)
        goal = self.db.get("milestone",self.project,latest[0][0])["next"] if latest else ""
        value = self.ask("创建项目任务，核对后再用于规划",goal)
        if value:
            active = [(title,data["body"]) for _,title,data,_ in notes(self.db,self.project)
                      if data["source"]=="本人确认"]
            note = None
            if active and self.agree("从已确认的项目线索中选一条作为本次任务偏好？"):
                i = self.choose("选择一条偏好，取消跳过",[t for t,_ in active])
                if i is not None:
                    note = self.ask("核对偏好，作为用户补充保存在任务中，联网规划前会预览。",active[i][1][:600])
                    if note and (not note.strip() or len(note)>600):
                        raise ValueError("补充限 600 字。")
            task = Session.create(self.tasks,build(),value)
            if note:
                task.note(note)
            self.bind("task",task.s["id"])
            self.open(task)

    def open(self,task):
        panel = TaskCenter(self.w,self.host)
        panel.load(task)
        panel.render()

    def resume(self):
        choices = [(i,r) for i,r in self.attached() if r["kind"]!="memory"]
        i = self.choose("恢复项目内容",[f"#{k} · {r['kind']}" for k,r in choices])
        if i is None:
            return
        item = choices[i][1]
        if item["kind"]=="task":
            self.open(Session(self.tasks,build(),self.tasks.load(item["key"])))
        else:
            self.view("checkpoint").resume(item["key"])

    def timeline(self):
        keys = {item["key"] for _,item in self.attached() if item["kind"]=="task"}
        self.show("\n".join(at[:16]+" UTC · "+label for at,label in activity(self.tasks,allowed=keys)) or "暂无任务活动。")

    def unlink(self):
        self.ready()
        self.delete("binding",self.project)
        self.overview()

    def delete_project(self):
        self.ready()
        if confirm(self.w,"永久移除本机项目、关联、进度及项目线索",self.name+"\n保留原始任务、记忆、工作现场和文件。"):
            drop(self.db,self.key)
            self.key = None
            self.w.title("智能工作空间")
            self.show("项目已移除。")


def open_panel(owner,host,key,goal):
    return Projects(owner,host,key,goal)
