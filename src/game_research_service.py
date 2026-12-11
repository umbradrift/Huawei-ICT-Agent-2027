"""Desktop provider adapters for isolated missing-guide research."""
from contextlib import closing
import json
import os
import re
import sqlite3
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

from .game_conversation import GameIdentity
from .game_manuals import GameResearchWorker, ResearchRequest
from .search_audit import SearchAuditAgent, SearchResult
from .screenshot_assistant import Endpoint, _NoRedirect


def brave_search(query, key):
    request = Request("https://api.search.brave.com/res/v1/web/search?" + urlencode({"q": query, "count": 5}),
                      headers={"X-Subscription-Token": key, "Accept": "application/json"})
    with build_opener(_NoRedirect()).open(request, timeout=12) as response:
        data = json.loads(response.read(500_001))
    results = []
    for item in data.get("web", {}).get("results", []):
        url = item.get("url", "")
        source = urlsplit(url)
        if source.scheme == "https" and source.hostname and source.username is None:
            results.append(SearchResult(url[:512], item.get("title", "")[:200],
                                        item.get("description", "")[:1200]))
    return results


class LocalGameRegistry:
    def __init__(self, path, catalog, genres):
        self.path = path
        self.catalog = catalog
        self.genres = frozenset(genres)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS local_games
                       (id TEXT PRIMARY KEY, name TEXT NOT NULL, genre TEXT NOT NULL, version TEXT, region TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS local_game_processes
                       (executable TEXT, path TEXT, game_id TEXT NOT NULL, PRIMARY KEY(executable, path))""")
            for slug, name, genre in db.execute("SELECT id, name, genre FROM local_games"):
                if slug not in catalog.games:
                    catalog.games[slug] = GameIdentity(slug, name, genre)

    def add(self, slug, name, genre, version=None, region=None):
        name = name.strip()
        if (not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 72
                or slug in self.catalog.games or genre not in self.genres
                or not 1 <= len(name) <= 100 or any(ord(char) < 32 for char in name)
                or any(value and (len(value) > 80 or any(ord(char) < 32 for char in value))
                       for value in (version, region))):
            raise ValueError("请填写未使用的英文游戏 ID、公开游戏名称和有效类别。")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO local_games VALUES (?, ?, ?, ?, ?)", (slug, name, genre, version, region))
        game = self.catalog.games[slug] = GameIdentity(slug, name, genre)
        return game

    def request(self, game):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT version, region FROM local_games WHERE id = ?", (game.game_id,)).fetchone()
        return ResearchRequest(game.game_id, game.name, game.genre_id, *row) if row else None

    def bind_process(self, game, executable, path):
        if not path:
            return
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO local_game_processes VALUES (?, ?, ?)",
                       (executable.casefold(), path.casefold(), game.game_id))

    def identify(self, executable, path):
        if path:
            with closing(sqlite3.connect(self.path)) as db:
                row = db.execute("SELECT game_id FROM local_game_processes WHERE executable = ? AND path = ?",
                                 (executable.casefold(), path.casefold())).fetchone()
            if row:
                return self.catalog.games.get(row[0])
        return self.catalog.identify(executable, path)


def configured_worker(manuals):
    key = os.environ.get("ICT_BRAVE_SEARCH_KEY", "").strip()
    if not key:
        raise ValueError("尚未配置搜索服务 ICT_BRAVE_SEARCH_KEY，继续使用本机手册。")
    research = Endpoint.configured("ICT_RESEARCH")
    audit = Endpoint.configured("ICT_SEARCH_AUDIT")
    return GameResearchWorker.with_model(
        manuals, research.chat_text,
        lambda _, draft: 0 < len(draft.markdown) <= 24_000,
        search=lambda query: brave_search(query, key),
        auditor=SearchAuditAgent(audit.chat_text),
    )
