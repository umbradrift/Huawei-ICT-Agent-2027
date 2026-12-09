# Counter-Strike 2（CS2）功能与机制手册

> **资料快照：2026-12-10（Asia/Shanghai）**。游戏持续更新；本文是给游戏助手按需检索的功能手册，不代替实时补丁说明。数值与职业选手配置必须带来源日期。CS2 是在线竞技射击游戏，核心循环是回合制的爆破/拆弹、经济管理、枪械对抗与地图控制。本手册不含剧情介绍。

## 版本与更新边界

官方主页在 12 月 8 日公布新加坡 Major 淘汰赛，11 月 17 日有面向游戏的 Cobblestone 更新。主页日期与玩家本地 Build 需分别核对。Valve 官方更新记录显示，2026-10-14 对 Demo/Replay 查看器增加下载进度条，改为拖拽式镜头控制，并允许在暂停状态下使用自由视角和追随视角；同年 10 月更新也调整 AUG 装填时间。因此设置路径、演示播放行为、武器数据、地图和 Workshop 内容都可能变化。查询具体问题时先确认 Steam 当前 Build、最近更新日期、游戏语言和玩家所在模式；若本地与本文不一致，以当前客户端菜单、更新说明和游戏脚本数据为准。[Valve 官方主页](https://www.counter-strike.net/home?l=english) · [Valve CS2 Updates](https://www.counter-strike.net/news/cs2-updates)。

## 主界面与常见操作区域

- **Play（游玩）**：进入官方匹配与训练/Workshop 地图。模式、地图池、组队规则会随赛季与更新调整，回答段位/地图池问题前需查当前公告。
- **Watch（观看）**：观看赛事/直播、自己的比赛记录并下载可用 Demo。比赛记录可能过期或受服务器保留策略影响。
- **Settings（设置）**：常用分区包括 Keyboard/Mouse、键位绑定、Crosshair、Game、Audio、Video。界面标签可能随补丁调整，最好指导用户按图标和标签确认。
- **Inventory（物品栏）**：管理武器外观、贴纸、音乐盒等装饰物。外观不代表枪械性能加成。
- **购买菜单**：购买阶段用于选枪、护甲、拆弹器和投掷物；可按武器类别切换，也可使用买枪绑定。经济与购买限制依据比赛规则。
- **HUD/雷达**：显示生命、护甲、弹药、队友、回合时间、金钱、击杀信息与地图雷达。雷达旋转、尺寸、缩放、队友显示、HUD 安全边距均影响信息读取。

## 游戏机制要点

标准爆破回合中，T 方目标是在时限内安放并守住 C4，CT 方阻止安放或拆除炸弹；消灭对方也可能结束回合。每回合开始有购买时间，个人存活、击杀、胜负、安放/拆除和队伍经济影响下一回合可买装备。护甲改变受到的伤害；头盔对不同武器的爆头结果不同。武器伤害还受命中部位、距离衰减、护甲比率、穿透和服务器判定影响，不能把“基础伤害”直接说成固定实际扣血。

步枪连续射击会产生后坐力和弹道扩散；移动、跳跃、蹲姿、开镜会影响不同武器的准确度。常见训练目标包括急停（停止移动后再开火）、预瞄、压枪、点射/连发选择、投掷物时机、交叉火力、补枪和回合经济。投掷物包括烟雾弹、闪光弹、燃烧弹/燃烧瓶、HE 手雷和诱饵弹；烟雾能遮挡视线并与火焰、子弹及爆炸发生游戏内交互。不要仅从截图推断穿烟可见性或命中因果，需结合 Demo 时间轴、玩家视角和事件数据。

## 容易误解的机制

- **响应式烟雾**：Valve 展示了烟雾随空间变化，并与子弹和 HE 爆炸交互。短暂透烟的时间和角度要看具体回放。 [Valve CS2 功能介绍](https://www.counter-strike.net/cs2)
- **持枪跑速与命中减速**：《武器和装备表》中的 Speed 是持枪移动参考。受击时的速度变化属于另一套机制，要单独核对伤害、护甲、版本和命中条件。
- **看帧时间尖峰**：平均 FPS 可用于比较吞吐；瞬时帧时间和网络遥测用于定位卡顿。用户说「看见人就抖一下」时，让其在同一回合记录帧时间、Ping 与网络异常，而后对照。 [Valve 遥测说明](https://help.steampowered.com/en/faqs/view/5E6F-5B36-5485-F6B9)

## 武器数据：读数解释与常用步枪

下面仅列常见主战步枪的静态脚本值，供 AI 解释对比；这是 CS2.gs 读取版本 1.42.0.1、提取日 2026-12-07 的武器脚本快照，不是 Valve 面向玩家发布的平衡表。页面说明其字段直接来自武器脚本，武器数值可能在更新中变化。数据来源：[CS2.gs Weapons](https://cs2.gs/weapons/)，完整快照及字段解释见[武器和装备表](../reference/cs2/weapons.md)。表中“基础伤害/护甲伤害/头部值”不是所有场景下的实际最终伤害保证。

| 武器 | 阵营 | 价格 | 基础伤害 | 护甲伤害 | 护甲穿透 | 弹匣/备弹 | 射速（RPM） | 移动速度 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| AK-47 | T | $2,700 | 36 | 27.9 | 78% | 30/90 | 600 | 215 |
| M4A1-S | CT | $2,900 | 38 | 26.6 | 70% | 20/60 | 600 | 225 |
| M4A4 | CT | $2,900 | 33 | 23.1 | 70% | 30/120 | 667 | 225 |
| Galil AR | T | $1,800 | 30 | 23.2 | 78% | 35/140 | 667 | 215 |
| FAMAS | CT | $1,950 | 30 | 21 | 70% | 25/100 | 667 | 220 |

**字段释义**：价格是购买成本；基础伤害是脚本基准单发伤害；护甲伤害是在命中有护甲区域时按护甲规则计算的参考值；护甲穿透表示伤害计算中穿过护甲的比例相关参数，并不等于命中后直接扣除的生命百分比；RPM 是每分钟理论射击次数；弹匣/备弹分别为装入枪内与携带的剩余子弹；移动速度为持枪移动参数，游戏单位不是现实世界 km/h。DPS 是理论持续射击指标，不包含换弹、命中率、后坐力控制和击杀所需部位，不应作为实战胜负预测。头部、胸腹、手脚倍率不同，霰弹枪还涉及多个弹丸。需要比较精确击杀枪数时，先确认护甲/头盔、距离、部位和当前 Build，再查当前完整表或本地武器脚本；不要凭过期 Wiki 补全遗漏数据。

## 设置与推荐操作入口

这里描述设置类别及其用途，不提供“一刀切最佳值”。新手可先备份配置，再逐项调节，避免同时改多项后无法判断影响。

| 设置组 | 调整内容 | 对游戏的作用/注意事项 |
|---|---|---|
| Keyboard/Mouse | 鼠标灵敏度、缩放灵敏度、键位、滚轮行为 | 灵敏度取决于 DPI 与游戏内数值；跨设备照搬职业选手 eDPI 不等于适合本人。键位冲突会导致动作未触发。 |
| Crosshair | 样式、动态/静态、长度、间隙、粗细、颜色、描边、点、分享码 | 影响瞄准参照。分享码可快速导入，但分辨率、画面比例、缩放、版本变化会影响观感或代码有效性。 |
| Video | 分辨率、显示模式、刷新率、亮度、画质、垂直同步/帧率限制 | 影响清晰度、延迟和性能。先确认显示器刷新率与 GPU 能力；改分辨率可能造成画面比例变化。 |
| Audio | 主音量、音乐音量、语音、音频设备/输出模式 | 影响脚步、枪声与队友沟通。不要按所谓“职业设置”盲目放大音量，以舒适且可辨识为准。 |
| Game / HUD | 雷达、HUD、准星雷达、伤害/延迟/帧率遥测、提示、准星跟随等 | 影响信息密度和可读性。遥测指标名称和开关位置可能变化，按当前菜单逐项找。 |
| Buy binds / Console | 购买快捷键、跳投等绑定、开发者控制台 | 适合重复操作；绑定前解释按键会执行的动作。竞技服务器会限制作弊命令，训练命令只应在离线/允许的练习房间使用。 |

更细的参数和检查方式见 [CS2 设置参考](../reference/cs2/settings.md)。

## Demo 与 Replay 下载及复盘

Demo 是比赛记录，不是普通屏幕录像。自己的 Premier/匹配比赛可在 Watch/比赛记录中下载仍可用的记录；职业比赛页面通常在 Rewatch 区提供 Demo 下载。可复现示例：[HLTV：G2 vs Legacy，PGL Major Singapore 2026](https://www.hltv.org/matches/2400773/g2-vs-legacy-pgl-major-singapore-2026)，页面列出三张地图的 Demo 下载入口。HLTV 的赛事和比赛列表：[PGL Major Singapore 2026](https://www.hltv.org/major/matches)。请尊重赛事/平台条款，公开赛事 Demo 不代表可任意再发布。

下载压缩包后解压 `.dem` 文件。可以先用游戏 Watch 页面导入/打开，或放到 CS2 安装目录 `game/csgo` 再用开发者控制台 `playdemo 文件名` 播放；目录因 Steam 库位置不同而异。`demoui` 可打开演示控制界面（若当前版本仍支持）；游戏更新后播放旧 Demo 可能报错或不兼容，应先尝试比赛附近版本、官方更新记录和下载源说明。不要覆盖原始 Demo。

复盘顺序建议：先找失败回合，再按时间轴查看死亡前数秒；切换受害者/对手视角，分辨“没看到人”“看到了但没命中”“站位暴露”“队友无法补枪”等不同原因；查看雷达与队友位置，结合经济、装备、投掷物、交战人数、炸弹位置解释决策。统计数值只能描述结果，不能单独证明失误原因。2026-10-14 Valve 更新已明确提到拖拽镜头和暂停时的自由/追随视角，具体按钮以当前客户端为准。[官方 Demo 查看器更新](https://www.counter-strike.net/newsentry/687519694976975304)。

## 训练地图与具体用途

Workshop 地图需通过 Steam Workshop 订阅，再在游戏 Play/Workshop 地图中启动；只有官方允许的离线/本地训练情境才使用练习命令。地图作者更新、兼容性和内容因版本而变，助手打开链接后应核对页面的 CS2 标签、更新时间与作者。

| 地图 | 用途 | 来源 |
|---|---|---|
| Aim Botz - Aim Training (CS2) | 静止/移动 Bot、快速热手、练习准星定位；不等同于真实对局的移动与决策 | [Steam Workshop 3070244462](https://steamcommunity.com/sharedfiles/filedetails/?id=3070244462) |
| Recoil Master - Spray Training (CS2) | 在练习环境逐枪看压枪轨迹，可先固定射距，再练固定长度连发 | [Steam Workshop 3100869952](https://steamcommunity.com/sharedfiles/filedetails/?id=3100869952) |
| Prefire Arena – Mirage | 分路线练预瞄、提前枪和常见交战角度 | [Steam Workshop 3828729004](https://steamcommunity.com/sharedfiles/filedetails/?id=3828729004) |
| Yprac Hub by Yesber | 综合训练：Aim Trainer、Prefire 路线、投掷物点位、地图沙盒和 Bot Arena；作者在 2026-12-07 更新了 HUD/API | [Steam Workshop 3070715607](https://steamcommunity.com/sharedfiles/filedetails/?id=3070715607) |

训练前可先设 5–10 分钟小目标（例如只练静止目标爆头、只练一张地图的预瞄路线），训练后记录命中率/失误类型；这是实用建议，不是官方训练要求。

## 职业准星：可核实的近期分享码

第三方 CSstats 页面记录其“最近一次追踪到的比赛”配置，并标出日期/分辨率。记录随比赛变化，且并非 Valve 官方认证；将其作为导入示例而非效果保证。资料抓取日 2026-12-10：

| 选手 | 来源记录的最近使用日期/分辨率 | CS2 分享码 |
|---|---|---|
| donk | 2026-12-07 / 960p | `CSHMaMsuZ4tkuSMkpx6ajXU9XyuWcjcxMG5nKQKj8STPGH` |
| apEX | 2026-12-08 / 960p | `CS7L8UXsXzfyfCKuMOjcNZdGuopKeasKFunwJLtunRhjyE` |
| m0NESY | 2026-11-21 / 960p | `CSb7uHXB989YebCcoiuafDiUKZntFPoXCVySN5sMcwOAYF` |
| NiKo | 2026-10-13 / 960p | `CS4rk5QbqZ9Hkbo4RZENU6GMn48e3MnDOyhaN7XKRe3Wab` |
| ZywOo | 2026-11-25 / 768p | `CSiEtn9ZZPTQALvQusPP3Sk7pKoqscTrFTRnArWDLwddGG` |

代码来自比赛追踪页面，未在当前游戏客户端实测导入。来源 [CSstats Pro Crosshairs](https://csstats.gg/crosshairs)。导入入口通常在 Settings → Crosshair → Share or Import；若按钮标签不同，查当前客户端。套用前可保存原准星码。分辨率/画面比例对准星像素观感有影响，先用自己的分辨率检视。职业玩家的准星会变，助手在用户明确询问“最新代码”时应在线核查该选手最近比赛，而不是复用本表。

## 玩家常见诉求与助手任务

从社区发帖和现有产品需求可以观察到，玩家经常想知道“我为什么总输枪”“该练什么”“不想从头拖完整场 Demo”“怎么找到一个回合/某玩家的关键时刻”，以及如何分析预瞄、站位、交叉火力、道具时机和重复犯错。社区示例：[玩家讨论：本地 Demo 教练与自定义练习](https://www.reddit.com/r/LearnCSGO/comments/1x2el3s/i_built_a_free_local_cs2_coach_that_analyzes_your/)、[玩家讨论：Demo 自动复盘工具](https://www.reddit.com/r/LearnCSGO/comments/1rmi34x/i_built_a_tool_that_automatically_reviews_your/)。这是从论坛需求信号作出的归纳，不代表所有玩家的普遍偏好。

游戏助手适合提供：按自然语言定位 Demo 回合；解释某次对枪可能原因并给证据时间戳；汇总近期重复问题；把薄弱项映射到 Yprac/Aim Botz 具体训练；解释枪械、经济、地图和设置术语；保存每款游戏的偏好和训练历史。对于屏幕截图，只应描述截图可见元素，不把单帧猜测包装成确定事件；复盘因果应要求 Demo 或更多上下文。竞技模式的复盘使用用户提供的回放或可见画面。

## 知识手册更新触发器

遇到以下任一情况，提示需要核验最新信息：客户端 Build 或补丁日期变化；地图池/模式/规则轮换；武器脚本或价格/伤害更新；设置菜单重排；Demo 查看器、下载、播放异常；Workshop 地图失效或作者更新；职业选手换队、换分辨率或改准星。先检查 Valve 更新记录，其次检查 Steam Workshop 作者页面；数值查当前游戏脚本/版本化数据库；职业配置查选手最近比赛并注明采集日期。若权威来源不能确认，明确标记“未核实/待查”，不要猜数值、代码或路径。

## 来源清单

1. [Valve CS2 更新总表](https://www.counter-strike.net/news/cs2-updates) — 游戏规则、UI、武器与 Demo 的官方变更记录。
2. [Valve 2026-10-14 Demo Viewer 更新](https://www.counter-strike.net/newsentry/687519694976975304) — 拖拽镜头与暂停视角变更。
3. [Valve Workshop FAQ](https://www.counter-strike.net/workshop/workshopfaq/?l=english) — Workshop 地图与玩法说明。
4. [Steam Workshop：Aim Botz](https://steamcommunity.com/sharedfiles/filedetails/?id=3070244462)；[Yprac Hub](https://steamcommunity.com/sharedfiles/filedetails/?id=3070715607) — 地图作者、兼容标签、功能和更新记录。
5. [CS2.gs 武器脚本数据](https://cs2.gs/weapons/) — 第三方从武器脚本读取的武器数值与字段口径，需随 Build 复核。
6. [HLTV PGL Major Singapore 2026 比赛页面](https://www.hltv.org/matches/2400773/g2-vs-legacy-pgl-major-singapore-2026) — 实际 Demo 下载入口示例。
7. [CSstats 职业准星记录](https://csstats.gg/crosshairs) — 近期比赛配置与采集日期，非官方认证。
8. [Reddit 玩家复盘工具讨论](https://www.reddit.com/r/LearnCSGO/comments/1x2el3s/i_built_a_free_local_cs2_coach_that_analyzes_your/)；[自动复盘讨论](https://www.reddit.com/r/LearnCSGO/comments/1rmi34x/a_tool_that_automatically_reviews_your/) — 玩家需求的非代表性样本。
