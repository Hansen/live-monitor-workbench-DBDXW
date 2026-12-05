#!/usr/bin/env python3
"""Copy the bundled app into a separate runtime directory and install dependencies."""
import argparse
import json
import platform
import shutil
import subprocess
import sys
import venv
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]


def install(target, prepare_only=False):
    target = Path(target).expanduser().resolve()
    source = SKILL / 'assets' / 'workbench'
    if target == SKILL or SKILL in target.parents or target in SKILL.parents:
        raise ValueError('运行目录必须位于 skill 目录之外')
    marker = target / '.live-monitor-install.json'
    if target.exists() and any(target.iterdir()):
        if not marker.exists():
            raise ValueError('目标目录非空；请选择一个新的空目录，避免覆盖现有工作台')
        raise ValueError('工作台已安装；请沿用现有目录，升级前需另行备份与检查录制状态')
    if not prepare_only:
        if platform.system() != 'Darwin':
            raise ValueError('完整安装目前支持 macOS；其他系统可用 --prepare-only 检查源码')
        if sys.version_info < (3, 11):
            raise ValueError('需要 Python 3.11 或更高版本')
        if not Path('/Applications/Google Chrome.app').is_dir():
            raise ValueError('请先安装 Google Chrome 到 /Applications')
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            raise ValueError('请先安装 FFmpeg（包含 ffprobe），并加入 PATH')
    shutil.copytree(source, target, dirs_exist_ok=True)
    marker.write_text(json.dumps({'skill':'live-monitor-workbench','dependencies_ready':False}))
    for name in ('启动工作台.command','停止工作台.command'):
        (target/name).chmod(0o755)
    if prepare_only:
        print('已准备源码（未安装依赖、未启动服务）：' + str(target))
        return
    venv.create(target/'.venv', with_pip=True)
    python = target/'.venv/bin/python'
    subprocess.run([str(python),'-m','pip','install','-r',str(target/'requirements.txt')], check=True)
    subprocess.run([str(target/'.venv/bin/streamget'),'install-node','--path',str(target/'data/node')], check=True)
    marker.write_text(json.dumps({'skill':'live-monitor-workbench','dependencies_ready':True}))
    print('安装完成。尚未启动服务或监控。启动：')
    print('/bin/zsh "' + str(target/'启动工作台.command') + '"')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',default=str(Path.home()/'Applications/LiveMonitorWorkbench'))
    parser.add_argument('--prepare-only',action='store_true',help='仅复制源码；不安装依赖、不联网、不启动')
    args=parser.parse_args()
    try:
        install(args.target,args.prepare_only)
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        print('安装未完成：'+str(exc),file=sys.stderr)
        print('若目录已创建，保留它检查错误；确认其中没有运行数据后再选择新目录重试。',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
