"""Local start/stop and optional macOS login startup."""
import json
import os
import plistlib
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
PLIST = Path.home() / 'Library/LaunchAgents/local.live-workbench.plist'
LABEL = 'local.live-workbench'


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def start():
    DATA.mkdir(exist_ok=True)
    pidfile = DATA / 'supervisor.pid'
    command = subprocess.run(['ps', '-p', pidfile.read_text().strip(), '-o', 'command='], capture_output=True, text=True).stdout if pidfile.exists() else ''
    if str(ROOT / 'supervisor.py') not in command:
        # Recognize a running legacy server by its full command before stopping it.
        old = DATA / 'server.pid'
        if old.exists():
            pid = int(old.read_text())
            command = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True).stdout
            if 'server.py' in command and (str(ROOT) in command or command.strip().endswith('server.py')):
                os.kill(pid, signal.SIGTERM)
                for _ in range(25):
                    if not alive(pid):
                        break
                    time.sleep(1)
        log = (DATA / 'supervisor.log').open('a')
        p = subprocess.Popen([sys.executable, '-u', str(ROOT / 'supervisor.py')], cwd=ROOT,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        pidfile.write_text(str(p.pid))
    for _ in range(30):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=2) as r:
                if json.load(r)['ok']:
                    return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError('工作台未能启动，请查看 data/server.log')


def autostart(enabled):
    if enabled:
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_bytes(plistlib.dumps({'Label': LABEL, 'ProgramArguments': [str(ROOT / '.venv/bin/python'), str(ROOT / 'supervisor.py')],
            'WorkingDirectory': str(ROOT), 'RunAtLoad': True, 'StandardOutPath': str(DATA / 'supervisor.log'), 'StandardErrorPath': str(DATA / 'supervisor.log')}))
    else:
        PLIST.unlink(missing_ok=True)
    # RunAtLoad takes effect on next login; the current supervisor is unchanged.


def stop():
    file = DATA / 'supervisor.pid'
    if file.exists():
        pid = int(file.read_text())
        command = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True).stdout
        if str(ROOT / 'supervisor.py') in command:
            os.kill(pid, signal.SIGTERM)

if __name__ == '__main__':
    if sys.argv[1:] == ['stop']:
        stop()
    else:
        start()
