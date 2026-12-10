"""Read-only game performance diagnosis; the desktop host selects a game PID."""
import argparse
import csv
import hashlib
import json
import math
import os
from collections import defaultdict
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
import uuid

from .game_manuals import read_graphics_manual

PRESENTMON_SHA256 = "809c339627136cb618b1c702a330045614d90bed42a9a4c74f0d817d8142845a"


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def analyze(rows, pid, fps, scene, samples=(), disk_read_rates=()):
    if not isinstance(fps, int) or not 10 <= fps <= 1000 or not scene.strip():
        raise ValueError("需要目标帧率（10–1000）和可重复的场景名称")
    chains = defaultdict(list)
    for row in rows:
        if row.get("ProcessID") != str(pid):
            continue
        interval = number(row.get("msBetweenPresents"))
        if interval and row.get("Application") and row.get("SwapChainAddress"):
            chains[row["Application"], row["SwapChainAddress"]].append(
                (interval, number(row.get("msGPUActive")), number(row.get("TimeInSeconds"))))
    if not chains:
        return {"status": "insufficient", "reason": "目标进程无有效呈现事件"}
    ranked = sorted(chains, key=lambda key: len(chains[key]), reverse=True)
    game, chain = ranked[0]
    frames = chains[game, chain]
    if len(ranked) > 1 and len(chains[ranked[1]]) >= 0.8 * len(frames):
        return {"status": "insufficient", "reason": "多个活跃交换链，无法确定主画面"}
    times = [ms for ms, _, _ in frames]
    duration = sum(times) / 1000
    if len(times) < 100 or duration < 5:
        return {"status": "insufficient", "reason": "采样不足，请在游戏实际运行时重试"}
    budget = 1000 / fps
    threshold = max(2 * budget, 33.3)
    long_frames = sum(ms > threshold for ms in times)
    p99 = percentile(times, .99)
    slow = [(ms, gpu) for ms, gpu, _ in frames if ms > budget * 1.1]
    measured = [(ms, gpu) for ms, gpu in slow if gpu is not None and gpu > 0]
    observations = []
    actions = []
    graphics_topics = []
    if len(measured) >= max(5, .8 * len(slow)):
        ratio = statistics.median(gpu / ms for ms, gpu in measured)
        if ratio >= .85:
            observations.append(f"超预算帧中 GPU 活跃时间占帧间隔的中位数为 {ratio:.0%}")
            actions.append("临时降低一级渲染分辨率，在同一路线复测")
            graphics_topics.append("resolution")
    if samples:
        observations.append(f"同期系统 CPU 峰值 {max(s[0] for s in samples):.0f}%，"
                            f"可用内存最低 {min(s[1] for s in samples)/2**30:.2f} GiB")
        if sum(s[1] < .08 * s[2] for s in samples) >= max(3, len(samples)/2):
            actions.append("持续物理内存余量较低，检查提交量和硬缺页后再决定是否释放内存")
    if disk_read_rates:
        observations.append(f"同期整机磁盘峰值读取 {max(disk_read_rates)/2**20:.1f} MiB/s")
    if p99 > budget * 1.1 or long_frames:
        status = "investigate"
        if not graphics_topics:
            graphics_topics.extend(("platform", "presentation"))
        if not actions:
            actions.append("在同一路线补录 WPR 的 CPU 和磁盘活动，核对长帧发生时段")
    else:
        status = "within_target"
    return dict(status=status, game=game, scene=scene, target_fps=fps,
                metric="application_present_interval", frames=len(times), seconds=duration,
                p50_ms=statistics.median(times), p95_ms=percentile(times, .95), p99_ms=p99,
                long_frame_threshold_ms=threshold, long_frames=long_frames,
                worst_frames=[{"seconds": stamp, "interval_ms": ms}
                              for ms, _, stamp in sorted(frames, key=lambda f: f[0], reverse=True)[:5]],
                long_frames_per_min=60 * long_frames / duration, observations=observations,
                suggested_trials=actions, graphics_topics=graphics_topics)


def graphics_context(report, *, settings=None, topics=None):
    """Give the advisor the measured report, confirmed menu values and relevant manual."""
    selected = report.get("graphics_topics", ()) if topics is None else topics
    if report.get("status") == "insufficient":
        selected = ()
    return {
        "report": report,
        "confirmed_settings": dict(settings or {}),
        "manual": read_graphics_manual(selected),
    }


def compare(before, after):
    for report in (before, after):
        if report.get("status") not in ("within_target", "investigate"):
            return {"status": "incomparable", "reason": "采样不足"}
    keys = ("game", "scene", "target_fps", "metric")
    if any(before[k] != after[k] for k in keys) or not .8 <= after["seconds"]/before["seconds"] <= 1.25:
        return {"status": "incomparable", "reason": "游戏、路线、帧率目标、指标或时长不同"}
    delta = after["p99_ms"] / before["p99_ms"] - 1
    change = after["long_frames_per_min"] - before["long_frames_per_min"]
    verdict = "inconclusive"
    if delta <= -.10 and change <= 0:
        verdict = "observed_improvement"
    elif delta >= .10 and change >= 0:
        verdict = "observed_regression"
    return dict(status=verdict, p99_change_percent=round(delta * 100, 2),
                long_frames_per_min_change=change)


def _disk_counters(psutil):
    try:
        return psutil.disk_io_counters()
    except (OSError, RuntimeError, psutil.Error):
        return None


def diagnose(pid, fps, scene, executable, seconds=30):
    if os.name != "nt":
        raise OSError("实时采集需要 Windows 桌面")
    if pid <= 0 or not 10 <= seconds <= 180:
        raise ValueError("需要游戏 PID 和 10–180 秒采集时长")
    if not 10 <= fps <= 1000 or not scene.strip():
        raise ValueError("请指定目标帧率和复测路线")
    import psutil
    tool = Path(executable).resolve(strict=True)
    if hashlib.sha256(tool.read_bytes()).hexdigest() != PRESENTMON_SHA256:
        raise ValueError("需要官方 PresentMon 2.6.1 x64 CLI")
    target = psutil.Process(pid)
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "frames.csv"
        args = [str(tool), "--process_id", str(pid), "--timed", str(seconds),
                "--terminate_after_timed", "--v1_metrics", "--no_track_input",
                "--no_console_stats", "--session_name", "GamePerf-" + uuid.uuid4().hex,
                "--output_file", str(output)]
        samples = []
        disk_read_rates = []
        previous_disk = _disk_counters(psutil)
        previous_time = time.monotonic()
        psutil.cpu_percent()
        with open(Path(folder) / "errors.log", "w+b") as errors:
            process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=errors)
            try:
                deadline = time.monotonic() + seconds + 15
                while process.poll() is None:
                    if time.monotonic() > deadline:
                        raise TimeoutError("采集超时")
                    if not target.is_running():
                        return {"status": "insufficient", "reason": "游戏已退出，请重新选择进程"}
                    cpu = psutil.cpu_percent(interval=.5)
                    current_disk = _disk_counters(psutil)
                    now = time.monotonic()
                    if previous_disk and current_disk and current_disk.read_bytes >= previous_disk.read_bytes:
                        disk_read_rates.append((current_disk.read_bytes - previous_disk.read_bytes)
                                               / (now - previous_time))
                    previous_disk, previous_time = current_disk, now
                    memory = psutil.virtual_memory()
                    samples.append((cpu, memory.available, memory.total))
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()
            if process.returncode:
                errors.seek(0)
                raise RuntimeError(f"PresentMon 返回 {process.returncode}：" +
                                   errors.read(1000).decode(errors="replace"))
        if not output.exists():
            return {"status": "insufficient", "reason": "采集器未产生帧记录"}
        with output.open(encoding="utf-8-sig", newline="") as stream:
            return analyze(csv.DictReader(stream), pid, fps, scene, samples, disk_read_rates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="游戏性能诊断，输出 JSON 报告")
    parser.add_argument("--pid", required=True, type=int)
    parser.add_argument("--fps", type=int, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--presentmon", required=True)
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(diagnose(args.pid, args.fps, args.scene, args.presentmon, args.seconds),
                     ensure_ascii=False, indent=2))
