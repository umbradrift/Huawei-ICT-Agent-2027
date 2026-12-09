# Mortal Kombat 1（PC）功能知识手册

> **用途**：无剧情的对战、训练和 UI 参考。Kameo 组合、招式帧数和角色平衡会变。
> **核验日期**：2026-12-10。WB Games Support 列出 December Hotfix；官方 December Update notes 含 PC/Practice HUD 修复。不同平台补丁可能不同，PC Steam/EGS 以客户端版本为准。

## 索引

`[MK1-OVERVIEW]` 模式；`[MK1-SYSTEM]` 战斗机制；`[MK1-FRAMES]` 帧数据；`[MK1-PRACTICE]` 训练；`[MK1-SETTINGS]` 设置；`[MK1-NEEDS]` 玩家需求；`[MK1-ASSISTANT]` 助手规范；`[MK1-UPDATE]` 新鲜度。

## [MK1-OVERVIEW] 模式与 UI

PC 主界面可进入 Online/Kombat League、Practice、Local、Invasions、Towers 等；模式的规则和角色可用性不同。主要选择 Main Fighter + Kameo；换一个 Kameo 会改变协助招式、连段资源与防守方案。回答前确认角色/Kameo、平台、模式和当前版本。December Update 在 Ranked 匹配前增加连接质量信息并允许玩家拒绝，意味着连接状态也需要纳入问题诊断。

## [MK1-SYSTEM] 战斗机制

战斗包括高/中/低攻击、防御、投技、连段、Kameo 协助、Meter、Breaker 与 Fatal Blow。招式后摇、Kameo 时机及对方防御状态决定风险；不凭角色名就断言某一套组合最强。多人模式与单人 Invasions 的战斗目标不同，装备/Modifier 也会改变 PVE 结果。

## [MK1-FRAMES] 帧数据

Practice HUD 可显示帧数据，适合查看启动、收招、命中/防御结果；但官方补丁曾修正 Up Block 后 HUD 值错误和多招式数值错误，故应核对当前版本。帧优劣还受距离、Kameo、Armor、推开和攻击类型影响；“负帧”不等于无条件可惩罚。给建议时注明角色/招式输入/是否强化/攻击是否被挡，并让当前 Practice 验证。

## [MK1-PRACTICE] 训练

Practice 设置包括 Opponent Type、Super Meter、Show HUD、Playback Recording、Getup/Reversal 等。可练基础连段、Kameo 接续、挡住对手招式后的惩罚、起身选择和防投。流程：录制一条常见攻势→设木桩重复→测试不同防御/惩罚→核对帧表→带回实战。December Update 新增 Practice Show HUD、Super Fill Amount 选项并修复帧数据显示，路径细节以当前 PC UI 为准。

## [MK1-SETTINGS] 设置

关注 Kontrols、输入映射、Kameo 键、帧 HUD、练习木桩、显示/画质、音效和字幕/屏幕阅读辅助。PC 玩家可调 DLSS/FSR 等画面选项（依版本/硬件）。先确认键盘或手柄布局、保存原值，再逐项更改。线上练习若延迟突然变大，检查模式和网络，不应误判为帧数变化。

## [MK1-NEEDS] 玩家需求线索

玩家会想知道 Kameo 如何配合、怎样把连段稳定接上、被挡后谁的回合、Frame Data HUD 数字代表什么，以及 Ranked 匹配连接质量是否可接受。官方补丁持续修正帧数据 UI，说明工具本身也可能有误。助手应把帧差翻成操作建议，提供一条木桩练习而非只扔术语；这些需求是基于系统和社区问答的归纳。

## [MK1-ASSISTANT] 助手规范

确认 PC 版本、Main Fighter/Kameo、招式是否强化、命中/格挡、Meter 与距离。帧数只引用匹配版本的官方补丁或当前 HUD；冲突时说明不确定性。只分析用户提供的战斗片段，不自动操作、宏化输入或在线代打。

## [MK1-UPDATE] 新鲜度

记录 `平台/补丁/主角色/Kameo/招式/强化状态/测量来源`。WB Support 当前公告列表含 December Hotfix；大补丁之后重测常见连段、确反和练习数据。

## [MK1-SCREENSHOT] 截图问答示例

**示例问题**：「对方这招被挡以后我按什么？」先读 Practice HUD 的帧数据、Main Fighter、Kameo、招式输入、是否强化、距离和是否在墙角；如果 HUD 值被遮住或画面只展示连段结算，先让用户打开完整 Practice HUD/录制操作。把“防御后负帧”作为候选惩罚窗口，再看用户最快招式与范围，测试普通惩罚和高收益惩罚是否分别能命中。不要忽略 Kameo 可能仍在场、Armor 或推开距离等条件。

**版本证据**：WB 的 December Update 说明修复了 Practice HUD 在 Up Block 后显示错误、若干招式帧数据不准确等问题，还加入 Show HUD 与 Super Fill Amount 训练设置。玩家截图若来自该更新之前，显示值不能直接当作现在事实；先查 PC Steam/EGS 当前版本，再复测。December Hotfix 还修改了多个角色招式的启动/收招/命中效果，精确数字只引用其原文并绑定具体招式，避免把某一角色调整推广全角色。

**示例问题**：「这套 Kameo 连段怎么打？」识别主角色、Kameo、连段输入、Meter、是否强化与位置；按截图顺序拆成起手、Kameo 介入、衔接、终结。若没有 Kameo Meter 或回放输入，提醒用户提供对应 HUD；不凭伤害值猜全套路线。可在 Practice 的 Playback Recording 重播对方动作，分别训练连段与对策，先确定普通版成立，再测耗费资源的强化版。

**示例问题**：「线上很卡，是招式帧变了吗？」先看匹配确认页的连接信息和玩家是否接受；Dec Update 已增加 Ranked 匹配连接信息/拒绝选项。若用户拒绝后仍卡顿，记录平台、网络、地区、模式和发生时间；不能从一张画面判断服务器根因。将本地 Practice 和线上场景分开复测。

回答时标明「截图确认」「官网版本规则」「推断/建议」。对于设置截图，确认 Show HUD、Super Fill、木桩类型、输入映射和平台。用户偏好应记为可纠正的信息（角色/Kameo/键位/当前补丁），不因一次角色选择永久假定其主玩角色。



若截图来自招式列表或连招教程，先核对输入方向是否相对角色面向、是否包含 Kameo 键、招式属于空中/地面还是强化版。用户使用键盘时，手柄按钮图示需要转换为其键盘绑定；请先查看 Controls 页，不要凭默认键位猜。练习建议逐次验证第一击、取消点和 Kameo 入场，再尝试完整连段。

结算图中的伤害、连击数或胜负只能说明该段画面/该局的结果，不足以单独评价配装强度。需要强度判断时结合角色版本、对手防守、资源花费和当前补丁；优先说明已知条件，不给无来源的“最优连段”排名。



若 Practice HUD 显示“Frame Data”与实战手感不符，先核对 December Update 是否已安装、是否为 Up Block 情境，再重置训练设置重测。记录招式、格挡类型、距离和截图日期；不要直接把误差写成新机制。


截图裁掉 Kameo HUD 时，先询问协助技能是否可用、是否在冷却；否则伤害和连段路线都可能判断错。还要确认主角色是否处于空中、倒地或特殊形态。


若用户只发出招式列表而不显示木桩状态，可解释术语但暂不推荐确反；先请他补一张包含双方状态和 Frame Data 的练习截图。


最终结论需注明测试版本。


记录距离和资源状态。


版本要复查。

## 来源

- 官方 MK1 支持/公告页：https://mortalkombatgamessupport.wbgames.com/hc/en-us/categories/16745181128723-Mortal-Kombat-1
- December Hotfix：https://mortalkombatgamessupport.wbgames.com/hc/en-us/articles/47404381392147-Mortal-Kombat-1-December-Hotfix
- December Update notes（Practice HUD 修复）：https://mortalkombatgamessupport.wbgames.com/hc/en-us/articles/24107595008659-Mortal-Kombat-1-December-Update-Patch-Notes
- September Update（PC Practice / Online Practice 信息）：https://mortalkombatgamessupport.wbgames.com/hc/en-us/articles/33709792136211-Mortal-Kombat-1-Patch-Notes-September-Update
- 官方玩家补丁页：https://www.mortalkombat.com/en-us/patch-notes
