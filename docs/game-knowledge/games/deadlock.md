# Deadlock（PC）功能手册

> **用途**：助手按需读取的游戏功能与对局说明，不含剧情。**版本核验**：截至 2026-12-10，Deadlock 仍是 Valve 持续开发的封闭测试作品；公告最新可见更新为 11-30。测试分支不同，需确认本机 build/模式。[官方 Steam 公告](https://steamcommunity.com/app/1422450/announcements/)｜[11/30 官方小更新](https://store.steampowered.com/news/app/1422450/view/680768104678034212)｜[City Never Sleeps 官方玩法/功能说明](https://www.playdeadlock.com/cityneversleeps)。章节 ID：`deadlock.overview`、`deadlock.ui`、`deadlock.lanes_souls`、`deadlock.items_heroes`、`deadlock.settings`、`deadlock.replay_training`、`deadlock.player_cases`、`deadlock.ai_policy`。

## [deadlock.overview] 核心循环

Deadlock 结合第三人称射击与线路推进。典型对局包含多条线路、己方与敌方小兵（Troopers）、灵魂资源（Souls）、商店购买、野区营地、守护者/行走者及最终基地目标。玩家要移动瞄准、攻击、用技能、收集灵魂并观察地图；滑索与冲刺影响支援。测试中地图、英雄和模式常调整，旧攻略可能失效。

## [deadlock.ui] HUD 与信息边界

区分 Hideout/大厅、匹配准备、实时对局、商店、结算、观战/回放。HUD 显示英雄状态、灵魂数、物品、比分、线路、目标和小地图；商店看购买与构筑。镜头、遮挡或 HUD 设置会造成信息缺失。小地图未见敌方英雄不能证明敌方不在附近；画面通常也不显示完整视野、敌人购买状态、技能冷却与队友意图。区分截图事实和推断。

## [deadlock.lanes_souls] 线路、灵魂与目标

击杀小兵产生可争夺的灵魂球，补刀和确认影响购买进度。线路压力与野区清理、击杀、物品强势期、集合争夺目标之间互相牵制。判断是否离线支援，应考虑兵线推进、灵魂损失、队友人数、路线时间和目标价值。不能只按击杀数判断局势，还要看经济、建筑与基地威胁。目标规则和反败为胜机制会更新；2026-11-30 小更新调整 Mid-Boss 水晶坠落时间与落后队伍抗性机制，需核对[官方更新记录](https://store.steampowered.com/news/app/1422450/view/680768104678034212)。

## [deadlock.items_heroes] 英雄与构筑

英雄技能与物品会提供射击、技能伤害、生存、移动、控制或团队功能。推荐构筑前询问英雄、线路、敌方威胁和目标，说明购买顺序与替代品。社区构筑可能过期，不能当作官方最优答案。2026 年官方 City Never Sleeps 更新称 Street Brawl 构筑推荐会按当前流行物品动态更新，这也说明需标清模式和适用范围。物品数值、技能成长、强势英雄与解锁规则高度易变，优先使用当前客户端商店/英雄页面及官方补丁。

## [deadlock.settings] 操作与画面

设置包括鼠标、键位、准星、画面、音频、镜头与 HUD。先明确瞄准、操作、键位、帧率或网络问题；少量调整并验证。格挡/招架、技能和移动键应按个人习惯设置。不要盲目套用第三方启动参数或控制台变量；测试版选项可能改变、重置或造成无法预期的效果。网络延迟与帧率问题分开诊断。

《City Never Sleeps》官方更新说明新增设置分享码、单项设置重置和Hideout镜头/按键自定义；用户报告误触或镜头不顺时，可先导出现有设置码，再截图准星、灵敏度、鼠标/键位和HUD区域，只改一项并可单项重置回滚。[官方设置更新](https://www.playdeadlock.com/cityneversleeps)。排查瞄准先区分灵敏度过高、帧率不稳、视角遮挡和技能施法模式；网络问题要同时查看游戏内网络数据，不能用“子弹没中”的截图判断为服务器延迟。测试版更新可能重置设置，建议在大补丁前后保留设置码。

## [deadlock.replay_training] 观战与复盘

官方更新说明已支持观战/回放时通过快捷键跳转到顶部英雄栏对应角色，并调整观战/回放镜头设置（[City Never Sleeps](https://www.playdeadlock.com/cityneversleeps)）。回放适合检查补刀、灵魂确认、支援/购买时机和目标团战。定位具体时间段，结合资源状态分析，不用结果倒推。回放能力与保留时间可能变化，以客户端为准。

截至11月26日官方小更新，Sandbox 的 Testing Tools→Bots++ 增加 Bot Drills，可选择敌方英雄和动作序列练习应对；这适合短时练“看见起手→闪避/格挡/控制”，然后回Hideout熟悉技能和移动，不应用训练表现直接推断实战胜率。[官方11月26日小更新](https://store.steampowered.com/news/app/1422450/view/680768104678032838)。若本机面板没有此选项，先核对build和当前测试地图，不要照旧截图寻找不存在的按钮。

单局练习可以分三步：先选一位英雄，练最后一击/灵魂球确认和射击换弹节奏；再练一次安全撤离（滑索、冲刺、控制技能何时用）；熟悉后再练小地图观察和离线支援。每局只设一项目标，并在结算查看对应数据。官方《City Never Sleeps》更新还增加Sandbox质量改进；回放顶部英雄快捷切换则方便比较自己与队友当时的位置。[官方功能更新](https://www.playdeadlock.com/cityneversleeps)。

复盘至少记录游戏时间、灵魂差距、线路/小兵波、敌方控制技能状态、队伍目标和死亡前后位置。11月26日官方更新增加赛后图表，包括控制时长/来源及按来源分类的减伤等指标；若当前结算页提供这些图表，可检查“被控太久”“技能没打出有效伤害”或“承伤来源”。这些数据能描述发生了什么，不能单独决定买什么或证明团战决策一定正确。

## [deadlock.player_cases] 玩家实际提问

社区常见求助包括出装、理解机制、找可靠攻略、线路经济与如何为团队做贡献。[回归玩家构筑求助](https://www.reddit.com/r/DeadlockTheGame/comments/1xpuwo4/just_got_back_into_playing_deadlock_and_could_use/)提到不会给角色买装备；[攻略来源讨论](https://www.reddit.com/r/DeadlockTheGame/comments/1xrefm6/how_do_i_find_and_make_good_guides/)反映玩家难判断攻略质量；[新手对Build顺序的疑问](https://www.reddit.com/r/DeadlockTheGame/comments/1w3qrxe/can_someone_explain_builds_to_me_in_the_simplest/)询问商店Build是否要严格从左到右购买；[新手自述难以理解中期目标](https://www.reddit.com/r/DeadlockTheGame/comments/1xv47y7/new_player_struggling_to_feel_like_im/)希望知道怎样在线上少送、跟上灵魂并帮助队友。以上均为个案，不代表总体统计。助手应把Build转为“核心件+按局势选择”，解释补刀、确认灵魂、控制风险和转线时机，而不是只丢一串购买清单。

## [deadlock.ai_policy] 按需读取与更新

HUD/截图读 `deadlock.ui`；对线和灵魂读 `deadlock.lanes_souls`；英雄/构筑读 `deadlock.items_heroes`；设置读 `deadlock.settings`；回放读 `deadlock.replay_training`。回答前确认测试 build、模式、英雄、线路、对局时间和用户目标。避免声称游戏已正式发布或机制永久稳定。Valve 每次地图、经济、英雄、物品或回放更新后复核；数值按需查官方 Steam 公告和客户端，静默更新也可能导致文档过时。
