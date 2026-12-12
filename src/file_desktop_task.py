"""Adapt a user-scoped desktop file task to the existing bounded tool runner."""
from .file_agent import FileAgent, run_file_task


class DesktopFileAgent(FileAgent):
    def __init__(self, roots, *, folder_draft=None, desktop_action=None, content=False, embed=None):
        if desktop_action is None:
            super().__init__(roots, folder_draft=folder_draft, content=content, embed=embed)
        else:
            super().__init__(roots, desktop_action, folder_draft=folder_draft, content=content, embed=embed)
        self.archive_plan = None
        self.proposed_action = None

    def call(self, tool_name, arguments):
        if tool_name in ("reveal_file", "open_document"):
            candidate = arguments["candidate_id"]
            details = self.get_file_details(candidate)
            self.proposed_action = (tool_name, candidate)
            return {"status": "pending_user_confirmation", "candidate": details}
        return super().call(tool_name, arguments)

    def confirm_action(self):
        if self.proposed_action is None:
            return None
        action, candidate = self.proposed_action
        self.proposed_action = None
        return super().call(action, {"candidate_id": candidate})


def desktop_file_task(query, agent, decide, *, recall=None, review=None):
    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        raise ValueError("请输入 1 至 4000 字的文件任务。")
    evidence = recall(query) if recall else None
    return run_file_task(query, agent, lambda request, tools, history: decide(
        {"request": request, "memory_evidence": evidence, "tools": tools, "history": history},
    ), review=review)
