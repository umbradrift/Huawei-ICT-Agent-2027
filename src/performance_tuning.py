"""Persistent single-change performance trials and optional read-only hardware samples."""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from uuid import uuid4

from .game_performance import compare, graphics_context


class TuningLog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS tuning_events (
                session TEXT, revision INTEGER, utc TEXT, event TEXT, state TEXT,
                PRIMARY KEY (session, revision)
            )""")

    def _commit(self, session, revision, event, state):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest, = db.execute("SELECT MAX(revision) FROM tuning_events WHERE session = ?", (session,)).fetchone()
            if latest != revision:
                raise ValueError("会话已变化，请重新载入。")
            db.execute("INSERT INTO tuning_events VALUES (?, ?, ?, ?, ?)",
                       (session, 0 if revision is None else revision + 1,
                        datetime.now(timezone.utc).isoformat(), event, json.dumps(state, ensure_ascii=False)))

    def begin(self, game, pid, scene, fps, seconds, settings, *, complete, nvidia=None,
              conditions=None, process_started=None):
        if (type(pid) is not int or pid < 1 or not scene.strip() or not game.strip()
                or type(fps) is not int or not 10 <= fps <= 1000
                or type(seconds) is not int or not 10 <= seconds <= 180):
            raise ValueError("请提供进程、复测场景、10–1000 目标帧率和 10–180 秒采样时长。")
        if complete is not True or not isinstance(settings, dict) or not settings:
            raise ValueError("请记录能访问的图形设置并确认菜单已覆盖，未知值写为未知。")
        session = uuid4().hex
        self._commit(session, None, "settings", {
            "game": game, "pid": pid, "scene": scene, "fps": fps, "seconds": seconds,
            "settings": settings, "nvidia": nvidia, "conditions": conditions or "",
            "process_started": process_started, "phase": "baseline", "round": 0,
        })
        return session

    def events(self, session):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT revision, utc, event, state FROM tuning_events
                                 WHERE session = ? ORDER BY revision""", (session,)).fetchall()
        return [{"revision": revision, "utc": utc, "event": event, **json.loads(state)}
                for revision, utc, event, state in rows]

    def latest(self, game, pid, process_started):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT session, state FROM tuning_events ORDER BY rowid DESC").fetchall()
        for session, encoded in rows:
            state = json.loads(encoded)
            if (state["game"], state["pid"], state["process_started"]) == (game, pid, process_started):
                return session
        return None

    def _state(self, session, *phases):
        rows = self.events(session)
        if not rows or rows[-1]["phase"] not in phases:
            raise ValueError("当前会话阶段不支持这个操作。")
        state = rows[-1]
        revision = state.pop("revision")
        state.pop("utc")
        state.pop("event")
        return revision, state

    def collect(self, session, sampler, *, conditions=None):
        revision, state = self._state(session, "baseline", "retest")
        phase = state["phase"]
        if phase == "retest" and conditions is not None:
            state["trial_conditions"] = conditions
        try:
            report = sampler(state)
        except Exception as error:
            self._commit(session, revision, "sample_error", {**state, "last_error": str(error)})
            raise
        state.pop("last_error", None)
        state["last_report"] = report
        if report.get("status") not in ("investigate", "within_target"):
            self._commit(session, revision, "sample_unavailable", state)
            return state
        if phase == "baseline":
            state.update(baseline=report, phase="suggest")
        else:
            comparison = compare(state["baseline"], report)
            if state.get("trial_conditions", state["conditions"]) != state["conditions"]:
                comparison = {"status": "incomparable", "reason": "用户报告复测条件改变"}
            state.update(comparison=comparison, phase="decision")
        self._commit(session, revision, phase, state)
        return state

    def propose(self, session, advise):
        revision, state = self._state(session, "suggest")
        settings = state["settings"]
        result = advise({**graphics_context(state["baseline"], settings=settings),
                         "conditions": state["conditions"], "nvidia": state["nvidia"],
                         "previous_trial": state.get("proposal"), "comparison": state.get("comparison")})
        if not isinstance(result, dict) or not isinstance(result.get("reason"), str) or not result["reason"].strip():
            raise ValueError("性能顾问未返回可核验的建议。")
        if result.get("action") == "adjust":
            name, value = result.get("setting"), result.get("value")
            if (not isinstance(name, str) or name not in settings or settings[name] in ("未知", "", None)
                    or not isinstance(value, str) or not value.strip() or value == settings[name]):
                raise ValueError("建议必须只调整一项已确认设置。")
            state.update(proposal={"name": name, "from": settings[name], "to": value,
                                   "reason": result["reason"]}, phase="change", round=state["round"] + 1)
        elif result.get("action") == "hold":
            state["advice"] = result["reason"]
        else:
            raise ValueError("性能顾问只能提出单项试调或保持。")
        self._commit(session, revision, "suggestion", state)
        return state

    def confirm_change(self, session, actual):
        revision, state = self._state(session, "change")
        if actual is None:
            state.update(actual=None, phase="suggest")
            self._commit(session, revision, "skipped", state)
        else:
            if not isinstance(actual, str) or not actual.strip():
                raise ValueError("请输入实际设置值。")
            if actual == state["proposal"]["from"]:
                raise ValueError("设置未改变。可选择跳过建议。")
            state.pop("trial_conditions", None)
            state.update(actual=actual, phase="retest")
            self._commit(session, revision, "user_change", state)

    def decide(self, session, decision, feel=""):
        revision, state = self._state(session, "decision")
        state["feel"] = feel
        proposal = state["proposal"]
        if decision == "keep" and state["comparison"]["status"] != "incomparable":
            state["settings"][proposal["name"]] = state["actual"]
            state.update(baseline=state["last_report"], phase="suggest")
        elif decision == "restored":
            state.update(phase="suggest", actual=None)
        elif decision == "repeat":
            state["phase"] = "retest"
        else:
            raise ValueError("请确认保留、已手动恢复或重测。不可比的轮次不能直接保留。")
        self._commit(session, revision, decision, state)

    def stop(self, session):
        revision, state = self._state(session, "baseline", "suggest", "change", "retest", "decision")
        state["phase"] = "done"
        self._commit(session, revision, "stopped", state)


_SENSOR_QUERY = (
    "Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor -ErrorAction Stop | "
    "Where-Object { $_.SensorType -in 'Temperature','Clock','Power','Load' } | "
    "Select-Object -First 256 Name,SensorType,Value,Identifier | ConvertTo-Json -Compress"
)


def read_hardware_sensors():
    """Read optional LHM WMI sensors with a fixed query and bounded runtime."""
    if os.name != "nt":
        return []
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        command = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", _SENSOR_QUERY],
                                 capture_output=True, timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
        data = json.loads(command.stdout) if command.returncode == 0 and command.stdout else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    return data if isinstance(data, list) else [data] if isinstance(data, dict) else []
