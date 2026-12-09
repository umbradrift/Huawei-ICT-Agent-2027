"""Small, labeled Q4 comparison for memory-to-memory retrieval."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from verify import Embedder, model_server

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.memory_selection import Memory
from src.memory_workflow import MemoryStore

# Each group contains a target pair and a plausible, unrelated same-topic record.
GROUPS = [
    (
        ("数电实验三｜提交｜11月28日｜二版｜K7RX", "数电第三次实验的二版报告由教学平台收件，11月28日回执 K7RX。"),
        ("数电实验三｜补交规则｜11月29日｜K7RX｜保留", "老师要求补传测量截图，原报告保持不动，附件关联回执 K7RX。"),
        ("数电实验四｜提交｜11月28日｜二版｜P8LM", "数电第四次实验的二版报告由教学平台收件，11月28日回执 P8LM。"),
    ),
    (
        ("联机蓝杉服｜锁版本｜12月2日｜Fabric｜1.21.1", "蓝杉服继续采用 Minecraft Java 1.21.1 与 Fabric，不跟随启动器升级。"),
        ("联机蓝杉服｜光影测试｜12月4日｜副本｜1.21.1", "试验新版光影时应新建实例，避免改变蓝杉服用于进服的原始配置。"),
        ("联机松林服｜锁版本｜12月2日｜Fabric｜1.21.1", "松林服继续采用 Minecraft Java 1.21.1 与 Fabric，启动器禁止升级。"),
    ),
    (
        ("票据报销｜批次 BX19｜12月3日｜项目组｜待复核", "项目组将发票放入财务共享目录，三张电子票归入 BX19，暂待复核。"),
        ("报销回执｜BX19｜12月5日｜退回｜补合同", "财务邮件说编号 BX19 需附合同扫描件，补齐之后才重新进入审核。"),
        ("票据报销｜批次 BX91｜12月3日｜项目组｜待复核", "项目组将两张电子票放入财务共享目录，纳入 BX91，暂待复核。"),
    ),
    (
        ("相册海边批次｜导入｜8月21日｜微信图｜待确认", "海边旅行照片批量从手机移入电脑，几个转发文件缺拍摄日期。"),
        ("相册海边批次｜日期核验｜8月23日｜原图｜已找齐", "朋友补发了原始文件，海边旅行中缺日期的转发文件可按原图时间归档。"),
        ("相册山景批次｜导入｜8月21日｜微信图｜待确认", "山景旅行照片批量从手机移入电脑，几个转发文件缺拍摄日期。"),
    ),
    (
        ("论文青藤稿｜提交｜6月12日｜R2｜已送审", "青藤论文第二版于六月十二日送审，图表使用此前生成的矢量稿。"),
        ("论文青藤稿｜反馈｜6月19日｜R2｜补数据", "审阅者要求给青藤工作补原始材料，并解释表格中两处缺测值。"),
        ("论文远岸稿｜提交｜6月12日｜R2｜已送审", "远岸论文第二版于六月十二日送审，图表使用此前生成的矢量稿。"),
    ),
    (
        ("宿舍笔记本｜显卡驱动｜12月6日｜4070｜已回滚", "宿舍电脑装了驱动后休眠黑屏，退回上一版本，唤醒恢复正常。"),
        ("宿舍笔记本｜显卡唤醒｜12月7日｜4070｜禁止自动升级", "保留能正常点亮内屏的显示驱动，关闭系统更新自动推送显卡驱动。"),
        ("家中台式机｜显卡驱动｜12月6日｜5090｜已回滚", "家里电脑装了驱动后休眠黑屏，退回上一版本，唤醒恢复正常。"),
    ),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("llama-server", "model", "projection"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with model_server(args.llama_server, args.model, 2, root / "llama.log") as port:
            embed = Embedder(port, args.projection)
            store = MemoryStore(root / "memory.sqlite3", embed.encode, embedding_model="q4-dense")
            for group_index, group in enumerate(GROUPS):
                for record_index, (title, detail) in enumerate(group):
                    store.save(Memory(f"{group_index}-{record_index}", title, detail))
            for mode in ("detail", "hybrid"):
                ranks = []
                for group_index in range(len(GROUPS)):
                    for anchor, target in ((0, 1), (1, 0)):
                        hits = store.related(f"{group_index}-{anchor}", mode)
                        ranks.append(next(i for i, memory in enumerate(hits, 1)
                                          if memory.id == f"{group_index}-{target}"))
                print(mode, "ranks", ranks, "Top-1", ranks.count(1),
                      "Top-3", sum(rank <= 3 for rank in ranks), "/", len(ranks), flush=True)


if __name__ == "__main__":
    main()
