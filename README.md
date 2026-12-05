# 直播监控工作台 · Codex Skill

在 macOS 本机管理指定抖音 / 快手账号的开播检测、自动分段录像、页面可见评论、指标与素材归档。包含 Codex 技能说明及完整工作台源码，无需云端服务器。

支持添加、暂停、恢复和删除监控；搜索、收藏、备注和删除录像；评论定位与 CSV 导出；录制中断重试、服务守护、磁盘保护，以及抖音评论窗口退出后的自动恢复。Chrome 显式启用沙箱。

## 安装为 Skill

把本仓库整个文件夹放入 `~/.codex/skills/live-monitor-workbench/`，确保 `SKILL.md` 直接位于该目录下。也可下载 ZIP 后解压到这个位置。打开新的 Codex 对话，输入：

> 使用 $live-monitor-workbench 帮我安装直播监控工作台。

`.skill` 文件与 ZIP 包内容相同，适用于支持该扩展名的导入工具；直接解压安装适用于 Codex。不同 AI 工具对技能目录和导入格式的要求可能不同。

## 安装工作台

需要 macOS、Python 3.11+、Google Chrome 和 FFmpeg（含 ffprobe）。如已安装 Homebrew，可自行运行 `brew install python@3.11 ffmpeg`；Chrome 使用官方下载版本。首次安装依赖和 Node.js 需要网络。

在仓库目录运行：

```sh
python3.11 scripts/install.py --target "$HOME/Applications/LiveMonitorWorkbench"
python3.11 scripts/doctor.py --target "$HOME/Applications/LiveMonitorWorkbench"
```

安装脚本只创建新的运行目录并安装依赖，不自动启动服务。目标目录非空时拒绝覆盖；若安装中断，先检查该目录再另选空目录重试。`--prepare-only` 只复制源码，供离线检查，不安装依赖。

安装后运行：

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/启动工作台.command"
```

浏览器打开 `http://localhost:8765/`。初始账号列表为空，通过“添加监控”输入自己的链接。关闭工作台网页不停止服务。停止服务：

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/停止工作台.command"
```

同一台电脑默认使用 8765 端口，只运行一个实例。先检查是否已有工作台，避免并行安装。桌面快捷方式、账号操作和登录启动说明见 [运行说明](references/operations.md)。

## 验证与限制

```sh
python3.11 scripts/validate_release.py
cd assets/workbench
python3.11 -m unittest discover -s tests -v
```

测试需要 requirements 中依赖及 FFmpeg，使用临时目录、模拟平台响应和本地测试视频，不验证真实直播平台是否允许采集。GitHub Actions 提供同样的自动测试；本地打包验收不代表已运行 GitHub CI。

快手限流或验证码不能由该技能保证解决。明确验证拦截时暂停自动检测与重开；用户手动处理后再检测。视频与评论均可能因平台限制、断网或休眠缺失，评论只读取页面可见 DOM。仅用于有权采集的内容。

本仓库没有预置 Cookie、账号数据库、浏览器 profile、历史截图或录像。依赖使用独立环境安装，未将第三方库、Chrome、FFmpeg、Node.js 二进制打包。第三方依赖遵循各自许可；本次未代作者选定本项目开源许可，如需明确授权他人再分发，可在发布前自行补充 LICENSE。

## 上传 GitHub

**只上传本目录的内容**，不要上传原始工作台运行目录。可以在 GitHub 新建空仓库，使用网页上传目录内文件（`.github/`、`.gitignore` 等隐藏文件建议用 Git 提交）。

若使用终端，在本目录依次执行下面命令；将 `REPOSITORY_URL` 替换成你新建仓库的 Git URL：

```sh
git init -b main
git add .
git commit -m "Package live monitor workbench as a Codex skill"
git remote add origin REPOSITORY_URL
git push -u origin main
```

还没有执行推送或创建远端仓库。发布前可先运行 `scripts/validate_release.py` 检查文件清单及已知敏感数据类型；检查不能替代自行审阅。
