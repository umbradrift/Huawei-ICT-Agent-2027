# 桌面网页操作

从「工具 → 网页操作」填写起始网页和任务。例如打开公开赛事页，切换比赛项目、展开报名条件，或翻到第二页核对日期。使用 [Playwright Python](https://github.com/microsoft/playwright-python) 操作页面的链接、按钮、下拉框和公开检索框。

## 独立安装与配置

```powershell
python -m pip install -r requirements-browser.txt
python -m playwright install chromium --only-shell
```

也可设 `ICT_BROWSER_CHANNEL=msedge` 或 `chrome` 使用电脑上已安装的浏览器。仍使用临时会话。需要代理时可设置 `ICT_BROWSER_PROXY` 为明确的 HTTP 或 HTTPS 代理地址。[Playwright 浏览器配置](https://playwright.dev/python/docs/browsers)

网页决策沿用 `ICT_CHAT_*` 配置，缺省沿用视觉端点。审核优先用 `ICT_BROWSER_AUDIT_BASE_URL`、`ICT_BROWSER_AUDIT_MODEL`、`ICT_BROWSER_AUDIT_API_KEY`，其次沿用搜索审核端点，均未配置时使用同一模型的独立审核请求。发送网页快照前，界面会显示两个端点供用户确认。

## 网页任务的范围

- 临时浏览器可点击、翻页、筛选、填公开检索词、滚动并读取渲染内容。模型只收到本轮通过审核的快照与至多五段已核对摘录，不能传入任意脚本或选择器。
- 网页请求检查用户授权的 HTTPS 主机及请求方法，仅允许 GET 和 HEAD。重定向不会自动续发，已授权的跳转地址可由模型另行打开。目标 CDN 可通过附加站点明确授权。
- 首版适用于公开页面读取。登录、需要 POST 的页面数据、文件下载、WebSocket 和主要用 Canvas 呈现的页面不在当前能力内。
- 输出显示任务答案与实际读取的页面地址。网页任务不接搜索建册的文件写入接口，浏览器上下文在任务结束时关闭。

## 开源选型快照

| 组件 | GitHub 星数 | 项目中的取舍 |
| --- | ---: | --- |
| [Playwright](https://github.com/microsoft/playwright) / [Python 接口](https://github.com/microsoft/playwright-python) | 102.3k / 15.2k | 本版使用。将控件执行和模型决策分开，可用本机 Chromium 或已安装 Chrome、Edge。Apache-2.0。 |
| [Browser Use](https://github.com/browser-use/browser-use) | 123.2k | Python 智能体框架，包含自己的浏览器任务编排。MIT。 |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | 40.9k | 可给 MCP 客户端提供浏览器工具。Apache-2.0。 |
| [Stagehand](https://github.com/browserbase/stagehand) | 26.3k | JavaScript/TypeScript 浏览器自动化框架，包含模型辅助操作。MIT。 |

## 单独测试

```powershell
python -m unittest discover -s tests -p test_browser_task.py
$env:ICT_TEST_PLAYWRIGHT="1"
python -m unittest discover -s tests -p test_browser_task.py
```

第二条测试路径使用真实 Chromium 和本地构造的动态页面，检查筛选后翻页、读取新结果以及阻止写请求。自动化测试不需要模型密钥。真实模型调用和 Windows 界面仍需对应环境验收。
