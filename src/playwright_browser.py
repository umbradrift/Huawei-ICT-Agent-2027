"""Playwright adapter for a fresh browser context and allow-listed web controls."""
from contextlib import contextmanager
import json
import os
from urllib.parse import unquote, urljoin, urlsplit

_CONTROLS = ('a[href],button,[role="button"],[role="link"],select,'
             'input:not([type]),input[type="search"],input[type="text"],'
             'input[type="number"],textarea,'
             'input[type="button"],input[type="submit"],input[type="checkbox"],input[type="radio"]')

_DESCRIBE = """element => {
  const tag = element.tagName.toLowerCase();
  const type = element.type || "";
  const label = element.getAttribute("aria-label") || element.innerText ||
     element.labels?.[0]?.innerText || element.placeholder || element.title ||
     (type === "button" || type === "submit" ? element.value : "") ||
     element.getAttribute("name") || tag;
  return { label: label.trim().slice(0, 100),
    actions: tag === "select" ? ["select"] :
      (tag === "textarea" || (tag === "input" && ["text", "search", "number"].includes(type))) ? ["fill"] : ["click"],
    options: tag === "select" ?
      [...element.options].filter(option => !option.disabled && !option.parentElement?.disabled && option.label.length <= 80)
        .slice(0, 8).map(option => option.label) : [],
    href: tag === "a" ? element.href : null,
    target: tag === "a" ? element.href :
      (element.hasAttribute("formaction") ? element.formAction : element.form?.action) || "" };
}"""


class PlaywrightBrowser:
    def __init__(self, context, scope):
        self.context = context
        self.scope = scope
        self.page = context.new_page()
        self.handles = {}
        self.snapshot_number = 0

    def open(self, url):
        if not self.scope.allows(url):
            raise ValueError("网页地址超出授权范围。")
        self.page.goto(url, wait_until="commit", timeout=15_000)

    def _clear(self):
        for handle, _ in self.handles.values():
            handle.dispose()
        self.handles.clear()

    def snapshot(self, offset):
        self._clear()
        self.snapshot_number += 1
        text = self.page.locator("body").inner_text(timeout=4000)
        if not text.strip() and self.snapshot_number == 1:
            from playwright.sync_api import TimeoutError as PlaywrightTimeout

            try:
                self.page.wait_for_function(
                    "() => Boolean(document.body?.innerText.trim() || "
                    "document.querySelector('button,input,select,textarea'))",
                    timeout=8000,
                )
            except PlaywrightTimeout:
                pass
            text = self.page.locator("body").inner_text(timeout=4000)
        portion = text[offset:offset + 3800]
        view = {"url": self.page.url, "title": self.page.title()[:160], "text": portion,
                "has_more": offset + len(portion) < len(text), "controls": []}
        # Keep element identity stable as client-side widgets change between turns.
        for handle in self.page.locator(_CONTROLS).element_handles():
            if len(view["controls"]) >= 25 or not handle.is_visible() or not handle.is_enabled():
                handle.dispose()
                continue
            original = handle.evaluate(_DESCRIBE)
            data = dict(original)
            href = data.pop("href")
            if href and not self.scope.allows(urljoin(self.page.url, href)):
                handle.dispose()
                continue
            target = data.pop("target")
            if not data["options"]:
                data.pop("options")
            identifier = f"{self.snapshot_number}-{len(view['controls']) + 1}"
            data["id"] = identifier
            if len(json.dumps(view, ensure_ascii=False)) + len(json.dumps(data, ensure_ascii=False)) > 14500:
                handle.dispose()
                continue
            self.handles[identifier] = (handle, original)
            if target:
                data["_target"] = target
            view["controls"].append(data)
        return view

    def _control(self, identifier, action):
        handle, info = self.handles[identifier]
        if (action not in info["actions"] or not handle.evaluate("element => element.isConnected")
                or handle.evaluate(_DESCRIBE) != info):
            raise ValueError("网页控件已变化，请重新发起任务。")
        return handle

    def click(self, identifier):
        handle = self._control(identifier, "click")
        href = handle.get_attribute("href")
        if href and not self.scope.allows(urljoin(self.page.url, href)):
            raise ValueError("链接超出授权范围。")
        existing = set(self.context.pages)
        handle.click(timeout=4000)
        for popup in self.context.pages:
            if popup not in existing and not popup.is_closed():
                popup.wait_for_load_state("domcontentloaded", timeout=6000)
                if self.scope.allows(popup.url):
                    self.page = popup
                    break
                popup.close()

    def fill(self, identifier, text):
        self._control(identifier, "fill").fill(text, timeout=4000)

    def select(self, identifier, option):
        self._control(identifier, "select").select_option(label=option, timeout=4000)

    def enter(self, identifier):
        self._control(identifier, "fill").press("Enter", timeout=4000)

    def scroll(self):
        self.page.mouse.wheel(0, 650)

    def wait(self):
        # Bounded pause for client-side pagination and filter results.
        self.page.wait_for_timeout(700)

    def back(self):
        self.page.go_back(wait_until="domcontentloaded", timeout=12_000)


@contextmanager
def launch_browser(scope):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ValueError("网页操作需要可选的 Playwright 依赖，安装方法见浏览器手册。") from None
    with sync_playwright() as playwright:
        proxy = configured_proxy()
        options = {"proxy": proxy} if proxy else {}
        channel = os.environ.get("ICT_BROWSER_CHANNEL", "").strip()
        if channel not in ("", "msedge", "chrome"):
            raise ValueError("ICT_BROWSER_CHANNEL 只支持 msedge 或 chrome。")
        if channel:
            options["channel"] = channel
        try:
            browser = playwright.chromium.launch(headless=True, chromium_sandbox=True, timeout=15_000, **options)
        except Error as error:
            raise ValueError("Chromium 未能启动。请检查 Playwright 浏览器安装与系统环境。") from error
        try:
            context = browser.new_context(accept_downloads=False, service_workers="block")
            context.route("**/*", lambda route: route_request(route, scope, Error))
            context.route_web_socket("**/*", lambda websocket: websocket.close())
            yield PlaywrightBrowser(context, scope)
        finally:
            browser.close()


def configured_proxy():
    value = os.environ.get("ICT_BROWSER_PROXY", "").strip()
    if not value:
        return None
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("ICT_BROWSER_PROXY 应为 HTTP 或 HTTPS 代理地址。")
    server = parts.netloc.rsplit("@", 1)[-1]
    result = {"server": f"{parts.scheme}://{server}"}
    if parts.username is not None:
        result["username"] = unquote(parts.username)
    if parts.password is not None:
        result["password"] = unquote(parts.password)
    return result


def route_request(route, scope, request_error):
    request = route.request
    if not scope.permits_request(request.url, request.method) or request.resource_type == "media":
        route.abort()
        return
    try:
        response = route.fetch(max_redirects=0, timeout=8000)
    except request_error:
        route.abort()
        return
    try:
        if 300 <= response.status < 400:
            # Browser-native redirects are not reliably routed at each hop.
            target = urljoin(request.url, response.headers.get("location", ""))
            if target != request.url and scope.allows(target):
                route.fulfill(status=409, content_type="text/plain; charset=utf-8",
                              body=f"页面要求跳转。这是已授权的跳转目标，可以另行打开：{target}")
            else:
                route.fulfill(status=409, content_type="text/plain; charset=utf-8",
                              body="页面发生未授权或无法核验的跳转。")
        else:
            route.fulfill(response=response)
    finally:
        response.dispose()
