# 竞技、训练、音游、解谜与无障碍

日期 2026-12-10。场景设计优先使用玩家主动提供的画面、官方回放、训练模式和赛后导出的统计。同一游戏的训练、非排位、联赛及正式比赛可能有不同的第三方工具限制。

| 类型 | 玩家需求 | 可见证据与助手输出 |
|---|---|---|
| 战术 FPS。《CS2》《VALORANT》 | 死亡之后难判断是站位、时机、准星还是沟通。只看 K/D 难以找到练习目标。 | 用户提供回放、回合时间和一到三张关键帧。输出可观察的失误、两种选择及一条下次练习目标，保留历史复盘。 [VALORANT 官方回放](https://playvalorant.com/en-us/news/dev/replays-everything-you-need-to-know/) · [CS2 游戏页](https://store.steampowered.com/app/730/) |
| 大逃杀。《Fortnite》 | 想知道转移路线、暴露时段或队伍失去人数优势的原因。 | 用赛后回放、地图和时间点重建移动路线。标记证据完整度，记录替代路线。 [Epic 回放文档](https://dev.epicgames.com/documentation/en-us/fortnite/replays-feature-in-fortnite-creative) |
| MOBA。《League of Legends》 | 想理解对线换血、经济差或目标开团时机。 | 输入回放或赛后表。对比任务时间线、装备、资源与视角，留下一个可练的局面。游戏版本及可回放范围需要记录。 [Riot 开发文档](https://developer.riotgames.com/docs/lol) |
| 格斗。《TEKKEN 8》《Street Fighter 6》 | 希望让某个难处理的招式可复现，并知道自己可以怎么应对。 | 保存招式的时间点或回放画面，记录所用角色、版本与对手动作。给训练模式复现步骤、候选应对和需要复核的帧数据。 [TEKKEN 8 官方页](https://en.bandainamcoent.eu/tekken/tekken-8) · [Street Fighter 6 游戏页](https://store.steampowered.com/app/1364780/) |
| 音游。《osu!》 | 不知道自己偏早、偏晚，还是在某个密度段掉准确率。 | 读取分数页、误差分布或合法回放。给节奏偏移和选图练习建议。UR 反映时序波动，和整体准确率分别看。 [osu! UR 文档](https://osu.ppy.sh/wiki/en/Gameplay/Unstable_rate) · [官方 API 文档](https://osu.ppy.sh/docs/) |
| 合作解谜。《Portal 2》《We Were Here Together》 | 希望得到一点提示，或者把双方听到的线索拼在一起。 | 玩家分别提供可见线索，输出分级提示。默认先指出要观察的物体，用户要求时再展开完整解法。 [Portal 2 游戏页](https://store.steampowered.com/app/620/) · [We Were Here Together 官方商店页](https://store.steampowered.com/app/865360/) |
| 视觉与操作辅助 | 字幕太小、菜单选项找不到、输入方式切换后不舒服。 | 根据用户指定的画面解释已有设置，并记住适用的字体、颜色、字幕及设备偏好。 [Xbox 无障碍选项](https://www.xbox.com/en-US/community/for-everyone/accessibility) · [Forza 功能实例](https://news.xbox.com/en-us/2021/11/04/gaming-for-everyone-the-accessibility-features-of-forza-horizon-5/) |

首批原型以截图问答、非对局训练和赛后记录为主。规则核查后再逐场景判断是否适合悬浮显示。分析用到的画面要能回到具体时间点和截图 ID，用户可以纠正助手机制判断或补更多前后帧。
