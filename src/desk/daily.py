"""On-demand clipboard and selected-material workflows. All writes go to new directories."""
from datetime import date
from pathlib import Path

from ..assistant.documents import PICTURES
from ..assistant.outputs import inputs
from ..desktop_forms import Form
from ..file_insights import MIB
from ..study.pdf import recognize
from .context import Desk
from . import materials as m


class Daily(Desk):
    def __init__(self,owner,host,key,goal):
        self.parts = []
        groups = {
            "submit_pack":[("从通知生成检查表",self.pack),("选文件打包",lambda:self.pack(True))],
            "daily_lab":[("批量改名副本",self.rename),("图片比较",self.photos),("格式与编码",self.encoding),
                         ("扫描件增强",self.scan),("按体积压缩",self.compress),("打印检查",self.printing)],
            "clip_lab":[("添加剪贴板文字",self.clip),("截图识别",self.read_image),("去重拼接",self.join),
                        ("识别列",lambda:self.join(True)),("复制结果",self.copy),("清空",self.clear)]}
        others = [(name,lambda k=k:self.view(k)) for k,name in
                  [("submit_pack","材料打包"),("daily_lab","文件加工"),("clip_lab","剪贴板"),
                   ("translate","翻译"),("pdf","PDF 处理"),("batch","批量转换")] if k!=key]
        super().__init__(owner,host,key,goal,[groups[key],others])
        self.show("只处理主动选择的文件或文字，输出到独立副本。剪贴板最多保留本窗口最近 20 项。\n"
                  "提交前请核对原始通知，检查表按文件名和类型检查，无法判断内容是否符合要求。")

    def pack(self,direct=False):
        text = self.goal
        if not direct:
            data = Form(self.w,"提取提交要求",[("text","粘贴通知，核对后可修改",text,6)]).result
            if not data:
                return
            text = data["text"]
        items,limit = m.requirements(text)
        form = Form(self.w,"核对材料清单",[("need","必需类别或文件名片段，空格分开",items,2),
                 ("name","压缩包名称（如学号姓名）","提交材料",1),("size","上限 MiB",limit,1)]).result
        if not form:
            return
        self.show("待检查 · "+form["need"]+"\n"+form["name"]+" · 上限 "+form["size"]+" MiB")
        ctx = self.files((),True)
        if not ctx:
            return
        def done(result):
            name,data = next(iter(result.items()))
            detail = "\n".join(ctx.inputs)+f"\n{name} · {len(data)/MIB:.3f} MiB"
            self.show("清单初检通过\n"+detail)
            self.save_output("提交材料",detail,lambda:result)
        self.run(lambda:m.pack(inputs(ctx),form["need"],form["name"],form["size"]),done)

    def rename(self):
        ctx = self.files((),True)
        if not ctx:
            return
        rule = self.ask("可用 {序号} {原名} {标题} {日期}，日期取今天，标题尝试读取文档首行。","{日期}-{序号}-{原名}")
        if rule:
            def preview(files):
                detail = "\n".join(f"{Path(src).name} → {name}" for src,name in zip(ctx.inputs,files))
                self.save_output("改名副本",detail,lambda:files)
            self.run(lambda:m.rename(inputs(ctx),rule,date.today().isoformat()),preview)

    def photos(self):
        ctx = self.files(PICTURES,True)
        if ctx:
            self.run(lambda:m.photo_report(inputs(ctx,PICTURES,40),self.check),self.show)

    def encoding(self):
        ctx = self.files(())
        if not ctx:
            return
        name,data = next(iter(inputs(ctx,maximum=1,limit=4*MIB).items()))
        choices = [None,"gb18030","utf-8-sig","utf-16"]
        n = self.choose("检测文件头，或选择原始文本编码",["自动识别",*choices[1:]])
        if n is not None:
            info,files = m.diagnose(name,data,choices[n])
            self.show(info)
            if files:
                self.save_output("转 UTF-8 文本",info,lambda:files)

    def language(self):
        languages = ["chi_sim+eng","eng"]
        n = self.choose("本机 Tesseract 语言",languages)
        return languages[n] if n is not None else None

    def scan(self):
        types = set(PICTURES)|{".pdf"}
        ctx = self.files(types)
        if not ctx:
            return
        turn = self.choose("逆时针旋转角度",["0","90","180","270"])
        if turn is None:
            return
        lang = self.language()
        if lang:
            self.save_output("增强与 OCR 可检索 PDF",ctx.inputs[0]+" · 将重新渲染，原有表单等不会保留。",
                             lambda:m.enhance(next(iter(inputs(ctx,types,1,30*MIB).values())),turn*90,lang,self.check))

    def compress(self):
        types = set(PICTURES)|m.VIDEO|{".pdf"}
        ctx = self.files(types)
        if ctx:
            kb = self.ask("目标大小 KiB，图片转 JPEG、视频转 MP4、PDF 尝试无损压缩","500")
            if kb:
                ctx.cancel = self.stop.is_set
                def work():
                    name,data = next(iter(inputs(ctx,types,1).items()))
                    return m.compress(ctx,name,data,int(kb))
                self.save_output("压缩副本",f"{ctx.inputs[0]} → ≤ {kb} KiB\n图片不保留透明度，视频仅取首路画面及音频，PDF 重写可能影响签名。",work)

    def printing(self):
        ctx = self.files({".pdf"})
        if ctx:
            pages = self.ask("页码，例如 1,3-5。留空全部。仅预检，不发送到打印机。")
            if pages is not None:
                self.run(lambda:m.printing(next(iter(inputs(ctx,{".pdf"},1,32*MIB).values())),pages),self.show)

    def add_text(self,value):
        if value.strip():
            self.parts = (self.parts+[value[:24000]])[-20:]
            self.join()

    def read_image(self):
        ctx = self.files(PICTURES)
        if ctx:
            lang = self.language()
            if lang:
                self.run(lambda:recognize(next(iter(inputs(ctx,PICTURES,1,20*MIB).values())),lang),self.add_text)

    def clip(self):
        if self.agree("本次读取系统剪贴板文本，确认不含凭据等敏感信息？"):
            self.add_text(self.w.clipboard_get())

    def join(self,table=False):
        self.show(m.tidy(self.parts,table))

    def copy(self):
        if self.parts and self.agree("用当前显示结果覆盖系统剪贴板？"):
            self.w.clipboard_clear()
            self.w.clipboard_append(self.text.get("1.0","end-1c"))

    def clear(self):
        self.parts.clear()
        self.show("已清空本窗口。")


def open_panel(owner,host,key,goal):
    return Daily(owner,host,key,goal)
