"""Interactive measurement, reproducible incident reports and development preflight."""
from datetime import datetime
from pathlib import Path

from ..assistant.outputs import inputs
from ..assistant.panel import confirm
from ..assistant.tasks import step
from ..companion.games import crash_logs
from ..desktop_forms import Form
from ..file_insights import MIB
from ..windows_diagnostics import probe
from .context import Desk
from . import telemetry as t


class Lab(Desk):
    def __init__(self,owner,host,key,goal):
        self.series = []
        self.evidence = []
        routes = dict(system_lab=[
            [("开始采样",self.collect),("保存采样",self.save),("历史趋势",self.history),("载入",self.load),
             ("删除采样",lambda:self.delete("samples","local")),("长帧对齐",self.frames)],
            [("日志分类",self.logs),("系统崩溃事件",self.crashes),("网络复查",self.network),
             ("故障复现报告",self.report),("前后变化",lambda:self.view("tracking")),
             ("项目环境",lambda:self.view("app_lab"))]],
            app_lab=[
            [("分析依赖",self.manifest),("环境检查计划",self.dev),("运行库与 PATH",lambda:self.view("runtimes")),
             ("配置筛选与迁移",self.prefs),("换机助手",lambda:self.view("portable"))],
            [("新建场景",self.mode),("应用场景",self.apply),("移除场景",lambda:self.delete("mode","local")),
             ("保存窗口布局",lambda:self.view("workspace")),("资源趋势",lambda:self.view("system_lab"))]])
        super().__init__(owner,host,key,goal,routes[key])
        self.show("采样经授权后开始，默认只保留在本窗口。手动保存后可以跨天对照。\n"
                  "长帧对齐需要同一场景的 CSV，列为 seconds,frame_ms。网络数据列为 rtt_ms，超时填 -1。\n"
                  "环境清单分析不执行依赖脚本。配置迁移只提取支持的编辑器选项。")

    def result(self,text):
        self.show(text)
        self.evidence = (self.evidence+[datetime.now().isoformat(timespec="seconds")+"\n"+text[:6000]])[-8:]

    def collect(self):
        value = self.ask("采样 2–180 秒，读取 CPU、内存、磁盘与网络计数、进程名称及占用。","10")
        if value:
            self.run(lambda:t.sample(int(value),self.check),self.received)

    def received(self,rows):
        self.series = rows
        self.result(t.describe(rows))

    def save(self):
        if not self.series:
            raise ValueError("请先采样。")
        name = self.ask("本机保存采样含应用名称，填写测试场景")
        if name:
            self.db.add("samples","local",name,self.series,confirmed=True)
            self.history()

    def history(self):
        lines = []
        for key,at,name in self.db.rows("samples","local")[:30]:
            rows = self.db.get("samples","local",key)
            lines.append(f"{at[:19]} UTC · {name}\n"+"\n".join(t.describe(rows).splitlines()[:6]))
        self.show("\n\n".join(lines) or "暂无采样记录。")

    def load(self):
        key = self.pick("samples","local","选择一轮采样")
        if key:
            self.received(self.db.get("samples","local",key))

    def one(self,ext,fn):
        ctx = self.files(ext)
        if ctx:
            self.run(lambda:fn(next(iter(inputs(ctx,ext,1,16*MIB).values()))),self.result)

    def frames(self):
        if not self.series:
            raise ValueError("请先采样或载入同场景的记录。")
        form = Form(self.w,"时间对齐",[("fps","目标帧率","120",1),
                    ("offset","帧采集起点相对资源起点的秒数，稍后开始填正数","0",1)]).result
        if form:
            self.one({".csv"},lambda data:t.correlate(data,self.series,float(form["offset"]),int(form["fps"])))

    def logs(self):
        ctx = self.files({".log",".crash",".txt"},True)
        if ctx:
            self.run(lambda:crash_logs(ctx),self.result)

    def crashes(self):
        target = self.ask("查看近 24 小时 Windows 应用崩溃事件，按应用名筛选，留空显示全部")
        if target is not None:
            def work():
                rows = [f"{r['time']} · {r['app']} · {r['module']} · {r['code']}" for r in probe("crash")
                        if target.casefold() in r["app"].casefold()]
                return "\n".join(rows[:100]) or "未检出匹配事件，不能排除未记录的退出。"
            self.run(work,self.result)

    def network(self):
        n = self.choose("选择检查方式",["分析已采集 RTT CSV","生成 DNS、HTTPS 和 ICMP 检查计划"])
        if n==0:
            self.one({".csv"},t.network_csv)
        elif n==1:
            self.view("compose").start("检查网络体验",[step("network")])

    def report(self):
        data = Form(self.w,"编辑报告，移除不需要的进程名或路径",[("issue","故障与版本","",2),
                  ("steps","复现步骤、预期与实际结果","",4),("details","本窗口最近八次结果，可删改",
                   "\n\n".join(self.evidence)[-16000:],10)]).result
        if data:
            text = "\n\n".join([data["issue"],data["steps"],data["details"],"观测相关性需单项复测确认。"])
            self.save_output("复现报告",text,lambda:{"incident.txt":text.encode()})

    def manifest(self):
        ctx = self.files({".txt",".toml",".json",".xml",".gradle",".kts"},True)
        if ctx:
            self.run(lambda:t.dependencies(inputs(ctx,maximum=10,limit=2*MIB)),self.result)

    def dev(self):
        self.view("compose").start("核对开发工具并准备 Python 隔离环境",[step("developer"),step("venv")])

    def prefs(self):
        ctx = self.files({".json"})
        if ctx:
            text = t.preferences(next(iter(inputs(ctx,{".json"},1,MIB).values())))
            self.save_output("可迁移的编辑器选项，仅生成副本",text,lambda:{"editor-settings.json":text.encode()})

    def mode(self):
        names = ["游戏","学习","办公","会议"]
        n = self.choose("选择场景",names)
        if n is None:
            return
        layouts = self.db.rows("scene","local")
        i = self.choose("窗口布局，取消则跳过",[r[2] for r in layouts]) if layouts else None
        actions = [["game_profile","audio"],["courses","archive_desk"],["calendar","mail"],["audio","meeting"]][n]
        note = self.ask("记录场景目标，例如刷新率、画质、音量。应用时需核对设置。",names[n])
        if note and confirm(self.w,"保存场景",note+"\n"+"、".join(actions)):
            self.db.add("mode","local",names[n]+" · "+note[:66],
                        dict(scene=layouts[i][0] if i is not None else None,actions=actions,note=note),confirmed=True)
            self.show("已保存。")

    def apply(self):
        key = self.pick("mode","local","选择场景")
        if not key:
            return
        mode = self.db.get("mode","local",key)
        if mode["scene"] and self.agree("预览并核对对应窗口布局？"):
            self.view("workspace").restore(self.db.get("scene","local",mode["scene"]))
        self.view("compose").start(mode["note"],[step(k) for k in mode["actions"]])


def open_panel(owner,host,key,goal):
    return Lab(owner,host,key,goal)
