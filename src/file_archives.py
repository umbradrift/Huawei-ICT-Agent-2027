"""Build an immutable, local ZIP proposal. Only the desktop host can publish it."""
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED

from .file_agent import DOCUMENT_SUFFIXES, _checked_path, _identity
from .file_changes import check_empty
from .file_insights import read_checked, MIB
from .folder_draft import _relative

ARCHIVE_TOOLS = {
    "plan_zip": {"ids": "candidate_id[]，仅文档图片", "name": "新 ZIP 文件名"},
    "plan_unzip": {"candidate_id": "ZIP 候选编号", "name": "新目录名"},
}


class ArchivePlan:
    def __init__(self, agent, action, params):
        self.agent = agent
        self.action = action
        self.name = _relative(params["name"])
        if "/" in self.name or self.name.startswith("."):
            raise ValueError("只允许根目录内单个新名称")
        ids = params["ids"] if action == "plan_zip" else [params["candidate_id"]]
        if not isinstance(ids, list) or not 1 <= len(ids) <= 60 or len(set(ids)) != len(ids):
            raise ValueError("需要 1–60 个不同候选")
        self.ids = tuple(ids)
        roots = {agent.candidates[i][0] for i in ids}
        if len(roots) != 1:
            raise ValueError("不能跨目录打包")
        self.root = roots.pop()
        self.root_id = _identity(_checked_path(self.root, self.root))[:2]
        check_empty(self.root, self.name)
        if action == "plan_zip":
            if not self.name.lower().endswith(".zip"):
                raise ValueError("请使用 .zip 文件名")
            out = BytesIO()
            remaining = 64*MIB
            with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
                for cid in ids:
                    path, info = agent._resolve_candidate(cid)
                    if path.suffix.casefold() not in DOCUMENT_SUFFIXES:
                        raise ValueError("只允许打包支持的文档与图片")
                    name = _relative(path.relative_to(self.root).as_posix())
                    z.writestr(name, read_checked(self.root, path, info, remaining))
                    remaining -= info.st_size
            self.files = {self.name: out.getvalue()}
            self.contents = z.namelist()
        elif action == "plan_unzip":
            from .mods.layouts import unpack
            path, info = agent._resolve_candidate(ids[0])
            if path.suffix.casefold() != ".zip":
                raise ValueError("仅支持单个 ZIP")
            files = unpack(read_checked(self.root, path, info, 64*MIB), remaining=128*MIB)
            if any(PurePosixPath(n).suffix.casefold() not in DOCUMENT_SUFFIXES for n in files):
                raise ValueError("仅支持文档与图片 ZIP，不提取脚本或未知格式")
            names = {n.casefold() for n in files}
            if any(str(parent).casefold() in names for n in files for parent in PurePosixPath(n).parents):
                raise ValueError("压缩包中的文件名与目录冲突")
            self.contents = list(files)
            self.files = {self.name + "/" + _relative(n): data for n, data in files.items()}
        else:
            raise ValueError("未知压缩任务")

    def preview(self):
        return dict(status="pending_user_confirmation", destination=self.name,
                    count=len(self.contents), examples=self.contents[:12],
                    bytes=sum(map(len, self.files.values())))

    def publish(self):
        if _identity(_checked_path(self.root, self.root))[:2] != self.root_id:
            raise ValueError("授权目录已变化")
        for cid in self.ids:
            self.agent._resolve_candidate(cid)
        check_empty(self.root, self.name)
        if self.action == "plan_unzip":
            (self.root / self.name).mkdir()
        for relative, data in self.files.items():
            path = self.root / relative
            for parent in reversed(path.parents):
                if parent != self.root and parent.is_relative_to(self.root):
                    _checked_path(self.root, parent.parent)
                    parent.mkdir(exist_ok=True)
            check_empty(self.root, relative)
            with path.open("xb") as stream:
                stream.write(data)
        return len(self.files)
