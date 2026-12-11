"""Reviewed source catalog and isolated public-game lookups."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
from urllib.parse import urlsplit

from .browser_task import BrowserScope
from .search_audit import AuditedSearch, SearchAuditRejected


TOPICS = {
    "patches": "最新版本 patch notes 更新公告",
    "events": "活动公告 event dates",
    "data": "机制 数值 game data wiki",
    "guides": "社区攻略 guide",
    "esports": "最新赛事 news schedule",
    "calculator": "游戏计算器",
}

_FIELDS = frozenset(("角色", "武器", "队伍", "目标", "角色等级", "武器等级", "技能等级",
                     "敌人等级", "攻击力", "生命值", "防御力", "暴击率", "暴击伤害", "循环秒数",
                     "物品", "配方", "设施", "目标产率", "等级", "倍率", "地图"))


@dataclass(frozen=True)
class GameSource:
    id: str
    mode: str
    name: str
    url: str
    purpose: str


class GameSourceCatalog:
    def __init__(self, handbook):
        self._games = {}
        for section in re.split(r"(?m)^## ", Path(handbook).read_text(encoding="utf-8"))[1:]:
            slug, _, body = section.partition("\n")
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in self._games:
                raise ValueError("资讯手册游戏 ID 无效或重复。")
            rows = []
            for line in body.splitlines():
                entry = re.fullmatch(r"\| (search|browser) \| \[([^\]]+)\]\((https://[^\s]+)\) \| ([^|]+) \|", line)
                if entry:
                    mode, name, url, purpose = entry.groups()
                    BrowserScope(url)
                    if any(row.url == url for row in rows):
                        raise ValueError("资讯手册中入口重复。")
                    rows.append(GameSource(str(len(rows) + 1), mode, name, url, purpose))
                elif line.startswith("| search ") or line.startswith("| browser "):
                    raise ValueError("资讯手册来源行格式不正确。")
            if not rows:
                raise ValueError("资讯手册中游戏缺少入口。")
            self._games[slug] = tuple(rows)

    def entries(self, game_id, manuals=None):
        if game_id in self._games:
            return self._games[game_id]
        learned = []
        if manuals is not None:
            for url in manuals.research_sources(game_id):
                try:
                    scope = BrowserScope(url)
                except ValueError:
                    continue
                learned.append(GameSource(str(len(learned) + 1), "search", next(iter(scope.origins)), url,
                                          "来自本机建册的已审核公开来源。"))
        return tuple(learned)


class GameOnline:
    def __init__(self, sources, manuals, auditor, *, search=None, browse=None, clock=None):
        self.sources = sources
        self.manuals = manuals
        self.auditor = auditor
        self.search = search
        self.browse = browse
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def options(self, game_id):
        return [{**asdict(entry), "available": bool(self.search if entry.mode == "search" else self.browse)}
                for entry in self.sources.entries(game_id, self.manuals)]

    def lookup(self, game, plan, public_question="", *, save_updates=False):
        checked = self.clock()
        base = {"checked_at": checked.isoformat(), "records": []}
        if not isinstance(plan, dict):
            return {**base, "status": "invalid_plan"}
        topic = plan.get("topic")
        if not isinstance(topic, str) or topic not in TOPICS:
            return {**base, "status": "invalid_plan"}
        ids = plan.get("source_ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 2 or any(type(item) not in (str, int) for item in ids):
            return {**base, "status": "invalid_plan"}
        entries = {entry.id: entry for entry in self.sources.entries(game.game_id, self.manuals)}
        ids = list(dict.fromkeys(map(str, ids)))
        if any(key not in entries for key in ids):
            return {**base, "status": "invalid_source"}
        inputs = self._calculation_inputs(plan.get("parameters"), public_question)
        notes = []
        used_browser = False
        for key in ids:
            source = entries[key]
            try:
                if source.mode == "search" and self.search:
                    notes.extend(self._search(game, source, topic))
                elif (source.mode == "browser" and self.browse and not used_browser
                      and topic in ("calculator", "data", "guides")):
                    used_browser = True
                    result = self.browse(source, game.name, topic, inputs)
                    notes.append({
                        "source": source.name, "url": source.url, "method": "browser",
                        "reported": result.answer if result.excerpts else "未取得可核验的结果原文。",
                        "pages": result.pages, "parameters": inputs,
                        "excerpts": result.excerpts,
                    })
                else:
                    notes.append({"source": source.name, "url": source.url, "status": "unavailable"})
            except SearchAuditRejected:
                notes.append({"source": source.name, "url": source.url, "status": "withheld"})
            except Exception:
                notes.append({"source": source.name, "url": source.url, "status": "unavailable"})
        public_news = [item for item in notes if item.get("method") == "search"]
        archived = False
        if save_updates and topic in ("patches", "events", "esports") and public_news:
            try:
                self.manuals.save_public_update(game.game_id, topic, checked, public_news)
                archived = True
            except (OSError, ValueError):
                pass
        return {"status": "completed" if notes else "no_results", "checked_at": checked.isoformat(),
                "records": notes, "archived": archived}

    def _search(self, game, entry, topic):
        scope = BrowserScope(entry.url)
        host = next(iter(scope.origins))
        query = f"site:{host} {game.name} {TOPICS[topic]}"
        reviewed = AuditedSearch(
            lambda text: [result for result in self.search(text) if scope.allows(result.source)],
            self.auditor,
        )(query)
        return [{"source": entry.name, "url": result.source, "title": result.title,
                 "excerpt": result.text, "method": "search"} for result in reviewed[:3] if result.text.strip()]

    @staticmethod
    def _calculation_inputs(values, question):
        if not isinstance(values, dict):
            return {}
        return {key: value for key, value in values.items()
                if key in _FIELDS and isinstance(value, str) and 1 <= len(value.strip()) <= 60
                and value in question and re.fullmatch(r"[\w .+%×、，,·-]+", value)}
