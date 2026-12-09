# Minecraft（PC）功能知识手册

> **用途：** 为游戏助手提供非剧情类的界面操作、生存、合成、建造、多人游戏与模组支持。按需读取锚点；不要把 Java 与 Bedrock 的操作或版本号混用。  
> **资料核对日期：2026-12-10。** 官方发布节奏很快，数值、按钮位置、兼容性、服务器规则均须按当前游戏版本核实。

## 按需索引

- [`edition`](#edition)：确认 Java / Bedrock 版本与版本号。
- [`ui`](#ui)：坐标、界面、截图与画面识别。
- [`survival`](#survival)：生存流程与风险提示。
- [`craft`](#craft)：合成和材料规划。
- [`build`](#build)：建筑、方块数量和布局协助。
- [`multiplayer`](#multiplayer)：服务器、联机和版本兼容。
- [`mods`](#mods)：Java 模组与故障排查。
- [`freshness`](#freshness)：应在线确认的内容。

<a id="edition"></a>

## edition：先识别版本

PC 玩家可能使用 **Minecraft: Java Edition** 或 **Minecraft: Bedrock Edition for Windows**。回答前请从主菜单、启动器或用户提供的截图读取版别和精确版本号；不要假设跨版一致。以本次核查日为例，官方分别列出 Java **26.4** 与 Bedrock **26.70**。仅为当日状态；预览版不等于正式版。官方发布页：[Java 26.4](https://www.minecraft.net/en-us/article/minecraft-java-edition-26-4)、[Bedrock 26.70](https://www.minecraft.net/en-us/article/minecraft--bedrock-edition-26-70-changelog)。版本争议查对应版日志。

<a id="ui"></a>

## ui：坐标、界面与截图

Java 默认按 **F3** 打开调试屏幕，读取 XYZ、朝向、区块等信息；26.4 更新说明提到调试屏幕重新设计。部分笔记本需按 Fn+F3，按键可能被改过。Bedrock 可在暂停菜单的设置中打开“显示坐标”（不同 UI 布局下菜单位置可能变化）。Y 表示高度；判断“在哪层”时核实维度和 XYZ。官方坐标说明：[Exploring Minecraft](https://www.minecraft.net/en-us/article/exploring-minecraft)。

识别截图中的 HUD、聊天、菜单、物品栏和手持物。Java 官方帮助说明可用 **F2** 截图、**F1** 隐藏 HUD；截图目录因操作系统和实例设置而异。Bedrock 请查专门说明，不要套用 Java 快捷键。截图指南：[Java](https://help.minecraft.net/hc/en-us/articles/40719065932557-Take-and-Manage-Screenshots-in-Minecraft-Java-Edition)、[Bedrock](https://help.minecraft.net/hc/en-us/sections/27983418545293-Minecraft-Game-Guides)。

<a id="survival"></a>

## survival：生存助手

建议按物品、生命/饥饿值、时间、难度、维度和目标拆成短步骤。可规划工具、落脚点、背包、补给和回家路线，提示坠落、溺水、熔岩、敌对生物及死亡掉落风险。先问是否允许作弊、命令或改难度；可能影响规则/成就，不可擅自操作。服务器自定义规则优先。

公开求助例子包括开启坐标避免迷路、希望 F3 只显示坐标，以及模组包更新后崩溃。这是具体玩家痛点的例子，不代表发生率。[坐标显示反馈](https://feedback.minecraft.net/hc/en-us/community/posts/48633106503053-Just-put-simple-coords)、[模组包崩溃求助](https://www.reddit.com/r/CurseForge/comments/1wdqddc/how_much_time_do_you_actually_waste_debugging/)。

<a id="craft"></a>

## craft：合成

先确认目标物品、版别、配方和材料，再给出网格、数量及工作站。配方书可以协助查阅已解锁的合成方式；并非每个配方都要求玩家先解锁才能手动合成。Java 和 Bedrock 的配方、物品、堆叠上限或更新细节可能不同，遇到新物品/近期改动要查当前版数据。清单分列总需求、已有和待收集数量。官方入门：[How to craft](https://www.minecraft.net/en-us/article/how-craft)。

<a id="build"></a>

## build：建筑与摆放计划

按长宽高、层数、墙厚、空心/实心及门窗计算方块数。复述尺寸假设并列材料；条件不全则询问，不凭截图声称精确尺寸。大型建造可逐层输出网格或坐标，先做样板确认。执行前展示目标区域、材料和回退方案；范围不确定先模拟。

<a id="multiplayer"></a>

## multiplayer：服务器与联机

加入前核对版别、完整版本、地址/端口、白名单、权限和公告。Java 与 Bedrock 通常不能直接互连；跨版需要服务器桥接且不保证兼容。服务器可能有插件、模组、数据包或自定义规则，客户端可用不等于服务端可用。公开玩家名、地址、聊天或截图前，说明共享内容并取得用户明确要求。

<a id="mods"></a>

## mods：模组兼容与安全

此节仅适用于 **Java**。先记录游戏版本、加载器/版本、Java 环境、模组文件、依赖及客户端/服务端属性。逐项核对游戏版本与加载器，不能凭文件名认定兼容。锁定整包版本；更新前备份实例和存档，在副本中测试。Modrinth 元数据可核验版本、加载器和依赖，但不担保安全或无冲突：[Modrinth API 文档](https://docs.modrinth.com/api/operations/getdependencies/)、[实例版本与加载器帮助](https://support.modrinth.com/en/articles/8827653-installing-updating-mod-loaders-and-game-versions)。加载器依赖和游戏版本须匹配，见：[Fabric Loader](https://docs.fabricmc.net/develop/loader/)、[Forge 模组文件](https://docs.minecraftforge.net/en/1.21.x/gettingstarted/modfiles/)。Bedrock 附加包不同，勿照搬 Java `.jar` 指引。排障先收集 `latest.log`、崩溃报告和变更记录，逐项隔离；不直接删模组或覆盖世界。

## 截图与协助示例

**坐标/找路截图：**先问玩家使用 Java 还是 Bedrock、是否单人及当前维度。Java 截图若显示 F3，读取 XYZ 与维度；Bedrock 若看不到坐标，先指导在暂停菜单设置中启用显示坐标，再让玩家回到游戏截新图。只凭地图小点或地形外观不推断坐标。**合成截图：**确认打开的是玩家背包、工作台、熔炉还是其他站点；检查材料栏中真实数量、目标物品图标和配方书是否过滤，再列缺少材料。**桌面/模组故障截图：**先看启动器实例名称、Minecraft 版本和加载器，再看报错标题；用用户选择的实例目录定位日志，不自动上传世界文件。官方截图指南可帮助用户找到 Java 截图；若截图目录中没有目标图，确认启动器是否指定独立游戏目录。

**安全操作流程：**移动存档、启停模组、覆盖配置文件或执行世界命令之前，先报告准确路径、将变更写入哪个副本以及回退方式。助手可先生成“只读诊断摘要”：版别/版本、加载器、最近修改的模组、错误中首个明确异常、需补充资料。把“崩溃一定是某模组导致”标成推测，除非日志指向该模组。玩家截图可能包含服务器名、账号昵称或聊天信息，引用或写入长期记忆前应只保存与任务相关的内容，并告知会记录什么。

<a id="freshness"></a>

Java 截图说明还提供 F1 隐藏 HUD 的方法；若目的是识别坐标、物品或菜单状态，不应先隐藏界面。

## freshness：刷新与回答边界

需按需查新：版本号/更新、配方/属性、坐标和截图位置、服务器版本、加载器、模组依赖、Realms/联机功能。优先官方 Minecraft 发布说明与帮助中心；模组兼容查询使用其项目主页或可信索引的具体文件元数据；玩家论坛仅用于了解真实疑问，不能作为游戏规则的最终依据。无法确认时标注版别、日期和不确定项，并索要版本号、截图或日志。禁止把旧版 wiki 页面直接当成当前事实，也不要编造模组可用性、命令效果或服务器规则。
