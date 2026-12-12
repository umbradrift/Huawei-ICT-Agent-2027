"""On-demand Windows system workflows. No device operations at import time."""
import re

TOOLS = {
    "boot": ("开机启动管理", "开机速度 开机耗时 启动项管理 启动影响 启动程序用途"),
    "battery": ("电源与续航", "电池健康 耗电分析 续航时间 电源策略 电池损耗"),
    "thermal": ("温度与散热", "硬件温度 散热 降频 CPU温度 GPU温度 温度过高 功耗"),
    "drivers": ("驱动管理", "驱动版本 驱动更新 驱动回退 显卡驱动 驱动程序"),
    "updates": ("系统更新", "Windows更新 更新记录 更新失败 更新历史 补丁失败"),
    "associations": ("默认应用管理", "默认应用 文件关联 打开方式 默认浏览器 默认播放器"),
    "locks": ("文件占用排查", "文件被占用 无法重命名 文件无法删除 文件锁 文件正在使用"),
    "storage": ("存储设备", "硬盘健康 硬盘状态 U盘状态 存储健康 磁盘异常 固态硬盘"),
    "runtimes": ("系统环境管理", "环境变量 PATH管理 Python多版本 Java环境 Node环境 路径冲突"),
    "snapshot": ("系统状态快照", "系统快照 系统变化 软硬件变化 驱动变化 设置对比"),
}

PATTERNS = (
    ("snapshot", r"系统.{0,5}快照|对比.{0,5}(系统|驱动变化)"),
    ("locks", r"文件.{0,9}(占用|正在使用|无法(移动|删除|重命名)|删不掉)|无法(移动|删除|重命名).{0,6}文件|哪个程序占用"),
    ("updates", r"(系统|windows|win1[01]).{0,3}更新|更新(历史|失败|记录)|补丁安装失败"),
    ("drivers", r"驱动(程序|管理|更新|版本|回退|回滚)|(?:更新|回退|回滚).{0,6}驱动"),
    ("associations", r"默认(应用|浏览器|播放器|打开)|文件关联|更改打开方式"),
    ("boot", r"启动项|开机.{0,5}(自启|启动|耗时|太慢|速度|慢|多久)|启动影响"),
    ("battery", r"电池(健康|损耗|容量|耗电)|续航|电源策略|耗电|掉电太快"),
    ("storage", r"(硬盘|U盘|磁盘|存储设备).{0,5}(健康|温度|异常|寿命|状态)|检查U盘"),
    ("thermal", r"温度|散热|降频|过热|(?:CPU|GPU|显卡|处理器).{0,4}(功耗|频率)"),
    ("runtimes", r"环境变量|(?:python|java|node(?:\.js)?).{0,5}(环境|版本|多版本|路径)|"
                 r"(?:清理|重复|检查|管理).{0,3}PATH(?![a-z])|PATH(管理|重复|冲突|去重)"),
)


def requested(text):
    value = text.strip()[:2000]
    if value.startswith("/") or re.search(r"游戏|模组|攻略", value):
        return None
    for key, (title, _) in TOOLS.items():
        if title in value:
            return key
    return next((key for key, pattern in PATTERNS if re.search(pattern, value, re.I)), None)
