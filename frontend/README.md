# 交互式操作台

在项目根目录运行：

```powershell
python frontend/console.py
```

操作台在内存中创建一个真实的 `Switch`，通过同一接口处理每个事件，并用事件队列驱动 `done` 和 `tick`。它不连接外部 Agent，也不写入核心协议输出。

命令：

```text
register <id> <skill[,skill...]> <capacity> <delay秒> <cost>
discover <skill> [target]
request <task-id> <skill> <绝对deadline秒> [dep[,dep...或-]] [target或-]
offline <id>
cancel <task-id>
advance <秒数>
show
help
quit
```

示例：

```text
register A math 1 2 3
register B math,code 2 3 2
request T1 math 20
request T2 code 25 T1
show
advance 2
show
```

`show` 显示在线节点、排队任务、活动归属、仿真时钟与最近动作。`advance` 按 deadline/完成的事件优先级推进仿真；操作台会丢弃节点故障前排定的旧完成事件，包括同节点恢复重试的旧回执。策略可用 `--mode static|random|round_robin|least_load|custom` 指定，默认为 `custom`。
