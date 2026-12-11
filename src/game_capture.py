"""Single-shot capture workflow and the local gallery."""
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sqlite3
import time
from uuid import uuid4


MAX_IMAGE_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class GameWindow:
    hwnd: int
    pid: int
    started: float
    executable: str


@dataclass(frozen=True)
class Display:
    handle: int
    name: str
    bounds: tuple[int, int, int, int]


@dataclass(frozen=True)
class WindowState:
    display: Display | None
    foreground: bool
    capture_allowed: bool = True


@dataclass(frozen=True)
class FallbackOffer:
    game_id: str
    window: GameWindow
    display: Display
    expires: float


@dataclass(frozen=True)
class CaptureResult:
    status: str
    capture_id: str | None = None
    offer: FallbackOffer | None = None
    detail: str = ""


class CaptureError(RuntimeError):
    """Capture failed. Only explicitly recoverable failures allow display capture."""

    def __init__(self, message, *, fallback_allowed=False):
        super().__init__(message)
        self.fallback_allowed = fallback_allowed


class CaptureLibrary:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS game_captures (
                    capture_id TEXT PRIMARY KEY,
                    game_id TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    source TEXT NOT NULL CHECK (source IN ('window', 'display', 'import')),
                    executable TEXT,
                    window_handle INTEGER,
                    process_id INTEGER,
                    display_name TEXT,
                    encoding TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    image BLOB NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS game_captures_game_time
                ON game_captures (game_id, captured_at DESC)
            """)

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def save(self, game_id, source, image, *, window=None, display=None):
        from PIL import Image

        if not 1 <= len(image) <= MAX_IMAGE_BYTES:
            raise ValueError("图片大小无效。")
        with Image.open(BytesIO(image), formats=["PNG", "JPEG", "WEBP"]) as decoded:
            encoding = decoded.format
            width, height = decoded.size
            if width * height > 40_000_000:
                raise ValueError("图片超过像素上限。")
            if source != "import":
                if encoding != "PNG":
                    raise ValueError("捕获后端必须返回 PNG。")
                decoded.load()
                if not any(high for _, high in decoded.convert("RGB").getextrema()):
                    raise CaptureError("收到全黑帧。请重试或导入游戏截图。", fallback_allowed=True)
            else:
                decoded.verify()
        capture_id = uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute("""
                INSERT INTO game_captures VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (capture_id, game_id, datetime.now(timezone.utc).isoformat(), source,
                  window.executable if window else None, window.hwnd if window else None,
                  window.pid if window else None, display.name if display else None,
                  encoding, width, height, sha256(image).hexdigest(), image))
        return capture_id

    def games(self):
        with closing(self._connect()) as db:
            return [row[0] for row in db.execute("SELECT DISTINCT game_id FROM game_captures")]

    def recent(self, game_id):
        with closing(self._connect()) as db:
            return db.execute("""
                SELECT capture_id, captured_at, source, width, height
                FROM game_captures WHERE game_id = ?
                ORDER BY captured_at DESC LIMIT 100
            """, (game_id,)).fetchall()

    def get(self, game_id, capture_id):
        with closing(self._connect()) as db:
            return db.execute("""
                SELECT * FROM game_captures WHERE game_id = ? AND capture_id = ?
            """, (game_id, capture_id)).fetchone()

    def source(self, game_id, capture_id):
        with closing(self._connect()) as db:
            row = db.execute("SELECT source FROM game_captures WHERE game_id = ? AND capture_id = ?",
                             (game_id, capture_id)).fetchone()
            return row["source"] if row else None


class CaptureSession:
    """A desktop host owns this session and calls it serially."""

    def __init__(self, library, inspect_window, grab, clock=time.monotonic):
        self.library = library
        self.inspect_window = inspect_window
        self.grab = grab
        self.clock = clock
        self.offer = None
        self.approval = None

    def cancel_fallback(self):
        self.offer = None
        self.approval = None

    def approve_display(self, offer):
        if offer is not self.offer or offer is None or self.clock() >= offer.expires:
            self.cancel_fallback()
            return None
        self.offer = None
        self.approval = replace(offer, expires=self.clock() + 30)
        return self.approval

    def capture_window(self, game_id, window):
        self.cancel_fallback()
        state = self.inspect_window(window)
        if state is None or not state.capture_allowed:
            return CaptureResult("unavailable", detail="绑定窗口已关闭、最小化或限制捕获。")
        try:
            image = self.grab("window", window, None)
            current = self.inspect_window(window)
            if current is None or not current.capture_allowed:
                return CaptureResult("unavailable", detail="捕获期间目标窗口已失效。")
            capture_id = self.library.save(game_id, "window", image, window=window)
            return CaptureResult("saved", capture_id)
        except CaptureError as error:
            current = self.inspect_window(window)
            if (error.fallback_allowed and current and current.capture_allowed
                    and current.foreground and current.display is not None):
                self.offer = FallbackOffer(game_id, window, current.display, self.clock() + 60)
                return CaptureResult("consent_required", offer=self.offer, detail=str(error))
            return CaptureResult("unavailable", detail=str(error))

    def capture_display(self, approved_offer):
        # This method is only called by the desktop consent flow, never by a model.
        offer = self.approval
        if offer is None or approved_offer is not offer:
            return CaptureResult("unavailable", detail="这次显示器截图未获确认。")
        self.cancel_fallback()
        if self.clock() >= offer.expires:
            return CaptureResult("unavailable", detail="显示器截图确认已过期，请重新发起。")
        if not self._display_matches(offer):
            return CaptureResult("unavailable", detail="游戏已离开前台或切换了显示器。")
        try:
            image = self.grab("display", offer.window, offer.display)
            if not self._display_matches(offer):
                return CaptureResult("unavailable", detail="捕获期间游戏离开前台或显示器发生变化。")
            capture_id = self.library.save(offer.game_id, "display", image,
                                           window=offer.window, display=offer.display)
            return CaptureResult("saved", capture_id)
        except CaptureError as error:
            return CaptureResult("unavailable", detail=str(error))

    def _display_matches(self, offer):
        state = self.inspect_window(offer.window)
        return bool(state and state.capture_allowed and state.foreground
                    and state.display == offer.display)
