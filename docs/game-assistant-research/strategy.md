# 策略、模拟、自动化、沙盒与运动游戏

日期 2026-12-10。以公开玩家问题和官方资料建立需求假设。测试同一问题时应同时检查版本、模式、DLC 和模组是否一致。

| 类型 | 可解决的具体问题 | 需要玩家给的证据 | 第一版输出与局限 |
|---|---|---|---|
| 工厂自动化。《Factorio》《Satisfactory》 | 一条传送带够多少台机器，工厂突然停产是缺料、输出堵塞还是电网跳闸。 | 配方、机器工作状态、传送带规格、电力图表。 | 按统一时间单位算吞吐和瓶颈，给出逐项排查顺序。超频、配方、mod 需要确认。 [Factorio 玩家提问](https://forums.factorio.com/viewtopic.php?p=368745) · [Satisfactory 断电讨论](https://steamcommunity.com/app/526870/discussions/0/3758849893337238216/) |
| 城市建设。《Cities: Skylines》 | 某个路口拥堵，货运和通勤交织，改路后可能把队伍移到另一条路。 | 交通与路口视图、区域用途、改之前和之后的截图。 | 提出一处小变更与回查指标。截图里的拥堵是现象，根因待比对。 [交通玩家讨论](https://steamcommunity.com/app/255710/discussions/0/798967297092880315/) |
| 殖民地模拟。《RimWorld》 | 有工作但角色闲置，可能涉及工种优先级、可达范围和禁区。 | 工作表、角色状态、出问题的工位与附近区域。 | 排查可见状态，优先让玩家查看最可能的限制，然后记住已验证过的修法。 [闲置问题](https://steamcommunity.com/app/294100/discussions/0/3199240675515547273/) |
| 回合制策略。《Civilization VI》 | 当前该选什么科技、政策或城市地块。 | 胜利目标、时代、政策与地块候选、地图局部。 | 解释眼前收益、下一阶段收益和机会成本。不同 DLC、地图和难度分别打标签。 [官方游戏页](https://store.steampowered.com/app/289070/) |
| 沙盒建造。《Minecraft》 | 找回建筑、坐标、常用配方或自己的建造方案。 | 带坐标或标记的画面、物品栏、种子或存档名称（可选）。 | 把地点、用途、回程路线和截图一起记下来。Java 和 Bedrock 的显示方式分开。 [官方截图指南](https://www.minecraft.net/en-us/article/screenshotting-guide) |
| 模组兼容 | 模组和整合包升级后打不开，玩家不确定是加载器、游戏版本还是依赖。 | 主动提供模组列表、版本和日志。 | 明确可核对的冲突证据，列出兼容版本和备份步骤。以实际加载结果验收。 [Modrinth 依赖 API](https://docs.modrinth.com/api/operations/getdependencies/) |
| 生存制作。《ARK》 | 材料难找，当前背包已有物品不知道能做哪些配方。 | 地图、库存、配方和已解锁项。 | 按当前角色阶段列获取路线和替代方案。服务器配置、地图和刷新条件可能影响结论。 [Organic Polymer 玩家提问](https://steamcommunity.com/app/346110/discussions/0/1752402450223380498/) |
| MMO。《World of Warcraft》 | 任务追踪和地图之间找不到目标，前置条件不明。 | 游戏版本、任务日志、小地图、职业或阵营。 | 步骤化解释任务目前状态，标记可能缺的前置条件和此前进度。 [暴雪新手指南](https://news.blizzard.com/en-us/article/24315280/new-players-starter-guide-welcome-to-world-of-warcraft-forever) |
| 体育。《EA SPORTS FC》 | 阵型、球员角色和战术描述很多，需要选符合自己打法的组合。 | 队伍和战术菜单、模式与赛季、赛后数据。 | 解释站位与职责区别，提出一小组能做对比的设定。 [EA FC IQ 和战术说明](https://www.ea.com/games/ea-sports-fc/fc-25/news/pitch-notes-fc-25-gameplay-deep-dive) |
| 驾驶与赛车。《Euro Truck Simulator 2》《Forza Horizon 5》 | 导航路线为什么绕路，或者调校后为什么更难稳定控制。 | 路线、赛道、天气、圈速、车辆调校和控制设备。 | 给可复测的对照设置。为手柄、方向盘和无障碍辅助保留不同个人偏好。 [ETS2 路线讨论](https://steamcommunity.com/app/227300/discussions/0/6861841362669895661/) · [Forza 官方无障碍功能](https://news.xbox.com/en-us/2021/11/04/gaming-for-everyone-the-accessibility-features-of-forza-horizon-5/) |

这类助手可以通用一张问题卡，记录当前存档或赛季、版本、画面证据、玩家目标、已尝试动作、结果和还缺的信息。生产配比和资源收益用明确规则计算。玩家复盘把修改前后的截图关联起来，以便下次继续。
