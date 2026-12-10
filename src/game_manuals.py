"""On-demand game guides and an isolated worker for local guide refreshes."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import urlsplit

from .search_audit import AuditedSearch


def _slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("Expected a game or genre ID")
    return value


def _chapters(text):
    parts = re.split(r"(?m)^## (.+?)\s*$", text)
    return list(zip(parts[1::2], (part.strip() for part in parts[2::2]), strict=True))


def read_graphics_manual(topics=()):
    """Return the catalog and decision rules plus explicitly selected sections."""
    path = Path(__file__).resolve().parents[1] / "docs/game-knowledge/graphics.md"
    chapters = {}
    for heading, body in _chapters(path.read_text(encoding="utf-8")):
        topic, title = heading.split(" ", 1)
        chapters[topic] = {"title": title, "body": body}
    selected = list(dict.fromkeys(("decision", *topics)))
    if len(selected) > 5 or any(topic not in chapters for topic in selected):
        raise ValueError("Choose up to four recognized graphics topics")
    return {
        "catalog": {topic: section["title"] for topic, section in chapters.items()},
        "sections": {topic: chapters[topic] for topic in selected},
    }


def _atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_text(text, encoding="utf-8")
        staged.replace(path)


@dataclass(frozen=True)
class ResearchRequest:
    game_id: str
    game_name: str
    genre_id: str
    observed_version: str | None = None


@dataclass(frozen=True)
class ResearchDraft:
    game_id: str
    version: str
    checked_on: date
    sources: tuple[str, ...]
    markdown: str


class GameManuals:
    """A bundled read-only corpus and an independently writable local directory."""

    def __init__(self, bundled, local):
        self.bundled = Path(bundled).resolve()
        self.local = Path(local).resolve()
        if self.local.is_relative_to(self.bundled):
            raise ValueError("Local manuals require a separate directory")

    def _guides(self, game_id, genre_id):
        game = _slug(game_id)
        genre = _slug(genre_id)
        references = self.bundled / "reference" / game
        paths = [
            (self.local / f"{game}.md", "local"),
            (self.bundled / "games" / f"{game}.md", "bundled"),
            *((path, f"reference:{path.stem}")
              for path in sorted(references.glob("*.md"))),
            (self.bundled / "genres" / f"{genre}.md", "genre"),
        ]
        for path, origin in paths:
            try:
                text = path.read_text(encoding="utf-8")
            except FileNotFoundError:
                continue
            chapters = _chapters(text)
            if chapters:
                yield origin, text, chapters

    def index(self, game_id, genre_id):
        """Return scope and section titles only, in resolution order."""
        return [{"source": origin, "chapters": [title for title, _ in chapters]}
                for origin, _, chapters in self._guides(game_id, genre_id)]

    def read(self, game_id, genre_id, title, *, source=None):
        """Read one section from the selected scope or use the normal precedence."""
        for origin, text, chapters in self._guides(game_id, genre_id):
            if source is not None and origin != source:
                continue
            for heading, body in chapters:
                if heading == title:
                    summary = text.split("\n## ", 1)[0].strip()
                    return {"source": origin, "summary": summary, "title": heading, "body": body}
        return None

    def publish(self, request, draft):
        """Publish a host-reviewed draft, keeping the previous local text addressable."""
        game = _slug(request.game_id)
        if (draft.game_id != game or not draft.version.strip()
                or (request.observed_version and draft.version != request.observed_version)
                or not draft.sources or not _chapters(draft.markdown)):
            raise ValueError("Draft has incomplete or mismatched scope")
        for url in draft.sources:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
                raise ValueError("Expected public HTTPS source links")
        path = self.local / f"{game}.md"
        text = (
            f"# {request.game_name}\n\n"
            f"版本 {draft.version}。查证日期 {draft.checked_on.isoformat()}。\n\n"
            + draft.markdown.strip() + "\n\n## 资料来源\n\n"
            + "\n".join(f"- <{url}>" for url in draft.sources) + "\n"
        )
        if path.exists():
            previous = path.read_text(encoding="utf-8")
            old_hash = sha256(previous.encode()).hexdigest()
            _atomic_text(self.local / "history" / game / f"{old_hash}.md", previous)
        _atomic_text(path, text)
        return path


class GameResearchWorker:
    """Accept public game metadata and publish host-reviewed drafts.

    Network research uses with_search to receive a guarded search capability.
    The basic constructor accepts a researcher that already supplies vetted drafts.
    """

    def __init__(self, manuals, research, review, *, workers=2):
        self.manuals = manuals
        self.research = research
        self.review = review
        self.executor = ThreadPoolExecutor(max_workers=workers)
        self.jobs = {}
        self.lock = Lock()

    @classmethod
    def with_search(cls, manuals, research, review, *, search, auditor, workers=2):
        """Give research(request, search) access to screened public results."""
        guarded_search = AuditedSearch(search, auditor)

        def research_with_audit(request):
            return research(request, guarded_search)

        return cls(manuals, research_with_audit, review, workers=workers)

    def submit(self, request):
        game = _slug(request.game_id)
        _slug(request.genre_id)
        with self.lock:
            pending = self.jobs.get(game)
            if pending is not None and not pending.done():
                return pending
            future = self.executor.submit(self._run, request)
            self.jobs[game] = future
            return future

    def _run(self, request):
        draft = self.research(request)
        if not self.review(request, draft):
            raise ValueError("Guide research did not pass review")
        return self.manuals.publish(request, draft)

    def close(self):
        self.executor.shutdown()


def route_game_question(manuals, worker, question, identify, *, process_name=None,
                        verify_process=None):
    """Return available chapters immediately and optionally queue a missing guide.

    identify(question, verified_hint) returns a ResearchRequest or None.
    verify_process receives only the executable basename, never its full path.
    """
    hint = None
    if process_name and verify_process is not None:
        hint = verify_process(re.split(r"[/\\\\]", process_name)[-1])
    game = identify(question, hint)
    if game is None:
        return {"game": None, "chapters": [], "research": None}
    chapters = manuals.index(game.game_id, game.genre_id)
    known = any(item["source"] in ("local", "bundled") for item in chapters)
    return {"game": game, "chapters": chapters,
            "research": None if known else worker.submit(game)}
