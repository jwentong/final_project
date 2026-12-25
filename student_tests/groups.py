"""通过教师 Channel 独立进程运行八类公开生成场景。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from channel import Channel
from simulator import scenario, simulate

if __name__ == "__main__":
    channel = Channel()
    try:
        for group in range(1, 9):
            print(group, simulate(channel, scenario(group, 42)))
    finally:
        channel.close()
