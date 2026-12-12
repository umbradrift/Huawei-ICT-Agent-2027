"""Local video sampling, user-selected clips and match summaries."""
import csv
from io import StringIO
import math
from pathlib import Path
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory
import time

from ..assistant.documents import program
from ..assistant.outputs import LIMIT
from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..file_insights import extract

VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".avi"}


def identity(path):
    if path.suffix.lower() not in VIDEO or not path.is_file():
        raise ValueError("请选择支持的本机录像文件。")
    return _identity(_checked_path(root_path(path.parent),path))


def render(path, stamp, start, seconds, check, *, clip=False):
    if identity(path)!=stamp or not 0<=start<86400 or not 1<=seconds<=(120 if clip else 1800):
        raise ValueError("录像已变化或时间范围无效。")
    with TemporaryDirectory() as tmp:
        target = Path(tmp)/("selection.mp4" if clip else "frames.gray")
        opts = (["-map","0:v:0","-map","0:a:0?","-c:v","libx264","-preset","fast","-crf","23","-c:a","aac"]
                if clip else ["-an","-vf","fps=2,scale=64:36,format=gray","-f","rawvideo"])
        args = [program("ffmpeg"),"-nostdin","-v","error","-abort_on","empty_output+empty_output_stream","-protocol_whitelist","file",
                "-format_whitelist","mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi","-ss",str(start),
                "-i",str(path),"-t",str(seconds),"-map_metadata","-1","-map_chapters","-1",
                *opts,"-threads","2",str(target)]
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
            deadline = time.monotonic()+300
            try:
                while proc.poll() is None:
                    check()
                    if time.monotonic()>deadline or target.exists() and target.stat().st_size>LIMIT:
                        raise ValueError("超过处理时间或输出大小限制。")
                    time.sleep(.15)
            finally:
                if proc.poll() is None:
                    proc.kill()
            if proc.returncode or not target.exists() or not 0<target.stat().st_size<=LIMIT or identity(path)!=stamp:
                raise ValueError("转码失败、录像变化或所选时间无内容。")
        data = target.read_bytes()
        if clip and b"vide" not in data:
            raise ValueError("未取得可用视频片段。")
        return data


def highlights(data, offset=0):
    size = 64*36
    if len(data)<2*size or len(data)%size:
        raise ValueError("可分析的画面不足。")
    scores = []
    for i in range(size,len(data),size):
        delta = sum(abs(a-b) for a,b in zip(data[i-size:i],data[i:i+size]))/size
        if delta>=8:
            scores.append((round(delta,2),offset+i/size/2))
    chosen = []
    for score, t in sorted(scores,reverse=True):
        if all(abs(t-when)>=8 for when,_ in chosen):
            chosen.append((t,score))
        if len(chosen)>=12:
            break
    return sorted(chosen)


def matches(data):
    rows = list(csv.DictReader(StringIO(extract(data,".csv"))))
    if not 1<=len(rows)<=10000:
        raise ValueError("请提供 1–10000 局比赛。")
    groups = {}
    for r in rows:
        outcome = (r.get("result") or "").strip().lower()
        if outcome not in {"win","loss","draw","胜","负","平"}:
            raise ValueError("result 仅支持 win、loss、draw 或胜、负、平。")
        name = (r.get("map") or "未标地图").strip()[:60]
        score = float(r["score"]) if r.get("score") else None
        if score is not None and not math.isfinite(score):
            raise ValueError("分数无效。")
        groups.setdefault(name,[]).append((outcome in ("win","胜"),score))
    def summary(label, series):
        values = [s for _,s in series if s is not None]
        return (f"{label}  {len(series)} 局 · 胜率 {mean(w for w,_ in series):.1%}"+
                (f" · 评分均值 {mean(values):.2f}" if values else ""))
    return "\n".join([summary("全部", [p for group in groups.values() for p in group])] +
                     [summary(k,v) for k,v in sorted(groups.items(), key=lambda item:-len(item[1]))[:100]])
