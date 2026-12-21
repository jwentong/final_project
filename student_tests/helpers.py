"""测试共用的小工具，事件构造函数直接用教师的 public_cases。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from public_cases import agent, event, register, request, task  # noqa: E402,F401
from student import Switch  # noqa: E402


def run(events, mode="static"):
    """依次送入事件，返回交换机和每一步的动作。"""
    switch = Switch()
    return switch, [switch.step(dict(e, mode=mode)) for e in events]
