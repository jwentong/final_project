# AgentSwitch 交互操作台

基于真实运行的 `student.Switch` 实例，所有快照、负载、路由与结果均来自 `Switch.step(event)` 与 `Switch.snapshot()`，不使用预置数据。仅依赖 Python 标准库与教师提供的 `baselines.py`。

## 启动方法

在项目根目录执行：

```bash
python frontend/server.py
```

浏览器打开 `http://127.0.0.1:8000`。如需更换端口：`python frontend/server.py 8123`。按 `Ctrl+C` 停止。

## 操作说明

- **策略选择**：`static`、`random`、`round_robin`、`least_load`、`custom`，切换后对后续事件生效。
- **节点管理**：「拓扑与节点负载」卡片显示能力、容量、时延（delay）、费用（cost）、当前负载与在线状态；点击「下线」触发 `offline` 事件，点击「上线」按同名节点重新 `register`。左侧表单可注册新节点。
- **发起请求**：填写能力、允许时长（deadline，相对当前时钟）、前驱任务 ID（逗号分隔）与可选指定节点，提交后即调用 `Switch.step(request)`。
- **推进时钟**：「推进一步」按时间顺序处理下一个 `done` 或 `tick` 事件；「自动推进」连续执行待处理事件。
- **查看结果**：等待队列、动态转发路径（活动任务 → 执行节点）、任务终态（result / reject / expire / cancelled）、事件与动作日志均实时刷新。

## 事件推进规则

`server.py` 中的 `Console` 只负责把 `start` 动作转成 `now + delay` 时刻的 `done` 事件，并在 `request` 时入队 `deadline` 时刻的 `tick` 事件；全部调度决策仍由 `student.Switch.step()` 完成，与 `simulator.py` 的离散事件语义一致。
