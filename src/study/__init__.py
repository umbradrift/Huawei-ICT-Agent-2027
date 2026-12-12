"""Desktop workflows for user-selected study and office materials."""
import re

TOOLS = {
    "word": ("Word 排版", "Word助手 文档排版 论文排版 统一字体 自动目录 添加页码"),
    "excel": ("Excel 清洗与分析", "Excel助手 清洗表格 数据清洗 统计分析 生成图表 公式生成"),
    "slides": ("PPT 制作与讲稿", "PPT助手 生成演示文稿 做幻灯片 提取讲稿"),
    "pdf": ("PDF 深度处理", "PDF 拆分 重排 压缩 页面提取 搜索 PDF OCR"),
    "materials": ("智能资料库", "个人知识库 资料库 建立索引 查资料 搜索资料"),
    "courses": ("课程与作业管理", "课程资料 作业管理 作业截止 课程待办 作业清单"),
    "meeting": ("会议助手", "会议纪要 录音转写 开会 会议录音 行动事项"),
    "mail": ("邮件助手", "邮件分类 邮件摘要 邮件附件 回复草稿 收件箱"),
    "translate": ("双语翻译", "划词翻译 截图翻译 文档翻译 双语对照 翻译助手"),
    "batch": ("批量格式转换", "批量转码 批量格式转换 批量转换 格式转换助手"),
}

SHORTCUTS = (
    ("translate", r"翻译|双语对照"),
    ("batch", r"批量.{0,5}(格式转换|转换|转码|转成|转为|转到)"),
    ("materials", r"资料库|个人知识库|搜索资料"),
    ("courses", r"课程(资料|待办|管理)|作业(管理|截止|清单|待办)|提取截止日期"),
    ("meeting", r"会议(纪要|录音|助手|转写)|录音转写"),
    ("mail", r"邮件(分类|摘要|附件|回复|助手|草稿)|回复邮件"),
    ("pdf", r"(?=.*PDF)(?=.*(拆分|重排|提取页面|页面提取|压缩|OCR|检索|搜索|抽页|助手))"),
    ("slides", r"提取讲稿|演示文稿|制作幻灯片|(?=.*PPT)(?=.*(制作|做|生成|讲稿|助手|风格))"),
    ("excel", r"清洗表格|(?=.*(Excel|表格))(?=.*(清洗|统计|助手|图表|公式))"),
    ("word", r"论文排版|文档排版|(?=.*Word)(?=.*(排版|助手|页码|目录|格式|模板))"),
)


def requested(text):
    text = text.strip()[:4000]
    if text.startswith("/") or re.search("游戏|攻略|模组", text):
        return None
    for key, (title, _) in TOOLS.items():
        if title.replace(" ", "").lower() in text.replace(" ", "").lower():
            return key
    return next((key for key, pattern in SHORTCUTS if re.search(pattern, text, re.I)), None)
