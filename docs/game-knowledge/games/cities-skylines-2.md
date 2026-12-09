# 《Cities: Skylines II》城市管理手册

> **资料快照：2026-12-09（Asia/Shanghai）**，PC 版。玩家规划道路、分区、公共服务、交通、经济和城市景观；游戏模拟市民与企业的活动。本文记录功能与操作，不含剧情。交通、需求、经济、建筑资产与菜单均可能因更新或模组变化。

## 当前版本与更新

截至快照日，PC 当前主要版本为 **1.7.0f1「Park Adventures – Free Update」**，2026-12-02 发布。它是免费基础游戏更新；**Park Adventures 是同期付费扩展**，解锁公园区工具和更多游乐园、动物园、自然保护区等专属内容，拥有基础更新不代表购买了 DLC。免费更新加入 Activity Diverts（市民可在长椅等道具位置停留）、道路旁栅栏/树篱、更多地表材质与小公园/广场资产，并有里程碑发展点和解锁调整。来源：[Paradox / Iceflake 官方新闻](https://www.paradoxinteractive.com/games/cities-skylines-ii/news)；[官方 Steam 1.7.0f1 补丁页](https://store.steampowered.com/news/app/949230/view/704412002724873322)；[DLC 上线公告](https://store.steampowered.com/news/app/949230/view/704412002724874879)。

## 城市管理循环与主要菜单

城市从道路连接、低密度住宅、基础供电供水和垃圾处理起步，再按居民/企业需求分区、提供学校/医疗/消防/警务、处理交通和公共交通，最后扩展产业、旅游和地标。应按“服务覆盖—预算—容量—道路与人口流量”诊断，避免在缺少需求或预算时一次性建设所有设施。

| 工具/信息面板 | 作用 |
|---|---|
| Roads | 铺路、交叉口、道路工具和道路升级；道路网会影响分区形状、通行路线和服务车辆通达。 |
| Zoning | 按住宅、商业、工业、办公等分区；建筑地块会受道路边缘、格网和地块形状影响。 |
| Electricity / Water / Sewage | 建立供电、供水与污水网络；检查连接、产能、管线和输出方向。 |
| Services | 医疗、消防、警察、教育、垃圾等公共设施与服务覆盖。 |
| Transport | 公交、铁路、地铁等线路与站点；看路线、班次、载客量和换乘关系。 |
| Economy / Budget | 收入、开支、税率、服务预算和贷款；看净余额与支出构成，而非只盯总现金。 |
| Info Views | 交通、噪音、污染、教育、就业、土地价值、服务和资源等专题图层。 |
| Districts / Policies | 划定区域和政策，应用区域级管理；政策效果依版本与系统而变。 |
| Parks / Leisure | 放置休闲设施；1.7 免费基础资产与付费 Park Adventures 的工具须区分。 |

## 可复核的诊断计算

城市预算可按**净现金变化 = 税收及其他收入 − 服务/建筑/维护开支**做简单核对。若每月持续为负，先查看哪些服务预算、车辆维护、贷款利息或特殊设施开支增长，再逐项调整；不要直接把所有服务预算降到最低，因为覆盖率和满意度也会受影响。税率上调会影响企业/居民，需观察迁出、需求与服务问题，不应保证“加税必然解决赤字”。

交通问题可做分段排查：在交通 Info View 定位拥堵道路，再追踪进出该路段的主要起点/终点；检查是否把高速/干道流量直接导入单一十字路口、是否缺少平行路线、公共交通或货运路线是否与居民通勤冲突。观察“拥堵位置、方向、时段和车辆类型”，再只改一处路网测试。切勿仅以交通百分比当城市健康总分。

服务设施规划先对照信息面板的覆盖与负载，再考虑新增建筑：若设施覆盖了目标居民区但仍有等待时间，应核对容量、道路可达性和服务车辆；若问题只是线路拥堵，单纯增建服务设施可能增加车流。公共交通可统计某线路的乘客/容量：若连续过载，增加班次或车辆、调整站点/换乘或拆分线路；若几乎无人乘坐，检查线路是否连通、站点是否靠近住宅/就业点、票价/步行路径和竞争路线。实际选项以当前 UI 为准。

## 设置、存档与模组

PC Settings 通常可调整图像、分辨率、画面比例、画质、输入、音频和界面。大型城市卡顿时先记录 CPU/GPU、内存、人口、模拟速度和模组资产，再分辨渲染帧率与模拟速度问题；单纯降低画质不一定提升大型城市的模拟 Tick。Paradox Mods 可管理官方平台的代码/资产模组；更新后先核对依赖、版本和模组作者兼容说明，并复制存档测试。订阅的 Creator Pack/DLC 是内容授权，不应混同于用户制作模组。

## 玩家常见问题与助手任务

玩家常问交通堵塞如何解决、分区工具为何画出不想要的地块、商业需求/顾客/就业为何变化、服务覆盖为何看起来正常却仍报警、预算为什么持续亏损，以及道路/建造工具怎么吸附。社区例子：[新版交通问题求助](https://www.reddit.com/r/CitiesSkylines2/comments/1xvj2sh/traffic_problems_as_a_new_player/)；[玩家要求改善分区系统](https://www.reddit.com/r/CitiesSkylines2/comments/1y7pmzp/please_iceflake_fix_the_zoning_systems_please/)；[玩家整理的主要挫败点](https://www.reddit.com/r/CitiesSkylines2/comments/1sipdym/post_your_top_10_issues_in_cs2_that_make_you/)。这些帖子是意见样本，不是全体玩家调查。

AI 助手适合依截图定位菜单/Info View、解释当前 UI 术语、按预算与覆盖数据定位瓶颈、将交通问题分解成一步一测的改造方案、解释付费 DLC 和免费更新差别、为新手列出建城顺序。截图里看不到的服务容量、路径、预算细节不能猜；先问用户打开对应面板或提供道路/线路/经济数据。城市存档已有大量建设时，任何拆路、迁建和调预算都应先展示影响与建议，让用户确认后操作。

## 更新触发与未确认项

出现新补丁、模拟/交通重做、分区工具改变、道路/服务/预算参数、DLC 与免费资产边界变化或模组 API 更新时，重新核验官方公告和当前客户端。针对特定城市提供数字建议前，需确认游戏版本、DLC、模组、人口、当前信息面板、服务预算与模拟速度。本文不提供所有建筑容量/道路吞吐量，也不把玩家报告的“交通 AI 有问题”当成已证实的通用机制。

## 来源清单

- [Paradox Cities: Skylines II 新闻索引](https://www.paradoxinteractive.com/games/cities-skylines-ii/news) — 官方更新索引及历史补丁。
- [Steam 官方 1.7.0f1 补丁说明](https://store.steampowered.com/news/app/949230/view/704412002724873322) — 免费更新工具与平衡变更。
- [Steam 官方 Park Adventures 上线公告](https://store.steampowered.com/news/app/949230/view/704412002724874879) — DLC 与免费内容的区分。
- [Reddit：新手交通问题](https://www.reddit.com/r/CitiesSkylines2/comments/1xvj2sh/traffic_problems_as_a_new_player/)；[分区系统反馈](https://www.reddit.com/r/CitiesSkylines2/comments/1y7pmzp/please_iceflake_fix_the_zoning_systems_please/)；[主要痛点汇总](https://www.reddit.com/r/CitiesSkylines2/comments/1sipdym/post_your_top_10_issues_in_cs2_that_make_you/) — 非代表性玩家需求样本。
