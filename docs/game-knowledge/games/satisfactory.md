# 《Satisfactory》工厂规划与操作手册

> **资料快照：2026-12-09（Asia/Shanghai）**，以 PC 稳定分支为主。游戏是第一人称开放世界工厂建造与探索；合作模式及控制台版本也已支持跨平台联机，但专用服务器目前仅 PC 可用。启用模组时联机成员需使用相同模组。配方、地图节点和 UI 会随更新变化，计算时要核对版本、机器等级、资源节点纯度、超频和替代配方。

## 当前版本

官方 Steam 公告于 2026-12-01 发布 **1.2.5.2（Build 523335）**，主要为 FICSMAS 2026 活动和既往节日奖励修复。此前 **1.2.5.1（Build 520140，2026-11-18）** 改善大型存档的联机连接/同步，并说明 PC 与主机跨平台联机现已开放；专用服务器仍不支持跨平台联机。1.2 更新于 2026-06-02 稳定发布，包含降雨、车辆重制、流体货运站、卡车和节点随机化等内容。[1.2.5.2 官方 Steam 公告](https://store.steampowered.com/news/app/526870/view/679642204775386018)；[1.2.5.1 官方公告](https://store.steampowered.com/news/app/526870/view/679641571029680377)；[开发者官网](https://www.satisfactorygame.com/)。

## 游戏循环、主界面与模式

玩家以第一人称在星球探索、扫描资源、解锁 HUB/里程碑和 MAM 科研，再搭建采矿、加工、输送、供电及运输网络，逐步完成阶段性生产目标。存档是持续扩建的世界；规划优先级通常是先完成当前解锁需求，再把常用材料自动化，最后扩充产能和运输。

| 菜单/系统 | 用途与注意点 |
|---|---|
| HUB / Milestones | 查看阶段目标、提交物品并解锁建筑/科技。检查目标是一次性提交还是生产链需求。 |
| MAM | 通过收集样本和资源解锁专属科技；研究内容需确认已获得相应材料/硬盘。 |
| Build Gun / Build Menu | 选择建筑、幽灵预览、吸附和方向调整。预览存在不代表可建，需看红色碰撞/材料提示。 |
| Codex / 手册 | 查物品、建筑、配方与解锁关系；可用来核对当前配方和机器速率。 |
| Map / Scanner | 探索地形并定位资源。地图标记不一定显示玩家的全部建筑与管线状态。 |
| Server Manager / Session | 管理在线会话或 PC 专用服务器。跨平台联机通过 Epic Online Services；联机模组必须一致。 |
| Creative Mode | 可在创建/载入相关设置中启用创意选项；会改变资源/建造限制，应确认存档设置后再给建议。 |

## 生产链与计算示例

每台机器配方界面通常列出输入/输出每分钟速率；准确规划先将所有速率统一成“物品/分钟”。通用方法：**机器数 = 目标产量 ÷ 单机产量**，非整数时可以调整超频、欠频或接受部分利用率；输送带容量必须不低于总需求。替代配方、超频和节点纯度会改变结果。

**标准铁锭例子（基础配方、100% 时钟）**：普通铁矿节点上的 Miner Mk.1 产出 60 矿石/分钟；一个 Smelter 消耗 30 矿石/分钟并产出 30 铁锭/分钟。因此一台该矿机恰好供应两台冶炼炉，产出 60 铁锭/分钟。若目标是 90 铁锭/分钟，则还需确认矿机能提供 90 矿石、传送带可输送 90/min，并配三台冶炼炉；单纯多放炉子不会提高上游供给。[官方 Wiki：生产链](https://satisfactory.wiki.gg/wiki/Tutorial%3AProduction_line)；[矿石数据](https://satisfactory.wiki.gg/wiki/Iron_Ore)。

具体可让助手处理：

- “我要每分钟 40 个铁板”——先按当前配方查单台 Constructor 产量，算出机器数与上游铁锭消耗，再检查带速是否够。
- “产线停了”——沿 Miner → Belt → Splitter/Merger → Machine → Storage 顺序看输入、输送上限、电力、配方、输出堵塞和停机状态，报告第一个不足环节。
- “做一个多产品火车网络”——把物品、装车/卸车站、需求量/min、往返时间和车厢槽位列成表，估算运力并建议分车厢或拆站；结论需考虑装卸节奏与空箱回程。
- “流体管线为何达不到额定值”——检查泵方向/高度、管道分支、流体站装卸速率和消费波动；流体系统需结合当前版本与实测，不能把峰值流量当稳定吞吐。

## 运输、建筑规划与设置

传送带适合高频短距离物流；卡车/火车/无人机适合跨区运输；铁路站台、列车时刻表、信号和站间距离会影响吞吐。1.2 更新后车辆寻路与燃料/货运相关功能已变化，旧版路线建议要重新验证。建筑蓝图/复制粘贴能减少重复搭建，但需留意地形高度、碰撞、吸附、建筑间距、电力网和维修通道。该游戏鼓励审美建造，助手应同时提供“紧凑方案”和“便于扩展/检修方案”，不要默认效率是唯一目标。

Settings 菜单包含画面、声音、控制、界面与游戏性选项；主机与 PC 菜单、输入设备可能不同。Online Session 和 Server Manager 设置影响会话访问与服务器；改动后可能需要重启会话。定期复制备份存档，官方支持页列出 Windows 存档位置 `%LOCALAPPDATA%\FactoryGame\Saved\SaveGames`。[官方支持与跨平台说明](https://www.satisfactorygame.com/support)。

## 玩家常见痛点和助手任务

玩家经常纠结配方比例、分流器/合流器吞吐、火车站物流、跨地图扩厂、规划空间和管线/车辆自动化；大型改造建错后会花很多时间拆除。样本：[玩家称产线连锁规划容易过载](https://www.reddit.com/r/satisfactory/comments/17ri08s/how_do_people_avoid_getting_overwhelmed_by_the_ripples_of_everything/)；[火车系统改造后发现不可用的经历](https://www.reddit.com/r/SatisfactoryGame/comments/1g18u3p/most_infuriatingdevastatingtimeconsuming_mistakes/)；[对训练/规划工具不足的抱怨](https://steamcommunity.com/app/526870/discussions/0/4329623982991365942/?ctp=2)。这些是论坛帖子，不代表整体玩家调查。

助手能通过自然语言收集目标产量、资源点、解锁科技、机型、配方和空间约束，给出分阶段施工图式清单、计算表、输送带/管线需求、火车站方案以及改造前备份提醒。若用户只给一张截图，无法知道未显示的机器设置、超频、电网和运输路线；应询问相邻环节或让用户读取机器每分钟速率。建造/拆除涉及已有建筑和资源返还，不应未经用户确认就自动执行。

## 需更新核验

当官方更新、替代配方、节点纯度/数量、机器等级、带速、车辆、火车、流体、蓝图吸附、跨平台或专用服务器规则变化时，重新查游戏版本和更新公告。保存文件加载后检查 DLC/模组与会话成员是否匹配。当前快照的最新补丁来自官方 Steam 公告；配方细节使用官方 Wiki，若与游戏内 Codex 不一致，以当前游戏显示为准。

## 来源

- [官方 Steam 公告：1.2.5.2 / Build 523335](https://store.steampowered.com/news/app/526870/view/679642204775386018) — 2026-12-01 活动补丁。
- [官方 Steam 公告：1.2.5.1 / Build 520140](https://store.steampowered.com/news/app/526870/view/679641571029680377) — 2026-11-18 联机改进与跨平台说明。
- [Satisfactory 官方网站](https://www.satisfactorygame.com/) 与 [Support](https://www.satisfactorygame.com/support/) — 更新、跨平台、模组与存档位置。
- [官方 Wiki：生产链](https://satisfactory.wiki.gg/wiki/Tutorial%3AProduction_line)、[铁矿石](https://satisfactory.wiki.gg/wiki/Iron_Ore)、[游戏菜单](https://satisfactory.wiki.gg/wiki/Game_menus) — 计算示例和界面信息。
- [玩家工厂规划讨论](https://www.reddit.com/r/satisfactory/comments/17ri08s/how_do_people_avoid_getting_overwhelmed_by_the_ripples_of_everything/)；[建错火车规划的经历](https://www.reddit.com/r/SatisfactoryGame/comments/1g18u3p/most_infuriatingdevastatingtimeconsuming_mistakes/) — 玩家痛点样本。
