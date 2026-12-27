# 系统规格：AgentSwitch 任务交换协议与验收条件

## 1. 需求与范围

AgentSwitch 是一台面向 AI Agents 的应用层交换机。请求方只声明“需要什么能力”（或指定目标节点），交换机依据节点能力、剩余并发容量、执行耗时、成本与截止时间完成选路、派发、排队、依赖唤醒、故障改路与结果交付。

核心范围：

- 节点注册、能力更新、上下线；
- 按能力或目标节点发现（`discover`，包含忙节点）；
- 任务请求、去重、无路由拒绝、满载排队；
- 并发位占用与释放、回执关联、唯一交付；
- 故障下线后的任务回收、按序改路、旧回执忽略；
- 任务依赖（根任务—并行分支—汇合）与超时、取消；
- 五种策略：`static`、`random`、`round_robin`、`least_load`、`custom`；
- 可观测接口 `snapshot()` 与本地操作台。

非目标：底层分组网络转发、真实大模型调用、持久化存储与跨机分布式一致性。

## 2. 从电话交换到任务交换

| 电话交换概念 | AgentSwitch 对应 | 本项目实现 |
|---|---|---|
| 被叫号码与号码分析 | 节点 ID 或服务能力 | `request.target` 指定节点；否则按 `task.skill` 过滤在线且能力匹配的节点 |
| 信令（摘机、拨号、振铃、应答） | 注册、发现、请求、回执、取消、时钟 | `register / offline / discover / request / done / cancel / tick` |
| 中继与话路占用 | 节点并发位 `capacity` | 每次 `start` 占用 1 个并发位；`active` 记录任务→节点归属 |
| 振铃超时、挂机 | 截止时间与取消 | `deadline` 之前必须交付；`tick` 到期回收；`cancel` 主动释放 |
| 故障改路 | 节点下线后的重路由 | `offline` 把该节点执行中任务按到达顺序放回等待队列并立即重新调度 |
| 话单与计费 | 每次派发的费用 | 每次 `start` 计入节点 `cost`，失败重试同样计费；单位成功成本 = 总派发费用 ÷ 按时成功数 |
| 接通率与时长 | 完成率、时延、公平性 | 按时完成率 `R`、归一化时延 `L`、Jain 公平性 `J`、综合得分 `P` |

## 3. 状态模型

### 3.1 交换机内部状态

- `nodes`：在线节点表，`id -> {skills, capacity, delay, cost, active}`。`active` 为该节点当前执行中的任务 ID 集合，`busy = |active|`。
- `tasks`：所有已见任务记录，`id -> {skill, deadline, deps, target, arrival, seq, state, node, start, delay_at_start}`。
- `waiting`：等待队列，按到达序号 `seq` 升序保存（入队顺序）。
- `completed`：已成功交付的任务 ID 集合，用于依赖判断。
- `stats`：每个节点累计 `[busy_slot_time, capacity_time]`，跨离线/恢复周期保留，用于 `custom` 策略的利用率均衡。
- 策略状态：`random` 的固定随机种子 42；`round_robin` 的全局游标 `cursor`；自定义优先级参数。

### 3.2 任务状态机

```text
request ──► waiting ──start──► running ──done(当前执行者)──► done
               │                  │
               │                  ├─ done(旧执行者) ──► 忽略，状态不变
               │                  ├─ tick(now ≥ deadline) ──► expired
               │                  ├─ cancel ──► cancelled
               │                  └─ offline ──► waiting（保留原 seq，重新入队）
               ├─ reject（无匹配） ──► rejected
               ├─ tick(now ≥ deadline) ──► expired
               └─ cancel ──► cancelled
```

终态：`done`、`expired`、`cancelled`、`rejected`。终态任务不再被派发，也不再次交付。

### 3.3 资源与时间规则

1. 一个任务最多占用一个并发位；节点同时执行数不得超过 `capacity`。
2. `start` 的前提：节点在线、能力匹配、有空闲并发位、所有前驱已成功（`deps ⊆ completed`）、`now < deadline`、目标节点约束满足。
3. 必须在 `deadline` 之前交付：`now < deadline` 才允许 `result`；`now ≥ deadline` 时只能 `expire`。
4. 同一时刻事件顺序：到期（`tick`）→ 完成（`done`）→ 其他输入（`register/offline/request/cancel`）。
5. 每次 `start` 立即计费；任务因下线改派或超时失败，已产生的费用不退还。
6. 一次事件可返回多个动作：先返回本次事件的终态动作（`result/expire/cancelled/reject`），再按队列顺序返回已就绪任务的 `start`。
7. 旧回执：仅当 `done.agent == task.node` 且任务处于 `running` 时接受；否则返回 `[]`，不得释放当前节点资源。
8. 重复请求：任务 ID 已存在时返回 `[]`，不重复派发、不重置状态。
9. 重复注册：在线节点再次 `register` 时更新 `skills/capacity/delay/cost`，保留其 `active` 占用与历史统计；离线节点重新注册视为恢复在线。
10. 等待队列按到达序号排序；节点下线时其执行中任务保留原到达序号重新入队，因此排在后来到达的等待任务之前。
11. 无匹配节点（无在线节点支持该能力，或指定目标不在线/能力不符）立即 `reject`；存在匹配节点但均满载时进入等待队列，待空位释放或节点恢复后调度。
12. `tick` 事件可携带任务 ID，但语义是“检查所有到期任务”：所有 `deadline ≤ now` 的未终态任务按入队顺序返回 `expire`。

## 4. 接口定义

### 4.1 `Switch.step(event) -> list[action]`

输入事件字段：`type`、`time`、`mode`，以及各自附加字段：

| type | 附加字段 | 行为 |
|---|---|---|
| `register` | `agent: {id, skills, capacity, delay, cost}` | 注册或更新节点，随后尝试调度等待任务 |
| `offline` | `id` | 移除节点；执行中任务回队列并改派；返回 `start` 动作列表 |
| `discover` | `skill`, `target`（可空） | 返回 `[["found", [...]]]`，按 ID 升序，包含忙节点 |
| `request` | `task: {id, skill, deadline, deps, target}` | 去重；已过期则 `expire`；无匹配 `reject`；否则入队并尝试调度 |
| `done` | `id`, `agent` | 校验当前执行者；合法则 `result` 并调度等待任务，否则 `[]` |
| `cancel` | `id` | 未终态任务返回 `cancelled` 并释放资源，随后调度等待任务 |
| `tick` | 可选 `id` | 所有到期任务按序 `expire` 并释放资源，随后调度等待任务 |

动作：`["found", ids]`、`["start", task_id, node_id]`、`["result", task_id]`、`["expire", task_id]`、`["reject", task_id]`、`["cancelled", task_id]`。无动作返回 `[]`，不得返回 `None`。

### 4.2 `Switch.snapshot() -> dict`

```json
{"online": ["A", "B"], "waiting": ["T2"], "active": {"T1": "A"}}
```

- `online`：在线节点 ID 升序；
- `waiting`：等待任务 ID，按入队顺序（到达序号）；
- `active`：运行中任务到当前执行节点的映射。

## 5. 调度策略

| 策略 | 候选过滤 | 选择规则 |
|---|---|---|
| `static` | 在线、能力匹配、有空位、目标约束 | 可用节点中 ID 最小者 |
| `random` | 同上 | `random.Random(42)` 固定种子随机选择 |
| `round_robin` | 同上 | 候选按 ID 排序，`cursor % len(pool)`；每次成功派发后 `cursor += 1` |
| `least_load` | 同上 | `busy / capacity` 最小，平局取 ID 最小 |
| `custom` | 上述过滤 + `now + delay < deadline` | 见下 |

`custom` 策略（均衡最早截止期）：

1. 对每个等待任务，仅在满足 `now + delay < deadline` 的候选节点中选择，避免启动必然超时的任务；
2. 任务优先级键 `deadline + 3 × arrival`（同时到达退化为 EDF，到达时间差距大时趋向 FCFS，兼顾严重过载时的归一化时延）；
3. 节点评分（越小越优）：
   `score(n) = (busy_time + remaining_active + delay) / (capacity_time + 0.1 × capacity) + 0.05 × cost/10 + 0.02 × delay/remaining + 0.02 × delay/allowed`
   其中 `busy_time/capacity_time` 为节点累计占用与容量时间（离线期间不累计容量时间），`remaining_active` 为当前执行中任务的剩余耗时估计，`remaining = deadline - now`，`allowed = deadline - arrival`。
4. 每轮在所有“前驱已完成且存在可行节点”的等待任务中选优先级最小者，派给该任务评分最优的可行节点，循环直至无任务可派发。

## 6. 非功能约束

- 仅使用 Python 3.12 标准库与课程提供的 `baselines.py`；
- 标准输出保留给协议（`worker.py` 的 JSON 行），调试信息只能写 `sys.stderr`；
- 单次响应 ≤ 64 KiB，单事件响应 ≤ 4 秒；运行限制 1 CPU / 192 MiB；
- 评测只提取 `student.py`，不得读取评测文件、硬编码答案或绕过调度直接返回结果；
- 相同事件序列与种子下结果确定可复现。

## 7. 验收条件

| 编号 | 验收条件 | 验证方式 |
|---|---|---|
| AC-01 | 注册、重复注册、下线、恢复后的快照正确 | 公开用例 01–04 |
| AC-02 | 按 ID、按能力查询包含忙节点，能力变化后查询同步 | 公开用例 05–08，自测 `test_discover_*` |
| AC-03 | 单次派发、回执关联、指定目标、无路由拒绝 | 公开用例 09–12 |
| AC-04 | 并发关联、三种基线策略排序规则 | 公开用例 13–16 |
| AC-05 | 满载排队、释放再调度、容量为 2 | 公开用例 17–20 |
| AC-06 | 等待前驱、串行唤醒、并行分支与汇合 | 公开用例 21–24，自测 `test_dependency_diamond_*` |
| AC-07 | 到期回收（含无 id 的 `tick` 检查全部到期任务） | 公开用例 25，自测 `test_tick_without_id_*` |
| AC-08 | 取消先返回 `cancelled` 再派发就绪任务并释放资源 | 公开用例 26，自测 `test_cancel_*` |
| AC-09 | 故障改路、旧回执忽略、结果只交付一次、最终资源归零 | 公开用例 27–30，自测 `test_stale_receipt_*`、`test_offline_*` |
| AC-10 | `custom` 不启动无法在截止前完成的任务 | 自测 `test_custom_never_starts_*` |
| AC-11 | 公开测试 30/30；自拟测试全部通过 | `python run_public_tests.py`；`python -m unittest discover -s student_tests -v` |
| AC-12 | 四张对照图、原始数据、脚本与报告齐全且可复现 | `python results/run_experiments.py`；`report/REPORT.docx` |
