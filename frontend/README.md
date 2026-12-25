# AgentSwitch 本地网页操作台

仅使用 Python 3.12 标准库，直接驱动真实 `student.Switch`（与仿真器同一实现）。

## 启动

在项目根目录执行：

```bash
python frontend/server.py --port 8000
```

浏览器打开 <http://127.0.0.1:8000/>。可用 `--host`、`--port` 修改监听地址。

## 功能与真实交换过程对应

| 界面操作 | 发送给 Switch 的事件 | 观察到的状态 |
|---|---|---|
| 切换路由策略 | 后续事件携带 `mode` | `custom`、`static`、`random`、`round_robin`、`least_load` |
| 点击拓扑中的节点（或“下线”按钮） | `offline` / `register` | 在线集合、忙碌度、被改派的任务及新路径 |
| 注册 / 更新节点 | `register` | 节点能力、容量、耗时、成本 |
| 提交任务请求 | `request` | 等待队列、执行中会话、选路节点、截止时间 |
| 查询能力发现 | `discover` | 返回 `found` 列表 |
| 取消任务 | `cancel` | 状态变为已取消并释放节点 |
| +1s / +5s / 单步 / 自动运行 | 按节点 `delay` 安排 `done`、按 `deadline` 安排 `tick` | 到期、完成、回执、队列释放与后续派发 |
| 注入演示任务 | 4 个并发/排队/依赖请求，并将节点 A 下线 | 故障改路：T1 从 A 改派到 B（`A→B` 路径与费用） |

## 接口

- `GET /api/state`：返回交换机 `snapshot()`、节点、等待队列、执行中会话、最近结果、事件日志和指标。
- `POST /api/action`：请求体为 `{"op": "...", ...}`，`op` 支持 `reset`、`register`、`toggle`、`request`、`cancel`、`discover`、`advance`、`set_mode`、`demo_tasks`。

所有拓扑、路径、队列、负载与日志均来自 `Switch.step()` 的返回动作与 `Switch.snapshot()`，界面不做伪造或离线回放。

## 指标口径

- 按时完成率 = `done` 任务数 / 已提交任务数；被拒、到期未完成、已取消均不计为完成。
- 单位成功成本 = 累计节点单次成本 / 完成数（含改路重复执行产生的费用）。
- 平均时延 = 完成任务的 `finish − arrival` 均值。
- 待处理定时事件：队列中尚未触发的 `done` 与 `tick` 定时器数量。
