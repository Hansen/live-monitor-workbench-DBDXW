# 维护与验证

**简体中文** | [English](architecture.en.md)

署名：张怀森｜大冰的小屋

源自作者对直播采集工作流的持续迭代与优化。

[文档首页](../README.md) · [操作说明](operations.md)

源码在 `assets/workbench/`，无需前端编译。`server.py` 是 stdlib HTTP + SQLite 状态管理、轮询和 FFmpeg 分段录制；`static/` 是原生 JS/CSS。`resolver.py` 在独立子进程解析流，单次超时不阻塞主循环。`supervisor.py` 单实例守护、重启异常退出的服务，macOS 使用 caffeinate 防止空闲休眠。

`browser_collector.py` 用 Playwright 驱动本机 Chrome，显式开启沙箱，读取页面可见评论、指标和心跳；`browser_probe.py` 在快手专用浏览器中执行新页面导航检测；`kuaishou_resolver.py` 解析完整初始页面状态、区分未开播、限流和验证。解析未知结构应报错，不猜测为未开播，也不选择推荐的其他主播。

正常默认轮询 60 秒，抖音最低 30 秒、快手最低 60 秒；新安装无写入重试阈值 90 秒，磁盘保留 3 GB，可在设置中调整。文件按账号、日期、场次归档；FFmpeg 输出分段碎片化 MP4 和实际分段时间清单。评论 offset 是接收时间相对录制启动时间，可人工校准，不是平台时间戳。

回归命令在工作台源码目录执行：`python -m unittest discover -s tests -v`。测试包含开播触发、抖音窗口恢复、暂停快手不受影响、启动失败不打断视频、真实 FFmpeg 本地视频写入、评论去重和时间关联、停滞重试、守护进程故障恢复、删除和路径保护。临时数据与服务隔离；测试通过不代表真实平台会话或当前直播已验证。

若修改发行版文件，应重新生成 `MANIFEST.json` 的 SHA-256 清单（除该文件本身外的仓库文件），再执行发布检查。GitHub CI 只跑离线测试，不含真实账号 Cookie、浏览器登录或平台压力请求。当前主要运行环境是 macOS，Linux CI 只验证源码和隔离测试，Windows 未支持。

主界面通过 `static/i18n.js` 翻译受控界面文本与模板静态片段，插入的用户内容不参与翻译；后台消息仅精确匹配已知提示，保留其余原文。`static/language-ui.js` 更新静态标签与当前视图，不提交表单或重置未保存输入。本地帮助页 `static/help.html` 不请求账号或会话 API。主界面和帮助页共用语言偏好键 `live-monitor-language`，仅保存 zh / en；兼容读取旧帮助键 `live-monitor-help-language`。通过 storage 事件同步同源页面；浏览器禁用存储时仍可切换，但不会记忆。日期、时间和数字按显示语言格式化，原始数据和导出格式不变。
