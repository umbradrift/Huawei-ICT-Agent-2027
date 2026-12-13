"""An on-demand agenda built from existing local records, without automatic execution."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..assistant.tasks import STATES
from ..companion.records import Records
from ..study.library import Library
from .projects import scope


@dataclass(frozen=True)
class Suggestion:
    priority: int
    label: str
    panel: str
    key: str = ""


def course_items(rows,now):
    for _,course,due,title,done in rows:
        if done:
            continue
        target = datetime.fromisoformat(due)
        date_only = len(due)==10
        if date_only:
            target += timedelta(days=1)
        if target>now+timedelta(days=7):
            continue
        if target<=now:
            status,priority = "已到期",0
        elif target<=now+timedelta(days=1):
            status,priority = "一天内",1
        else:
            status,priority = "一周内",5
        hint = "（仅日期，按当日结束估算）" if date_only else ""
        yield Suggestion(priority,f"{status} · {due}{hint} · {course} {title}","courses")


def overview(journal,rules,records,library,catalog,now=None):
    now = now or datetime.now()
    suggestions = list(course_items(library.tasks(),now))
    notices = rules.alerts(int(now.timestamp()))
    if notices:
        suggestions.append(Suggestion(1,f"收件箱 · {len(notices)} 条待处理提醒","agenda"))
    for rule in rules.rows():
        delay = rule["due"]-now.timestamp()
        if rule["kind"]=="time" and rule["enabled"] and 0<delay<=86400:
            when = datetime.fromtimestamp(rule["due"]).strftime("%m-%d %H:%M")
            suggestions.append(Suggestion(2,f"即将提醒 · {when} · {rule['label']}","agenda"))
    for key,_,name in records.rows("project","local"):
        rows = records.rows("milestone",scope(key))
        if not rows:
            continue
        k,stamp,_ = rows[0]
        age = int((now.timestamp()-datetime.fromisoformat(stamp).timestamp())//86400)
        point = records.get("milestone",scope(key),k)
        if age>=3 and point["next"].strip():
            suggestions.append(Suggestion(6,f"{age} 天未更新进度 · {name} · {point['next'][:100]}","projects",name))
    summary = [Counter(),Counter()]
    failures = Counter()
    for key,stamp,state,title in journal.recent():
        days = (now.timestamp()-datetime.fromisoformat(stamp).timestamp())/86400
        if 0<=days<14:
            window = summary[int(days>=7)]
            window["total"] += 1
            window["done"] += int(state=="done")
            if days<7:
                task = journal.load(key)
                failures.update({r["tool"] for r in task["results"] if r["status"] in ("failed","missing")})
                window["calls"] += task.get("decisions",0)
        if state in ("verify","running","ask","paused","review"):
            priority = 2 if state in ("verify","running") else 4
            suggestions.append(Suggestion(priority,STATES[state]+" · "+title,"task",key))
    for key,count in failures.most_common(3):
        if count>=2 and key in catalog.tools:
            suggestions.append(Suggestion(3,f"{catalog.tools[key].title} · 近七天 {count} 个任务曾失败或缺少证据，建议复查","acceptance"))
    def line(c):
        return f"已完成 {c['done']}/{c['total']} · 规划请求 {c['calls']} 次"
    report = f"按最近 200 条任务的最后更新时间统计\n近 7 天 {line(summary[0])}\n此前 7 天 {line(summary[1])}"
    return report,sorted(suggestions,key=lambda s:s.priority)


def show(dash):
    from tkinter import messagebox
    from ..assistant.panel import TaskCenter,select_one
    from ..assistant.tasks import Session
    report,items = overview(dash.journal,dash.rules,Records(dash.data/"companion.sqlite3"),
                            Library(dash.data/"study.sqlite3"),dash.catalog)
    if not items:
        messagebox.showinfo("今日简报",report+"\n暂无待处理建议。",parent=dash.root)
        return
    i = select_one(dash.root,"今日简报 · 选择一项查看",["查看近两周任务统计"]+
                   [" ".join(item.label.split()) for item in items])
    if i is None:
        return
    if i==0:
        messagebox.showinfo("任务统计",report,parent=dash.root)
        return
    item = items[i-1]
    if item.panel=="task":
        panel = TaskCenter(dash.root,dash.host)
        panel.load(Session(dash.journal,dash.catalog,dash.journal.load(item.key)))
        panel.render()
    else:
        dash.host.open_task_panel(dash.root,item.panel,item.key)
