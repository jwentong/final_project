# AgentSwitch 终端操作台（frontend）

`frontend/app.py` 是一个只依赖 Python 标准库的终端操作台，直接使用 `student.Switch`：

- 显示**节点拓扑**、每个节点的**能力/容量/负载/时延/成本/在线状态**；
- 显示**等待队列**、**活动会话**、**动态路径**（任务 → 执行节点）、**结果**；
- 支持**发起请求**（`req <skill> [allowance]`）、**设置节点上下线**（`off <id>` / `on <id>`）；
- 支持推进仿真时间（`next` / `run`），自动产生 tick / done 事件；
- 状态显示全部来自 `Switch.snapshot()`，动作来自每次 `step()` 的真实返回。

## 启动命令

在 `final_project` 目录下：

```bash
python frontend/app.py          # 交互模式（输入 help 查看命令）
python frontend/app.py --demo   # 自动演示：注册 → 请求 → 故障改派 → 完成
```

自动演示的输出见 `docs/evidence/frontend_demo.txt`。

## 交互命令

| 命令 | 说明 |
|---|---|
| `nodes` / `show` | 显示拓扑、负载、队列、活动会话与结果 |
| `req math 20` | 发起一个 skill=math、允许时长 20 s 的请求 |
| `off A0` / `on A0` | 节点下线 / 重新上线（register） |
| `next [t]` | 推进到下一事件；给 t 则推进到时刻 t |
| `run` | 自动运行到所有事件结束 |
| `log [n]` | 查看最近 n 条事件 → 动作日志 |
| `demo` | 运行内置演示 |
| `quit` | 退出 |
