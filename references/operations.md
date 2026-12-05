# 本地运行说明

下文 `<APP>` 指安装目录，如 `~/Applications/LiveMonitorWorkbench`。不要直接在 `assets/workbench` 内启动，否则容易将运行数据混进仓库。网页是 localhost，不能直接当作公网网站发布。

## 启停与已有实例

读取 `<APP>/data/supervisor.pid` 和对应进程命令，确认它属于该目录。不要仅因 8765 返回健康状态就认定它是当前安装实例。已有服务应复用，升级前确认正在录制的场次，备份代码和运行数据。安装脚本不覆盖已有目录。

启动：`<APP>/.venv/bin/python <APP>/service_control.py start`。停止：同一命令改成 `stop`。停止操作异步完成；重启前等待旧 supervisor 进程实际退出，避免被旧 PID 判定为“仍运行”。关闭网页不会停止后台任务。`supervisor.py` 是生产入口，直接运行 `server.py` 不包含守护及防空闲休眠。

可创建桌面 `.command` 文件，只执行目标目录内的“启动工作台.command”，用该用户的实际路径生成，不复制他人的绝对路径。登录启动是设置页中的可选项，默认不创建 LaunchAgent。电脑关机、合盖或手动休眠仍会中断采集。

## 账号操作

用户指定链接后使用工作台 UI 添加；不要自行预置真实账号。支持抖音直播间 `https://live.douyin.com/<房间号>`、带直播间号的搜索分享链接，和快手 `/profile/<ID>`、`live.kuaishou.com/u/<ID>` 链接。

本机 API 可用于受控管理：先 GET `/api/state`，在内存中取 `token`，POST 时发送 `X-Workbench-Token` 与 JSON。token、Cookie、签名流地址不应打印、提交 Git 或对外传输。不要使用页面脚本读取第三方账号的浏览器存储。

- POST `/api/accounts`：`{"name":"备注","url":"用户指定链接"}`。
- POST `/api/account/action`：`{"id":"账号ID","action":"pause"}`；其他动作有 `resume`、`check`、`auto_record`（切换）、`browser`、`browser_background`、`browser_stop` 和 `delete`。
- `check` 需要先启用监控，且会恢复正常轮询，不能当作“暂停状态的单次检测”。用户只授权单次检查时应保持账号暂停，打开浏览器后读取 `data/browser_probes/<ID>/startup.json` 的本次启动结果，并核对生成时间；不要点击恢复或额外生成探测请求。
- 删除监控保留历史素材。删除场次素材使用 `/api/session/delete` 和确认字段，会永久删除该场视频，活动录制不可删。

## 评论与平台验证

评论页通过专用 Chrome profile 采集可见 DOM；“已连接”代表脚本心跳，最近评论入库才证明收到消息。未开播时可以没有评论窗口；开播自动录制会启动窗口，录制期间掉线会恢复。

快手自动检测复用一个专用检测标签页，新的请求 ID 匹配新的结果，不能沿用旧快照判断未开播。登录或滑块验证期间先暂停，打开专用窗口让用户手动完成。明确验证拦截会阻止自动重开，切换无窗口模式也会被禁止。只同步该专用浏览器本地会话，不复制日常 Chrome 登录资料。

数据路径：`data/workbench.sqlite3`、`data/profiles/`、`data/browser_sessions/`、`data/browser_probes/`；录像默认在 `recordings/`。这些内容全部留在运行目录，不上传 GitHub。
