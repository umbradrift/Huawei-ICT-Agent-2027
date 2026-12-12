"""Local file tools for an agent running with the user's Windows permissions."""
from copy import deepcopy
import ctypes
import os
from pathlib import Path
import stat
from uuid import uuid4

from .action_review import Gate


DOCUMENT_SUFFIXES = frozenset({
    ".pdf", ".txt", ".md", ".csv", ".docx", ".xlsx", ".pptx",
    ".png", ".jpg", ".jpeg", ".webp",
})
TOOL_NAMES = ("list_search_roots", "search_files", "get_file_details",
              "reveal_file", "open_document")


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _checked_path(root, path):
    relative = path.relative_to(root)
    current = root
    for part in ("", *relative.parts):
        current = current / part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & (0x400 | 0x1000 | 0x40000 | 0x400000):
            raise PermissionError("Links, reparse points and offline placeholders are outside this tool's supported scope")
    if not current.resolve(strict=True).is_relative_to(root):
        raise PermissionError("Path left the authorized root")
    return info


def windows_action(action, path):
    if os.name != "nt":
        raise OSError("Desktop actions require Windows")
    if action == "open_document":
        os.startfile(path)
        return

    from ctypes import wintypes

    ole = ctypes.OleDLL("ole32")
    shell = ctypes.OleDLL("shell32")
    ole.CoInitializeEx.argtypes = [wintypes.LPVOID, wintypes.DWORD]
    ole.CoTaskMemFree.argtypes = [wintypes.LPVOID]
    shell.SHParseDisplayName.argtypes = [
        wintypes.LPCWSTR, wintypes.LPVOID, ctypes.POINTER(wintypes.LPVOID),
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    shell.SHOpenFolderAndSelectItems.argtypes = [
        wintypes.LPVOID, wintypes.UINT, wintypes.LPVOID, wintypes.DWORD,
    ]
    pidl = wintypes.LPVOID()
    ole.CoInitializeEx(None, 2)
    try:
        shell.SHParseDisplayName(str(path), None, ctypes.byref(pidl), 0, None)
        shell.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
    finally:
        ole.CoTaskMemFree(pidl)
        ole.CoUninitialize()


class FileAgent:
    """A short-lived tool session. Only the host configures search roots."""

    def __init__(self, roots, desktop_action=windows_action, *, folder_draft=None, content=False, embed=None):
        self.roots = {key: Path(path).resolve(strict=True) for key, path in roots.items()}
        if any(not path.is_dir() for path in self.roots.values()):
            raise ValueError("Each search root must be a directory")
        self.desktop_action = desktop_action
        self.candidates = {}
        self.folder_draft = folder_draft
        from .file_insights import Insights
        self.insights = Insights(self, embed) if content else None

    def list_search_roots(self):
        return [{"id": key, "path": str(path)} for key, path in self.roots.items()]

    def register(self, root, path, info):
        candidate_id = uuid4().hex
        self.candidates[candidate_id] = (root, path, _identity(info))
        return self._details(candidate_id, path, info)

    def search_files(self, root_id, name="", *, limit=20, suffix="", since=None, until=None):
        from .file_insights import by_name
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100")
        root = self.roots[root_id]
        errors = []
        rows = sorted(by_name(root, name, suffix, since, until, errors),
                      key=lambda r: (r[0].name.casefold() != name.strip().casefold(), -r[1].st_mtime_ns,
                                     str(r[0]).casefold()))
        return {"files": [self.register(root, p, i) for p, i in rows[:limit]], "total_matches": len(rows),
                "partial": bool(errors), "errors": errors}

    @staticmethod
    def _details(candidate_id, path, info):
        from .file_insights import modified
        return {"modified": modified(info), "id": candidate_id, "name": path.name, "path": str(path),
                "size": info.st_size, "modified_ns": info.st_mtime_ns}

    def _resolve_candidate(self, candidate_id):
        root, path, expected = self.candidates[candidate_id]
        info = _checked_path(root, path)
        if _identity(info) != expected or not stat.S_ISREG(info.st_mode):
            raise ValueError("The file changed since search. Search again.")
        return path, info

    def get_file_details(self, candidate_id):
        path, info = self._resolve_candidate(candidate_id)
        return self._details(candidate_id, path, info)

    def reveal_file(self, candidate_id):
        path, _ = self._resolve_candidate(candidate_id)
        self.desktop_action("reveal_file", path)
        return {"id": candidate_id, "status": "dispatched"}

    def open_document(self, candidate_id):
        path, _ = self._resolve_candidate(candidate_id)
        if path.suffix.casefold() not in DOCUMENT_SUFFIXES:
            raise ValueError("This file type is not enabled for document opening")
        self.desktop_action("open_document", path)
        return {"id": candidate_id, "status": "dispatched"}

    def call(self, tool_name, arguments):
        """Dispatch one typed model tool call without accepting shell commands."""
        if self.folder_draft is not None and tool_name in FOLDER_TOOL_ARGUMENTS:
            return self.folder_draft.call(tool_name, arguments)
        from .file_insights import CONTENT_TOOLS
        if self.insights and tool_name in CONTENT_TOOLS:
            return getattr(self.insights, tool_name)(**arguments)
        if tool_name not in TOOL_NAMES:
            raise ValueError("Unknown file tool")
        return getattr(self, tool_name)(**arguments)


FILE_TOOL_ARGUMENTS = {
    "list_search_roots": {},
    "search_files": {"root_id": "string", "name": "optional string", "suffix": "optional .ext",
                     "since": "optional YYYY-MM-DD", "until": "optional YYYY-MM-DD", "limit": "optional integer"},
    "get_file_details": {"candidate_id": "string"},
    "reveal_file": {"candidate_id": "string"},
    "open_document": {"candidate_id": "string"},
}

FOLDER_TOOL_ARGUMENTS = {
    "preview_folder": {"offset": "optional integer"},
    "file_companions": {"source": "relative path"},
    "stage_organize": {"directory": "optional relative directory, 默认根目录"},
    "stage_file_moves": {"moves": [{"source": "relative file path", "target": "relative file path"}]},
    "stage_folder_rule": {"directory": "optional relative directory", "suffix": "optional extension",
                          "destination": "optional relative directory", "prefix": "optional text",
                          "replace": "optional pair of literal strings"},
    "undo_folder_step": {},
    "redo_folder_step": {},
}


def run_file_task(request, agent, decide, *, max_calls=8, review=None):
    """Run a bounded file task. decide(request, tools, history) returns a dict."""
    if type(max_calls) is not int or max_calls < 1:
        raise ValueError("Tool call budget must be positive")
    from .file_insights import CONTENT_TOOLS
    tools = dict(FILE_TOOL_ARGUMENTS)
    if agent.insights:
        tools.update(CONTENT_TOOLS)
    if agent.insights and hasattr(agent, "archive_plan"):
        from .file_archives import ARCHIVE_TOOLS
        tools.update(ARCHIVE_TOOLS)
    if agent.folder_draft is not None:
        tools.update(FOLDER_TOOL_ARGUMENTS)
    gate = Gate(review)
    history = []
    for _ in range(max_calls + 1):
        decision = decide(request, deepcopy(tools), deepcopy(history))
        if "answer" in decision:
            answer = decision["answer"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Expected a nonempty answer")
            return answer
        if len(history) == max_calls:
            break
        name = decision["tool"]
        try:
            args = deepcopy(decision["arguments"])
            if not isinstance(args, dict):
                raise ValueError("工具参数需要 JSON 对象")
            draft = agent.folder_draft
            if draft is not None and name in ("stage_file_moves", "stage_folder_rule", "stage_organize"):
                if name == "stage_organize":
                    moves = draft.organize(**args)
                else:
                    moves = draft.moves_for_rule(**args) if name == "stage_folder_rule" else args["moves"]
                denied = gate.files(draft.preview()["root"], moves)
                # Apply the exact expansion reviewed by the user, never re-run the rule.
                result = denied or agent.call("stage_file_moves", {"moves": moves})
            elif name in ("plan_zip", "plan_unzip") and name in tools:
                from .file_archives import ArchivePlan
                proposal = ArchivePlan(agent, name, args)
                if name == "plan_zip":
                    moves = [{"source": n, "target": proposal.name} for n in proposal.contents]
                else:
                    moves = [{"source": n, "target": proposal.name + "/" + n} for n in proposal.contents]
                denied = gate.files(proposal.root, moves,
                                    action="ZIP 打包预览" if name == "plan_zip" else "ZIP 解压预览")
                if not denied:
                    agent.archive_plan = proposal
                result = denied or proposal.preview()
            elif draft is not None and name == "preview_folder":
                result = draft.preview()
            else:
                result = agent.call(name, args)
            if draft is not None and name in FOLDER_TOOL_ARGUMENTS and "steps" in result:
                offset = args.get("offset", 0) if name == "preview_folder" else 0
                if type(offset) is not int or offset < 0:
                    raise ValueError("无效页码")
                result = dict(cursor=result["cursor"], status=result["status"], total=len(result["entries"]),
                              entries=result["entries"][offset:offset+80], skipped=len(result["skipped"]),
                              last_moves=result["steps"][-1][:12] if result["cursor"] else [])
        except (KeyError, TypeError, ValueError, OSError) as error:
            result = {"status": "error", "detail": str(error)}
        history.append({"tool": name, "result": result})
    raise RuntimeError("File task exceeded its tool call budget")
