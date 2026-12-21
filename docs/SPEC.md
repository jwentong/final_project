# AgentSwitch 系统规格（SPEC）

本文档定义 `student.py` 中应用层交换机的输入、状态、动作与验收条件，作为实现与测试的唯一依据。协议原文见仓库根目录 `PROTOCOL.md`，评分公式见 `SCORING.md`。

## 1. 需求概述

交换机接收三类参与者的事件：

- **请求方**：提交任务（`request`）、取消任务（`cancel`）、查询服务节点（`discover`）。
- **服务节点**：注册或更新能力（`register`）、下线（`offline`），执行完成后由仿真器投递回执（`done`）。
- **仿真器时钟**：到达截止时刻投递 `tick`，要求交换机处理到期任务。

交换机依据能力、容量、截止时间和调度策略选择执行节点，维护等待队列与活动会话，把结果恰好交付一次。所有决策只依赖当前事件与已见事件，不读取评测文件。

## 2. 交换对象与资源

| 对象 | 字段 | 说明 |
|---|---|---|
| 节点 Node | `id`、`skills`、`capacity`、`delay`、`cost` | `capacity` 为并发位总数；`delay` 为单任务执行时长（仿真秒）；`cost` 为每次派发立即支付的费用 |
| 任务 Task | `id`、`skill`、`deadline`、`deps`、`target` | `deadline` 为绝对截止时刻；`deps` 为前驱任务编号；`target` 指定执行节点或为 `null` |
| 并发位 | 节点 `busy` / `capacity` | 每次 `start` 占用 1 位，任务交付、过期或取消时归还 |
| 费用 | 累计派发费用 | 每次 `start` 立即计入节点 `cost`，失败与重试同样计费 |
| 等待队列 | `waiting` | 按任务原始到达序号升序排列（先到先服务） |
| 活动会话 | `active` | 任务编号到执行节点编号的映射 |

## 3. 输入事件

| type | 附加字段 | 处理语义 |
|---|---|---|
| `register` | `agent`（含 `id`、`skills`、`capacity`、`delay`、`cost`） | 新增节点；若节点已存在则更新能力与参数并**保留当前占用**。节点重新上线后占用为 0 |
| `offline` | `id` | 节点下线，释放其占用；其上执行中的任务回到等待队列（按原到达序号插回），允许立即改派 |
| `discover` | `skill`、`target` | 返回在线且能力匹配的节点编号（升序），包含忙节点；`target` 非空时只检查该节点 |
| `request` | `task` | 任务编号重复则忽略并返回 `[]`；无可用匹配立即拒绝；有匹配但无空位或前驱未完成则入队等待 |
| `done` | `id`、`agent` | 仅当 `active[id] == agent` 时为有效回执：交付结果、归还并发位；否则视为旧回执，返回 `[]` |
| `cancel` | `id` | 任务尚未结束（等待中或执行中）才生效：归还资源并确认取消；否则返回 `[]` |
| `tick` | `id` | 将所有 `deadline <= now` 的未结束任务过期，归还资源 |

`reset` 与 `snapshot` 由 `worker.py` 转接：`reset` 新建 `Switch` 实例；`snapshot` 调用 `Switch.snapshot()`。每个业务事件都带 `mode`，同一场景内保持不变。

## 4. 输出动作

一次 `step()` 返回动作列表，无动作返回 `[]`。动作顺序：**先终态动作，再 `start`**。

| 动作 | 含义 |
|---|---|
| `["found", ["A","B"]]` | `discover` 的匹配结果，按编号升序，无匹配为 `[]` |
| `["start", tid, nid]` | 在节点 `nid` 上占用 1 个并发位开始执行任务 `tid` |
| `["result", tid]` | 对应有效 `done` 回执，成功交付并归还并发位 |
| `["expire", tid]` | 到达或超过截止时刻，归还并发位 |
| `["reject", tid]` | 拒绝尚未执行的任务 |
| `["cancelled", tid]` | 确认取消并归还并发位 |

## 5. 内部状态与状态转换

### 5.1 节点

- 属性：`id`、`skills`（集合）、`capacity`、`delay`、`cost`、`busy`、`online`、`last_t`、`online_time`、`busy_time`。
- `online_time` / `busy_time` 累计节点在线期间的容量时间与占用时间（惰性结算：每次访问节点时把 `now - last_t` 区间累加进去），用于自定义策略的公平性判断。
- 状态转换：不存在 → 在线（`register`）→ 离线（`offline`）→ 在线（再次 `register`，保留累计时间，占用清零）。

### 5.2 任务

状态集合：`WAITING`、`ACTIVE`、`DONE`、`EXPIRED`、`REJECTED`、`CANCELLED`。

```
request(重复) ──────────────► 忽略
request ──► 无匹配/目标无效 ──► REJECTED
request ──► WAITING ──start──► ACTIVE ──有效 done──► DONE
                │                │
                │                ├─offline──► WAITING（改派，保留原到达序号）
                │                ├─cancel───► CANCELLED
                │                └─tick─────► EXPIRED
                ├─cancel──► CANCELLED
                └─tick────► EXPIRED
```

- 任务记录保留在 `tasks` 中用于去重与依赖判断；`completed` 集合只记录 `DONE` 的任务。
- 只有 `deps ⊆ completed` 的任务才能被派发；前驱失败的任务一直等待到自身截止时刻过期。

### 5.3 交换机

| 字段 | 类型 | 说明 |
|---|---|---|
| `nodes` | `dict[str, dict]` | 节点表（含离线节点，用于重新上线时保留累计统计） |
| `tasks` | `dict[str, Task]` | 任务表 |
| `seen` | `set[str]` | 已提交过的任务编号（含终态任务），用于重复请求去重 |
| `waiting` | `list[str]` | 等待队列，始终按任务到达序号升序 |
| `active` | `dict[str, str]` | 活动任务 → 执行节点 |
| `completed` | `set[str]` | 成功交付的任务编号 |
| `cursor` | `int` | 轮询游标，`round_robin` 每次成功派发后加 1 |
| `rng` | `random.Random(42)` | `random` 策略的随机源，每个实例固定种子 42 |
| `mode` | `str` | 当前策略，取自事件的 `mode` 字段 |
| `seq` | `int` | 到达序号计数器，每次接受新任务加 1 |

## 6. 处理规则

1. **同刻次序**：仿真器按"超时（`tick`）→ 完成（`done`）→ 其他输入"投递事件，同类按入队次序。交换机逐事件处理；`tick` 到达时把所有 `deadline <= now` 的未结束任务全部过期（按到达序号升序返回 `expire`）。
2. **先到先服务**：调度时按 `waiting` 顺序扫描；跳过前驱未完成的任务，继续检查后面的任务，不因队首阻塞而停止。
3. **无匹配立即拒绝**：`request` 到达时，若无任何在线节点具备该能力（或 `target` 指定的节点不在线、不具备该能力），立即 `reject`。有匹配节点但全部满载时入队等待。`deadline <= now` 的任务直接拒绝。
4. **满载排队**：队列中的任务在每次状态变化后（`register`、`offline`、`request`、`done`、`cancel`、`tick`）重新尝试派发。
5. **故障改派**：`offline` 时，该节点上所有 `ACTIVE` 任务回到 `WAITING`，保留原到达序号，随即参与调度；旧回执因 `active` 已不匹配而被忽略。
6. **过期与完成同刻**：`tick` 先于同刻 `done` 处理，先过期再释放资源，迟到的回执不再交付；`result` 仅在 `now < deadline` 时有效。
7. **唯一交付**：任务终态后从 `active` / `waiting` 移除，再次收到 `done` 返回 `[]`；重复 `request` 返回 `[]`。
8. **取消顺序**：`cancel` 先返回 `["cancelled", tid]`，再派发已就绪的等待任务。
9. **调试输出**：标准输出保留给协议，调试信息只能写入 `sys.stderr`。

## 7. 调度策略

### 7.1 候选过滤（所有策略）

候选节点必须同时满足：在线、`skill ∈ skills`、`target` 为空或等于节点编号、`busy < capacity`。

### 7.2 对照策略（与 `baselines.choose` 一致）

| 策略 | 选择规则 |
|---|---|
| `static` | 候选中编号最小者 |
| `random` | 以固定种子 42 的 `random.Random.choice` 从按编号排序的候选中随机选择 |
| `round_robin` | 按编号排序的候选 `pool[cursor % len(pool)]`，每次成功派发后 `cursor += 1` |
| `least_load` | `(busy / capacity, id)` 最小者 |

四种对照策略不做"能否赶在截止前完成"的过滤：即使当前开始必然过期，也照常 `start`（公开用例 25 的预期行为）。

### 7.3 自定义策略 custom

在候选过滤基础上增加可行性条件：`now + delay < deadline`（严格早于截止时刻交付）。在可行候选中取综合分最小者，平分按编号升序：

```
slack = deadline - now
load  = (busy + 1) / capacity
util  = busy_time / online_time（online_time > 0，含 now - last_t 区间；否则记 0）

score = W1 * (delay / slack)     # 归一化时延：越紧迫越偏向快节点
      + W2 * (cost / 4)          # 成本：4 为评分公式参考值
      + W3 * load                # 瞬时负载均衡
      + W4 * util                # 当前累计利用率：越低越优先，拉平同能力节点的利用率（提升 Jain 公平指数）
```

- 权重经 8 类场景网格搜索标定为 `W1=1.0, W2=0.1, W3=0.5, W4=1.5`。T9 在 seed 1–4 上搜索 36 组权重，当前权重排名第 1/36（mean P 0.7699，均值 J 0.9170），在未参与选参的留出种子 7/13/42 上 mean P 0.7717，高于最好的对照策略 round_robin 的 0.7277；脚本 `results/tune_custom.py`，原始数据 `results/raw/tune_custom.json`。初版公式的 util 曾把 `delay` 预估进分母与分子，导致慢节点即使空闲也被算成高利用率而被饿死（见 `student_tests/` 先失败后通过记录），现已改为当前累计比值。
- 复杂度：每次派发扫描至多 `N` 个候选节点，O(N)；单场景最坏 O(事件数 × N)，`N ≤ 100`，满足单次响应 4 秒、64 KiB 限制。
- 已知反例：综合分在"便宜但慢"与"较贵但快"节点间可能偏向前者；当后续有更紧迫任务到达时，占用慢节点并发位会放大排队，导致后续任务超时。报告给出具体数值反例。

## 8. 模块接口与约束

- 文件：`student.py`，仅依赖 Python 3.12 标准库与教师提供的 `baselines.py`。
- 类：`Switch()`，无参构造；每个场景新建实例。
  - `step(event) -> list`：处理一个业务事件，返回动作列表。
  - `snapshot() -> dict`：返回 `{"online": [升序在线节点], "waiting": [队列顺序任务], "active": {任务: 节点}}`。
- 运行限制：1 CPU、192 MiB 内存、单次响应 4 秒、响应 64 KiB。
- 本地开发解释器：`F:\anaconda\python.exe`（3.13.9，仅用 3.12 兼容语法）；评测环境为 Python 3.12。

## 9. 验收条件

| 编号 | 验收项 | 通过标准 | 验证命令 |
|---|---|---|---|
| A1 | 公开用例 | 30/30 通过 | `python run_public_tests.py` |
| A2 | 第一阶段场景 | 注册 A/B、查询 math、指定节点发 T1，回执仅交付一次，`active` 清空，前后快照正确 | `student_tests/` 对应用例 |
| A3 | 正常与故障路径 | 故障路径第 3 秒改派 B、第 5 秒旧回执返回 `[]`、第 7 秒交付一次，两次派发费用均计入 | `student_tests/` 对应用例 |
| A4 | 边界行为 | 发现含忙节点、重复注册保留占用、无匹配立即拒绝、满载排队、依赖与汇合、重复请求与取消、到期与完成同刻 | 公开用例 5–8、18–28 |
| A5 | 自拟测试 | 至少 3 个，其中 2 个保留先失败后通过的真实提交记录 | `python -m unittest discover -s student_tests` |
| A6 | 策略 | 五种策略均可运行，`demo.py --group 1 --size 20 --seed 42` 无协议错误 | `python demo.py --group 1 --size 20 --seed 42` |
| A7 | 性能 | group 2（100 节点、2000 请求）全部策略正常完成，单次响应 < 4 秒 | `python demo.py --group 2 --seed 42` |
| A8 | 隐藏场景模拟 | group 1–8 多 seed 无 `ValueError`，custom 的 P 值优于各对照策略 | `results/` 复现脚本 |
| A9 | 操作台 | 显示拓扑、动态路径、选路、负载、队列与结果，数据来自同一 `Switch` 的 `snapshot` 与真实事件日志 | `frontend/README.md` 启动命令 |
| A10 | 交付物 | `student.py`、`frontend/`、`student_tests/`、`docs/`、`results/`、`report/REPORT.docx` 齐全，PR 开放且标题合规 | GitHub PR 页面 |
