# AgentSwitch 系统规格说明书（SPEC）

- **项目名称**：面向 AI Agents 的智能交换网络设计与仿真（AgentSwitch）
- **作者 / 学号**：尹俊杰 / 2024280377
- **运行环境**：Python 3.12（核心交换机仅使用标准库及教师提供的 `baselines.py`）

---

## 1. 系统定位与电话交换原理映射

AgentSwitch 是一台工作在**应用层**的智能体任务交换机：底层分组网络仅负责事件消息的可靠传递，交换机维护在线节点注册表、能力索引、等待队列与活动会话表，在有限并发容量与截止时间约束下完成任务选路、派发、回执关联及故障恢复。

| 传统数字程控电话交换概念 | AgentSwitch 应用层任务交换实现 |
|---|---|
| 用户号码 / 号码分析 | 节点 ID（`target` 指定寻址）或服务能力（`skill` 按能力发现与路由） |
| 呼叫信令与接续流程 | `register` / `offline` / `discover` / `request` / `done` / `cancel` / `tick` 事件驱动状态转换 |
| 话路 / 中继占用与释放 | 节点并发位（`busy / capacity`）：`start` 占 1 位，`result` / `expire` / `cancelled` / `offline` 释放 |
| 路由选择与溢出控制 | `static` / `random` / `round_robin` / `least_load` / `custom` 策略；无匹配拒绝、满载排队、故障改路 |
| 话单（CDR）与计费统计 | 每次 `start` 独立记账 `cost`（含失败与重试），按完成率 $R$、归一化时延 $L$、成本 $C$ 与公平性 $J$ 统计 |

---

## 2. 交换对象与数据结构

1. **服务节点（Agent）**：`id`（唯一标识）、`skills`（能力集合）、`capacity`（最大并发数）、`delay`（单次处理时延，仿真秒）、`cost`（单次派发成本），运行态维护当前并发占用 `busy` 及累计在线容量时间 `capacity_time`、累计占用时间 `usage_time`。
2. **任务（Task）**：`id`（全局唯一）、`skill`（所需能力）、`deadline`（绝对截止时刻，必须满足交付时刻 `t < deadline`）、`deps`（前驱任务编号列表）、`target`（可选指定节点 ID 或 `null`），以及到达时刻 `submit_time` 与入队序号。
3. **核心状态集合**：
   - `nodes`：在线节点表（支持 `register` 更新能力并保留原占用、`offline` 移除节点）。
   - `waiting`：等待队列（保持入队顺序；包含因满载或前驱未完成而暂存的任务）。
   - `active`：活动会话映射 `task_id -> (node_id, expected_finish)`，用于核验回执归属并忽略旧回执。
   - `completed` / `finished`：已成功交付任务集合（用于解锁后继 `deps`）及所有已入系统任务编号集合（用于拦截重复请求、确保单任务最多交付一次）。

---

## 3. 事件输入、状态转换与动作输出契约

所有 `step(event)` 调用均在 4 秒、64 KiB 以内返回动作列表（无动作返回 `[]`），标准输出仅保留给 `worker.py` 协议通信。

| 输入事件 | 状态转换与处理规则 | 预期返回动作 |
|---|---|---|
| `register` | 注册新节点；若节点已在线则更新 `skills`/`capacity`/`delay`/`cost` 并保留现有 `busy` 占用。若有等待任务就绪且有空位，触发调度。 | `[]` 或 `[["start", ...], ...]` |
| `offline` | 将节点移出在线表，清零其占用，将其上所有活动任务退回等待队列并立即尝试改路派发（已支付费用不回退）。 | `[]` 或 `[["start", ...], ...]` |
| `discover` | 按 `skill` 与可选 `target` 查询全部在线节点（**包含忙节点**），按节点 ID 升序排列。 | `[["found", [id1, ...]]]` |
| `request` | 重复 ID 直接忽略返回 `[]`；已过截止时刻返回 `expire`；非 `custom` 模式下无任何匹配在线节点立即 `reject`；否则入等待队列并尝试调度。 | `[]`、`[["reject", tid]]` 或 `[["start", tid, aid]]` |
| `done` | 仅当 `tid` 在 `active` 中且 `active[tid] == agent` 时生效；若 `time < deadline` 则释放并发位、记为完成、返回 `result` 并尝试调度就绪任务；旧回执静默忽略。 | `[]` 或 `[["result", tid], ...]` |
| `cancel` | 撤销未结束任务：若在 `active` 则释放节点并发位，若在 `waiting` 则移除；先返回 `cancelled`，再尝试调度因释放资源而就绪的等待任务。 | `[]` 或 `[["cancelled", tid], ...]` |
| `tick` | 按入队次序扫描全部 `deadline <= time` 的未结束任务（含执行中与等待中），释放占用、发出 `expire`，随后调度因空位释放而就绪的等待任务。 | `[]` 或 `[["expire", ...], ...]` |

### 状态转换约束与优先级
- **同刻次序**：同一仿真时刻依次处理超时（`tick`）、完成（`done`）、其他输入；同类事件按入队顺序处理。
- **终态优先**：单次 `step()` 若同时产生终态动作与新派发动作，必须先输出终态动作（`result` / `expire` / `cancelled`），再输出 `start`。
- **前驱与唯一交付**：仅当 `deps ⊆ completed` 时任务才可派发；单个任务生命周期内最多返回一次 `result`。
- **快照契约**：`snapshot()` 返回 `{"online": sorted(ids), "waiting": [按入队顺序], "active": {tid: aid}}`。

---

## 4. 路由策略接口规范

- `static`：可用候选节点（在线、能力匹配、满足 `target`、未满载）中取 ID 最小者。
- `random`：使用每个 `Switch` 实例独立的 `random.Random(42)` 调用 `baselines.choose`。
- `round_robin`：游标 `cursor` 从 0 起算，经 `baselines.choose` 选路，每次成功 `start` 后递增 1。
- `least_load`：经 `baselines.choose` 按 `(busy / capacity, id)` 最小选路。
- `custom`：面向复合目标 $P = 0.40R + 0.25(1-L) + R[0.20\min(1,4/C)+0.15J]$ 的在线边际效用与 DAG 关键路径调度算法（含可行性截止门控 `now + delay < deadline`、快贵节点保护与在线 Jain 公平性感知）。

---

## 5. 可验证验收条件

1. **公开用例验收**：`python run_public_tests.py` 达到 **30/30**（基础功能 50.00/50）。
2. **协议健壮性验收**：`student_tests/` 包含不少于 3 项自拟边界测试（涵盖同刻超时与回执、重复注册能力变更保占用、DAG 关键路径与不可达截止过滤、故障恢复及并发满载），其中至少 2 项保留“先失败、修复后通过”的真实开发证据。
3. **性能对比验收**：在 `simulator.py` 的 H1–H8 场景及异构紧时限压力测试中，`custom` 策略在无任何协议错误的前提下稳定优于三种基准策略均值 $B$。
4. **操作台与实验验收**：`frontend/` 可连接真实 `Switch` 实例交互演示；`results/` 保存可复现脚本、原始数据及 4 张对照实验图；`report/REPORT.docx` 按学校模板完整撰写且不含公开手写签名。
