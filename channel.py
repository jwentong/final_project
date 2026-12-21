import json
import queue
import subprocess
import sys
import threading
from pathlib import Path


class Channel:
    """交换策略通过标准输入输出接收当前事件，评测端独立维护执行状态。"""
    def __init__(self, folder=None):
        if folder:
            command = ["docker", "run", "--rm", "-i", "--network=none",
                       "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                       "--memory=192m", "--cpus=1", "--pids-limit=24", "--user=65534:65534",
                       "-v", str(Path(folder).resolve()) + ":/app:ro", "-w", "/app",
                       "python:3.12-slim", "python", "-B", "worker.py"]
        else:
            command = [sys.executable, "-B", "worker.py"]
        self.p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL if folder else None)
        self.answers = queue.Queue(2)
        self.starting = bool(folder)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            line = self.p.stdout.readline(65537)
            self.answers.put(line)
            if not line or len(line) > 65536:
                return

    def __call__(self, event):
        self.p.stdin.write(json.dumps(event).encode() + b"\n")
        self.p.stdin.flush()
        # 首次 reset 需等待 Docker 创建容器，业务事件仍执行 4 秒限制。
        raw = self.answers.get(timeout=45 if self.starting else 4)
        self.starting = False
        if not raw or len(raw) > 65536:
            raise ValueError("响应缺失或过长")
        return json.loads(raw)

    def close(self):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
