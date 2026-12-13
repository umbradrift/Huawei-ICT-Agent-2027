"""Interactive authorities for the ten office tools. No file selection or I/O at launch."""
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, simpledialog, ttk
from uuid import uuid4

from ..assistant.catalog import Context
from ..assistant.documents import PICTURES
from ..assistant.outputs import LIMIT, inputs, publish, withdraw
from ..assistant.panel import confirm, select_one
from ..desktop_forms import Form, chat_endpoint
from ..everyday.panels import Panel
from ..file_insights import MIB
from . import TOOLS, batch, communication as comm, office, pdf
from .library import Library, deadlines

GUIDES = {
    "word": "选择 DOCX 或纯文本。调整正文和一至三级标题，保留原件。纯文本以 #、##、### 加空格标记标题。"
            "可选加目录和页码。打开副本后请在 Word 更新目录域并检查分页。",
    "excel": "选择 XLSX 或 CSV，首行作为字段名。去首尾空白和空行，可选整行去重。"
             "输出所选表的数据副本和数值统计公式、均值图表。含公式的源表请先另存为值，原格式不迁移。",
    "slides": "选择文本、Office 或有文本层的 PDF。按标题分组，每页列出至多四句摘录，全文放入备注。"
              "也可以从已有 PPTX 提取讲稿。",
    "pdf": "支持最多 200 页。页码留空表示全部，或输入 3,1,5-7。压缩只处理内容流和重复对象。"
           "检索使用文字层，OCR 在本机用 Tesseract 逐页识别，最多 20 页。输出新副本，签名、表单和书签可能丢失。",
    "batch": "一次选择同一目标格式的文件，最多 20 份、合计 128 MiB。转 TXT 或 DOCX 以正文为主。"
             "支持静态图转 PNG、JPEG、WEBP，音视频转 MP3，视频转 MP4。媒体转换需 FFmpeg。",
    "materials": "只索引主动选择的资料。保存本机正文快照，可按空格分隔多个词检索。"
                 "源文件修改后重新导入，删除快照不会删除原件。",
    "courses": "以课程名分组导入资料，选中文档后提取待核对的日期。按本机时间登记，可修改日期、手工添加、完成或撤销。",
    "meeting": "默认麦克风只在授权后录音，最长一小时。请取得参会者同意。停止后另存 WAV。"
               "转写使用本地 faster-whisper 模型，也可直接导入文字纪要。摘要为原文摘录，请核实行动项。",
    "mail": "从本机导入 EML，选中一封查看分类、摘要和可导出的附件。"
            "请核实发件人和附件来源。回复仅另存 EML 草稿，请在邮件客户端确认后发送。",
    "translate": "划词后复制，再按「读取所选复制文本」。也可粘贴、选文档或导入截图。"
                 "截图先在本机 OCR，只发送核对后的文字给所选模型。每次最多 24000 字。",
}


class StudyPanel(Panel):
    def __init__(self, parent, service, key):
        super().__init__(parent, service, TOOLS[key][0])
        self.key = key
        self.publish_callback = None
        self.receipts = []
        self.view = ""
        self.source = ""
        self.show(GUIDES[key])
        if key not in {"mail", "courses", "materials"}:
            self.list.pack_forget()
        else:
            self.list.configure(height=7)
        if key in {"word", "excel", "slides", "pdf", "batch"}:
            self.office_controls()
        elif key in {"materials", "courses"}:
            self.library_controls()
        elif key == "meeting":
            self.button("授权录音", self.record)
            self.button("本机转写录音", self.transcribe)
            self.button("从文字整理", self.minutes)
        elif key == "mail":
            self.button("导入邮件", self.mail)
            self.button("导出所选附件", self.attachments)
            self.button("写回复草稿", self.reply)
            self.button("模型辅助起草", self.draft)
        elif key == "translate":
            self.button("读取所选复制文本", self.clip)
            self.button("粘贴或修改", self.edit)
            self.button("导入文档或截图", self.translation_file)
            self.button("核对并翻译", self.translate)
        self.bar()
        self.button("撤回上次输出", self.undo)
        self.button("使用说明", lambda: self.show(GUIDES[key]))
        ttk.Button(self.line, text="停止处理或录音", command=self.stop.set).pack(side="right")
        self.status.set("只读取主动选择的资料。生成文件会保存在独立的新目录。")

    def combo(self, label, choices):
        ttk.Label(self.line, text=label).pack(side="left", padx=4)
        box = ttk.Combobox(self.line, state="readonly", values=list(choices), width=12)
        box.current(0)
        box.pack(side="left")
        return box

    def entry(self, label, width=20):
        ttk.Label(self.line, text=label).pack(side="left", padx=4)
        field = ttk.Entry(self.line, width=width)
        field.pack(side="left", padx=3)
        return field

    def flag(self, label):
        value = tk.BooleanVar(self.w, True)
        ttk.Checkbutton(self.line, text=label, variable=value).pack(side="left", padx=5)
        return value

    def context(self, allowed, many=False):
        chooser = filedialog.askopenfilenames if many else filedialog.askopenfilename
        paths = chooser(parent=self.w, title="选择本次允许读取的文件",
                        filetypes=[("支持的文件", " ".join("*"+s for s in sorted(allowed)))])
        if paths:
            return Context(self.data, inputs=tuple(paths) if many else (paths,), cancel=self.stop.is_set)

    def save(self, title, work, ctx=None, preview=""):
        folder = filedialog.askdirectory(parent=self.w, title="选择新副本的存放目录", mustexist=True)
        if not folder:
            return
        ctx = ctx or Context(self.data, cancel=self.stop.is_set)
        ctx.destination, ctx.token = folder, uuid4().hex
        details = "\n".join(map(str, ctx.inputs)) + "\n" + preview
        if not confirm(self.w, "确认生成新副本", f"{title}\n输出位置  {folder}/ICT-{ctx.token}\n{details}"):
            return

        def create():
            files = work()
            ctx.check()
            return publish(ctx, files, title), files

        def done(result):
            output, files = result
            if output.status == "ok":
                self.receipts.append(output.receipt)
                if self.publish_callback:
                    self.publish_callback(output)
            sample = next((v.decode("utf-8")[:16000] for k, v in files.items()
                           if k.endswith(".txt") and self.key not in ("batch", "mail")), "")
            self.show(output.fact+"\n"+output.local+"\n\n"+sample)
        self.run(create, done)

    def undo(self):
        if not self.receipts:
            raise ValueError("当前窗口尚无可撤回的输出。")
        receipt = self.receipts[-1]
        root = Path(receipt["root"])
        target = root.with_name("ICT-withdrawn-"+root.name[4:])
        if self.agree(f"核验内容后移至撤回区？不会删除文件。\n{root}\n→ {target}"):
            def done(path):
                self.receipts.pop()
                self.show("已撤回至 "+path)
            self.run(lambda: withdraw(receipt, target), done)

    def office_controls(self):
        if self.key in ("word", "slides"):
            self.style = self.combo("模板", office.STYLES)
        if self.key == "word":
            self.toc = self.flag("添加目录")
            self.numbers = self.flag("添加页码")
            self.button("选择并排版", self.word)
        elif self.key == "excel":
            self.sheet = self.entry("工作表名（空取当前表）")
            self.dedup = self.flag("去除重复行")
            self.button("选择并分析", self.excel)
        elif self.key == "slides":
            self.title = self.entry("演示标题", 26)
            self.button("从资料制作", self.deck)
            self.button("统一字体", self.restyle)
            self.button("提取讲稿", self.notes)
        elif self.key == "pdf":
            self.mode = self.combo("操作", ["提取重排", "拆分", "压缩", "检索", "OCR"])
            self.pages = self.entry("页码", 14)
            self.query = self.entry("检索词", 12)
            self.lang = self.combo("OCR", ["chi_sim+eng", "eng", "chi_sim"])
            self.button("选择 PDF", self.pdf)
        else:
            self.target = self.combo("目标格式", batch.TARGETS)
            self.button("选择并转换", self.convert)

    def one(self, title, allowed, transform):
        ctx = self.context(allowed)
        if ctx:
            def work():
                (name, data), = inputs(ctx, allowed, maximum=1, limit=32*MIB).items()
                return transform(name, data)
            self.save(title, work, ctx)

    def word(self):
        style, toc, numbers = self.style.get(), self.toc.get(), self.numbers.get()
        self.one("Word 排版 · "+style, {".docx", ".md", ".txt"},
                 lambda name, data: {"formatted.docx": office.word(name, data, style, toc, numbers)})

    def excel(self):
        sheet, dedup = self.sheet.get(), self.dedup.get()
        self.one("导出表格和统计", {".csv", ".xlsx"},
                 lambda name, data: {"analysis.xlsx": office.clean_table(name, data, sheet, dedup)})

    def deck(self):
        title, style = self.title.get().strip(), self.style.get()
        if not title:
            raise ValueError("请先填写演示标题。")
        ctx = self.context(office.DOCS, True)
        if ctx:
            self.save("制作演示 · "+title, lambda: {"slides.pptx": office.deck(
                inputs(ctx, office.DOCS, 10, 32*MIB), title, style)}, ctx)

    def restyle(self):
        style = self.style.get()
        self.one("统一幻灯片文本框字体和标题色 · "+style, {".pptx"},
                 lambda _, data: {"styled.pptx": office.restyle(data, style)})

    def notes(self):
        self.one("提取讲稿", {".pptx"}, lambda _, data: {"notes.txt": office.notes(data).encode()})

    def pdf(self):
        mode, pages, query, lang = self.mode.get(), self.pages.get(), self.query.get(), self.lang.get()
        def work(_, data):
            return pdf.process(data, mode, pages, query, lang, self.check)
        self.one(f"PDF {mode} · {pages or '全部页'}", {".pdf"}, work)

    def check(self):
        if self.stop.is_set():
            raise InterruptedError("已停止。")

    def convert(self):
        target = self.target.get()
        allowed = batch.TARGETS[target]
        ctx = self.context(allowed, True)
        if ctx:
            self.save("批量转换到 "+target, lambda: batch.convert(ctx, inputs(ctx, allowed, 20, LIMIT), target), ctx)

    def library_controls(self):
        self.library = Library(self.data/"study.sqlite3")
        self.group = self.entry("课程或分组", 14)
        self.query = self.entry("关键词")
        self.button("导入资料", self.index)
        self.button("检索或列出", self.search)
        self.button("展开快照", self.expand)
        self.button("移除索引", self.remove)
        if self.key == "courses":
            self.bar()
            self.button("提取截止日期", self.due)
            self.button("添加待办", self.add_task)
            self.button("全部待办", self.tasks)
            self.button("完成或重开", lambda: self.change(False))
            self.button("删除事项", lambda: self.change(True))

    def index(self):
        group = self.group.get().strip() or "未分类"
        ctx = self.context(office.DOCS, True)
        if not ctx or not confirm(self.w, "确认在本机保存正文快照",
                                  f"{group} · 同组同路径会更新索引。资料保存在本机 SQLite 中，移除前持续可查。\n"
                                  + "\n".join(map(str, ctx.inputs))):
            return

        def work():
            docs = inputs(ctx, office.DOCS, 30, 32*MIB)
            return self.library.add(group, ctx.inputs, docs, ctx.check)

        def done(total):
            self.query.delete(0, "end")
            self.search()
            self.show(f"已索引 {total} 份资料。可以输入关键词检索。")
        self.run(work, done)

    def search(self):
        group, query = self.group.get().strip(), self.query.get().strip()
        def done(rows):
            self.view = "index"
            self.display(rows, lambda r: f"{r[2]} · {Path(r[3]).name} · {r[5][:65]}")
            self.show(f"命中 {len(rows)} 份快照。内容以导入时为准。")
        self.run(lambda: self.library.search(query, group), done)

    def inspect(self):
        row = self.selected()
        if self.view == "index":
            self.show(f"{row[3]}\n快照时间  {row[4]} UTC\nSHA-256  {row[-1]}\n\n{row[5]}")
        elif self.view == "tasks":
            self.show(self.task_label(row))
        elif self.view == "mail":
            self.show(row.preview())

    def document(self):
        if self.view != "index":
            raise ValueError("请先检索并选中资料。")
        return self.selected()

    def expand(self):
        self.show(self.library.body(self.document()))

    def remove(self):
        row = self.document()
        if self.agree(f"移除本机正文快照？源文件保持不变。\n{row[3]}"):
            self.library.remove(row)
            self.search()

    def due(self):
        row = self.document()
        suggestions = list(deadlines(self.library.body(row)))
        if not suggestions:
            self.show("未找到明确的截止日期，可手工添加待办。")
            return
        labels = [f"{d} {'（年份推测）' if guessed else ''} · {s}" for d, s, guessed in suggestions]
        index = select_one(self.w, "选择候选，登记前请核对", labels)
        if index is not None:
            due, title, _ = suggestions[index]
            self.add_task(row[2], due, title)

    def add_task(self, course="", due="", title=""):
        result = Form(self.w, "核对并保存本机待办", [
            ("course", "课程", course or self.group.get(), 1),
            ("due", "本地日期 YYYY-MM-DD，可附加 HH:MM", due, 1),
            ("title", "事项", title, 3)]).result
        if result:
            self.library.add_task(**result)
            self.tasks()

    @staticmethod
    def task_label(row):
        _, group, due, text, done = row
        now = datetime.now().isoformat(" ", timespec="minutes")
        status = "已完成" if done else "已逾期" if due < now[:len(due)] else "待办"
        return f"{status} · {due} · {group} · {text}"

    def tasks(self):
        self.view = "tasks"
        rows = self.library.tasks()
        self.display(rows, self.task_label)
        self.show(f"共 {len(rows)} 项，未完成 {sum(not r[-1] for r in rows)} 项。")

    def change(self, delete):
        if self.view != "tasks":
            raise ValueError("请先列出待办。")
        row = self.selected()
        if self.agree(("删除事项？" if delete else "切换完成状态？")+"\n"+self.task_label(row)):
            self.library.change(row, delete)
            self.tasks()

    def record(self):
        minutes = simpledialog.askinteger("授权录音", "最长录制分钟数，可随时停止", parent=self.w,
                                          initialvalue=10, minvalue=1, maxvalue=60)
        if not minutes or not self.agree(f"确认已取得参会者同意，使用默认麦克风录音至多 {minutes} 分钟？"
                                         "停止后选择本地存放位置，取消保存会丢弃本次录音。"):
            return
        self.run(lambda: comm.record(minutes*60, self.stop.is_set),
                 lambda data: self.save("保存本地录音", lambda: {"meeting.wav": data}))
        self.status.set("● 正在录音 · 点击「停止处理或录音」结束")

    def transcribe(self):
        ctx = self.context(comm.RECORDINGS)
        if not ctx:
            return

        def work():
            data, = inputs(ctx, comm.RECORDINGS, 1).values()
            text = comm.transcribe(data, ctx.check)
            return {"minutes.txt": comm.digest(text).encode(), "transcript.txt": text.encode()}
        self.save("本机转写与行动项提取", work, ctx)

    def minutes(self):
        self.one("从文字提取行动项", office.DOCS,
                 lambda name, data: {"minutes.txt": comm.digest(office.read_text(name, data)).encode()})

    def mail(self):
        ctx = self.context({".eml"}, True)
        if not ctx:
            return

        def work():
            results = []
            for data in inputs(ctx, {".eml"}, 30, 32*MIB).values():
                ctx.check()
                results.append(comm.read_mail(data))
            return sorted(results, key=lambda item: item.group)

        def done(items):
            self.view = "mail"
            self.display(items, lambda item: f"{item.group} · {item.subject} · {item.sender}")
            self.inspect()
        self.run(work, done)

    def attachments(self):
        files = self.selected().attachments
        if not files:
            raise ValueError("没有可导出的普通附件。")
        self.save("附件未经过安全扫描，请核对来源", lambda: files, preview="\n".join(files))

    def draft(self):
        mail = self.selected()
        result = Form(self.w, "编辑并脱敏，仅提供必要摘录", [
            ("excerpt", "来信摘录", mail.body[:8000], 10),
            ("intent", "希望如何回复", "", 3)]).result
        if not result:
            return
        endpoint = chat_endpoint()
        message = (f"将以下内容发给 {endpoint.base} 的 {endpoint.model}，仅生成草稿。"
                   f"\n\n来信摘录\n{result['excerpt']}\n\n回复意图\n{result['intent']}")
        if confirm(self.w, "核对外发内容", message):
            self.run(lambda: comm.suggest_reply(endpoint, **result),
                     lambda body: self.reply(mail, body) if not self.stop.is_set() else None)

    def reply(self, mail=None, body=""):
        mail = mail or self.selected()
        result = Form(self.w, "编辑草稿 · 不发送", [
            ("address", "核实收件地址", mail.sender, 1),
            ("text", "回复内容", body or "你好，\n\n关于「"+mail.subject+"」，\n\n谢谢！", 8)]).result
        if result:
            raw = comm.reply_draft(mail, **result)
            self.save("另存邮件草稿 · 不发送", lambda: {"reply.eml": raw},
                      preview=result["address"]+"\n"+result["text"])

    def set_source(self, text):
        self.source = text.strip()
        self.show(self.source or "未识别到文字，请重新选择。")

    def clip(self):
        if self.agree("仅读取当前剪贴板文字，先在本机预览？"):
            self.set_source(self.w.clipboard_get())

    def edit(self):
        result = Form(self.w, "本机预览", [("source", "翻译原文", self.source, 14)]).result
        if result:
            self.set_source(result["source"])

    def translation_file(self):
        allowed = office.DOCS | PICTURES
        ctx = self.context(allowed)
        if not ctx:
            return
        lang = "chi_sim+eng"
        if Path(ctx.inputs[0]).suffix.lower() in PICTURES:
            langs = ["chi_sim+eng", "eng", "chi_sim"]
            n = select_one(self.w, "截图本机识别语言", langs)
            if n is None:
                return
            lang = langs[n]

        def work():
            (name, data), = inputs(ctx, allowed, 1, 32*MIB).items()
            return comm.translation_source(name, data, lang)
        self.source = ""
        self.run(work, self.set_source)

    def translate(self):
        source = self.source
        segments = list(comm.chunks(source))
        choices = ["简体中文", "英语", "日语", "法语", "德语", "西班牙语", "韩语"]
        n = select_one(self.w, "选择译文语言", choices)
        if n is None:
            return
        endpoint = chat_endpoint()
        target = choices[n]
        if not confirm(self.w, "核对外发原文", f"向 {endpoint.base} 的 {endpoint.model} 发送下列原文，"
                       f"分为 {len(segments)} 次，翻译到{target}。请先移除私人信息。\n\n"+source):
            return

        def work():
            result = comm.bilingual(endpoint, source, target, self.check)
            return {"bilingual.txt": result.encode()}
        self.save("生成双语对照 · 将调用已确认的模型", work)
