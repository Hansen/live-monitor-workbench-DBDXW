---
name: live-monitor-workbench
description: 在 macOS 本机安装、启动、维护抖音与快手直播监控工作台，管理指定账号的开播检测、自动录像、页面可见评论和素材。适用于直播采集工作台的搭建、账号管理、状态检查及故障恢复；不用于作品发布、短视频下载或绕过平台验证。
---

# 直播监控工作台

**简体中文** | [English](SKILL.en.md)

署名：张怀森｜大冰的小屋

源自作者对直播采集工作流的持续迭代与优化。

本技能包含可运行的本地工作台源码，位于 `assets/workbench/`。面向 macOS、Python 3.11+、Google Chrome、FFmpeg；首次安装需要网络。默认监听 `http://localhost:8765/`。

## 用户引导

按用户偏好提供中文或英文说明，并使用同语言文档。首次使用见[新手引导](references/getting-started.md) / [Getting started](references/getting-started.en.md)；排错见[故障排查](references/troubleshooting.md) / [Troubleshooting](references/troubleshooting.en.md)；迁移前见[备份升级](references/backup-upgrade.md) / [Backup and upgrades](references/backup-upgrade.en.md)。所有使用说明保留署名“张怀森｜大冰的小屋”。工作台主界面右上角可切换简体中文 / English，与本地“使用说明”共用当前浏览器的语言偏好。切换只改变显示，不提交表单或修改监控设置；账号名、评论、备注和平台原始诊断保持原文。

## 安装与启动

先确认用户是否已有工作台及其路径。已有实例应沿用，避免重复安装、端口冲突或覆盖登录会话。新安装运行：

```sh
python3.11 scripts/install.py --target "$HOME/Applications/LiveMonitorWorkbench"
```

脚本安装依赖并打印启动命令，不会自动启动、添加账号、配置登录启动或操作桌面。用 `scripts/doctor.py --target <安装路径>` 检查依赖和服务。启动、停止、账号操作和桌面入口见 [运行说明](references/operations.md)。首次打开账号列表为空；通过工作台“添加监控”输入用户指定链接。

## 运行与恢复约定

- 修改或重启前检查正在录制的任务；有录制时避免直接重启服务。视频、数据库和浏览器会话存放在安装目录，不写进技能目录。
- 检测成功返回未开播、请求失败和验证受阻是不同状态。以最新检测时间、进程心跳、视频写入和评论入库分别判断，不能用“后台已连接”证明采集成功。
- 成功检测开播且自动录制开启后，FFmpeg 启动录像并打开评论窗口。抖音录制期间窗口退出后通常约 5～7 秒恢复，页面加载有 120 秒宽限；窗口恢复期间评论可能缺失。暂停账号后不重开。
- 快手默认使用无窗口专用浏览器检测；手动登录使用普通窗口模式，共用同一专用 profile。不要读取或复制用户日常 Chrome 的 Cookie/profile。验证窗口不要刷新或切换模式。
- 快手明确要求安全验证时停止自动请求和自动重开；限流按退避处理。用户要求暂停时保持暂停，只在用户要求后做有界单次复查。验证码由用户完成，不能承诺解除风控或通过反复请求解决。
- 删除素材会永久删除该场录像，优先展示具体场次、文件数量和占用空间，按用户明确授权操作。

## 验收

部署后检查 `/api/health`、账号启用与自动录制状态、最近检测及错误、评论心跳/最后入库、录制文件增长。源码修改可运行 `python -m unittest discover -s tests -v`；测试使用临时目录，不连接真实直播平台。参阅 [实现与验证边界](references/architecture.md)。

真实账号未开播时，只能确认配置、检测和受控测试，不能宣布真实直播已验证。评论来源是页面可见 DOM，存在滚动、重绘和结构变化导致的漏采；不能保证全量评论或绝对不漏录。平台限制、断网、关机和休眠也可能中断采集。
