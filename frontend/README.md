# 操作台

交互式终端操作台，状态来自同一个 `Switch` 实例的 `step()` / `snapshot()`。

启动：

```bash
python frontend/console.py
```

常用命令：

```text
add A math 1 2 6       注册节点 A（技能 math，容量 1，时延 2，成本 6）
req T1 math 8          提交任务 T1（技能 math，截止为当前时刻 + 8）
off A                  节点 A 下线（执行中任务立即改路）
on A                   节点 A 恢复上线
discover math          按能力发现节点
advance 5 | run        推进时钟 / 跑完所有待办事件
show | topo            查看拓扑、负载、队列与执行中任务
log                    查看事件与动作日志
demo                   运行“单次交换 + 故障改路 + 旧回执忽略”演示
```
