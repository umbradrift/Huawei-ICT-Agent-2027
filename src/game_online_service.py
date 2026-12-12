"""Connect vetted game sources to existing search, browser, and audit adapters."""
import json
from importlib.util import find_spec
import os

from .browser_panel import _BROWSER_INSTRUCTION
from .browser_task import BrowserScope, run_browser_task
from .desktop_forms import structured
from .game_online import GameOnline
from .game_research_service import brave_search
from .playwright_browser import launch_browser
from .search_audit import SearchAuditAgent


def configured_online(sources, manuals, endpoint, review, *, action_review=None):
    auditor = SearchAuditAgent(review.chat_text)
    key = os.environ.get("ICT_BRAVE_SEARCH_KEY", "").strip()
    search = (lambda query: brave_search(query, key)) if key else None

    def browse(entry, game, topic, inputs):
        scope = BrowserScope(entry.url)
        task = (
            f"在这个公开交互工具查阅 {game}，任务类型 {topic}。来源用途是：{entry.purpose}。"
            f"用户本轮授权的已知构筑参数：{json.dumps(inputs, ensure_ascii=False)}。"
            "缺少必要值就列出需要的字段。不要代填默认角色或数值。"
            "如页面真实给出与输入一致的结果，先用 keep_excerpt 保留结果原文和单位，再答复。"
            "无法操作或只能读取默认示例时说明，不能给虚构的数字。"
        )
        with launch_browser(scope) as browser:
            return run_browser_task(browser, scope, task,
                lambda payload: structured(endpoint, _BROWSER_INSTRUCTION, payload),
                auditor, max_steps=20, review=action_review, allowed_inputs=frozenset(inputs.values()))

    return GameOnline(sources, manuals, auditor, search=search,
                      browse=browse if find_spec("playwright") is not None else None)
