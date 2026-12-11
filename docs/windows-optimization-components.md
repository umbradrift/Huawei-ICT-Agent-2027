# Windows 性能组件下载清单

采集日期 2026-12-11 UTC。组件按游戏性能分支使用场景选取，GitHub 星数为本次查询时的快照。微软 Sysinternals 与厂商分发组件按用途列入。

下载 20 个组件和一份 Mem Reduct 官方校验文件。Portable、CLI 或 x64 包优先，综合工具保留发布者提供的安装程序或脚本。PresentMon CLI 与现有分支固定的 2.6.1 版本及 SHA-256 一致。CompactGUI 取发布方的 3.8.0 正式版。本轮完成下载、文件格式和可得校验值的核对，Windows 运行、安装和性能结果待验证。

## 下载包

| 文件 | 内容 | 大小 |
| --- | --- | ---: |
| `windows-optimization-components.zip` | 诊断与专项优化 | 80.7 MB |
| `windows-optimizer-reference.zip` | WinUtil、Win11Debloat、Optimizer、PCL 社区版 | 13.5 MB |
| `Winhance-v26.12.09.zip` | Winhance 安装程序 | 87.1 MB |
| `CapFrameX-1.9.2-portable.zip` | CapFrameX 官方便携包 | 76.4 MB |

## 组件、版本与来源

| 组件 | 用途 | 已下载版本 | GitHub 星数 | 来源 |
| --- | --- | --- | ---: | --- |
| WinUtil | 综合系统设置、维护与安装参考 | 26.11.13 | 67,520 | [发行方页面](https://github.com/ChrisTitusTech/winutil/releases/tag/26.11.13) |
| Win11Debloat | Windows 11 精简参考 | 2026.12.09 | 65,210 | [发行方页面](https://github.com/Raphire/Win11Debloat/releases/tag/2026.12.09) |
| Optimizer | 系统设置与启动项参考 | 17.2 | 18,597 | [发行方页面](https://github.com/hellzerg/optimizer/releases/tag/17.2) |
| System Informer | 进程和资源观察 | v4.0.26241.138 | 16,712 | [发行方页面](https://github.com/winsiderss/systeminformer/releases/tag/v4.0.26241.138) |
| Winhance | 综合优化与设置参考 | v26.12.09 | 15,610 | [发行方页面](https://github.com/memstechtips/Winhance/releases/tag/v26.12.09) |
| Mem Reduct | 内存工作集与缓存实验 | v.3.5.2 | 11,538 | [发行方页面](https://github.com/henrypp/memreduct/releases/tag/v.3.5.2) |
| CompactGUI | 文件压缩专项 | v3.8.0 | 9,627 | [发行方页面](https://github.com/IridiumIO/CompactGUI/releases/tag/v3.8.0) |
| LibreHardwareMonitor | 温度、功耗与负载采样 | v0.9.6 | 9,603 | [发行方页面](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/tag/v0.9.6) |
| BleachBit | 磁盘清理专项 | v6.0.6 | 7,744 | [发行方页面](https://github.com/bleachbit/bleachbit/releases/tag/v6.0.6) |
| PCL 社区版 | 启动器参考，当前版本已移除内存优化 | v2.15.1 | 5,269 | [发行方页面](https://github.com/PCL-Community/PCL-CE/releases/tag/v2.15.1) |
| WinDirStat | 磁盘空间定位 | release/v2.9.3 | 4,766 | [发行方页面](https://github.com/windirstat/windirstat/releases/tag/release/v2.9.3) |
| CrystalDiskInfo | 磁盘健康读取 | 9.9.5 | 3,557 | [发行方页面](https://crystalmark.info/en/download/) |
| PresentMon CLI | 现有性能分支的帧时间采集 | v2.6.1 | 2,744 | [发行方页面](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1) |
| CapFrameX | 游戏帧时间的图形化对照 | v1.9.2 | 1,439 | [发行方页面](https://github.com/CXWorld/CapFrameX/releases/tag/v1.9.2) |
| Autoruns | 启动项盘点 | 14.31 | — | [发行方页面](https://learn.microsoft.com/sysinternals/downloads/autoruns) |
| Disk Usage | 目录占用统计 | 1.64 | — | [发行方页面](https://learn.microsoft.com/sysinternals/downloads/du) |
| Intelligent Standby List Cleaner | Standby 列表管理实验 | 1.0.4.8 | — | [发行方页面](https://www.wagnardsoft.com/content/Download-Intelligent-standby-list-cleaner-ISLC-1048) |
| Process Explorer | 进程与资源诊断 | 17.22 | — | [发行方页面](https://learn.microsoft.com/sysinternals/downloads/process-explorer) |
| Process Monitor | 文件与进程事件观察 | 4.2 | — | [发行方页面](https://learn.microsoft.com/sysinternals/downloads/procmon) |
| RAMMap | 物理内存组成和工作集观察 | 1.64 | — | [发行方页面](https://learn.microsoft.com/sysinternals/downloads/rammap) |

PCL2 原版作者官网将下载指向爱发电发布帖。本次未取得可校验的原版安装包，已取得 PCL 社区版 x64。WPR、Storage Sense、powercfg 和 DISM 留给 Windows 宿主接入。 [PCL 作者官网](https://meloong.com/pcl) · [微软 WPR 文档](https://learn.microsoft.com/windows-hardware/test/wpt/windows-performance-recorder)

已下载的 PCL 社区版 v2.15.1 已移除内存优化，只留作启动器参考。独立提取可参考仍含此功能的 v2.14.6 源码。 [移除记录](https://github.com/PCL-Community/PCL-CE/pull/3067) · [提取可行性](windows-optimization-research.md#pcl2-百宝箱内存优化)

## 文件校验与复现

每个归档的 ZIP 校验通过。表中 SHA-256 由下载字节计算。发行页有 SHA-256 的组件与发行方值比对，Mem Reduct 使用发行页附带的校验文件，ISLC 安装包与 WinGet 清单 SHA-256 一致。其余文件记录本地值，供后续定位同一份下载。归档内的原始发布文件可用下列入口重新取得。

| 文件 | SHA-256 | 校验依据 | 下载 |
| --- | --- | --- | --- |
| `winutil.ps1` | `e9d05a59d564b4fbb61fcfa1a594504a0f81e8d27c787119e72a99b57ddbe66d` | 发行页资产 SHA-256 | [原始文件](https://github.com/ChrisTitusTech/winutil/releases/download/26.11.13/winutil.ps1) |
| `Win11Debloat.zip` | `6bf14f2dbb1a243ced370064f99a7f5505a5b31f05c7e9903611e475d0e2ed45` | 发行页资产 SHA-256 | [原始文件](https://github.com/Raphire/Win11Debloat/releases/download/2026.12.09/Win11Debloat.zip) |
| `Optimizer-17.2.exe` | `83ebcbb82f719cc9b8ac66eccd33a0f56ca44a59275d9269b1500f52dbf0c924` | 发行页资产 SHA-256 | [原始文件](https://github.com/hellzerg/optimizer/releases/download/17.2/Optimizer-17.2.exe) |
| `Winhance.Installer.exe` | `4ae09c90cb7c886cba057c2e64b0af90ed9118fc8c7d3953ff5a4916bc0c4053` | 发行页资产 SHA-256 | [原始文件](https://github.com/memstechtips/Winhance/releases/download/v26.12.09/Winhance.Installer.exe) |
| `memreduct-3.5.2-bin.7z` | `ec41ca15ff623f53850d9ee01986d3f8ff457ec93457a6ceeb993b7164023d15` | 发布方附带校验文件 | [原始文件](https://github.com/henrypp/memreduct/releases/download/v.3.5.2/memreduct-3.5.2-bin.7z) |
| `memreduct-3.5.2.sha256` | `02e3f01be0a340103ee8401f9d8c89b37c47e80c90a1c526b24b8f9ebfed93dc` | 本地 SHA-256 | [原始文件](https://github.com/henrypp/memreduct/releases/download/v.3.5.2/memreduct-3.5.2.sha256) |
| `LibreHardwareMonitor.zip` | `086d9f1b5a99e643edc2cfaaac16051685b551e4c5ac0b32a57c58c0e529c001` | 发行页资产 SHA-256 | [原始文件](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/download/v0.9.6/LibreHardwareMonitor.zip) |
| `PresentMon-2.6.1-x64.exe` | `809c339627136cb618b1c702a330045614d90bed42a9a4c74f0d817d8142845a` | 发行页资产 SHA-256 | [原始文件](https://github.com/GameTechDev/PresentMon/releases/download/v2.6.1/PresentMon-2.6.1-x64.exe) |
| `release_1.9.2_portable.zip` | `0c3374d382abb359439f8898bdaaa1c4e6a7cc0fdd936022c0ead0ca213bda08` | 发行页资产 SHA-256 | [原始文件](https://github.com/CXWorld/CapFrameX/releases/download/v1.9.2/release_1.9.2_portable.zip) |
| `WinDirStat.zip` | `c980fee14389eb3a160415b0a07361900f3630f232501884863fec40f369a4a4` | 发行页资产 SHA-256 | [原始文件](https://github.com/windirstat/windirstat/releases/download/release/v2.9.3/WinDirStat.zip) |
| `BleachBit-6.0.6-portable.zip` | `285a53c01f95cf859250c1b612f27c2ff1247c5af53eb8e8c6744b374f1ed19e` | 发行页资产 SHA-256 | [原始文件](https://github.com/bleachbit/bleachbit/releases/download/v6.0.6/BleachBit-6.0.6-portable.zip) |
| `CompactGUI-3.8.0.exe` | `f21963a68c25b72d59a8431af2e0e98b4a701e87c4f4a47ec4363238d7d384d2` | 本地 SHA-256 | [原始文件](https://github.com/IridiumIO/CompactGUI/releases/download/v3.8.0/CompactGUI.exe) |
| `systeminformer-4.0.26241.138-bin.zip` | `3e12cc4f1ffa1cc34ab9202a9dfe410724cb8b68aaf2efa43c01d3705b27219e` | 发行页资产 SHA-256 | [原始文件](https://github.com/winsiderss/systeminformer/releases/download/v4.0.26241.138/systeminformer-4.0.26241.138-bin.zip) |
| `PCL2_CE_Release_x64.exe` | `168bd8369d5ed4e5478942677562913330ef1d30a5193870af910bd18198050c` | 发行页资产 SHA-256 | [原始文件](https://github.com/PCL-Community/PCL-CE/releases/download/v2.15.1/PCL2_CE_Release_x64.exe) |
| `Autoruns.zip` | `986a89d58b44018deac4ea960575dc3a2b895b790e2c181219748898543455ad` | 本地 SHA-256 | [原始文件](https://download.sysinternals.com/files/Autoruns.zip) |
| `RAMMap.zip` | `ff0f3dbb5132fcbe55290e9114b4712d5796a2baf05fb77005d72a5a6f7240f2` | 本地 SHA-256 | [原始文件](https://download.sysinternals.com/files/RAMMap.zip) |
| `ProcessMonitor.zip` | `f4156a80f127f65d40decdcedc7c50720f7bdbc9f81dce34e3a2f8d9737b561f` | 本地 SHA-256 | [原始文件](https://download.sysinternals.com/files/ProcessMonitor.zip) |
| `ProcessExplorer.zip` | `6de3a2e79344720eadb5751817d5eaa35b8fdd5541fbc25e08f21f69e3884a22` | 本地 SHA-256 | [原始文件](https://download.sysinternals.com/files/ProcessExplorer.zip) |
| `DU.zip` | `5c4f6578075554ede19f9f72bac03ec09885bd4686640f1fcf70870f045e63e9` | 本地 SHA-256 | [原始文件](https://download.sysinternals.com/files/DU.zip) |
| `CrystalDiskInfo9_9_5.zip` | `1a4cb60b54f721acd878046fd248e911718662450ec843c717d2608a7b5ce4d7` | 本地 SHA-256 | [原始文件](https://downloads.sourceforge.net/project/crystaldiskinfo/9.9.5/CrystalDiskInfo9_9_5.zip) |
| `ISLC-1.0.4.8.exe` | `6292d1c55f671aef93c4e8e2df554753e7457b361771844fe92a812801956e3c` | WinGet 清单 | [原始文件](https://download.wagnardsoft.com/ISLC/ISLC%20v1.0.4.8_setup.exe) |
