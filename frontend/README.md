# AgentSwitch 操作台

这是一个本地网页操作台，直接复用项目根目录的 `student.Switch`，通过真实事件日志和 `snapshot()` 观察任务交换过程。界面不参与调度决策，核心逻辑仍只存在于 `student.py`。

## 启动

在项目根目录执行（只需要 Python 3.12 标准库）：

```powershell
py -3.12 -B frontend/server.py
```

默认地址：`http://127.0.0.1:8000`。端口被占用时可指定其他端口：

```powershell
py -3.12 -B frontend/server.py --port 8765
```

按 `Ctrl+C` 停止。服务器默认只监听本机 `127.0.0.1`，不会绑定公网地址。

## 界面功能

- **节点状态**：默认有 4 个本地模拟节点：
  - A：math，容量 1，delay 2，cost 2
  - B：math，容量 2，delay 3，cost 5
  - C：code，容量 1，delay 1，cost 1
  - D：math + code，容量 1，delay 4，cost 3
  每个节点卡片显示技能、在线状态、并发占用、delay/cost，并可切换上线/下线、调整容量。
- **发起请求**：填写技能、选路策略（static/random/round_robin/least_load/custom）、允许完成时间、目标节点和可选前驱任务，生成 `request` 事件。
- **查询可用节点**：发送 `discover` 事件，结果显示在表单下方；忙节点也会出现在结果中。
- **时间推进**：`推进 1 秒`、`下一事件` 或 `自动运行`，分别处理到期的 `done` 和 `tick` 事件。
- **拓扑与动态路径**：中心为 AgentSwitch，周围为 4 个节点；连线颜色区分空闲、忙碌、最近派发和离线，最近一次 `start` 任务显示为“任务 → 交换机 → 节点”。
- **队列与活动会话**：直接显示 `snapshot().waiting` 和 `snapshot().active`；等待任务显示技能、截止时间、目标、策略和前驱，活动任务显示执行节点；可取消任务。
- **近期结果**：按时完成、拒绝、超时、取消的任务列表。
- **真实事件日志**：按时间列出 `Switch.step(event)` 的输入和返回动作；点击事件摘要可展开原始 JSON，动作列直接显示协议 JSON。

## 运行方式与设计说明

`server.py` 只使用 Python 3.12 标准库：

- `Runtime` 使用同一个 `Switch` 实例保存状态，所有业务事件都调用 `Switch.step(event)`。
- 请求到达时按 `deadline` 安排 `tick`；收到 `start` 动作后按节点 `delay` 安排 `done`，与 `simulator.py` 的事件推进方式一致。
- 每次推进后通过 `Switch.snapshot()` 读取 `online`、`waiting` 和 `active`，再结合事件日志生成界面状态。
- 节点上下线会发送 `offline` 或重新发送 `register`；容量调整通过重新 `register` 完成，`student.Switch` 会保留当前占用。
- 浏览器端只有 `index.html`、`style.css`、`app.js` 三个文件，不引入外部库或 CDN。

## 建议演示流程

1. 启动服务器并打开页面，确认节点 A/B/C/D 在线。
2. 以 `custom` 策略提交两个 `math` 请求，目标都选 A；观察第一个立即进入活动会话、第二个进入等待队列。
3. 点击“推进 1 秒”直到第一个完成，观察 A 释放并发位后第二个被调度。
4. 让执行中的节点下线，观察任务回到等待队列并改派到其他节点；点击“上线”恢复节点。
5. 把某个节点的容量调大或调小，观察等待任务的调度和队列变化。
6. 打开事件日志中的某一条 `request` 或 `start`，核对输入事件与返回动作。

## 对应核心文件

- `student.py`：任务交换状态机与五种策略，教师评测只提取此文件。
- `PROTOCOL.md` / `public_cases.py` / `simulator.py`：教师提供的协议、公开用例和仿真器。
- `docs/ACCEPTANCE.md`：公开测试与操作台验收记录。
