#!/bin/zsh
cd "${0:A:h}"
.venv/bin/python service_control.py stop
echo '正在安全停止工作台和后台守护。'
