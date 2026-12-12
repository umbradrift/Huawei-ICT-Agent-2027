"""Normalize independently available Windows evidence into comparable readings."""
from collections import Counter
from hashlib import sha256
from statistics import median
import math
import re

from .. import software_inventory as software
from .. import windows_settings as native
from ..settings_power import LABELS, SUPPLIES, value_text
from ..windows_diagnostics import probe
from .report import Entry, Report

DEFAULTS = ("http", "https", ".html", ".pdf", ".txt", ".docx", ".xlsx", ".jpg", ".png", ".mp3", ".mp4", ".mkv")
UPDATE_STATUS = ("未开始", "进行中", "成功", "部分成功", "失败", "已中止")
CODES = {
    0x80070070: "可能没有足够的安装空间。先核对系统卷可用空间，清理前备份。",
    0xC1900101: "升级可能遇到驱动兼容问题。核对近期驱动变化和设备厂商支持信息。",
    0xC1900208: "可能有不兼容应用。请查看安装程序列出的具体名称，先确认兼容版本。",
    0x8007000D: "更新数据可能无效。先使用系统疑难解答，再重试并复查历史。",
    0x80070005: "可能缺少授权，受管理设备请联系管理员。",
    0x80240017: "此更新可能不适用于当前系统版本或架构，请核对版本。",
}
GiB = 1024**3


def number(value, low=0, high=0xfffffffe):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def startup_items():
    items, skipped = native.startup()
    for (name, source), count in Counter(items).items():
        key = source + "\0" + name
        group = software.category(name)
        if re.search("onedrive|同步|icloud|dropbox", name, re.I):
            group = "文件同步"
        if software.PROTECTED.search(name):
            group = "系统或共享组件线索"
        tip = ("可在启动应用中核对启动影响。不依赖自动启动时可只停用这一项，再比较下一次开机。"
               if group in {"浏览器", "播放器", "游戏启动器", "办公软件"} else
               "仅凭名称无法判断必要性。先保留，核对发布者、用途及依赖。")
        yield Entry("启动登记", key, name, f"{source} · {group} ×{count}", tip)
    if skipped:
        raise ValueError("部分启动范围不可用")


def boot_report(reader=probe):
    report = Report()
    report.collect("启动登记", startup_items)

    def timings():
        items = reader("boot_events")
        boots = [r for r in items if r["event"] == 100 and number(r["ms"], 1)][:6]
        if boots:
            latest = boots[0]
            previous = [i["ms"] for i in boots[1:]]
            text = f"最近一次 {latest['ms']/1000:.1f} 秒"
            if previous:
                reference = median(previous)
                text += f"，前 {len(previous)} 次中位数 {reference/1000:.1f} 秒，差值 {(latest['ms']-reference)/1000:+.1f} 秒"
            report.notes.append(text+"。")
        else:
            report.notes.append("没有取得有效的开机总耗时。")
        for r in boots:
            yield Entry("启动事件", r["stamp"], r["stamp"], f"{r['ms']/1000:.1f} 秒",
                        f"主阶段 {r['main']/1000:.1f} 秒 · 启动后阶段 {r['post']/1000:.1f} 秒。缺字段时显示 0。")
        slow = [r for r in items if r["event"] == 101 and r["app"] and number(r["ms"], 1)]
        for i, r in enumerate(sorted(slow, key=lambda r: -r["ms"])[:10]):
            yield Entry("启动事件", f"{r['stamp']}-{i}", r["app"], f"事件报告 {r['ms']/1000:.1f} 秒",
                        r["stamp"] + " · 历史应用事件，不一定属于最近一次开机。不要将各程序耗时相加。")

    report.collect("启动事件", timings)
    report.notes.append("登记不等于已启用，程序用途根据名称推测。重新登录或重启后请重新采集。")
    return report


def power_settings():
    api = native.NativePower()
    scheme = api.active()
    yield Entry("电源方案", "active", "当前方案", scheme)
    partial = False
    for key, title in LABELS.items():
        if key == "lid" and not api.has_lid():
            continue
        for source, label in SUPPLIES.items():
            try:
                value = value_text(key, api.read(scheme, source, key))
            except (OSError, KeyError):
                partial = True
                value = "未能读取"
            yield Entry("电源方案", key+source, label+" · "+title, value)
    if partial or api.active() != scheme:
        raise ValueError("电源方案已变化或采集不完整。")


def battery_report(reader=probe):
    import psutil
    report = Report()

    def status():
        now = psutil.sensors_battery()
        if now is None:
            report.notes.append("系统没有报告电池，台式机可只看电源方案。")
            return
        value = f"{now.percent:.0f}% · " + ("接通电源" if now.power_plugged else "电池供电")
        if not now.power_plugged and now.secsleft > 0:
            value += f" · 系统估计剩余 {now.secsleft//60} 分钟"
        yield Entry("供电", "status", "当前状态", value)

    def cells():
        for i, r in enumerate(reader("battery_cells"), 1):
            design, full = r.get("design"), r.get("full")
            info = "容量信息不足"
            if number(design, 1) and number(full, 1):
                info = f"满充 / 设计容量 {full/design:.1%}（{full:.0f} / {design:.0f}）"
            rate = r.get("rate")
            if r.get("draining") and number(rate, 1):
                if r.get("relative") is False:
                    info += f" · 当前放电 {rate/1000:.1f} W"
                if number(r.get("remaining"), 1):
                    info += f" · 按此速率约 {60*r['remaining']/rate:.0f} 分钟"
            yield Entry("电池容量", str(i), f"电池 {i}", info,
                        "容量比是固件报告值的估算。负载与温度影响瞬时放电速率，不能据单次读数判断是否需要更换。")

    report.collect("供电", status)
    report.collect("电池容量", cells)
    report.collect("电源方案", power_settings)
    report.notes.append("续航短时先在电池使用情况查看耗电应用，再试缩短电池供电下的熄屏时间。")
    return report


def driver_source(provider):
    # Only fixed destinations. Device identifiers are never part of the URL.
    provider = provider.strip().casefold()
    if provider in ("nvidia", "nvidia corporation"):
        return "https://www.nvidia.com/en-us/drivers/"
    if provider in ("advanced micro devices, inc.", "amd", "advanced micro devices, inc"):
        return "https://www.amd.com/en/support/download/drivers.html"
    if provider in ("intel", "intel corporation", "intel(r) corporation"):
        return "https://www.intel.com/content/www/us/en/download-center/home.html"
    return "https://support.microsoft.com/en-us/windows/hardware/drivers/update-drivers-through-device-manager-in-windows"


def driver_items(reader):
    data = reader("driver_list")
    partial = not data or len(data) > 1500
    for row in data[:1500]:
        if not row["id"]:
            partial = True
            continue
        key = sha256(row["id"].casefold().encode()).hexdigest()
        vendor = row.get("vendor") or "未知提供商"
        signed = {True: "报告已签名", False: "未报告签名"}.get(row.get("signed"), "签名未知")
        details = f"{vendor} · {row['version'] or '版本未知'} · {row['date']} · {row['inf']} · {signed}"
        yield Entry("驱动", key, (row["kind"]+" · "+(row["name"] or "未命名设备")), details,
                    "先记下当前版本。优先查看 Windows 可选更新和整机厂商对应型号的官方支持页。"
                    "若更新后出现异常，可在设备管理器的设备属性 → 驱动程序中查看是否能回退。"
                    "完成后按系统提示重启，再对比版本并测试设备。\n官方参考入口  " + driver_source(vendor))
    if partial:
        raise ValueError("驱动清单不完整")


def driver_report(reader=probe):
    report = Report()
    report.collect("驱动", lambda: driver_items(reader))
    report.notes.append("登记版本不代表存在更新。未扫描第三方下载源。可筛选设备名称、提供商、INF 或版本。")
    return report


def os_build(reader):
    row, = reader("os_build")
    yield Entry("系统版本", "os", row["name"], f"{row['version']}.{row['revision']} · {row['arch']}")


def update_report(reader=probe):
    report = Report()
    report.collect("系统版本", lambda: os_build(reader))

    def entries():
        failed = 0
        for i, item in enumerate(reader("update_history")):
            status = item["status"]
            code = item["code"] & 0xffffffff
            name = UPDATE_STATUS[status] if status in range(6) else "状态未知"
            action = {1: "安装", 2: "卸载"}.get(item["action"], "变更")
            hint = "请结合当前版本和最近一次相同更新的结果核实。历史记录不会自动消失。"
            if status in (3, 4, 5):
                failed += 1
                hint = CODES.get(code, "请在更新历史中按 KB 编号和错误代码核对详情，运行 Windows 更新疑难解答。")
            key = f"{item['id']}-{item['stamp']}-{item['action']}"
            yield Entry("更新历史", key, f"{action}{name} · {item['title']}",
                        f"{item['stamp']} · 0x{code:08X}", hint)
        report.notes.append(f"最近最多 100 条中，失败、中止或部分成功 {failed} 次。旧失败可能已经解决。")

    report.collect("更新历史", entries)
    return report


def associations(subjects=DEFAULTS):
    for key, value in native.associations(subjects).items():
        yield Entry("默认应用", key, key, value,
                    f"在默认应用页搜索 {key}，选择合适程序，复查后用可信样例验证。"
                    "一次性打开可在资源管理器右键选择「打开方式」，不勾选始终使用。")


def defaults_report(extra=""):
    ext = extra.strip().lower()
    if ext:
        ext = "."+ext.lstrip(".")
        if not re.fullmatch(r"\.[a-z0-9]{1,16}", ext):
            raise ValueError("请输入单个扩展名，例如 .flac。")
    report = Report()
    subjects = DEFAULTS + ((ext,) if ext and ext not in DEFAULTS else ())
    report.collect("默认应用", lambda: associations(subjects))
    report.notes.append("分别核对 HTTP、HTTPS 和文件后缀。未识别可能表示未关联或无法读取。")
    return report


def storage_report(reader=probe):
    report = Report()

    def volumes():
        for r in reader("volumes"):
            size, free = r["size"], r["free"]
            value = "未就绪或容量未知"
            advice = "请检查介质连接。"
            if number(size, 1, 2**63) and number(free, 0, size):
                value = f"{r['system']} · 已用 {(size-free)/GiB:.1f} / {size/GiB:.1f} GiB · 空闲 {free/size:.1%}"
                advice = "剩余空间不足 10%，建议检查大文件。" if free/size < .1 else "可在磁盘助手检查目录占用。"
            yield Entry("卷", r["drive"], r["drive"]+(" 可移动" if r["removable"] else " 本地"), value, advice)

    def physical():
        for r in reader("physical"):
            text = [r["status"], r["operational"], r["bus"], r["kind"]]
            if number(r["size"], 1, 2**63):
                text.append(f"{r['size']/GiB:.1f} GiB")
            alerts = []
            if r["status"].casefold() not in ("healthy", "unknown", "正常", "健康"):
                alerts.append("存储状态异常，优先备份重要资料。")
            for key, label, unit in (("temperature","温度","°C"), ("wear","磨损读数","%"),
                                     ("hours","通电","小时"), ("readErrors","不可纠正读错误",""),
                                     ("writeErrors","不可纠正写错误","")):
                val = r.get(key)
                if number(val, 0, 2**63):
                    text.append(f"{label} {val}{unit}")
                    if key.endswith("Errors") and val:
                        alerts.append("有不可纠正错误记录，请备份并核对厂商诊断。")
            if alerts:
                report.notes.append(f"磁盘 {r['number']} · "+" ".join(dict.fromkeys(alerts)))
            yield Entry("物理盘", r["number"], r["number"]+" · "+r["name"], " · ".join(text),
                        "仅显示设备实际报告的可靠性计数。USB 桥接设备可能不提供这些信息。")

    report.collect("卷", volumes)
    report.collect("物理盘", physical)
    report.notes.append("卷和物理盘分开显示，不根据盘符推断物理设备。未提供健康数据时不能判定健康。")
    return report
