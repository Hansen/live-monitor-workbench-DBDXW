#!/usr/bin/env python3
"""Read-only local dependency and service checks. Does not contact live platforms."""
import argparse
import json
import shutil
import urllib.request
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',default=str(Path.home()/'Applications/LiveMonitorWorkbench'))
    args=parser.parse_args(); target=Path(args.target).expanduser().resolve()
    node=target/'data/node'
    result={'app_exists':(target/'server.py').is_file(),
            'python_environment':(target/'.venv/bin/python').is_file(),
            'chrome_installed':Path('/Applications/Google Chrome.app').is_dir(),
            'ffmpeg':bool(shutil.which('ffmpeg')),'ffprobe':bool(shutil.which('ffprobe')),
            'node_installed':any(node.glob('*/bin/node')) or (node/'bin/node').is_file()}
    try:
        with urllib.request.urlopen('http://localhost:8765/api/health',timeout=2) as reply:
            result['service_healthy']=bool(json.load(reply).get('ok'))
    except (OSError,ValueError):
        result['service_healthy']=False
    result['note']='端口健康状态不证明属于此安装目录；也不证明平台登录、录像或评论采集正常。'
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if all(result[key] for key in ('app_exists','python_environment','chrome_installed','ffmpeg','ffprobe','node_installed')) else 1


if __name__=='__main__':
    raise SystemExit(main())
