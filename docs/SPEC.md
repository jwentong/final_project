# AgentSwitch 系统规格（SPEC）

## 1. 目标与范围

实现 `student.py` 中 `Switch.step(event)` 与 `Switch.snapshot()`，得到一台应用层“任务交换机”：

- **输入**：业务事件 `register / offline / discover / request / done / cancel / tick`；
- **输出**：一次事件对应的动作列表（`found / start / result / expire / reject / cancelled`），无动作时返回 `[]`；
- **资源约束**：每个节点有 `capacity` 个并发位；任务只能被派到 在线、能力匹配、target 兼容且仍有空位的节点；
- **运行约束**：只使用 Python 3.12 标准库和教师提供的 `baselines.py`；标准输出留给协议（调试信息写 `sys.stderr`）；单次响应 < 4 s、< 64 KiB。

## 2. 交换对象（电话交换 → 任务交换）

| 数字程控电话交换 | AgentSwitch |
|---|---|
| 拨打分机号码 | `task.target` 指定节点 id（可为 `null`，按能力选路） |
| 号码分析 / 路由 | 按 `skill` 匹配在线节点并选路（static/random/round_robin/least_load/custom） |
| 振铃、应答、挂机等信令 | `register / discover / request / done / online-offline / cancel / tick` |
| 话路占用与释放 | 节点的并发位 `capacity`：`start` 占用，`result / expire / cancelled / offline` 释放 |
| 话单与计费 | 每次 `start` 立即计入 `cost`；失败、重试、改派都照常计费 |

## 3. 状态与数据结构

| 容器 | 含义 |
|---|---|
| `nodes: dict` | 在线节点：`{id, skills, capacity, delay, cost}`；`offline` 删除，重新 `register` 恢复 |
| `load: dict` | 每个节点的已占用并发位（重复注册保留已有占用） |
| `tasks: dict` | 任务表：`{task, arrival, seq, state}` |
| `waiting: list` | 等待队列（task id，按入队顺序）；包含“依赖未满足”和“节点满载”两类任务 |
| `active: dict` | 活动会话：`task id -> node id` |
| `completed: set` | 已成功交付（`result`）的任务集合，用于判断 `deps` 是否满足 |
| `seen: set` | 出现过的任务 id，用于“重复编号忽略” |
| `cursor: int` | round_robin 游标（从 0 开始，每次成功派发后 +1） |
| `rng` | `random.Random(42)`，random 策略使用 |
| `usage / cap_time` | 时间加权的累计占用 / 容量，仅用于 custom 的公平性评分 |

任务状态机：

```
            (有匹配)                 start                  done(当前执行者)
 新请求 ─────────────► waiting ─────────────► running ───────────────────► done
   │                     │   ▲                    │
   │(无匹配)             │   │ offline(回队首)     ├─ tick(deadline 到) ─► expired
   ▼                     ├───┴────────────────────┤
 rejected                │                        └─ cancel ─────────────► cancelled
                         └──── cancel（未运行）──► cancelled
```

## 4. 事件处理规则（必须满足）

| 事件 | 处理 | 返回动作 |
|---|---|---|
| `register` | 新增/更新节点属性（skills、capacity、delay、cost），保留已有 load；随后尝试调度等待任务 | 视情况 `start...` |
| `offline` | 删除节点；该节点上执行中的任务回到等待队列（按原 seq 排在队首），load 清零；随后调度 | 视情况 `start...` |
| `discover` | 在线节点中按 `skill` 和可选 `target` 过滤（包含忙节点），id 升序 | `[["found", [...]]]` |
| `request` | 重复 id 忽略；无任何匹配节点（在线、skill、target）立即拒绝；否则入等待队列并尝试调度 | `[]` / `[["reject", id]]` / `start...` |
| `done` | 仅当 `active[id] == agent` 时接受：交付 `result`、释放并发位、加入 `completed`；旧执行者的回执忽略 | `[["result", id], ...start...]` |
| `cancel` | 运行中：`cancelled` 并释放并发位；等待中：`cancelled` 并移出队列；随后调度 | `[["cancelled", id], ...start...]` |
| `tick` | 把所有 `deadline <= now` 的 waiting/running 任务按 seq 置为过期（expire）；随后调度 | `expire...` → `start...` |
| 其它 | 忽略 | `[]` |

补充规则：

- 一次事件可以返回多个动作：**先返回终态动作**（result/expire/reject/cancelled/found），**再调度已就绪的等待任务**（start）。
- 同一时刻的顺序：`tick(-1) → done(0) → 其它(1)`，由仿真器的堆优先级保证；同类按入队次序。
- `start` 要求：`now < deadline`、`now + delay < deadline`（custom 显式过滤）、任务不在 running、`deps` 全部在 `completed` 中、节点有空位、skill 匹配、target 兼容。
- 只有所有前驱**成功**后才能派发子任务；依赖失败的任务留在队列中直到过期。
- 对单个任务最多交付一次（`result` 后从 active 移除）。

## 5. 选路规则

候选集：`candidates = {n ∈ nodes | skill ∈ n.skills ∧ (target 为 None 或 n.id=target) ∧ load[n] < n.capacity}`

| 策略 | 规则 |
|---|---|
| `static` | 可用节点中 id 最小者 |
| `random` | `random.Random(42)` 从候选中随机选择 |
| `round_robin` | 候选按 id 排序，取 `pool[cursor % len(pool)]`；每次成功派发 cursor +1 |
| `least_load` | `min((load/capacity, id))` |
| `custom` | 见下（本实现的自定义策略） |

默认模式（非 custom）采用 **FIFO**：按 `waiting` 顺序，跳过 `deps` 未完成的任务，选择可服务的节点；找到一个可派发的任务即执行 `start`，再继续扫描。

## 6. custom 自定义选路

**选路依据**（对每个等待中的就绪任务 × 每个有空位的候选节点打分）：

1. 可行性过滤：`now + delay < deadline`，来不及的不派发（避免白花成本、占住并发位）；
2. 候选评分：

```
score(t, n) = W_DELAY · delay / (deadline − now)
            + W_COST  · cost / 4
            + W_LOAD  · (load[n] + 1) / capacity
            + W_UTIL  · utilization[n]        (utilization[n] = usage[n] / cap_time[n])
```

   其中 `W_DELAY=1.0, W_COST=0.35, W_LOAD=0.30, W_UTIL=12.0`；
3. 任务优先级：**EDF**（截止时间早的任务优先；同 deadline 者取分低者，再按节点 id 字典序）。

**复杂度**：单次 `_pick_custom` 需扫描等待队列 W 个任务，对每个就绪任务遍历其同能力候选节点 m 个 → `O(W·m)`。一次成功派发后重复扫描，最坏 `O(k·W·m)`（k 为该事件派出的任务数）。`snapshot()` 为 `O(N + W)`；`_account` 每事件 `O(N)`。在隐藏评测规模（N≤100，请求≤2000）下远低于 4 s 限制。

**一个表现较差的场景**：H4 热点业务（80% 请求集中在一个能力，供给远小于需求）下，custom 的 P≈0.32，与其它策略一样都被容量限制——此时无论怎么选路多数任务都注定超时。另外在实验 2 中节点数=12、负载较轻时，custom 的平均服务时延为 3.81 s，略高于 static 的 3.33 s（custom 的成本/公平项有时选了慢一点的节点）。说明本策略并非在所有工况都最优。

## 7. 模块接口

```python
class Switch:
    def step(self, event: dict) -> list: ...
    def snapshot(self) -> dict:
        # {"online": [...升序], "waiting": [...入队序], "active": {task_id: node_id}}
```

## 8. 可验证的验收条件

1. `python run_public_tests.py` → **30/30**（基础功能 50/50）。证据：`docs/evidence/public_after_impl.txt`；
2. `python -m unittest discover -s student_tests -v` → **8/8 OK**。证据：`docs/evidence/student_tests_after.txt`；
3. 原始 stub 上：公开测试 0/30、自拟测试 8 failures（先失败证据：`docs/evidence/public_stub_before.txt`、`student_tests_before.txt`）；
4. `python frontend/app.py --demo` 能显示节点拓扑、负载、等待队列、活动会话与结果（`docs/evidence/frontend_demo.txt`）；
5. `python results/experiments.py` / `group_benchmark.py` 可复现 4 张对照图数据；
6. `snapshot()` 的结构与排序符合 PROTOCOL.md；隐藏评测（custom）无协议错误。
