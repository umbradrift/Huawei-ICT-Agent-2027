"""Durable decision checkpoints. Local paths, receipts and UI capabilities never enter planner data."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from time import monotonic
from threading import Lock
from uuid import uuid4

from .catalog import GROUPS, Output
from .protocol import PROMPT

_active = set()
_guard = Lock()

STATES = {"ready": "等待规划", "review": "等待确认", "running": "执行中或上次意外中断",
          "verify": "等待核对", "ask": "等待补充", "paused": "已暂停", "done": "已完成",
          "cancelled": "已取消"}
COMPLETE = {"ok", "confirmed"}
TERMINAL = {"done", "cancelled"}


def short(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\x00" in value:
        raise ValueError("文本为空或过长。")
    return value.strip()


class Conflict(ValueError):
    pass


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS assistant_tasks(
                  id TEXT PRIMARY KEY, rev INTEGER NOT NULL, modified TEXT, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS assistant_events(
                  task TEXT, rev INTEGER, at TEXT, kind TEXT, PRIMARY KEY(task,rev));
            """)

    def recent(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""SELECT id,modified,json_extract(body,'$.state'),substr(json_extract(body,'$.goal'),1,64)
                FROM assistant_tasks ORDER BY modified DESC LIMIT 200""").fetchall()

    def load(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT body FROM assistant_tasks WHERE id=?", (key,)).fetchone()
        if not row:
            raise Conflict("任务已删除。")
        return json.loads(row[0])

    def save(self, state, kind):
        at = datetime.now(timezone.utc).isoformat()
        key, old = state["id"], state["rev"]
        result = {**state, "rev": old+1, "updated": at}
        body = json.dumps(result, ensure_ascii=False, allow_nan=False)
        with closing(sqlite3.connect(self.path)) as db, db:
            if old < 0:
                db.execute("INSERT INTO assistant_tasks VALUES(?,?,?,?)", (key, 0, at, body))
            elif db.execute("UPDATE assistant_tasks SET rev=?,modified=?,body=? WHERE id=? AND rev=?",
                            (old+1, at, body, key, old)).rowcount != 1:
                raise Conflict("任务已在其他窗口推进，请重新打开。")
            db.execute("INSERT INTO assistant_events VALUES(?,?,?,?)", (key, old+1, at, kind))
        return result

    def remove(self, task):
        with closing(sqlite3.connect(self.path)) as db, db:
            if not db.execute("DELETE FROM assistant_tasks WHERE id=? AND rev=?",
                              (task["id"], task["rev"])).rowcount:
                raise Conflict("任务已变化。")
            db.execute("DELETE FROM assistant_events WHERE task=?", (task["id"],))


def step(tool, args=None, source=0, why="用户手动选择"):
    return dict(tool=tool, args={} if args is None else args, source=source, why=why)


class Session:
    def __init__(self, journal, catalog, state):
        self.db, self.catalog, self.s = journal, catalog, state
        self.private = {}
        self.candidates = {}
        from ..desk.derived import Derived
        self.derived = Derived()
        self.review_detail = ""

    @classmethod
    def create(cls, db, catalog, goal):
        state = dict(id=uuid4().hex, rev=-1, goal=short(goal, 4000), state="ready", queue=[],
                     notes=[], results=[], expanded=[], query=goal.strip(), group="", page=0, turns=0,
                     question="", answer="", denied=[], refs=[], hints=[], error="")
        return cls(db, catalog, db.save(state, "create"))

    def change(self, kind, **updates):
        if "queue" in updates and kind not in ("claim","result","parallel","studio"):
            updates.setdefault("branch",{})
        if "queue" in updates and (kind not in ("result","parallel") or not updates["queue"]):
            updates.setdefault("repair_links",{})
            updates.setdefault("repair_origins",{})
        if "queue" in updates and kind not in ("pause", "resume"):
            updates.setdefault("retry_tail", [])
            updates.setdefault("retry_rebased", False)
            updates.setdefault("retry_ordered", False)
        self.s = self.db.save({**self.s, **updates}, kind)

    def require(self, *states):
        if self.s["state"] not in states:
            raise ValueError("当前任务状态不允许此操作。")

    def cards(self):
        s = self.s
        return self.catalog.search(s["query"], s["group"], s["page"])

    def payload(self):
        s = self.s
        data = {k: deepcopy(s[k]) for k in ("goal", "notes", "hints", "denied", "error", "query", "group", "page")}
        data.update(groups=GROUPS.copy(), **self.cards(),
                    manuals=[self.catalog.tools[k].manual() for k in s["expanded"] if k in self.catalog.tools],
                    results=[dict({k: deepcopy(row[k]) for k in ("id", "tool", "status", "fact", "metrics", "at")},
                                  file_count=self.file_count(row))
                             for row in s["results"]])
        return data

    def file_count(self, row):
        if row["status"] != "ok":
            return 0
        return len(row.get("receipt", {}).get("files", ())) or len(self.candidates.get(row["id"], ()))

    def validate(self, item, model=False, planned=()):
        if type(item) is not dict or set(item) != {"tool", "args", "source", "why"}:
            raise ValueError("每步需含 tool、args、source 和 why。")
        tool = self.catalog.require(item["tool"], item["args"])
        from ..desk.intent import check
        check(self.s,item,planned)
        short(item["why"], 180)
        if model and tool.key not in self.s["expanded"]:
            raise ValueError("必须先展开工具说明。")
        if model and tool.key in self.s["denied"]:
            raise ValueError("用户已拒绝此工具。")
        source = item["source"]
        count = len(self.s["results"])
        if type(source) is not int or not 0 <= source <= count + len(planned):
            raise ValueError("只能使用已有结果或同一计划的前序结果。")
        if source:
            if tool.key in ("courses", "memories"):
                origin = self.s["results"][source-1] if source <= count else planned[source-count-1]
                if origin["tool"] != "word_bundle":
                    raise ValueError("专项草稿只接收资料摘录工具的输出。")
            elif tool.source not in ("files", "convert", "screen", "restore"):
                raise ValueError("该工具不支持文件交接。")
            if source > count:
                earlier = self.catalog.tools[planned[source-count-1]["tool"]]
                from .exchange import OUTPUT_TYPE, CARDS, compatible
                if earlier.key in OUTPUT_TYPE and tool.key in CARDS and not compatible(earlier.key,tool.key):
                    raise ValueError("上游文件格式不适用，请换用兼容工具或独立选择输入。")
                if earlier.mode != "create" and earlier.key not in {"download", "find", "dated_find", "locate_game", "word", "excel", "slides", "pdf", "translate", "batch", "game_clip", "daily_lab", "submit_pack", "webdesk"}:
                    raise ValueError("引用的前序工具不生成文件或候选。")
            elif not self.file_count(self.s["results"][source-1]):
                raise ValueError("没有可用的文件交接结果。重新打开后请重新选择搜索候选。")
        return tool

    def plan(self, steps, model=False, recipe=False):
        self.require("ready")
        self.validate_plan(steps, model, recipe)
        self.change("plan", queue=deepcopy(steps), state="review", error="", turns=0)

    def validate_plan(self, steps, model, recipe):
        if (type(steps) is not list or not 1 <= len(steps) <= (40 if recipe else 4)
                or len(self.s["results"]) + len(steps) > 40):
            raise ValueError("一次计划 1 至 4 步，每项任务最多 40 步。")
        seen = set()
        for i, item in enumerate(steps):
            tool = self.validate(item, model, steps[:i])
            signature = self.signature(item)
            previous = self.s["results"]
            completed = [r for r in previous if self.signature(r["step"]) == signature and r["status"] in COMPLETE]
            repeat_probe = (tool.mode == "read" and completed and
                            any(r["status"] == "confirmed" for r in previous[completed[-1]["id"]:]))
            if (not recipe and signature in seen) or (model and completed and not repeat_probe):
                raise ValueError("重复步骤。需要复查时请用户手动选择。")
            if model and sum(self.signature(row["step"]) == signature for row in self.s["results"]) >= 2:
                raise ValueError("相同操作已尝试两次，请改用其他方法或询问用户。")
            seen.add(signature)

    def expired_searches(self):
        """Only local, ephemeral folder searches can be offered again after reopening."""
        rows = self.s["results"]
        missing = {}
        for item in self.s["queue"]:
            source = item["source"]
            if not 1 <= source <= len(rows):
                continue
            row = rows[source-1]
            if (row["status"] == "ok" and row["tool"] in {"find", "dated_find", "locate_game"}
                    and not self.file_count(row) and row["step"]["source"] == 0):
                missing[source] = row["step"]
        return missing

    def refresh_searches(self):
        """Rebuild references in one journal revision. Never perform or restore grants."""
        self.require("review", "paused")
        missing = self.expired_searches()
        if not missing:
            raise ValueError("没有需重新查找的候选。")
        count = len(self.s["results"])
        if count + len(self.s["queue"]) + len(missing) > 40:
            raise ValueError("重新查找将超出 40 步，请先移除不需要的分支。")
        queue, remap = [], {}
        for index, item in enumerate(deepcopy(self.s["queue"]), count+1):
            source = item["source"]
            if source in missing and source not in remap:
                original = missing[source]
                queue.append(step(original["tool"], deepcopy(original["args"]),
                                  why=f"重新查找 #{source} 的候选，请重新选择目录与文件。"))
                remap[source] = count + len(queue)
            item["source"] = remap.get(source, source)
            queue.append(item)
            remap[index] = count + len(queue)
        self.validate_plan(queue, model=False, recipe=True)
        self.change("refresh_searches", queue=queue, state="review", error="", turns=0,
                    branch=self.s.get("branch", {}))

    @staticmethod
    def signature(item):
        return json.dumps([item["tool"], item["args"], item["source"]], sort_keys=True)

    def decide(self, reply):
        self.require("ready")
        if type(reply) is not dict:
            raise ValueError("决策不是对象。")
        action = reply.get("action")
        s = self.s
        keys = set(reply) - {"action"}
        if action == "search" and keys == {"query", "group", "page"}:
            if not self.catalog.search(reply["query"], reply["group"], reply["page"])["cards"]:
                raise ValueError("检索页不存在。")
            self.change("search", group=reply["group"], query=reply["query"], page=reply["page"],
                        turns=s["turns"]+1, error="")
        elif action == "expand" and keys == {"ids"}:
            ids = reply["ids"]
            visible = {card["id"] for card in self.cards()["cards"]}
            if (not isinstance(ids, list) or not 1 <= len(ids) <= 4 or
                    any(type(k) is not str or k not in visible for k in ids) or len(set(ids)) != len(ids)):
                raise ValueError("只能展开当前页的 1 至 4 个不同编号。")
            self.change("expand", expanded=([i for i in s["expanded"] if i not in ids]+ids)[-6:],
                        turns=s["turns"]+1, error="")
        elif action == "plan" and keys == {"steps"}:
            self.plan(reply["steps"], True)
        elif action == "ask" and keys == {"question"}:
            self.change("ask", question=short(reply["question"], 400), state="ask", turns=0, error="")
        elif action == "finish" and keys == {"answer", "evidence"}:
            refs = reply["evidence"]
            ok = {r["id"] for r in s["results"] if r["status"] in COMPLETE}
            if (type(refs) is not list or any(type(i) is not int or i not in ok for i in refs)
                    or len(set(refs)) != len(refs) or bool(ok) != bool(refs)):
                raise ValueError("请引用真实完成的证据编号。")
            answer = short(reply["answer"], 1500) if ok else "没有可核实的完成结果。请补充线索或重新规划。"
            if ok:
                from ..desk.intent import finish_issue
                issue = finish_issue(s, refs)
                if issue:
                    self.change("partial", state="ask", question=issue, error="", answer="", refs=[])
                    return
                self.change("finish", state="done", answer=answer, refs=refs, error="")
            else:
                self.change("no_evidence", state="ask", question=answer, error="")
        else:
            raise ValueError("不支持的动作或字段。")

    def think(self, ask, cancel=lambda: False, *, provider="direct"):
        self.require("ready")
        from . import budget
        deadline = monotonic()+self.s.get("seconds",180)
        visited = set()
        for _ in range(10):
            if self.s.get("decisions",0)>=self.s.get("calls",40) or monotonic()>=deadline:
                self.change("budget",state="paused",error="任务请求或本轮时间达到上限，请核对预算。")
                return
            if cancel():
                self.pause()
                return
            # Other planner-visible fields are immutable within this authorized round.
            s = self.s
            frame = (s["query"],s["group"],s["page"],frozenset(s["expanded"]),s["error"])
            if frame in visited:
                self.change("stalled",state="paused",
                            error="本轮规划重复检索相同内容，已停止请求。请补充目标或手动选择工具。")
                return
            visited.add(frame)
            try:
                budget.check(self.s,1)
            except ValueError as exc:
                self.change("budget",state="paused",error=str(exc))
                return
            try:
                self.change("decision", decisions=self.s.get("decisions", 0)+1,
                            used_hints=sorted(set(self.s.get("used_hints", ())).union(self.s["hints"])))
                started = monotonic()
                trace = dict(provider=provider,call=self.s["decisions"],failed=True)
                try:
                    with budget.observe(trace):
                        response = ask(self.payload())
                    trace["failed"] = False
                finally:
                    trace["ms"] = round(1000*(monotonic()-started))
                    self.change("response",planner_trace=(self.s.get("planner_trace",[])+[trace])[-100:])
            except Conflict:
                raise
            except json.JSONDecodeError:
                response = None
            except Exception:
                self.change("offline", state="paused", error="模型请求失败，请核对端点或使用本机工具。")
                return
            if monotonic()>=deadline:
                self.change("budget",state="paused",error="本轮超时，返回的计划未采用。")
                return
            if cancel():
                self.pause()
                return
            try:
                self.decide(response)
            except Conflict:
                raise
            except ValueError as exc:
                if self.s["error"]:
                    self.change("invalid", state="paused", error="决策连续无效，请修改目标或手动选择。")
                    return
                self.change("correction", error=str(exc))
            if self.s["state"] != "ready":
                return
        self.change("budget", state="paused", error="已达到本轮规划上限。")

    def note(self, text):
        self.require("ask", "paused", "ready", "review")
        self.change("user", notes=self.s["notes"]+[short(text, 600)], question="", state="ready",
                    queue=[], turns=0, error="")

    def pause(self):
        self.require("ready", "review", "ask")
        self.change("pause", state="paused")

    def resume(self):
        self.require("paused")
        self.change("resume", state="review" if self.s["queue"] else "ask" if self.s["question"] else "ready",
                    turns=0, error="")

    def close(self, cancelled=False):
        self.require("ready", "review", "paused", "ask")
        self.change("cancel" if cancelled else "complete", state="cancelled" if cancelled else "done",
                    queue=[], question="", answer="任务已取消，保留已有结果。" if cancelled else "用户结束了任务。")

    def claim(self, destination=None, sources=()):
        self.require("review")
        tool = self.validate(self.s["queue"][0])
        token = uuid4().hex
        pending = ""
        if destination:
            from .outputs import output_dir
            pending = "本次预定输出位置  " + str(output_dir(destination, token))
        self.change("claim", state="running", token=token, pending=pending, staged=None, input_ids=list(sources))
        return tool

    def perform(self, ctx):
        """Called only after UI consent. Publish a checkpoint before entering the adapter."""
        self.require("review")
        item = self.s["queue"][0]
        tool = self.validate(item)
        if tool.mode == "panel":
            raise ValueError("请使用专项交接。")
        from ..desk.objectives import join_suggestion
        expected = self.s.get("repair_links",{}).get(str(len(self.s["results"])+1)) or join_suggestion(self.s,item)
        if expected and tuple(expected)!=ctx.sources:
            raise ValueError("汇合输入与计划不符，请核对编号和顺序。")
        ctx.check()
        with _guard:
            if ctx.sources:
                from ..desk.dependencies import join_inputs
                join_inputs(self,item,ctx.sources)
            self.claim(ctx.destination,ctx.sources)
            token = self.s["token"]
            _active.add(token)
        try:
            self._perform(item, tool, ctx, token)
        finally:
            with _guard:
                _active.discard(token)

    def _perform(self, item, tool, ctx, token):
        ctx.token = token
        def checkpoint(receipt):
            self.require("running")
            if (self.s.get("staged") or self.s.get("token")!=token or
                    self.s.get("pending")!="本次预定输出位置  "+receipt["root"]):
                raise Conflict("副本与当前任务不匹配。")
            self.change("prepare_output",staged=deepcopy(receipt))
        ctx.before_write = checkpoint if tool.mode=="create" else None
        started = monotonic()
        try:
            if ctx.sources:
                from ..desk.dependencies import join_inputs
                ctx.hashes = join_inputs(self,item,ctx.sources,verify=True)
                ctx.inputs = tuple(ctx.hashes)
            elif item["source"]:
                from .outputs import verified_files
                receipt = self.s["results"][item["source"]-1]["receipt"]
                if receipt.get("files"):
                    ctx.inputs = verified_files(receipt)
                    ctx.hashes = {Path(receipt["root"]) / k: v for k, v in receipt["files"].items()}
                else:
                    ctx.identities = dict(self.candidates[item["source"]])
                    if not ctx.inputs or any(path not in ctx.identities for path in ctx.inputs):
                        raise ValueError("请选择本次搜索范围内的候选。")
            if tool.key == "versions_diff":
                goal = self.s["goal"]
                if "同名" in goal and len({Path(p).name.casefold() for p in ctx.inputs}) != 1:
                    raise ValueError("请按目标选择同名文档。")
                if ("两份" in goal or "2份" in goal) and len(ctx.inputs) != 2:
                    raise ValueError("本次请只选择两份文档。")
            ctx.check()
            current = self.db.load(self.s["id"])
            if current["rev"]!=self.s["rev"] or current["token"]!=token:
                raise Conflict("任务已变更。")
            from .meter import stage
            from ..desk.revisions import TRANSFORMS,supports
            ctx.previous = None
            if tool.key in ("cross_check","cross_tables") or tool.key in TRANSFORMS:
                ctx.scope,ctx.derived = self.s["id"],self.derived
                if ctx.reuse_result:
                    n = ctx.reuse_result
                    if type(n)!=int or not 1<=n<=len(self.s["results"]):
                        raise ValueError("上版编号失效。")
                    old = self.s["results"][n-1]
                    if not supports(tool.key,old):
                        raise ValueError("上版记录不可用。")
                    ctx.previous = old["receipt"]
                    ctx.previous_partial = old["tool"]=="cross_tables"
            with stage(self.s["id"],tool.key):
                result = self.catalog.execute(tool.key, item["args"], ctx)
        except Conflict:
            raise
        except InterruptedError:
            result = Output("已停止，必要时核对本机输出。", status="stopped")
        except Exception as exc:
            from ..desk.execution import failure
            result = Output(failure(exc), str(exc)[:500], status="failed")
        finally:
            ctx.before_write = None
        if self.s.get("staged") and result.status!="ok":
            self.change("incomplete_output",state="verify",pending=self.s["pending"]+"\n写入未确认。请检查目录，勿重复执行。")
            return
        if tool.key == "versions_diff" and result.status == "ok":
            self.review_detail = result.local
            self.change("compare_review", state="verify",
                        pending="请在本机核对正文差异和定稿选择，再记录交接结果。若重开后明细已清除，请重新比对。")
            return
        if result.status == "unconfirmed":
            self.change("verify_effect", state="verify", pending=result.fact)
            return
        self.record(result, pause=ctx.cancel(), elapsed=round(1000*(monotonic()-started)))

    def handoff(self, open_panel):
        self.require("review")
        item = self.s["queue"][0]
        if self.validate(item).mode != "panel":
            raise ValueError("此工具不能交接。")
        if item["tool"]=="file_manager":
            from ..desk.intent import verify_backup
            verify_backup(self.s)
        self.claim()
        self.change("handoff", state="verify")
        return open_panel(item["tool"])

    def recover_output(self, *, approved=False):
        """Attach only the already written, exact set. Never invoke an adapter."""
        from .outputs import verified_files
        self.require("running","verify")
        receipt = self.s.get("staged")
        token = self.s.get("token")
        with _guard:
            if (approved is not True or not receipt or token in _active or not token or
                    Path(receipt["root"]).name!="ICT-"+token or self.s.get("withdrawal") or
                    self.db.load(self.s["id"])["rev"]!=self.s["rev"]):
                raise Conflict("未授权、任务仍在执行或状态已变化。")
        paths = verified_files(receipt)
        if self.s["queue"][0]["tool"] in ("cross_check","cross_tables"):
            from ..desk.reconcile import verify_receipt
            verify_receipt(receipt,tables_only=self.s["queue"][0]["tool"]=="cross_tables")
        metrics = dict(files=len(paths),bytes=sum(p.stat().st_size for p in paths))
        self.record(Output("本人已核对中断前的副本，文件清单与摘要一致。",receipt["root"],
                           metrics,receipt,status="ok"))

    def reconcile(self, success, text):
        self.require("verify", "running")
        with _guard:
            if self.s.get("token") in _active:
                raise Conflict("另一窗口仍在执行该步骤。")
        if s := self.s.get("withdrawal"):
            return self.resolve_withdrawal(s)
        if success and self.s.get("staged"):
            raise ValueError("请先复核已写副本。")
        self.record(Output(short(text, 500), status="confirmed" if success else "unconfirmed"))
        self.review_detail = ""

    def reject(self, text=""):
        self.require("review")
        self.record(Output("用户拒绝该步骤。" + (short(text, 500) if text else ""), status="denied"))

    def record(self, output, pause=False, elapsed=None):
        self.require("running", "verify", "review")
        s = self.s
        item = s["queue"][0]
        n = len(s["results"])+1
        row = dict(id=n, step=item, tool=item["tool"], fact=output.fact[:1200], metrics=output.metrics,
                   status=output.status, receipt=output.receipt, at=datetime.now(timezone.utc).isoformat())
        original = s.get("repair_origins",{}).get(str(n))
        if original and output.status=="ok":
            row["replaces"] = original
        if s.get("input_ids"):
            row["sources"] = s["input_ids"]
        if s.get("token"):
            row["attempt"] = s["token"]
        if elapsed is not None:
            row["elapsed_ms"] = elapsed
        remaining = s["queue"][1:] if output.status in COMPLETE else []
        message = ""
        empty_search = False
        if (any(q["source"] == n for q in remaining) and
                not (output.receipt.get("files") or output.candidates)):
            remaining = []
            empty_search = item["tool"] in ("find","dated_find","locate_game") and not s.get("branch")
            message = "本次没有可交接的文件，" + ("可用「重试」重新安排查找和后续步骤。" if empty_search
                                              else "剩余计划已清空。")
        denied = s["denied"] + ([item["tool"]] if output.status == "denied" else [])
        alternate = None
        if s.get("branch") and not pause:
            from ..desk.flows import fallback
            alternate = fallback(self,output)
            if alternate:
                remaining = [alternate]
                message = "命中流程条件，原后续步骤停止，替代步骤等待确认。"
        state = "paused" if pause or output.status == "stopped" else "review" if remaining else "ready"
        retry = s["queue"] if (empty_search or output.status in ("failed","missing","stopped")) and not remaining else []
        self.change("result", state=state, results=s["results"]+[row], queue=remaining, denied=denied,
                    retry_tail=retry if len(retry)>1 else [],retry_ordered=bool(s.get("branch")),
                    error=message, token="", pending="", staged=None, input_ids=[], branch=s.get("branch",{}) if remaining and not alternate else {})
        self.private[n] = output.local
        if (state=="ready" and s.get("recovery") and not s.get("branch")
                and not row.get("sources") and (empty_search or output.status in ("failed","missing"))):
            from ..desk.dependencies import recovery_draft
            draft = recovery_draft(self)
            if draft:
                self.plan(draft,recipe=True)
        if output.candidates:
            self.candidates[n] = output.candidates

    def undo(self, n):
        """Never auto-replay an interrupted compensation or mutate a source file."""
        from .outputs import withdraw
        self.require("ready", "review", "paused", "done", "cancelled")
        rows = deepcopy(self.s["results"])
        if type(n) is not int or not 1 <= n <= len(rows):
            raise ValueError("无此结果。")
        row = rows[n-1]
        if row["status"] != "ok" or not row["receipt"].get("files"):
            raise ValueError("仅支持撤回本助手成功生成的新目录。")
        root = Path(row["receipt"]["root"])
        target = root.with_name("ICT-withdrawn-" + uuid4().hex)
        request = dict(n=n, target=str(target), state=self.s["state"])
        row["status"] = "undo_pending"
        with _guard:
            self.change("undo_claim", results=rows, state="verify", withdrawal=request,
                        pending=f"撤回中断后请核对两个位置，再点击记录交接结果。\n{root}\n{target}")
            _active.add(str(target))
        try:
            try:
                withdraw(row["receipt"], target)
            except Exception:
                if root.exists() and not target.exists():
                    self._clear_withdrawal(request)
                raise
            return self._complete_withdrawal(request)
        finally:
            with _guard:
                _active.discard(str(target))

    def resolve_withdrawal(self, request):
        from .outputs import verified_files
        with _guard:
            if request["target"] in _active:
                raise Conflict("撤回尚未结束。")
        receipt = self.s["results"][request["n"]-1]["receipt"]
        root, target = Path(receipt["root"]), Path(request["target"])
        if root.exists() and not target.exists():
            return self._clear_withdrawal(request)
        if root.exists() or not target.exists():
            raise ValueError("两个位置同时存在或均不存在，请先手动核对。")
        verified_files({**receipt, "root": str(target)}, withdrawn=True)
        return self._complete_withdrawal(request)

    def _clear_withdrawal(self, request):
        rows = deepcopy(self.s["results"])
        rows[request["n"]-1]["status"] = "ok"
        self.change("undo_blocked", results=rows, state=request["state"], pending="", withdrawal=None)

    def _complete_withdrawal(self, request):
        n, location = request["n"], request["target"]
        rows = deepcopy(self.s["results"])
        rows[n-1].update(status="withdrawn", fact="新输出已移至同级撤回目录。",
                         receipt={"withdrawn": location})
        self.change("undo", results=rows, refs=[], answer="", queue=[], state="paused", pending="", withdrawal=None)
        self.private[n] = location
        return location
