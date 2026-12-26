# AgentSwitch 系统规格（SPEC）

## 1. 目标与使用场景

AgentSwitch 是一台面向多智能体（AI Agents）任务分发的应用层模拟交换机。任务请求方不直接管理底层执行节点的忙闲与故障状态，只提交所需能力（`skill`）、绝对截止时刻（`deadline`）、前驱任务列表（`deps`）及可选目标节点（`target`）；交换机在有限并发容量与离线扰动下完成服务发现、路径选择、资源占用/释放与结果回执关联。

项目面向三类直接用户：
- **评测端与仿真器**：通过 `worker.py` 的标准输入/输出 JSON 行协议驱动 `student.Switch`，在 30 项公开用例与 8 类隐藏场景中检验协议合法性与调度性能。
- **实验分析者**：通过 `simulator.simulate` 在固定随机种子与相同事件流下对照 `random`、`round_robin`、`least_load` 和 `custom` 四种策略，分析到达率、节点数、故障比例和成本变化。
- **操作台演示者**：通过 `frontend/` 本地网页交互界面操作真实 `Switch` 实例，实时发起请求、修改节点容量、切换节点上下线并观察拓扑路径、队列与指标变化。

系统职责边界与传统交换的分工关系如下：
- **底层分组网络（由仿真器与本地 IPC 抽象）**：承担事件消息的可靠送达与仿真时钟推进，独立记录节点占用时长、累计费用与全局评分，不介入任务级选路与前驱判断。
- **应用层任务交换机（`student.py`）**：只依据当前及此前收到的事件在线决策，负责号码/能力寻址、并发位分配、队列管理、DAG 前驱检查、故障改路、超时清理与过期回执过滤。

## 2. 交换对象与状态数据结构

每次运行或每个用例从独立的 `Switch()` 实例启动，内部维护以下对象与状态集合：

| 对象/集合 | 关键字段与数据结构 | 语义与不变式 |
|---|---|---|
| 在线节点表 `agents` | `id -> {id, skills, skill_set, capacity, delay, cost, busy}` | 仅保存当前在线节点；`0 <= busy <= capacity`（重复注册缩容时保留既有 `busy`，不再新增派发直至低于新 `capacity`）。 |
| 能力倒排索引 `by_skill` | `skill -> set(agent_id)` | 与 `agents` 严格同步；重复注册更新 `skills` 或节点 `offline` 时同步增删。 |
| 活跃任务表 `tasks` | `task_id -> {id, skill, deadline, deps, target, arrival, seq}` | 仅保存尚未进入终态的任务（处于 `waiting` 或 `active`）；`seq` 为单调递增入队序号。 |
| 等待队列 `waiting` | `[task_id, ...]` | 按入队顺序（及中断重入队后的原始 `seq` 顺序）存放已受理、未处于执行中的任务。 |
| 活动会话表 `active` | `task_id -> agent_id` | 记录当前正在执行的任务及其唯一归属节点；`active` 与 `waiting` 互斥。 |
| 已完成集合 `completed` | `set(task_id)` | 仅包含在 `time < deadline` 内成功交付的任务，用于解锁后续任务 `deps`。 |
| 历史去重集 `seen_tasks` | `set(task_id)` | 记录所有曾通过 `request` 到达的任务编号（含已结束任务），保证重复请求幂等忽略。 |
| 调度辅助状态 | `_cursor`（初始 `0`）、`_rng`（`random.Random(42)`）、在线时间积分 `_usage`/`_cap_time`、`_pool_members`、`_agent_finishes`、`_dependents`、`_total_cost`/`_completed_count` | `_cursor` 每次成功派发递增 1；`custom` 策略在每次事件入口推进 `_advance_clock(now)` 同步维护与仿真器同源的利用率积分、活动完成时刻和等待依赖反向索引。 |

## 3. 事件输入、动作输出与状态转换

### 3.1 输入事件与处理语义

所有业务事件均包含 `type`、`time`（仿真秒）和 `mode`（`static` / `random` / `round_robin` / `least_load` / `custom`）；控制事件 `reset` 与 `snapshot` 由 `worker.py` 拦截并分别重建实例或调用 `snapshot()`。

| 事件 `type` | 附加字段 | 状态转换与返回动作约束 |
|---|---|---|
| `register` | `agent: {id, skills, capacity, delay, cost}` | 新增或更新节点能力、容量、时延和费用；重复注册必须保留当前 `busy`，更新能力索引；随后尝试调度已就绪等待任务。 |
| `offline` | `id` | 移除在线节点及能力索引；将该节点上所有 `active` 任务移出执行态并放回 `waiting`（保留既有先后次序），立即尝试改路派发；旧执行已产生成本由仿真器保留，不回退。 |
| `discover` | `skill`, `target`（可选） | 按 `skill` 和可选 `target` 过滤全部在线节点（**包含满载忙节点**），返回 `[["found", sorted_ids]]`，无匹配返回 `[["found", []]]`。 |
| `request` | `task: {id, skill, deadline, deps, target}` | 若 `id` 已在 `seen_tasks`，直接忽略返回 `[]`；否则记入 `seen_tasks`。若 `time >= deadline`，返回 `[["expire", id]]`；若当前不存在满足 `(skill, target)` 的在线节点（含忙节点），立即返回 `[["reject", id]]`；否则入队 `waiting` 并尝试调度。 |
| `done` | `id`, `agent` | 仅当 `active.get(id) == agent` 时有效，否则视为过期或错配回执，静默返回 `[]`。有效回执释放节点并发位、移除 `active` 与 `tasks`；若 `time < deadline`，加入 `completed` 并输出 `["result", id]`，否则输出 `["expire", id]`；之后调度已就绪等待任务。 |
| `cancel` | `id` | 若任务尚未结束，从 `tasks` 移除；处于 `active` 则释放对应节点并发位，处于 `waiting` 则移出队列；先输出 `["cancelled", id]`，再调度已就绪等待任务。已结束或不存在的任务返回 `[]`。 |
| `tick` | 可选 `id` | 扫描全部尚未结束（`active` 或 `waiting`）且 `deadline <= time` 的任务，按入队次序释放占用并输出 `["expire", tid]`；随后调度已就绪等待任务。 |

### 3.2 任务状态机与关键边界规则

单个任务在 `Switch` 内的状态迁移路径严格限定为：
- `NEW` → `EXPIRED`（到达时已 `time >= deadline`）或 `REJECTED`（到达时无匹配在线节点）或 `WAITING`（受理入队）。
- `WAITING` → `ACTIVE`（前驱全部在 `completed`、未到期且选出可用空闲节点，输出 `["start", tid, aid]`）。
- `WAITING` → `EXPIRED`（`tick` 检查到期）或 `CANCELLED`（收到 `cancel`）。
- `ACTIVE` → `COMPLETED`（收到当前归属节点的有效 `done` 且 `time < deadline`，输出 `["result", tid]`）。
- `ACTIVE` → `WAITING`（执行节点 `offline`，解除归属并尝试同刻立即改路进入新 `ACTIVE`）。
- `ACTIVE` → `EXPIRED`（到达截止时刻被 `tick` 回收或 `done` 时 `time >= deadline`）或 `CANCELLED`（收到 `cancel`）。

实现必须同时满足以下边界规则：
1. **终态优先于再调度**：同一事件中，必须先输出终态动作（`result`、`expire`、`cancelled`），再输出由资源释放或前驱满足触发的 `start` 动作。
2. **非阻塞等待队列**：调度遍历等待队列时，若队首任务因前驱未完成或指定节点/能力满载而暂不可派发，必须跳过它并继续检查后续已就绪任务，不能阻塞无依赖任务。
3. **同刻优先级**：仿真器事件堆优先级为 `tick (-1) < done (0) < 其他业务事件 (1)`，同类事件按入队先后处理；任务交付必须严格满足 `now < deadline`。
4. **单次交付唯一性**：任一任务最多产生一次 `result` 终态；故障改路后，旧节点的延迟 `done` 回执因不匹配 `active[tid]` 被忽略，不会重复释放新节点并发位或重复交付。

## 4. 路由策略与资源约束

### 4.1 策略接口

- `static`：从满足能力、目标和空闲条件的候选节点中选 ID 字典序最小者。
- `random`：调用 `baselines.choose`，使用交换机内部独立 `random.Random(42)` 实例随机选择。
- `round_robin`：调用 `baselines.choose`，游标初值为 `0`，每次成功派发后加 `1`。
- `least_load`：调用 `baselines.choose`，按 `(busy / capacity, id)` 升序选择。
- `custom`：隐藏评测（H1–H8）专用在线边际收益调度策略（Marginal-Gain Online Scheduler）。该策略仅使用当前及历史已接收事件进行在线决策，优化目标与评分函数一致：

$$P = 0.40 R + 0.25(1 - L) + R \cdot \left[0.20 \min\!\left(1, \frac{4}{C}\right) + 0.15 J\right]$$

其中 $R$ 为按时完成率，$L$ 为全量任务平均归一化时延（失败任务记 $1$），$C$ 为单位成功任务成本（含失败与重派费用），$J$ 为同能力组节点利用率的 Jain 公平指数均值。实现由五个解耦子机制构成（仅在 `mode == "custom"` 路径启用，不影响其余四种模式的 FIFO 语义）：
1. **严格截止时间可行性门控**：仅向满足 `now + delay < deadline` 的空闲节点派发，拒绝把任务送入必超时节点而浪费并发位与费用；若存在等待中的下游依赖且可满足更紧的有效截止时间 `eff_dl`，优先从满足 `now + delay < eff_dl` 的子集中选路。
2. **精确在线资源/成本/公平性记账**：每次 `step()` 依据 `dt = now - _last_time` 累计 `_usage[a] += dt * busy` 与 `_cap_time[a] += dt * capacity`，并维护活动任务预计完成时刻 `_agent_finishes[a]`、按主能力分组的历史成员表 `_pool_members` 及累计派发费用 `_total_cost`。
3. **DAG 关键路径有效截止时间反向传播与根优先**：利用反向依赖索引 `_dependents`（深度上限 4），对等待前驱计算有效截止时间 $\text{eff\_dl}(p) = \min(\text{dl}(p), \min_c(\text{eff\_dl}(c) - d_{\min}(c.\text{skill})))$ 与下游权重 $w(p) = 1 + 0.6 \sum_c w(c)$；一旦检测到场景含依赖任务（`_dag_requests > 0`），对无前驱根任务提高时延敏感度（`lat_mult = 4.0`，附加 `0.12 * delay` 惩罚），防止慢节点拖垮后续汇合链路。
4. **基于精确并发槽位堆的 Moore-Hodgson 过载削峰**：对存在空闲槽位的能力组，先过滤 `now + min_delay < deadline` 的就绪任务并按 `(eff_dl, -dag_w, deadline, seq)` 升序排列，再构建该能力组全部在线并发槽位最早完成时刻小顶堆仿真 EDF 分配；当预测完成时刻超期时，按归一化等待占比 `((now + avg_d - arrival) / allowance) / dag_w` 弹出收益最低的任务至 `shed` 队列，保证主队列 `accepted` 维持最大可完成子集。
5. **统一边际收益评分与非过载选择性等待**：结合当前平均费用估算 $\hat{C}$ 计算成本影子价格 $\lambda_C$（$\hat{C} \ge 4$ 时按 $\frac{0.80}{\hat{C}^2}$ 并附加超标加速项，$\hat{C} < 4$ 时按指数衰减至底值 `0.002`）与同能力组 Jain 指数精确增量 $\Delta J_a$，计算统一边际收益分 $S(a, t_s)$。在非过载且未指定 `target`、队尾压力可控（剩余队列长度 $\le 1.5 \sum \text{capacity}$）时，若某忙节点释放后的完成时刻与费用严格 Pareto 占优当前最优空闲节点，或在留足 `3 s` 截止裕度下综合得分高出至少 `0.04`（含每秒 `0.015` 等待风险折减），则选择性等待该忙节点释放。

策略单次事件时钟推进为 $O(M)$，能力组排序与槽位堆仿真为 $O(Q_s \log(Q_s + C_s))$（无空闲位时 $O(K_s)$ 快速跳过），单任务选路为 $O(K_s)$，空间复杂度为 $O(N_{\text{seen}} + M)$；其中 $M$ 为在线节点数，$K_s$、$C_s$、$Q_s$ 分别为能力 $s$ 的节点数、槽位数与就绪等待数。该策略在非预测突发故障（占优快廉节点刚承接并发突发并触发选择性等待后突然离线）下存在已知退化场景，已在对照实验反例中定量复现与分析。

### 4.2 运行环境与安全约束

- 核心交换机 `student.py` 仅允许依赖 Python 3.12 标准库及仓库内 `baselines.py`（兼容本地 Python 3.11 / 3.13 运行）。
- 标准输出 `sys.stdout` 严格保留给 `worker.py` 的 JSON 行协议，禁止写入任何调试日志；调试信息只能输出到 `sys.stderr`。
- 评测沙箱限制：禁网（`--network=none`）、只读文件系统、1 CPU、192 MiB 内存、单步响应超时 4 秒、单条响应上限 64 KiB。
- 严格在线决策，禁止读取评测脚本或私有数据、禁止硬编码用例结果、禁止伪造仿真输出。

## 5. 模块接口与目录分工

| 模块路径 | 接口与职责 | 依赖限制 |
|---|---|---|
| `student.py` | 暴露 `Switch` 类：`step(self, event: dict) -> list` 与 `snapshot(self) -> dict`（返回 `{"online": [...], "waiting": [...], "active": {...}}`）。 | 仅 Python 标准库 + `baselines.py` |
| `frontend/server.py` 等 | 本地 Web 操作台后端与静态页面，直接实例化并调用真实 `student.Switch`，维护事件时钟与指标统计，提供一键场景、动态上下线、容量修改与事件追踪。 | 仅 Python 标准库 + 原生 HTML/CSS/JS |
| `student_tests/` | 不少于 3 项自拟独立测试（覆盖协议边界与 `custom` 策略），并在 `student_tests/evidence/` 保留至少 2 项真实“先失败后通过”原始日志。 | `unittest` / 标准库（兼容 `pytest`） |
| `results/` | 复现实验脚本、结构/时序图生成脚本、原始 CSV/JSON 数据与 300 DPI 对照图表。 | Python + `matplotlib` / `numpy` |
| `docs/` 与 `report/REPORT.docx` | `SPEC.md`、`PLAN.md`、`AI_LOG.md`、`ACCEPTANCE.md` 及基于学校模板填写的最终 Word 报告（不含手写签名扫描件）。 | Markdown / Word |

## 6. 可验证的验收条件（AC）

| 编号 | 验收条件 | 验证命令或检查方式 | 通过判据 |
|---|---|---|---|
| AC01 | 公开协议全量通过 | `python run_public_tests.py` | 输出 `通过 30/30，基础功能 50.00/50`，30 项动作与快照逐步一致。 |
| AC02 | 注册更新与能力发现边界 | `student_tests/test_agentswitch_suite.py`（T1） | 重复注册保留 `busy` 并更新 `skills/capacity/delay/cost`；`discover` 包含忙节点且按 ID 升序。 |
| AC03 | 同刻排序与取消非阻塞释放 | `student_tests/test_agentswitch_suite.py`（T2） | 同刻 `tick` 先于 `done`；多任务同刻到期按入队序输出；`cancel` 先出 `cancelled` 再跳过未就绪 DAG 任务调度后续任务。 |
| AC04 | 故障改路、旧回执过滤与计费 | `student_tests/test_agentswitch_suite.py`（T3） | 节点离线立即改派，旧节点 `done` 返回 `[]`，恢复注册立即唤醒等待队列，仿真器累计两次派发费用。 |
| AC05 | DAG 并行汇合与重复 ID 幂等 | `student_tests/test_agentswitch_suite.py`（T4） | 根任务解锁双分支并发，双分支全部完成后触发汇合任务；重复 ID 在任何生命周期阶段均返回 `[]`。 |
| AC06 | 自主策略截止期可行性与选路 | `student_tests/test_agentswitch_suite.py`（T5） | 紧迫任务切至快速节点，宽松任务兼顾成本，不把任务派给 `now + delay >= deadline` 的必超时节点。 |
| AC07 | 隐藏场景 H1–H8 合法性与性能 | `student_tests/test_agentswitch_suite.py`（T6）及 `results/run_experiments.py` | 8 类场景零 `ValueError` 协议违例，综合分 $P$ 稳定高于 `random`/`round_robin`/`least_load`。 |
| AC08 | 资源与标准库合规 | 静态导入检查 + H2（100 节点 / 2000 请求）实测 | 仅导入标准库与 `baselines`，无 `stdout` 杂输出，单步耗时远低于 4 s，内存远低于 192 MiB。 |
| AC09 | 真实“先失败后通过”TDD 证据 | `student_tests/evidence/fail_run_v1.txt` 与 `pass_run_v2.txt` | 保留至少 2 项对 v1 实测失败、经 v2 修复后通过的原始终端输出与命令记录。 |
| AC10 | 交互操作台驱动真实 `Switch` | 启动 `python frontend/server.py` 并调用接口核验 | 支持发起请求、上下线切换、容量修改与 5 种策略切换，所有拓扑与队列状态来自 `Switch.snapshot()`。 |
| AC11 | 四张必选对照图与反例复现 | `results/run_experiments.py` 与 `results/all_results.json` | 完整生成到达率、节点数（含成功率）、故障比例、单位成本及反例图，重复运行数据完全一致。 |
| AC12 | 报告与文档交付完整且规范 | `report/REPORT.docx` 导出 PDF 逐页视觉核查 + `docs/*.md` | 保留学校首页表格与空白签名栏，正文覆盖评分 5 大维度，全部数据与本地实测文件逐项吻合，不改教师原文件。 |
