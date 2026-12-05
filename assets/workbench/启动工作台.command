#!/bin/zsh
set -e
cd "${0:A:h}"
.venv/bin/python service_control.py start
open http://localhost:8765/
echo '直播监控工作台已启动；后台守护会自动恢复异常退出的服务。'
