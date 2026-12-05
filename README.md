# 直播监控工作台 · Codex Skill

**简体中文** | [English](README.en.md)

**署名：张怀森｜大冰的小屋**

源自作者对直播采集工作流的持续迭代与优化。

在 Mac 上监控指定的抖音、快手直播账号：检测开播后自动录像，并采集页面可见评论与指标。包含可安装的 Codex Skill 和完整本地工作台源码，无需部署云端服务器。

[下载发布包](https://github.com/Hansen/live-monitor-workbench-DBDXW/releases/latest) · [自动测试](https://github.com/Hansen/live-monitor-workbench-DBDXW/actions/workflows/test.yml) · [反馈问题](https://github.com/Hansen/live-monitor-workbench-DBDXW/issues)

> 当前支持 **macOS**。工作台主界面和使用说明均可切换简体中文 / English，并记住当前浏览器的选择。平台登录、验证码和限流可能阻止采集；不保证绝对不漏录或获取全部评论。

## 使用文档与新手引导

每份文档页首都有中英文切换入口，并保留署名“张怀森｜大冰的小屋”。

| 想了解什么 | 文档 |
| --- | --- |
| 第一次安装、添加账号、验收第一场录像 | [新手引导](references/getting-started.md) |
| 状态含义、启停、评论、素材、设置与 API | [日常操作](references/operations.md) |
| 登录、限流、无评论或录像异常 | [故障排查](references/troubleshooting.md) |
| 保护历史数据、迁移、升级或卸载 | [备份与升级](references/backup-upgrade.md) |
| 实现细节与测试边界 | [维护说明](references/architecture.md) |

工作台右上角“语言 / Language”可切换简体中文 / English；主界面与本地“使用说明”共用语言偏好，刷新或重新打开后仍保留。同一来源的已打开页面会同步切换。账号名、评论、备注和平台原始诊断保持原文；切换不会改变监控、录制或未保存的表单内容。清除网站数据、使用另一浏览器或更换访问地址后需重新选择。首次使用建议按“新手引导”完成一场真实直播的验收。

## 能做什么

| 功能 | 使用方式与行为 |
| --- | --- |
| 账号监控 | 手动添加抖音直播间或快手主页 / 直播间链接，支持暂停、恢复和删除监控。首次安装没有预置账号。 |
| 自动录像 | 开启自动录制后，成功检测到开播就通过 FFmpeg 录制；按账号、日期和场次保存，自动分段。 |
| 评论与指标 | 读取直播页面可见评论、在线人数、点赞等可获取指标，记录更新时间；无法获取的数值保持空白。 |
| 评论定位 | 评论关联录制时间点，可搜索、导出 CSV，并在已有录像中定位回放、校准时间偏差。 |
| 素材管理 | 搜索、按日期筛选、收藏、备注、标记、分段回放、下载和删除整场录像。 |
| 异常恢复 | 后台守护恢复异常退出的服务；录像停止写入后重试；抖音录制期间评论窗口关闭后通常约 5～7 秒重开。 |
| 本地控制 | 显示检测、评论连接、数据更新时间和视频写入状态；可设置保存目录、磁盘保留空间和登录后启动。 |

快手使用专用浏览器会话检测。明确安全验证拦截时停止自动请求和重开窗口，交由用户手动处理；限流使用退避重试。Chrome 显式启用沙箱。

## 安装前准备

需要：

- 一台 Mac；Windows 暂未支持，Linux 只用于部分自动测试。
- Python **3.11 或更高版本**。下文命令以 `python3.11` 为例，其他已安装的兼容版本可替换。
- [Google Chrome](https://www.google.com/chrome/)，安装到 `/Applications/Google Chrome.app`。
- FFmpeg，包含 `ffmpeg` 和 `ffprobe`，两者须可从终端运行。
- Git，用于下载仓库；Codex，用于加载和调用 Skill。也可以直接使用本地工作台，不调用 Skill。
- 网络连接及足够的录像存储空间。首次安装会下载 Python 依赖和 Node.js。

如果已经安装 [Homebrew](https://brew.sh/)，可以运行：

```sh
brew install python@3.11 ffmpeg git
```

安装后，在“终端”中逐条运行：

```sh
python3.11 --version
ffmpeg -version
ffprobe -version
git --version
```

应分别看到版本信息。若出现 `command not found`，先完成对应工具的安装及 PATH 配置，再继续。

## 第一步：安装 Skill

在终端运行：

```sh
mkdir -p "$HOME/.codex/skills"
git clone https://github.com/Hansen/live-monitor-workbench-DBDXW.git "$HOME/.codex/skills/live-monitor-workbench"
```

完成后，下面这个文件应存在：

```text
~/.codex/skills/live-monitor-workbench/SKILL.md
```

如果你自定义了 `CODEX_HOME`，请改用该目录下的 `skills/live-monitor-workbench`。如果目标目录已经存在，先确认是否安装过本 Skill，不要覆盖它。

**不用 Git 的方式：**从[发布页](https://github.com/Hansen/live-monitor-workbench-DBDXW/releases/latest)下载 ZIP，解压后把 `live-monitor-workbench` 文件夹放进 `~/.codex/skills/`。不要多套一层同名目录。`.skill` 与发布 ZIP 的内容相同；Codex 可使用上述解压安装方式，不要求系统能直接打开 `.skill` 扩展名。

## 第二步：安装工作台

Skill 是给助手的操作说明，工作台是运行录像和数据采集的本地程序。它们使用两个不同的目录：

| 目录 | 用途 |
| --- | --- |
| `~/.codex/skills/live-monitor-workbench/` | Skill 和干净的源码，适合更新。 |
| `~/Applications/LiveMonitorWorkbench/` | 实际运行目录，保存依赖、登录会话、账号数据库和录像。 |

可以打开新的 Codex 对话，输入下面这句话，让助手按 Skill 安装：

```text
使用 $live-monitor-workbench 帮我安装直播监控工作台。先检查是否已有运行实例，安装完成后告诉我如何添加账号。
```

也可以自己在终端运行：

```sh
cd "$HOME/.codex/skills/live-monitor-workbench"
python3.11 scripts/install.py --target "$HOME/Applications/LiveMonitorWorkbench"
python3.11 scripts/doctor.py --target "$HOME/Applications/LiveMonitorWorkbench"
```

安装器会复制工作台源码，创建独立 Python 环境，安装固定版本的依赖和 Node.js。**不会自动启动服务或添加账号。**看到“安装完成”后，再运行下一步。

`doctor.py` 输出本地依赖检查结果。服务尚未启动时，`service_healthy: false` 是正常的；它也不代表平台登录、录像或评论已经可用。

目标目录非空时安装器会拒绝覆盖。安装失败后先保留该目录检查错误；若要重试，选择另一个空目录，不要直接删除可能已有录像或会话的目录。完整首次联网安装仍需在用户自己的环境中验证。

## 第三步：启动并添加账号

启动工作台：

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/启动工作台.command"
```

浏览器应打开 **[http://localhost:8765/](http://localhost:8765/)**，显示“直播监控工作台”。初始账号列表为空。

1. 点击 **“添加监控”**，输入账号备注和该账号的主页 / 直播间链接。
2. 点击 **“添加并启用监控”**。账号会出现在监控列表中。
3. 在 **“监控账号”** 页确认该账号的 **“自动录制”** 为 **“已开启”**。
4. 查看 **“最近检测”** 和错误提示。成功检测返回“未开播”时，工作台会等待下一轮检测；检测到开播后自动启动录像和评论采集窗口。

支持的链接形式如下；尖括号里的内容应换成你实际的账号或房间 ID，不要原样粘贴：

```text
https://live.douyin.com/<房间号>
https://www.douyin.com/jingxuan/search/...?live_web_rid=<房间号>
https://www.kuaishou.com/profile/<账号ID>
https://live.kuaishou.com/u/<账号ID>
```

需要登录时，点击账号的 **“打开采集浏览器”**，在专用 Chrome 窗口中手动登录。该窗口与平时使用的 Chrome 使用不同的资料目录；不需要复制日常 Chrome 的 Cookie。

## 日常使用

| 想做什么 | 在哪里操作 / 会发生什么 |
| --- | --- |
| 确认录像正在保存 | 查看账号的“视频最后写入”和“正在写入”状态；仅显示“直播中”不代表已经写入文件。 |
| 确认收到评论 | 查看“最近评论入库”；“后台已连接 / 窗口已连接”只代表连接心跳。 |
| 暂停一个账号 | 点击“暂停监控”。停止该账号录像与采集窗口，之后不会自动重开；其他账号继续。 |
| 恢复一个账号 | 点击“恢复监控”，重新安排检测。检测到开播且自动录制已开启时开始录像。 |
| 手动再检测 | 已启用的账号可点“检测”；这会继续正常监控，不是“暂停状态下仅查一次”。 |
| 查录像 | 进入“录制素材”，搜索或筛选，回放 / 下载分段，添加收藏、备注或关键时刻标记。 |
| 查评论 | 进入“评论时间轴”，搜索或导出 CSV；已关联录像的评论可以定位回放。 |
| 删除账号 | 点击“删除监控”，停止监控并保留历史素材。 |
| 删除录像 | 在“录制素材”点“删除素材”，核对账号、时间和分段数再确认。该场文件永久删除，录制中的场次不能删除。 |
| 调整存储 | 进入“采集设置”，设置新录像保存目录、分段时长和磁盘保留空间。已有录像保留原路径。 |

**关闭工作台网页不会停止后台采集。**电脑需要持续开机联网；合盖、手动休眠或关机可能造成缺口。默认每 60 秒检测一次，可在设置中调整；抖音至少 30 秒，快手至少 60 秒。

抖音录制期间评论窗口退出后会尝试恢复，视频录制继续。正在启动的页面有 120 秒加载宽限；未开播且没有录像任务时，关闭评论窗口不会自动重开。窗口关闭期间的评论不保证补回。

### 停止整个工作台

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/停止工作台.command"
```

停止操作可能需要一点时间。再次启动前等待服务和窗口退出，避免连续点击。也可以在 Finder 打开运行目录，双击里面的启动 / 停止 `.command` 文件。桌面入口和可选的登录启动见[运行说明](references/operations.md)。

## 常见问题

| 现象 | 怎么处理 |
| --- | --- |
| 找不到 Skill | 确认 `SKILL.md` 直接位于 `~/.codex/skills/live-monitor-workbench/`，再打开新的 Codex 对话。 |
| 安装提示目录非空 | 可能已安装，沿用原目录；新安装请选择空目录，不覆盖运行数据。 |
| 页面打不开，或看到另一个工作台 | 8765 默认只支持一个实例。确认原有服务的位置及状态，不要同时启动多个副本。 |
| 评论一直没有数据 | 先确认正在直播、采集窗口能正常显示评论及必要登录已完成；连接心跳不证明评论已入库。 |
| 快手要求滑块或安全验证 | 暂停账号，在专用采集窗口中手动处理；不要反复刷新、重开或切换无窗口模式。验证通过后再恢复并检查最新检测结果。 |
| 提示请求过快 / 风控 | 保持暂停并停止反复尝试。是否解除限制由平台决定；Skill 不能保证解决限流或补回缺失录像。 |
| 想升级 Skill | 更新技能目录前先检查本地改动；更新 Skill 不会自动升级已复制到运行目录的程序。工作台升级需先检查录制、备份数据，再单独处理。 |

## 本地数据与隐私

运行目录中的主要文件：

```text
LiveMonitorWorkbench/
├── .venv/                       Python 环境
├── data/workbench.sqlite3       账号、素材、评论、指标和设置
├── data/profiles/               专用浏览器资料与登录状态
├── data/browser_sessions/       本地会话同步文件
├── data/browser_probes/         快手检测的本地请求 / 回复
└── recordings/                  默认录像目录（可在设置中更改）
```

仓库和发布包没有预置真实账号、Cookie、浏览器资料、录像或历史截图。运行后产生的数据属于你的本地资料，**不要上传运行目录**。`.gitignore` 是辅助保护，不能替代上传前的文件核对。

平台请求直接访问抖音或快手，本项目不提供云端代采集服务。评论采集来自页面可见 DOM，快速滚动、重绘、网络及页面变化都可能漏采或重复。评论定位基于本机接收时间，可能需要校准。仅采集你有权使用的内容。

## 开发与验证

以下命令以完成工作台安装、使用默认目录为前提：

```sh
cd "$HOME/.codex/skills/live-monitor-workbench"
"$HOME/Applications/LiveMonitorWorkbench/.venv/bin/python" scripts/validate_release.py
cd assets/workbench
PYTHONDONTWRITEBYTECODE=1 "$HOME/Applications/LiveMonitorWorkbench/.venv/bin/python" -m unittest discover -s tests -v
```

测试使用临时数据库、模拟平台响应和本地视频，覆盖 49 项行为（含语言偏好和用户内容保护），包括 FFmpeg 写入、评论去重和定位、抖音窗口恢复、暂停保护和服务恢复；不会访问真实直播平台。GitHub Actions 执行发布检查及这些测试，可在[测试页](https://github.com/Hansen/live-monitor-workbench-DBDXW/actions/workflows/test.yml)查看最新结果。通过测试不代表当前账号已通过平台验证。

修改仓库文件后需更新 `MANIFEST.json` 的 SHA-256 清单，才能通过发布检查。实现细节见[维护说明](references/architecture.md)，操作细节见[运行说明](references/operations.md)。

## 许可与反馈

第三方依赖、Chrome、FFmpeg 和 Node.js 由安装器或用户另行安装，各自遵循其许可。本项目目前尚未选择开源 LICENSE；公开可见不等于已经授予任意再分发许可。

遇到问题请在 [Issues](https://github.com/Hansen/live-monitor-workbench-DBDXW/issues) 提供 macOS 版本、安装阶段和脱敏错误信息。不要提交 Cookie、验证码、登录二维码、含签名的视频流地址或完整账号数据库。
