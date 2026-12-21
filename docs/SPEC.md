# 系统规格 — AgentSwitch 应用层交换机

## 1. 用户需求

请求方只知道“要做什么”（能力 skill），不知道“谁来做”（节点 ID）。交换机需要：

1. 维护节点注册表与能力索引，支持节点上线、下线、能力变更查询。
2. 按能力（可选叠加指定 ID）解析出候选节点，在容量、截止时间约束下选一个派发。
3. 跟踪每个任务的执行会话，把回执与请求关联，保证同一任务只交付一次。
4. 处理故障改路、超时、取消、重复请求、前驱依赖。
5. 通过 `snapshot()` 对外暴露可观测状态，供操作台与评测核验。
6. 用同一个 `Switch` 实例支撑 static / random / round_robin / least_load / custom 五种选路模式。

## 2. 交换对象与电话交换的对应

| 电话交换概念 | 本系统对应物 |
|---|---|
| 号码 | 节点 ID（`agent.id`）；能力名 `skill` 相当于号段/业务码 |
| 号码分析 | `discover` 按能力（和可选 target）解析候选节点 |
| 信令 | register / discover / request / done / cancel / tick 与 found / start / result / reject / expire / cancelled |
| 接续 | `start` 在节点上占用一个并发位（话路） |
| 话路释放 | result / expire / cancelled / 改路时归还并发位 |
| 话单计费 | 每次 `start` 立即按节点 `cost` 计费，改路重新派发再计一次 |
| 故障处理 | `offline` 后原执行中任务回等待队列，可立即改路；旧回执作废 |

分层：底层分组传输只负责事件与动作的传递（`worker.py` 的 stdin/stdout），本交换机只做应用层调度决策，不涉及重传与路由。

## 3. 模块与接口

- `student.py`：唯一被评测提取的文件，只依赖 Python 3.12 标准库与 `baselines.py`。
  - `Switch.step(event) -> list`：处理一个事件，返回动作列表；无动作返回 `[]`（不得返回 None）。
  - `Switch.snapshot() -> dict`：`{"online": [...], "waiting": [...], "active": {...}}`。
- `worker.py`：把每行 JSON 事件转给 Switch，`reset` 新建实例，`snapshot` 转调 `snapshot()`。
- `baselines.choose(candidates, strategy, cursor, rng)`：教师提供，候选表需先过滤离线/能力不符/满载。
- `frontend/`：操作台，只读 `snapshot()` 与事件流，不参与评分。

## 4. 输入事件

所有业务事件含 `type`、`time`、`mode`。

| type | 字段 | 语义 |
|---|---|---|
| register | agent{id, skills, capacity, delay, cost} | 注册或更新节点；重复注册只更新能力，已占用并发位保留 |
| offline | id | 节点下线：移出在线表，其执行中任务回到等待队列并可立即改路；已发生的计算仍计费 |
| discover | skill, target | 按能力（target 非空时再按 ID）查询在线节点，包含忙节点 |
| request | task{id, skill, deadline, deps, target} | 新任务；id 全局唯一，重复 id 忽略 |
| done | id, agent | 执行节点回执；只接受与当前执行节点匹配、且不早于本次派发预计完成时刻的回执 |
| cancel | id | 取消尚未结束的任务并释放占用 |
| tick | 可带 id | 检查所有到期任务；带 id 时该任务的时钟已到 |

## 5. 输出动作

| 动作 | 语义 |
|---|---|
| `["found", [ids...]]` | discover 的应答，ID 升序；无匹配返回 `[]` |
| `["start", T, N]` | 在节点 N 上占用一个并发位开始执行，立即计费，完成时刻 = now + N.delay |
| `["result", T]` | 回执交付成功，释放占用，任务终态 |
| `["expire", T]` | 到达截止时间，释放占用，任务终态 |
| `["reject", T]` | 拒绝尚未执行的任务，终态 |
| `["cancelled", T]` | 确认取消，终态 |

一次事件可返回多个动作：**先返回终态动作（result/expire/reject/cancelled），再调度已就绪的等待任务**。

## 6. 任务状态机

```text
NEW --request--> WAITING --start--> RUNNING --done--> DONE
                   |  |                 |
                   |  |                 +--offline--> WAITING（改路）
                   |  +--deadline--> EXPIRED
                   +--cancel--> CANCELLED
NEW --无可用节点--> REJECTED
```

- 四种终态之后，对该任务编号不再产生任何动作。
- 每个任务最多产生一次 `result`。

## 7. 调度规则

1. 候选集 = 在线 ∩ 能力匹配 ∩（target 为空或等于该节点）∩ busy < capacity。
2. 无匹配立即 `reject`（没有任何在线节点具备该能力，或指定 target 不可用）。
3. 匹配节点全忙则入等待队列，队尾入队，先到先服务。
4. 队列调度时跳过前驱未全部成功完成的任务；只有所有前驱都交付成功后才可派发子任务。
5. 派发时机：request 处理完、终态动作释放资源后、offline 改路时、register 后、cancel 后、tick 处理完。
6. 选路策略：
   - `static`：可用节点中 ID 最小者。
   - `random`：固定种子 42 的 `random.Random(42)`，在 ID 升序候选表中随机取。
   - `round_robin`：游标从 0 开始，成功派发一次游标 +1，游标在 Switch 实例内维护。
   - `least_load`：先比 busy/capacity 比值，再比 ID。
   - `custom`：见第 8 节。
7. 单次事件可连续派发多个任务，派发顺序按等待队列入队次序。

## 8. custom 策略

排序键为三层元组：

```text
(是否迟到, 0.50×负载率 + 0.30×归一化费用 + 0.20×紧迫度, 节点耗时, 节点 ID)
```

- 是否迟到：`now + delay >= deadline` 记为 1，否则 0；迟到项先被淘汰，避免把任务交给注定超时的节点。
- 负载率：`busy / capacity`，兼顾 Jain 公平指数。
- 归一化费用：`cost / 10`，场景中费用上限为 10。
- 紧迫度：`1 - (deadline - 预计完成时刻) / (deadline - now)`，越接近截止越大。

复杂度：单个候选集 O(k)，k 为同能力可用节点数；整体派发为 O(队列长度 × k)。
已知较差场景：当所有低费用节点都已满载时，custom 退化成按负载率选择，与 least_load 接近；若费用差异极大而耗时差异很小，它会持续偏向便宜节点，导致该节点排队变长。

## 9. 资源约束

- 每个节点有 `capacity` 个并发位，在线期间总占用不得超过 capacity。
- 每个任务执行占 1 个并发位，终态或改路时归还。
- 一次派发立即支付该节点 `cost`，包含失败与重试（改路两次派发计两次费用）。
- 交付判定为 `now < deadline`；`now == deadline` 视为超时。

## 10. 时间与事件顺序

- 时间单位为仿真秒，只单调不减；Switch 不自行推进时钟，禁止 sleep 与多线程。
- 同一时刻处理顺序：**超时 → 完成 → 其他输入**；同类按入队次序。
- `tick` 处理：把所有 running 或 waiting 中 `now >= deadline` 的任务置为 expire（running 的先释放并发位）。
- 旧回执：`done` 必须来自当前执行节点，且到达时刻不早于本次派发的预计完成时刻；否则视为中断前的旧回执，静默丢弃。

## 11. 错误与边界处理

| 情形 | 期望行为 |
|---|---|
| 重复 request（同 id） | 返回 `[]`，不重复派发 |
| request 到达时已过截止 | 直接 `expire`（不派发） |
| done 的 id 不在运行中 / 节点不符 / 早于预计完成时刻 | 返回 `[]` |
| cancel 未知或已终态的 id | 返回 `[]` |
| discover 无匹配 | `[["found", []]]` |
| 同一事件既取消又释放出空位 | 先返回 `cancelled`，再派发已就绪等待任务 |
| deps 指向永不成功的任务 | 该任务排队直到自身超时，不报错 |

## 12. 运行限制

- 仅标准库 + `baselines.py`；标准输出只写协议，调试写 `sys.stderr`。
- 单次响应 ≤ 64 KiB、≤ 4 秒；评测环境 192 MiB 内存、1 CPU。
- 单事件处理为 O(任务数 × 候选节点数)，2000 请求规模实测 4 秒内完成。

## 13. 可验证验收条件

| 编号 | 场景 | 判定点 |
|---|---|---|
| 01-04 | 注册 / 重复注册 / 下线 / 恢复 | snapshot 的 online 集与升序 |
| 05-08 | 按 ID、按能力、能力缺失、能力变化 | found 的 ID 升序与空表 |
| 09-13 | 转发、回执关联、指定接收端、无路由、并发关联 | start/result/reject 归属正确 |
| 14-17 | 静态排序、最小负载、轮询、自定义唯一可用 | 选路符合策略定义 |
| 18-21 | 满载排队、释放再调度、容量为二、释放归属 | waiting/active 快照与“先 result 后 start” |
| 22-24 | 等待前驱、串行唤醒、并行汇合 | 前驱未完成不派发 |
| 25-26 | 超时、取消 | expire / cancelled 后资源释放 |
| 27-28 | 故障改路、运行快照 | offline 后立即改派、旧回执忽略 |
| 29-30 | 重复请求、过期回执 | 幂等与唯一交付 |

补充自检：

1. `python run_public_tests.py` 通过 30/30（实测 50.00/50）。
2. 每次 step 返回 list，无动作时 `[]`。
3. 每个任务最多一个 result / expire / cancelled。
4. 任意时刻同一节点 active 数 ≤ capacity（`student_tests` 每步断言）。
5. `python demo.py --group 1|6|8` 四种策略均不抛异常。