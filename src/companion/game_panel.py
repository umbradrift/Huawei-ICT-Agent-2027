"""Game-scoped analyses. No process injection, private APIs or background capture."""
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from ..assistant.outputs import inputs
from ..assistant.panel import confirm, select_one
from ..assistant.transfer import SAVE, CONFIG, snapshot
from ..desktop_forms import Form
from ..file_insights import MIB
from ..game_online import TOPICS
from ..screenshot_assistant import Endpoint
from ..windows_diagnostics import probe
from . import GAMES, games, news, replay, transfer
from .base import Center


class GamePanel(Center):
    def __init__(self, parent, host, key):
        super().__init__(parent,host,GAMES[key][0])
        self.key = key
        self.game = host.catalog.games.get(host.game_id)
        self.label = ttk.Button(self.line, command=lambda: self.call(self.choose))
        self.label.pack(side="left",padx=6)
        self.display_game()
        self.bar()
        actions = {
            "game_read": [("扫描配置",self.scan),("保存档案",self.save_profile)],
            "game_fit": [("硬件与目标匹配",self.fit),("实测与试调",self.tune)],
            "game_crash": [("分析本机日志",self.logs),("对比近期更新",self.compare),
                           ("系统事件","diagnose"),("检查运行库","install"),("检查 MOD",self.mods)],
            "game_move": [("先备份存档",self.backup),("预览迁移副本",self.move)],
            "game_patch": [("扫描当前目录",self.scan),("保存档案",self.save_profile),
                           ("与历史比较",self.compare),("检查公告","game_news")],
            "game_net": [("授权网络采样",self.network),("导入延迟 CSV",self.pings)],
            "game_clip": [("扫描录像",self.video),("按候选剪辑",self.cut),("手选时间剪辑",self.manual_cut)],
            "game_stats": [("导入比赛 CSV",self.stats),("录像时间线",self.video),("公开赛事资料","game_news")],
            "game_news": [("检查时效",self.age),("查询增量",self.update),("来源记录",self.sources)],
            "game_profile": [("扫描配置",self.scan),("保存档案",self.save_profile),("历史",self.history),
                             ("比较",self.compare),("试调记录",self.trials),("移除档案",self.remove)],
        }
        for label, fn in actions[key]:
            self.button(label,fn if callable(fn) else lambda target=fn:host.open_task_panel(self.w,target,""))
        self.latest_net = ""
        self.show({
            "game_fit":"输入实际分辨率与目标帧率，结合本机硬件和可选的同场景实测值给出试调建议。",
            "game_move":"迁移前关闭游戏及启动器。先备份存档，再复制整个选定目录并核对哈希。请在启动器中完成接管。",
            "game_crash":"只统计指定日志的规则命中和行号。另可与历史配置及系统事件交叉核对。",
            "game_net":"可读取公共站点样本，或导入带 rtt_ms 列的游戏延迟记录。超时写 -1。",
            "game_clip":"本机 FFmpeg 每秒采样两帧，按画面变化推荐候选。切镜、菜单也可能被选中，请复核后剪辑。",
            "game_stats":"CSV 每行一局，result 列填 win、loss、draw 或胜负平，可选 map 和 score 列。录像时间线仅表示画面变化。",
            "game_news":"按游戏检查补丁、活动与赛事的查阅时间。经授权检索后，仅追加经审核、有来源且内容变化的条目。",
        }.get(key,"选择游戏和授权目录，自动识别常用画质文件和 MOD 候选。输入版本与目标帧率后保存，更新前后选择相同目录。"))

        if self.key=="game_news" and self.game:
            self.age()

    def display_game(self):
        self.profile = self.video_state = None
        self.label.configure(text="选择游戏 · "+(self.game.name if self.game else "未选择"))

    def choose(self):
        rows = list(self.host.catalog.games.values())
        i = select_one(self.w,"选择游戏",[g.name for g in rows])
        if i is not None:
            self.game = rows[i]
            self.display_game()
            self.latest_net = ""
            self.show("已切换游戏，请重新采集。")
            if self.key=="game_news":
                self.age()

    def gid(self):
        if not self.game:
            raise ValueError("请先选择游戏。")
        return self.game.game_id

    def scan(self):
        self.gid()
        root = filedialog.askdirectory(parent=self.w,mustexist=True,title="选择游戏配置或实例目录")
        if not root:
            return
        fields = Form(self.w,"记录本次环境",[("version","版本标识","未知",1),
                                            ("fps","目标帧率","120",1)]).result
        if not fields:
            return
        fps = int(fields["fps"])
        if not 10<=fps<=1000 or not 1<=len(fields["version"])<=60:
            raise ValueError("请核对版本及 10–1000 的目标帧率。")
        self.profile = None

        def done(result):
            self.profile = dict(result,version=fields["version"],fps=fps)
            self.show(games.profile_text(self.profile))
        self.run(lambda:games.inspect_folder(root,self.check),done)

    def save_profile(self):
        gid = self.gid()
        if not self.profile:
            raise ValueError("请先扫描当前目录。")
        if confirm(self.w,"确认在本机保存版本、配置与 MOD 相对名称",games.profile_text(self.profile)):
            key = self.db.add("profile",gid,self.profile["version"],self.profile,confirmed=True)
            self.show(f"已保存 {self.game.name} 档案 #{key}。")

    def previous(self):
        gid = self.gid()
        key = self.pick("profile",gid,"选择游戏档案")
        if key:
            return self.db.get("profile",gid,key)

    def history(self):
        old = self.previous()
        if old:
            self.show(games.profile_text(old))

    def compare(self):
        old = self.previous()
        if old:
            new = self.profile or self.previous()
            if new:
                self.show(games.compare(old,new))

    def remove(self):
        self.delete("profile",self.gid())

    def trials(self):
        self.show(games.trials(self.data/"performance.sqlite3",self.gid()))

    def tune(self):
        if self.gid()!=self.host.capture_group or not self.host.window:
            raise ValueError("请先在主窗口绑定同一款游戏。")
        self.host.open_task_panel(self.w,"tune","")

    def fit(self):
        fields = Form(self.w,"同一场景下的显示与负载",[
            ("width","宽","1920",1),("height","高","1080",1),("target","目标 FPS","120",1),
            ("actual","实测 FPS（可空）","",1),("cpu","CPU 占用百分比（可空）","",1),
            ("gpu","GPU 占用百分比（可空）","",1)]).result
        if fields:
            args = {k:int(v) if k in ("width","height","target") else float(v) if v else None
                    for k,v in fields.items()}
            self.run(lambda:games.fit(probe("hardware")[0],**args),self.show)

    def logs(self):
        ctx = self.files({".log",".txt",".crash"},True)
        if ctx:
            self.run(lambda:games.crash_logs(ctx),self.show)

    def mods(self):
        from ..mod_quick_panel import QuickPanel
        QuickPanel(self.w,self.service,game=self.gid())

    def backup(self):
        ctx = self.files(SAVE|CONFIG,True)
        if not ctx:
            return
        ctx.destination = filedialog.askdirectory(parent=self.w,mustexist=True)
        if ctx.destination and confirm(self.w,"备份选定存档", "\n".join(ctx.inputs)+"\n→ "+ctx.destination):
            from uuid import uuid4
            ctx.token = uuid4().hex
            self.run(lambda:snapshot(ctx,"save"),lambda out:self.show(out.fact+"\n"+out.local))

    def move(self):
        source = filedialog.askdirectory(parent=self.w,title="游戏安装目录",mustexist=True)
        dest = source and filedialog.askdirectory(parent=self.w,title="新副本的存放位置",mustexist=True)
        if dest:
            def review(plan):
                if confirm(self.w,"迁移范围预览",plan.describe()):
                    self.run(lambda:transfer.copy_game(plan,self.check,confirmed=True),self.show)
            self.run(lambda:transfer.prepare(source,dest,self.check),review)

    def network(self):
        if not self.agree("向 www.microsoft.com 发送九次 ICMP 回显并读取全机流量计数？不发送游戏内容。"):
            return

        def done(text):
            self.show(text+("\n\n上次采样\n"+self.latest_net if self.latest_net else ""))
            self.latest_net = text
        self.run(lambda:games.sample_network(probe,self.check),done)

    def pings(self):
        ctx = self.files({".csv"})
        if ctx:
            def work():
                import csv
                from io import StringIO
                from ..file_insights import extract
                raw, = inputs(ctx,{".csv"},1,MIB).values()
                times = [int(row["rtt_ms"]) for row in csv.DictReader(StringIO(extract(raw,".csv")))]
                if not 2<=len(times)<=10000 or any(not -1<=v<=5000 for v in times):
                    raise ValueError("请提供 2–10000 个 -1 至 5000 的整数。")
                return games.network(times,None,None)
            self.run(work,self.show)

    def stats(self):
        ctx = self.files({".csv"})
        if ctx:
            self.run(lambda:replay.matches(next(iter(inputs(ctx,{".csv"},1,4*MIB).values()))),self.show)

    def video(self):
        ctx = self.files(replay.VIDEO)
        if not ctx:
            return
        path = Path(ctx.inputs[0])
        stamp = replay.identity(path)
        offset = simpledialog.askinteger("本机录像分析","起点秒数，每次最多分析 30 分钟",initialvalue=0,
                                         minvalue=0,maxvalue=86399,parent=self.w)
        if offset is None:
            return
        self.video_state = None

        def done(choices):
            self.video_state = (path,stamp,choices)
            self.show("变化明显的时刻，供复盘筛选\n"+("\n".join(f"{t:.1f} 秒 · 变化 {v:.1f}" for t,v in choices)
                      or "未发现明显切换，可手选时间。"))
        self.run(lambda:replay.highlights(replay.render(path,stamp,offset,1800,self.check),offset),done)

    def manual_cut(self):
        ctx = self.files(replay.VIDEO)
        if ctx:
            path = Path(ctx.inputs[0])
            self.export_clip(path,replay.identity(path),0)

    def cut(self):
        if not self.video_state:
            raise ValueError("请先扫描录像。")
        path,stamp,choices = self.video_state
        i = select_one(self.w,"选择片段中心",[f"{t:.1f} 秒 · 变化 {v}" for t,v in choices])
        if i is not None:
            self.export_clip(path,stamp,max(0,int(choices[i][0])-6))

    def export_clip(self,path,stamp,start):
        data = Form(self.w,"核对剪辑范围",[("start","开始秒数",str(start),1),("length","持续秒数 1–120","12",1)]).result
        if not data:
            return
        start,seconds = int(data["start"]),int(data["length"])
        labels = ["精彩候选","失误复盘","战术配合","其他"]
        i = select_one(self.w,"选择分类",labels)
        if i is not None:
            name = f"{labels[i]}/clip-{start}.mp4"
            self.save_output("剪辑录像",f"{path}\n{start} 秒起，最长 {seconds} 秒，包含原声。{name}",
                             lambda:{name:replay.render(path,stamp,start,seconds,self.check,clip=True)})

    def age(self):
        self.show("本机检查记录 · 点击查询增量并授权后才联网。\n"+"\n".join(f"{TOPICS[t]} · {state} · {last} · {days} 天复查"
                            for t,state,last,days in news.due(self.db,self.gid())))

    def sources(self):
        gid = self.gid()
        self.show("\n\n".join(TOPICS[t]+"\n"+"\n".join(news.newest(self.db,gid,t).get("sources",{}))
                              for t,_,_,_ in news.due(self.db,gid)))

    def update(self):
        gid = self.gid()
        chat = self.host.chat
        topics = news.due(self.db,gid)
        i = select_one(self.w,"复查主题",[TOPICS[t]+" · "+state for t,state,_,_ in topics])
        if i is None:
            return
        topic = topics[i][0]
        sources = [r for r in chat.source_catalog.entries(gid,chat.manuals) if r.mode=="search"]
        j = select_one(self.w,"选择已登记来源",[s.name+" "+s.url for s in sources])
        if j is None:
            return
        audit = Endpoint.configured("ICT_SEARCH_AUDIT")
        api = news.online(chat,audit)
        src = sources[j]
        if not self.agree(f"用 Brave 搜索 {self.game.name} · {TOPICS[topic]} · {src.url}，"
                          f"将摘要交给 {audit.base} 审核？"):
            return

        def done(result):
            added,_ = news.delta(self.db,gid,topic,result)
            text = "\n\n".join(f"{r['url']}\n{r['title']}\n{r['excerpt']}" for r in added)
            if confirm(self.w,"确认维护本地游戏手册",text or "未发现新内容，仅更新检查时间。"):
                n = news.commit(self.db,chat.manuals,gid,topic,result,confirmed=True)
                self.show(f"追加 {n} 条公开来源记录，已更新查询时间。")
        self.run(lambda:api.lookup(self.game,dict(topic=topic,source_ids=[src.id])),done)
