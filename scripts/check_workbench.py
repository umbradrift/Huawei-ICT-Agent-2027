"""Offline Chinese intent and task regression checks, separate from tool execution."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

from src.assistant.builtin import build
from src.assistant.tasks import Journal, Session
from src.desk.dependencies import graph
from src.desk.flows import CASES
from src.desk.planning import propose

# Curated requests, with the expected ordered list of tools. No model-generated grading.
REQUESTS = """
word_layout|请给这份Word排版|整理成报告自动排版的副本
sheet_clean|帮我清洗表格|报名记录要做表格去重
slides_build|把材料做成汇报用的幻灯片，生成演示文稿|按提纲制作PPT
slides_style|这几页统一幻灯片样式|帮我统一PPT字体
slides_notes|从这套幻灯片提取讲稿|需要导出备注给演讲人
doc_outline|从周报提取标题|帮我提取文档大纲
sheet_join|两份同表头的名单合并表格|把各组成绩做一次表格合并
sheet_diff|对比表格看谁还没签到|帮忙做Excel对比
sheet_summary|按班级分组汇总|按首列做分类统计
sheet_audit|给这份名册做表格体检|检查空值和重复行
page_text|想把网页转文本|离线提取网页正文
page_links|帮我整理网页链接|从收藏页提取网页链接
page_fields|整理一份网页表单清单|本地查看表单字段
page_tables|将网页表格转Excel|从离线页面提取网页表格
todo_extract|从通知提取待办|把发言记录做成行动项清单
doc_terms|统计术语看看哪些概念出现最多|从文档中摘出高频词汇
doc_stats|检查材料的文档字数|把每份材料都统计字数
pdf_audit|逐份检查PDF页面|看看PDF体检结果
pdf_split|把这本讲义逐页拆分PDF|这份电子书需要PDF拆页
pdf_rotate|顺时针旋转PDF|扫描页方向不对，旋转PDF
photo_grid|为这组照片制作照片索引|帮我做一张缩略图墙
photo_clean|发照片前清除图片元数据|清除EXIF，不改原件
manifest|给这些附件生成校验清单|统计每个文件哈希
same_files|检查重复文件但先不删|这些材料先做文件查重
page_tables sheet_clean|提取网页表格再清洗表格
page_tables sheet_summary|网页表格转Excel然后分组汇总
page_tables sheet_clean sheet_summary|提取网页表格，再清洗表格，接着分组汇总
page_links manifest|整理网页链接，然后生成校验清单
page_text todo_extract|提取网页正文再提取待办
page_text doc_stats|网页转文本之后统计字数
word_layout doc_outline|报告自动排版再提取文档大纲
slides_build slides_notes|生成演示文稿再提取讲稿
slides_build slides_style slides_notes|制作PPT然后统一PPT字体再导出备注
pdf_rotate pdf_split|顺时针旋转PDF之后逐页拆分PDF
pdf_split pdf_audit|逐页拆分PDF然后检查PDF页面
photo_clean photo_grid|先清除EXIF再制作照片索引
sheet_join sheet_clean|合并表格再做表格去重
sheet_join sheet_audit|合并表格再检查空值
doc_outline doc_terms|提取文档大纲后接着统计术语
page_text|提取网页正文，不要提取网页表格
sheet_audit|不要合并表格，只做表格体检
pdf_audit|只检查PDF页面，别旋转PDF
photo_grid|制作照片索引，不用清除EXIF
slides_notes|提取讲稿，不要统一幻灯片样式
doc_stats|统计字数，不需要提取待办
processes|只看后台进程|只查后台占用，按内存排
space|只检查磁盘|磁盘空间不足
project_search|最近下载的文件|看看近期下载
daily_lab|把扫描件增强|整理下相似照片|检查打印预检|帮我编码修复
clip_lab|把剪贴板去重|帮忙做截图转表格
system_lab|做一次资源趋势分析|分析后台归因|想看崩溃事件
app_lab|分析依赖是否冲突|帮我准备配置迁移|这个项目环境如何
studio|我想编辑流程|运行一次流程评测
file_manager|整理下载文件夹|收拾一下桌面|将文件按类型归类
backup|请给目录留个副本|先备份
recover|资料找不到了|昨晚的文档不见了
find|帮我找简历|查找「报名信息」
find backup|找到论文再备份
audio|耳机听不见了|帮我看一下麦克风
vision|屏幕上的英文怎么理解|弹窗写了什么
hardware health processes|电脑运行慢|电脑突然变慢
game_crash|游戏崩溃|有个游戏闪退了
meeting|把录音里的重点列下|整理会议纪要
mail|帮我看邮件内容
translate|翻译这份说明书
projects|回到项目|看看项目进度
"""

SCENARIOS = [
    "test_exchange.Exchange."+name for name in
    ("test_office","test_sheet","test_html","test_photos","test_pdf","test_manifest","test_handoff")
]+["test_delivery.Delivery."+name for name in (
    "test_full_chain_and_rollback","test_rollback_checks_every_output_before_moving",
    "test_approval_revision_and_limits","test_no_automatic_retry_and_local_failure",
    "test_changed_scope_and_stop","test_version_review_is_local","test_zip_has_real_content_and_checks_required_items",
    "test_conflicts_and_route","test_resume_without_candidates","test_search_only_result_is_not_backup",
    "test_retry_reuses_verified_pdf_with_new_size","test_project_requires_both_handoffs")
]+["test_brief.Brief.test_snooze","test_patterns.Patterns.test_simulation",
   "test_dependencies.GraphTests.test_partial_restart","test_awareness.AwarenessTests.test_project_and_delta",
   "test_recall.Recall.test_traversal_and_expiry","test_desk_planning.Planning.test_coordination"]


def cases():
    yield from CASES
    for line in REQUESTS.strip().splitlines():
        expected,*queries = line.split("|")
        for query in queries:
            yield query,expected.split()


def benchmark():
    problems = []
    samples = list(cases())
    if len({query for query,_ in samples})!=len(samples):
        raise ValueError("重复评测描述")
    catalog = build()
    with TemporaryDirectory() as temp:
        db = Journal(Path(temp)/"tasks.db")
        for query,expected in samples:
            session = Session.create(db,catalog,query)
            try:
                plan = propose(session)
                actual = [p["tool"] for p in plan]
                graph(session,plan)
                if actual!=expected:
                    problems.append((query,expected,actual))
            except ValueError as exc:
                problems.append((query,expected,str(exc)))
    return len(samples),problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios",action="store_true")
    args = parser.parse_args()
    n,problems = benchmark()
    print(f"中文请求工具顺序和计划校验 {n-len(problems)}/{n}")
    for row in problems:
        print(*row)
    good = not problems
    if args.scenarios:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
        suite = unittest.defaultTestLoader.loadTestsFromNames(SCENARIOS)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        good &= result.wasSuccessful() and not result.skipped and result.testsRun==len(SCENARIOS)
    return int(not good)


if __name__=="__main__":
    raise SystemExit(main())
