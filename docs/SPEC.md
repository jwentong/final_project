# AgentSwitch 规格说明（SPEC）

## 1. 目标与约束

实现应用层交换机 `Switch`，接收任务事件，根据能力、容量、截止时间、依赖和调度策略选择执行节点，追踪执行过程，并把结果唯一交付给请求方。

约束：

- 核心实现位于 `student.py`，实现 `Switch.step(event)` 和 `Switch.snapshot()`。
- 仅使用 Python 3.12 标准库和教师提供的 `baselines.py`。
- 标准输出保留给协议，调试信息写入 `sys.stderr`。
- 单次响应不超过 64 KiB，响应时间不超过 4 秒。
- 时间单位为仿真秒。
- 每组场景从新的 `Switch` 实例开始。
- 隐藏评测使用 `custom` 策略。

## 2. 输入事件

所有业务事件包含 `type`、`time`、`mode`。`mode` 为 `static`、`random`、`round_robin`、`least_load`、`custom`。`reset` 与 `snapshot` 由 `worker.py` 转接。

公开用例通过以下辅助函数构造事件：

- `agent(name, skills=None, capacity=1, delay=2, cost=2)` →
  `{"id": ..., "skills": [...], "capacity": ..., "delay": ..., "cost": ...}`
- `task(name, skill="math", deadline=20, deps=None, target=None)` →
  `{"id": ..., "skill": ..., "deadline": ..., "deps": [...], "target": ...}`
- `event(kind, time=0, **fields)` → `{"type": kind, "time": time, **fields}`

注意：`public_cases.py` 的 `event()` 不包含 `mode`；`mode` 由 `case()` 的第 4 个元素单独返回并由测试运行器传递/注入。实现应以实际收到的事件为准，兼容事件中带 `mode` 的情况，不读取 `public_cases.py`。

| type | 精确字段 | 期望行为 |
|---|---|---|
| `register` | `{"type":"register","time":0,"agent":{...}}` | 正常返回 `[]`；重复注册更新 skills/capacity/delay/cost，并保留已有占用 |
| `discover` | `{"type":"discover","time":0,"skill":"math","target":null}` | 返回 `["found", ["A","B"]]`；按 ID 升序；包含忙节点；无匹配返回 `["found", []]` |
| `request` | `{"type":"request","time":0,"task":{...}}` | 重复 id 返回 `[]`；无匹配返回 `["reject", id]`；满载或依赖未完成则入等待队列并返回 `[]`；可派发时返回 `["start", id, node]` |
| `done` | `{"type":"done","time":2,"id":"x","agent":"A"}` | 仅接受当前活动映射中匹配的 `id` 与 `agent`；返回 `["result", id]`，释放占用；不匹配或旧回执返回 `[]` |
| `offline` | `{"type":"offline","time":1,"id":"A"}` | 移除节点；无活动任务时返回 `[]`；有活动任务时任务回到等待并可立即改派，返回新的 `["start", id, node]`；旧节点回执失效 |
| `cancel` | `{"type":"cancel","time":1,"id":"x"}` | 撤销未结束任务，释放占用，返回 `["cancelled", id]`；随后可调度已就绪等待任务 |
| `tick` | `{"type":"tick","time":1}` | 检查到期任务；到达或超过 `deadline` 的任务返回 `["expire", id]` 并释放占用 |
| `snapshot` | `{"type":"snapshot","time":1}` | 公开用例期望快照字典；由测试运行器转接时直接调用 `snapshot()`，若 `step` 收到该事件也返回同一字典 |

`public_cases.py` 的 `case` 规则：`expected` 中 `before` 未列出的中间事件必须返回 `[]`。不要在这些事件上输出额外动作。

## 3. 动作与同事件多动作顺序

| 动作 | 含义 |
|---|---|
| `["found", ["A","B"]]` | 按 ID 升序返回匹配列表；无匹配 `["found", []]` |
| `["start", "T1", "A"]` | 在 A 上占用一个并发位并开始执行，立即计费 |
| `["result", "T1"]` | 匹配的 `done` 回执，成功交付并释放资源 |
| `["expire", "T1"]` | 到达截止时间，释放占用 |
| `["reject", "T1"]` | 拒绝尚未执行的任务 |
| `["cancelled", "T1"]` | 确认取消 |

同一事件可以返回多个动作，顺序必须是：**先终态动作，再调度已就绪的等待任务**。公开用例已固定：

- 释放再调度：`done` 返回 `[["result","x"], ["start","y","A"]]`
- 串行唤醒：前驱 `done` 返回 `[["result","x"], ["start","y","A"]]`
- 并行汇合：最后一个分支 `done` 返回 `[["result","y"], ["start","z","A"]]`
- 取消：先返回 `[["cancelled","x"]]`，再按需调度等待任务

## 4. 内部状态

至少维护：

- 节点表：`id`、`skills`、`capacity`、`delay`、`cost`、`used`；
- 等待队列：按入队顺序保存未派发任务，包括满载排队任务和依赖未完成任务；
- 活动映射：`task_id -> agent_id`；
- 任务表：`skill`、`deadline`、`deps`、`target`、状态、入队顺序；
- 已交付集合：保证单个任务最多交付一次；
- 轮询游标：初始 0；
- 固定随机种子 42 的随机数生成器；
- 费用记录：每次 `start` 立即计入该节点 `cost`；故障改派产生的新 `start` 再次计费，旧计算仍计费。

任务状态：等待、排队、执行中、已交付、已拒绝、已过期、已取消。

## 5. 调度规则

1. 候选节点必须在线且技能匹配；`target` 非空时只考虑该目标。
2. 无匹配立即返回 `["reject", id]`，不排队。
3. 有匹配但全忙则入等待队列，按入队顺序；`request` 返回 `[]`。
4. 依赖未完成的任务进入等待队列，`request` 返回 `[]`；只有所有前驱成功后才可派发。
5. 等待队列调度按入队顺序扫描，跳过前驱未完成的任务。
6. 策略：
   - `static`：可用节点中 ID 最小者；
   - `random`：固定随机种子 42；
   - `round_robin`：游标从 0 开始，成功派发一次后递增；公开用例中先派 A，下一次派 B；
   - `least_load`：按 `used / capacity` 最小，相同按 ID；公开用例中 A 容量 2、已用 1 后，下一任务派给 B；
   - `custom`：自行设计，需在报告给出伪代码、复杂度和反例。
7. `start` 占用一个并发位，完成时刻为当前时间加 `delay`；容量大于 1 可同时占用多个并发位。
8. `done` 只接受当前活动映射中匹配的 `id` 和 `agent`；交付 `result` 后释放该节点一个并发位；同一任务最多交付一次。
9. `offline` 后，该节点执行中任务回到等待并允许立即改派；旧执行节点的 `done` 必须返回 `[]`。
10. `cancel` 先返回 `cancelled`，释放占用，再调度已就绪等待任务。
11. 必须在 `deadline` 之前交付。公开用例 `deadline=1`、`tick time=1` 返回 `expire`，说明到达截止时刻即到期。同一时刻顺序：先超时，再完成，最后其他输入；同类按入队次序。

## 6. 快照

`snapshot()` 必须精确返回：

```json
{"online": ["A", "B"], "waiting": ["y"], "active": {"x": "A"}}