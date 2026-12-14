"""Short-lived, single-use desktop approval. Nothing here is serialized."""
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import monotonic
import json

from ..file_agent import _identity
from ..disk_space import root_path


def directory(value):
    if value:
        p = root_path(value)
        st = p.stat()
        return str(p),st.st_dev,st.st_ino


def fingerprint(session,ctx):
    state = session.s
    files = {Path(p).absolute():_identity(Path(p).stat()) for p in ctx.inputs}
    fields = (str(session.db.path.absolute()),state["id"],state["rev"],state["goal"],
              state["queue"][0],directory(ctx.root),directory(ctx.destination),
              list(files.items()),ctx.reuse_result,ctx.sources,ctx.text,ctx.window,ctx.binding,id(ctx.vision),
              sha256(ctx.preview).hexdigest())
    return sha256(json.dumps(fields,sort_keys=True,default=str).encode()).digest(),files


class Approval:
    def __init__(self,session,ctx):
        self.owner = session
        self.digest,self.files = fingerprint(session,ctx)
        self.deadline = monotonic()+300
        self.lock = Lock()

    def consume(self,session,ctx):
        with self.lock:
            owner,self.owner = self.owner,None
        ctx.check()
        if (owner is not session or monotonic()>=self.deadline or
                self.digest!=fingerprint(session,ctx)[0] or
                session.db.load(session.s["id"])["rev"]!=session.s["rev"]):
            raise ValueError("审批已使用、已过期或目标有变，请重新核对。")
        if self.files and not ctx.identities:
            ctx.identities = self.files.copy()
