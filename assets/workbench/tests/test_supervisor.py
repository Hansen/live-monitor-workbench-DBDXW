"""Exercise actual crash recovery in an isolated database and process group."""
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import shutil
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class SupervisorTest(unittest.TestCase):
    def test_server_crash_recovers_without_duplicate_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
            env=dict(os.environ,CAPTURE_DATA=str(folder/'data'),CAPTURE_RECORDINGS=str(folder/'recordings'),PORT=str(port))
            subprocess.run([sys.executable,'-c',"import server; server.initialize(seed=False); c=server.sqlite3.connect(server.DATA/'workbench.sqlite3'); c.execute(\"INSERT INTO accounts(id,name,platform,url,enabled) VALUES('test','isolated','douyin','https://live.douyin.com/1',0)\"); c.commit()"],cwd=ROOT,env=env,check=True)
            supervisor=subprocess.Popen([sys.executable,str(ROOT/'supervisor.py')],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def healthy():
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health',timeout=1) as r:
                        return json.load(r)['ok']
                except Exception:
                    return False
            def until(predicate):
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    if predicate(): return
                    time.sleep(.2)
                self.fail('Supervisor did not recover within 30 seconds')
            try:
                until(healthy)
                first=int((folder/'data/server.pid').read_text())
                os.kill(first,signal.SIGKILL)
                until(lambda: int((folder/'data/server.pid').read_text())!=first and healthy())
                second=int((folder/'data/server.pid').read_text())
                duplicate=subprocess.run([sys.executable,str(ROOT/'supervisor.py')],env=env,cwd=ROOT,timeout=3)
                self.assertEqual(duplicate.returncode,0)
                self.assertEqual(int((folder/'data/server.pid').read_text()),second)
                self.assertIn('服务中断',(folder/'data/supervisor.log').read_text())
            finally:
                supervisor.terminate()
                supervisor.wait(timeout=25)
            self.assertFalse(healthy())

if __name__=='__main__':unittest.main()
