# AgentSwitch 交互操作台

从仓库根目录运行 `python frontend/console.py`，只用 Python 3.12 标准库。建议使用 Windows Terminal。逐行输入以下命令重放故障。

```text
up B math 1 4 2
up A math 1 4 6
find math
advance 1
req T1 math 9
advance 2
down A
advance 2
advance 2
log
quit
```

同一 Switch 处理所有命令。界面从快照统计负载与队列，从实际 start 累积费用和改派路径。上例在 3 秒下线 A，5 秒 A 的旧回执无动作，7 秒 B 交付，合计 8 点。可运行 `python student_tests/replay.py` 自动核对三条路径。

|输入|含义|
|---|---|
|up A math,code 2 4 6|上线、恢复或更新节点，参数依次为 ID、能力、容量、耗时秒数、费用点数。数值为正整数。|
|down A / find math B|下线 A 或指定目标 B 发现服务。省略 B 查询全部匹配节点。|
|req T2 math 15 B|从现在起允许 15 秒，目标 B 可省略。|
|req T3 math 20 - T1,T2|不指定目标，依赖两项任务。前驱以逗号分隔。|
|cancel T2 / advance 2|取消或前进 2 秒，先处理到期再回执，时钟不会自动走。|
|mode custom|更改后续选路，可选 static（初始）、random、round_robin、least_load、custom。|
|show / log / reset / quit|显示当前状态、完整事件日志、清空并重建场景、退出。|
