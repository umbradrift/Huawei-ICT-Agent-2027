# 多游戏 MOD 助手

从桌面游戏助手的「工具 → MOD 助手 · 批量安装」打开，也可在对话中输入 `/mod 帮我安装选中的两个模组`。Minecraft 使用[专用的 Prism / Fabric 实例流程](mod-agent.md)。两种入口沿用现有桌面环境，批量内核只依赖 Python 标准库。

## 快速操作

1. 选择游戏主程序所在目录。主程序名有歧义时从下拉框指定游戏，再选择目录。2077 请选择包含 `bin/x64` 的游戏根目录。已有 Vortex 或 MO2 接管的目录应在对应管理器中部署。
2. 选择多个本地 ZIP，直接预览时输入框可以留空。Thunderstore 包保留 `作者-项目-版本.zip` 文件名。也可勾选联网并输入多个项目，使用逗号分隔。固定版本可避开查询最新版的接口。
3. 点「安装预览」，或用自然语言点「AI 处理」。普通预览不消耗模型额度。预览显示每项文件变化、依赖和警告。更新或降级已有项目请明确选「更新预览」。同名外部文件、冲突前置及不支持的安装器会中止整个方案。
4. 核对游戏目录、文件清单与来源，退出游戏和管理器，点「确认应用当前方案」。此入口直接写入选定目录，与 Prism 的副本模式不同。第三方 MOD 可能运行代码，文件校验无法证明其安全性。安装框架还需单独确认。助手不会自动运行下载的代码。
5. 「检查文件」核对助手安装的文件和已知依赖。「修复缺失」只补回有缓存的缺失文件。运行时冲突、实际启用、服务器一致性和存档兼容性需要在游戏中确认。
6. 可按编号启用、停用、卸载受管项目。依赖仍被使用时会拒绝移除，重新启用会连带启用受管前置。「停用全部受管项」保留外部 MOD、配置及存档，不保证恢复到出厂状态。
7. 「历史方案」按序号恢复以前的受管组合。「上次回滚预览」仅撤销最近一次已应用变化，确认后才写入。回滚也是一笔可逆事务。若断电或程序退出，重选原目录后点「恢复中断」。有外部变化时停止强制覆盖。
8. 「导出组合」保存已启用的 Thunderstore 项目和精确版本，不含二进制、账号或路径。「导入组合」按清单生成增量预览，已有的其他项目不会自动移除。

## 已支持的固定规则

| 范围 | 可自动处理 | 仍需注意 |
| --- | --- | --- |
| BepInEx | 186 款客户端的进程名和 9 套目录规则。识别明确的插件、配置、补丁和专属目录，自动处理根目录 DLL 和 .mm.dll | 通过样本验证的是目录规则。未在 186 款游戏中运行。普通插件不能替换核心。游戏选择不证明包兼容。 |
| Thunderstore | 用户指定项目、链接、固定版本、普通插件更新、递归前置、去重、共享前置保护、组合分享 | 版本号冲突会暂停。项目 API 不可达时请使用固定版本或本地 ZIP。已有外部框架只检测存在，具体版本需另核实。 |
| 加载器 | 致命公司与英灵神殿可分别识别下方实测的 Windows 框架包 | 只自动处理已记录 SHA-256 的两个样本，其他版本和其他游戏先安装对应加载器。不会擅自替换已有加载器。 |
| 星露谷物语 | 从嵌套文件夹提取多个 SMAPI 模组，识别 UniqueID、ContentPackFor、必需依赖和版本下限，保留用户配置 | 请先安装 SMAPI。未支持 XNB 替换。仅核查标准 JSON 清单。 |
| 环世界 | 标准 About/About.xml、必需依赖、互斥和排序提示 | 需在游戏里启用，核对 DLC 及加载顺序。未直接修改游戏的激活列表。 |
| 赛博朋克 2077 | 传统 .archive、.xl、.reds、.tweak 和 .yaml 资源按目录分派 | 已知结构之外、REDmod 和需专用框架的复杂包转人工确认。 |
| 上古卷轴 V 特别版 | 受支持的普通 Data 资源与插件，可导出供 MO2 / Vortex 导入的 ZIP | FOMOD 分支、插件激活和 LOOT 排序留给管理器。不要同时使用两个工具管理同一批文件。 |
| Nexus 与 Steam | 校验并打开项目链接；Nexus 可选读取主文件编号和版本 | 由用户在平台完成授权下载、订阅或启用。没有绕过平台限制，也不会自动订阅。 |

通用入口接受 ZIP，不解压任意 7z、RAR、安装程序或脚本。每批 1–64 个输入，依赖图最多 80 个在线项目。单包至多 128 MiB、5000 项，分配的解压内容合计至多 384 MiB。拒绝越界路径、重名、链接、设备名和已存在的未知文件。仅处理受管文件，可能保留空目录和用户配置。配置有外部改动时优先保留，必要时回滚会要求人工核对。

## AI 调用与边界

在用户已选目录和本轮包的前提下，宿主创建 `Batch` 和 `Tools`。本地包按编号引用，模型不提供文件系统路径。一次工具调用可以规划整个批次。例如使用已预先选择的项目：

```json
{"tool":"install_mods","packages":["notnotnotswipez-MoreCompany-1.8.1","Sligili-More_Emotes-1.3.3"],"archives":[]}
```

- 本地操作包括 install_mods、update_mods、update_all、enable_mods、disable_mods、uninstall_mods、restore_vanilla、check、repair_missing。search、ask 用于找候选和澄清。只有桌面宿主能提交方案、回滚、恢复、打开外部页面。
- AI 入口默认最多六轮，沿用 ICT_CHAT 或 ICT_VISION。允许联网并配置 ICT_BRAVE_SEARCH_KEY 后，可在 Thunderstore 当前游戏社区内检索。搜索批次先独立审核，失败时不交出原文。只接受用户指定或通过审核的候选。若有 ICT_NEXUS_API_KEY，仅在用户确认查询 Nexus 项目时发往官方 API。不要把任何密钥写入仓库、模型输入或配置示例。
- 「适配陌生游戏」请求游戏公开名称、用户选定的程序和样本 ZIP。隔离的研究请求只能在已有资源目录、PAK、BepInEx 插件三类规则和放弃之间选择。程序检查目录和样本布局，用户确认后保存在本机，再次选择该目录可复用。此处使用受限声明式规则，无法执行模型生成的任意代码。没有找到依据时保持只读。
- 本机图库旁的 mod-deployments 按目录分别保存 ledger.sqlite3、SHA-256 内容缓存和用户确认过的规则。记录包含计划前后状态、文件清单及版本。移动目录或删除缓存会影响回滚。普通包内容指纹用于本机一致性校验，不能代替作者签名。

## 测试与数据来源

```sh
python -m unittest discover -s tests -p test_mod_quick.py
python scripts/check-mod-downloads.py
```

第二条为可选联网试验，使用临时占位主程序，下载五个真实历史版本包，不执行这些包。第一次指定 MoreCompany 1.8.1 和 More Emotes 1.3.3，应得到共享的 BepInExPack 5.4.2100 和 Runtime Netcode Patcher 0.2.5，部署 26 个文件。另一组 BepInExPack Valheim 5.4.2202 部署 22 个 Windows 相关文件。分别校验和回滚，重复预览复用已缓存文件。历史版本用于复现实验，不能作为当前游戏版本推荐。

规则快照来自 [r2modmanPlus ecosystem.json](https://github.com/ebkr/r2modmanPlus/blob/7dfef0239e192edd84dc1ee834e5c33bc6e2d29b/src/assets/data/ecosystem.json)，保留[MIT 许可声明](r2modman-license.md)。更新规则时可在仓库根目录运行 `python scripts/import-r2-rules.py /path/to/ecosystem.json`，核对变更、来源版本与测试结果。只导入可见的 BepInEx 游戏客户端，排除服务器和其他加载器。

参考 [Thunderstore 清单](https://wiki.thunderstore.io/mods/creating-a-package)、[r2modman 文件结构](https://github.com/ebkr/r2modmanPlus/wiki/Structuring-your-Thunderstore-package)、[星露谷物语模组说明](https://stardewvalleywiki.com/Modding:Player_Guide/Getting_Started)、[环世界清单](https://rimworldwiki.com/wiki/Modding_Tutorials/About.xml)、[赛博朋克目录](https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-users/users-modding-cyberpunk-2077)、[LOOT 排序](https://loot.github.io/docs/help/Introduction-To-Load-Orders)。
