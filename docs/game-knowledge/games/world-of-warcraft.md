# 《魔兽世界》功能知识手册

> 只覆盖PC端玩法、界面和角色规划，不含剧情。WoW同时运行多个规则不同的客户端分支，回答前必须先识别玩家进的是哪个版本。

## 版本与分支

**核对日期：2026-12-10（UTC）。现代正式服资料以《Midnight: Echoes of the Worldcore》12.1.7为基准，2026-12-01上线；12月8日官方仍在发布热修。**来源：[12.1.7官方内容更新说明](https://worldofwarcraft.blizzard.com/en-us/news/24317868/midnight-echoes-of-the-worldcore-content-update-notes)、[官方12月8日热修](https://worldofwarcraft.blizzard.com/en-us/news/24315749/hotfixes-december-4-2026)。同时，WoW: Forever及Mists of Pandaria Classic、Season of Discovery、Burning Crusade Classic、Classic Era、Hardcore均是独立规则分支；不要混用现代服天赋、技能、装备或副本机制。[官方新闻索引](https://worldofwarcraft.blizzard.com/en-us/news/)

按需索引：角色/输出低→属性、专精、天赋、循环；副本机制→地下城手册、战斗记录；UI/按键→编辑模式、快捷键与设置；宏/插件异常→客户端分支和更新日期；房屋/专业→本版本功能页及角色进度。

开始诊断时先问四个轻量字段：角色所在地区/服务器、客户端分支、职业专精、当前目标内容（野外、地下城、团队副本、PvP或专业）。若用户说“刚更新就坏了”，再问版本号、插件是否全部禁用后复现、是否仅单角色发生。通过截图OCR识别时，不能把不同难度图标、天赋页签或经典服技能误认成当前版本状态。官方热修可能服务器端生效，也可能需要客户端更新；标明证据日期即可，避免承诺所有玩家同时看到同样结果。

## 界面和截图

- **角色与装备：**角色面板记录等级、物品等级、装备槽、套装、饰品、属性与专精；天赋页截图整棵天赋树和启用配置名；法术书与技能栏用来核对实际技能和按键。不要只凭角色面板总装等判断输出或入组能力。
- **战斗与副本：**打开地下城手册/副本日志查看首领技能、难度和掉落；需要复盘时提供战斗日志片段、伤害统计、首领阶段与时间线。标记团队人数、难度、目标、是否有嗜血/药水/饰品触发和目标易伤窗口。DPS比较需考虑专精、装备、战斗时长、移动/转火与机制执行。
- **UI和控制：**编辑模式可调整默认框架和布局；设置中检查显示、辅助功能、键位和游戏手柄。截图包括当前专精、动作条、关键资源条、冷却与团队框架；如按键失效，单独截快捷键绑定，不让玩家公开账号/角色敏感信息。
- **专业/房屋：**专业窗口查看配方、材料和专精进度；房屋系统按地块/目录/布置面板操作。此类功能各版本上线时间不同，必须先识别服务器补丁。

## 输出、属性与常见排查

输出不是固定按键顺序。先确认职业、专精、天赋、目标类型与当前版本，再按优先级（priority）解释技能条件、资源溢出、冷却对齐和关键增益窗口。若玩家提供日志，区分总伤害、目标伤害、有效输出时间及死亡/转火损失。属性权重会随装备、专精、目标与技能调整；不要给一套永久的“暴击永远第一”结论。模拟器结果是给定装备与假设下的预测，不等于实战保底。

在无日志时，可先做低成本排查：专精和天赋是否匹配目标；常用技能是否在动作条且按键绑定正确；角色是否因资源满溢或冷却错过爆发窗；战斗中断打/驱散/躲机制是否比多打一发更重要；目标是否离开范围或切换过多。玩家可提供个人信息遮挡后的细节，而不必共享账号。涉及宏时只解释游戏允许的条件与安全写法，不生成自动决策或一键循环外挂。

对新手回答先用游戏内的技能全名和条件描述，再给可练习的小步骤；缩写、模拟器代码和高端团队术语放在需要时再展开。

团队副本/大秘境辅助先读当前难度和首领手册，再以战斗事件或用户描述归类：未躲地板、打断漏掉、驱散时机、减伤空窗、目标切换/站位错等。辅助答复应给出下次可执行的提醒和证据时间点，避免只报一个DPS排名。近期官方 hotfix 公告曾明确包含UI、可访问性与键位/宏设置丢失问题；遇到设置消失先确认是否刚更新，指导用户先备份配置，再恢复或重设。[官方热修说明](https://worldofwarcraft.blizzard.com/en-us/news/24315749/hotfixes-december-4-2026)

玩家实际需求案例包括新手希望减少盯动作条、同时看清资源/打断，以及返回玩家觉得界面配置重新整理很耗时；论坛还有关于轮转助手、教学木桩和插件替代的讨论。[新手盯动作条求助](https://www.reddit.com/r/wow/comments/1ureli9/as_a_new_player_how_do_i_stop_watching_my_action/)、[新版本UI整理抱怨](https://www.reddit.com/r/wow/comments/1qjkkmw/setting_up_ui_now_is_actually_exhausting/)、[治疗轮转训练需求](https://us.forums.blizzard.com/en/wow/t/healers-are-struggling-to-learn-rotations-can-we-get-updated-training-dummies-to-match-the-dps-layouts/2340369)。这是可检索到的具体案例，并非代表性调查。对应的助手机会是将冷却、资源、打断与副本时间线转换成简明提醒，解释为何下一步建议某技能，而不是只输出陌生的循环代码；对于UI调整先生成备份建议和布局检查清单。不要把WoW: Forever、硬核服与现代服攻略混起来，也不要直接建议安装未经核验的插件。

## 版本元数据与界限

记录 `game=wow`、`branch=retail/forever/classic-era/SoD/MoP-classic/TBC-classic/hardcore`、`region`、`version=12.1.7`、`checked_at=2026-12-10`、`source_url`、`source_type`、`affected_sections`。补丁、职业数值、天赋、物品、首领、UI入口和插件兼容性易过期；每次新补丁按官方说明检查变更项并保留旧版本记录。12.1.7热修仍在推进；未核对客户端热修时刻的参数不应说成已生效。

本手册未实机启动当前PC客户端，菜单本地化和插件布局会有差异。默认提供截图分析、配装解释、循环建议和日志复盘；不提供自动按键、机器人脚本或规避反作弊的方法。

## 来源

- [12.1.7官方内容更新说明](https://worldofwarcraft.blizzard.com/en-us/news/24317868/midnight-echoes-of-the-worldcore-content-update-notes)
- [官方热修记录](https://worldofwarcraft.blizzard.com/en-us/news/24315749/hotfixes-december-4-2026)
- [暴雪官方新闻索引](https://worldofwarcraft.blizzard.com/en-us/news/)
- [官方客户端分支公告与服务资讯](https://worldofwarcraft.blizzard.com/en-us/news?blzcmp=blizzard-news%2F1000)
- [玩家轮转与UI求助实例](https://www.reddit.com/r/wow/comments/1ureli9/as_a_new_player_how_do_i_stop_watching_my_action/)、[暴雪论坛训练木桩建议](https://us.forums.blizzard.com/en/wow/t/healers-are-struggling-to-learn-rotations-can-we-get-updated-training-dummies-to-match-the-dps-layouts/2340369)
