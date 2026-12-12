# 软件安装与管理

在 Windows 桌面启动 [桌面助手](desktop-workflows.md)，选择「工具 → 软件安装与管理」。也可以在对话中输入「帮我安装 7-Zip」或用 `/software` 打开。对话只带入问题，打开窗口不会自动扫描、联网或安装。

## 使用方法

1. **核对已装软件**。点击「扫描本机软件」，按名称、用途或发布者筛选。双击可查看本机登记目录和日期。第一次扫描建立基线，下次扫描在「变更记录」中显示新出现、不再列出和版本变化。「同类和新增」帮助排查用途重复或同一期间新增的软件，同期出现无法证明捆绑安装。
2. **查找软件**。在「WinGet 软件包」输入公开软件名，或从本机清单选中一项按名称查询。核对精确 ID 和发布者。同名、不同渠道或不同版本可能属于不同产品。查看版本后可在新安装时填入指定版本，留空使用源中当前版本。旧版可能缺少修复。
3. **更新或卸载**。「检查可用更新」列出可识别的软件包，逐项预览。卸载也可以从搜索结果发起，程序另查已安装的精确 ID 和版本。操作前先退出应用，备份重要配置、插件和数据。助手没有自动回滚、配置迁移或批量强制更新功能。
4. **确认**。预览显示操作、包名、ID、当前版本和目标。安装及更新附上软件源详情。点取消或关闭预览不会启动安装程序。确认后将重新查询，信息变化要重新预览。安装过程请在系统窗口核对发布者、许可、附加软件和权限提示，可自行取消。完成后查看复查结果，重新扫描本机软件，更新清单与变更记录。
5. **查看目录线索**。有完整清单后，打开[磁盘空间助手](disk-space.md)扫描授权范围。已有的应用和游戏目录线索会标明清单时间、登记目录或名称关联。未匹配项也可能是存档、配置或便携软件，助手不会因此新增清理对象。

## AI 权限

点击「请 AI 帮忙」并授权才发送问题。本机页至多附带已选 10 项的名称、版本、发布者和用途。软件包页至多附带前 20 条公开候选。模型可再按一个公开软件名搜索一次，最多读取 20 条结果。不要在问题中粘贴密钥、私有路径或其他隐私。

模型可以解释或选择一条候选请求预览。首次风险审查可拒绝并附建议，原模型收到拒绝后只能回答。允许预览后仍需用户确认具体软件和版本。模型不能传入程序路径、命令行参数或执行确认。直接使用软件包页不需要模型。

## 数据与适用范围

- 本机 SQLite 文件 `software.sqlite3` 位于桌面助手数据目录，包含最近两次完整非空清单（含路径）、最多 2000 条变更与操作摘要，界面显示最近 200 条。不会保存 WinGet 完整输出。注册表条目不等同于可运行程序。便携软件、商店应用和部分用户的安装可能缺失。大小由安装程序估算，登记日期可能是维护日期，重新安装可能改变登记标识。
- 只读 Windows 当前用户及计算机 32/64 位卸载登记项。不会直接执行注册表卸载字符串。WinGet 通过固定的 WindowsApps 别名调用，核对默认 winget 源的名称、地址、类型和标识。仅按精确 ID 和版本发起交互式操作。程序不主动提权，不自动接受协议，不跳过校验。安装程序仍可能修改系统、下载依赖或要求重启。
- 驱动、安全软件和共享组件使用名称及 ID 关键词拦截，可能漏识别或误报。WinGet 表格解析只支持能完整识别的 ID 和数字版本（可带 v 前缀）。不支持的语言格式、截断行、同 ID 多实例、源变更或缺少 WinGet 时可能无法操作。请使用「系统应用设置」核对，或先检查 Windows 应用安装程序和源协议。退出码为零后仍查版本，卸载后只报告该 ID 是否仍列出，不保证磁盘没有残留。

## 验收

Linux 运行 `python -m unittest discover -s tests -p test_software.py -v`，模拟 WinGet 和模型，使用临时 SQLite。Windows 实机待验收。建议在可恢复的测试环境先核对本机清单，搜索一个已知包并取消预览，再逐项验证安装、更新、卸载与重扫结果，记录 WinGet 版本、显示语言及系统弹窗。在线模型和拒绝后的交互也需联调。

## 微软接口资料

[卸载项字段](https://learn.microsoft.com/en-us/windows/win32/msi/uninstall-registry-key) · [软件源](https://learn.microsoft.com/en-us/windows/package-manager/winget/source) · [搜索](https://learn.microsoft.com/en-us/windows/package-manager/winget/search) · [查看详情](https://learn.microsoft.com/en-us/windows/package-manager/winget/show) · [清单](https://learn.microsoft.com/en-us/windows/package-manager/winget/list) · [安装](https://learn.microsoft.com/en-us/windows/package-manager/winget/install) · [升级](https://learn.microsoft.com/en-us/windows/package-manager/winget/upgrade) · [卸载](https://learn.microsoft.com/en-us/windows/package-manager/winget/uninstall) · [返回码](https://github.com/microsoft/winget-cli/blob/master/doc/windows/package-manager/winget/returnCodes.md)
