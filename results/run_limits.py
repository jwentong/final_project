"""核对单次响应时间、响应大小和内存。用法：python results/run_limits.py

经过教师的 channel.py 和 worker.py，按隐藏评测的默认规模各跑一组。
"""
import ctypes
import json
import platform
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from channel import Channel  # noqa: E402
from simulator import scenario, simulate  # noqa: E402


class Counters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]


def peak_memory(process):
    """子进程内存峰值，单位 MiB。"""
    if sys.platform == "win32":
        info = Counters(cb=ctypes.sizeof(Counters))
        call = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        call.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        call(int(process._handle), ctypes.byref(info), info.cb)
        return info.PeakWorkingSetSize / 2 ** 20
    for line in open(f"/proc/{process.pid}/status"):
        if line.startswith("VmHWM"):
            return int(line.split()[1]) / 1024


print(f"Python {platform.python_version()}，{platform.system()}，种子 5000，custom 策略")
print("场景  请求数  最慢一次响应(ms)  最大响应(字节)  内存峰值(MiB)  全组用时(s)")
for group in range(1, 9):
    channel = Channel()
    slowest = largest = 0

    def send(e):
        global slowest, largest
        start = time.perf_counter()
        answer = channel(e)
        slowest = max(slowest, time.perf_counter() - start) if e["type"] != "reset" else 0
        largest = max(largest, len(json.dumps(answer)))
        return answer

    events = scenario(group, 5000)
    begin = time.perf_counter()
    simulate(send, events)
    spent = time.perf_counter() - begin
    print(f"H{group}  {sum(e['type'] == 'request' for e in events):6}  {slowest * 1000:14.1f}  {largest:13}  "
          f"{peak_memory(channel.p):12.1f}  {spent:10.2f}")
    channel.close()
