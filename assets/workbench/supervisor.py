"""Own the server process group; recover crashes and unresponsive monitoring."""
import fcntl
import json
import os
import signal
import shutil
import atexit
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('CAPTURE_DATA', ROOT / 'data'))
DATA.mkdir(parents=True, exist_ok=True)
stop = threading.Event()


def terminate_group(child):
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        child.wait(timeout=20)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def main():
    lock = (DATA / 'supervisor.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    (DATA / 'supervisor.pid').write_text(str(os.getpid()))
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    env = dict(os.environ, CAPTURE_SUPERVISED='1')
    caffeinate = shutil.which('caffeinate')
    if caffeinate:
        awake = subprocess.Popen([caffeinate, '-i', '-w', str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(lambda: awake.terminate() if awake.poll() is None else None)
        env['CAPTURE_CAFFEINATED'] = '1'
    while not stop.is_set():
        with (DATA / 'server.log').open('a') as log:
            child = subprocess.Popen([sys.executable, '-u', str(ROOT / 'server.py')], cwd=ROOT,
                                     env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
            (DATA / 'server.pid').write_text(str(child.pid))
            failures = 0
            try:
                while not stop.wait(10) and child.poll() is None:
                    try:
                        with urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8765') + '/api/health', timeout=4) as r:
                            healthy = json.load(r)['ok']
                        failures = 0 if healthy else failures + 1
                    except Exception:
                        failures += 1
                    if failures >= 6:
                        break
            finally:
                terminate_group(child)
        if not stop.is_set():
            with (DATA / 'supervisor.log').open('a') as log:
                log.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' 服务中断，5 秒后恢复，可能存在采集缺口\n')
            stop.wait(5)

if __name__ == '__main__':
    main()
