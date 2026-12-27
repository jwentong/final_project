# 终端操作台

## 启动

在项目根目录执行：

```bash
python frontend/console.py
```

自动演示（注册 A、B，T1 派给 B，A 下线，B 完成）：

```bash
python frontend/console.py --demo
```

## 功能

操作台只持有**一个** `student.Switch` 实例，界面上显示的内容全部来自
`switch.snapshot()` 和 `switch.step(event)` 返回的动作日志，与评测使用同一套事件。

支持命令：

| 命令 | 作用 |
|---|---|
| `reg A math 1 2 5` | 注册节点 A：技能 math，容量 1，耗时 2，成本 5 |
| `off A` / `on A` | 节点下线 / 重新上线 |
| `req T1 math 20` / `req T1 math 20 T0,T2` / `req T1 math 20 - A` | 提交请求（技能、截止时间、前驱、指定节点） |
| `done T1` | 模拟执行节点返回回执 |
| `cancel T1` | 取消任务 |
| `adv 5` | 推进逻辑时间，自动触发超时和完成回执 |
| `mode custom` | 切换策略（static/random/round_robin/least_load/custom） |
| `discover math` | 按能力查询在线节点（含忙节点） |
| `show` | 显示在线拓扑、每个节点负载条、等待队列、执行中任务、已交付结果 |
| `trace T1` | 查看任务 T1 的完整路径（请求→派发→改派→交付） |
| `demo` | 运行内置故障改路演示 |

`show` 显示的拓扑来自同一个 Switch：节点列表、`busy/capacity` 负载条、队列顺序、
active 映射与 results 都对应快照；`trace` 读取的是真实的动作日志。
