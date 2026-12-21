# 系统规格

列出用户需求、交换对象、状态转换、资源约束、模块接口及可验证的验收条件。
## 1 用户与系统需求
### 1.1 业务目标
实现一台应用层任务交换机 AgentSwitch。
接收来自请求方的Agent任务请求，**不指定具体执行节点，仅描述任务能力需求**；交换机根据节点能力、并发容量、截止时间做节点选择；处理节点下线故障、任务排队、超时、取消、任务分支汇合；追踪任务完整生命周期，保证任务结果仅交付一次；支持多种调度策略；仿真环境完成计费统计。

类比电话交换：
- 号码选路 → 按能力匹配执行节点
- 信令接续 → register / request / result / offline / cancel / expire 事件驱动状态流转
- 话路占用释放 → 节点并发槽占用与归还
- 话单计费 → 每次`start`派发动作产生计费，重试改派同样计费。

### 1.2 交换对象
1. **请求方**：提交任务，接收执行结果；任务可以指定目标节点，也可以仅声明需要的能力。每个任务拥有全局唯一`task_id`。任务携带：能力需求、截止时间、到达时刻、任务参数。
2. **模拟服务节点**：向交换机注册上线；上报自身能力集合、最大并发数、单次任务单价；可以随时下线；执行任务后返回result回执。节点拥有唯一`node_id`。
3. **交换机Switch**：核心，只处理事件，输出动作列表；不直接执行业务任务。
4. **仿真器**：推进仿真时钟，产生事件，执行动作，独立统计费用。

## 2 输入：事件Event集合（由仿真器传入 Switch.step(event)）
所有事件为字典，`event["kind"]`区分事件类型：

| event.kind | 关键字段 | 说明 |
|---|---|---|
| `register` | node_id, capabilities, max_concurrency, price | 节点注册/重新注册；重复注册更新能力参数，不破坏当前已经占用的并发 |
| `request` | task_id, capability, deadline, target_node(可选) | 新任务到达；target_node存在则定向派发；不存在则按能力匹配调度 |
| `result` | task_id, node_id | 节点任务执行完成回执，可能出现迟到旧回执（故障改派场景） |
| `offline` | node_id | 节点下线事件；该节点上正在运行的任务需要重新放回等待队列 |
| `cancel` | task_id | 用户主动取消任务 |
| `expire` | task_id | 任务到达截止时间，需要丢弃任务 |

> 同一仿真时刻事件处理优先级（强制）：
> 1. expire（到期事件）→ 2. result（完成回执） → 3. register / request / offline / cancel 其余事件。

## 3 Switch内部状态定义
> 全部状态保存在Switch实例内存，snapshot对外暴露部分状态。

1. **online_nodes：list**
在线节点；每个节点对象：
`{node_id:str, capabilities:set, max_concurrency:int, used_concurrency:int, price:float}`
- used_concurrency：当前已占用并发槽位；0 ≤ used_concurrency ≤ max_concurrency
- 重复register更新capabilities/max_concurrency/price，**used_concurrency保留原值**。
- 收到offline事件后，将节点移出online_nodes。

2. **waiting_tasks：list**
等待队列，尚未派发的任务；严格保持入队顺序。
每项：`{task_id, capability, deadline, target_node, arrive_time}`

3. **active_sessions：Dict[str, str]**
活动会话 `task_id → node_id`；代表任务已经派发，正在节点上运行。

4. **task_meta：Dict[str, dict] 内部元数据，不对外snapshot暴露**
记录每个任务私有信息：

{
"delivered": bool,      # 是否已经交付 result 结果；true 则后续回执全部忽略（关键防重复交付）
"dispatched_nodes": [], # 历次派发过的 node_id，用于仿真计费
"cancelled": bool,      # 是否被取消
"expired": bool         # 是否已经超时
}

## 4 对外接口
### 4.1 Switch.step(event) -> list[action]
输入：单个event字典；
输出：动作列表，无动作返回空列表`[]`。
动作格式示例：
- `["start", "T1", "A"]`：把任务T1派发给节点A执行
- `["result", "T1"]`：向请求方返回任务成功结果
- `["reject", "T1"]`：拒绝该任务，无节点可以处理
- `["cancel", "T1"]`：确认任务取消

### 4.2 Switch.snapshot() -> dict
输出必须严格格式，公开测试会校验快照：
```python
{
    "online": [...],     # 在线节点，按node_id升序排列
    "waiting": [...],    # 等待队列，保持入队先后顺序
    "active": {...}      # active_sessions原样输出 {task_id: node_id}
}
```
调试信息禁止 stdout 打印，全部写入 sys.stderr。标准输出留给仿真协议。

## 5 核心状态转换规则

1. **节点注册 register**
   - node 不存在：加入 online_nodes，used_concurrency=0
   - node 已在线：更新能力、最大并发、价格，**used_concurrency 不重置**。
2. **任务请求 request**
   - 如果指定 target_node：检查节点在线、具备对应能力，有空闲并发则 start 派发；否则进 waiting 队列；节点不存在直接 reject。
   - 不指定 target_node：筛选所有 online 具备对应 capability 的节点。
     - 候选集合为空 → 返回 reject 动作。
     - 候选不为空，存在节点有空闲并发：按调度策略选出节点，执行 start 派发；节点 used_concurrency+1；写入 active_sessions，task_meta 记录派发历史。
     - 候选全部满载：任务追加到 waiting_tasks 队尾。
3. **result 回执到达**
   - 查询 task_meta，如果 delivered=True → 返回空列表，丢弃迟到旧回执。
   - 未交付：生成`["result", task_id]`；标记 delivered=True；从 active_sessions 删除任务；对应节点 used_concurrency -=1；释放并发；**释放后触发等待队列调度，尝试调度 waiting 中可运行任务**。
4. **节点下线 offline**
   - 将该 node 从 online_nodes 移除。
   - 遍历 active_sessions，找出所有运行在此 node 上的 task_id：
     - 将任务从 active_sessions 移除；把任务重新放回 waiting_tasks 等待队列，等待重新选路改派。
     - 节点 used_concurrency 丢弃。
5. **cancel 任务取消**
   - 如果任务在 active：生成`["cancel",task_id]`，移出 active；释放节点 used_concurrency。
   - 如果任务在 waiting：直接从 waiting 队列删除。
   - 更新 task_meta 标记 cancelled=True；**完成后触发等待队列调度**。
6. **expire 到期事件**
   - active 中：移出 active，释放节点并发。
   - waiting 中：从 waiting 队列删除。
   - task_meta 标记 expired=True；不会产生 result。
7. **等待队列唤醒逻辑**

> 
> 每当发生资源释放：任务完成 result /cancel/ 节点下线；必须扫描 waiting 队列头部任务，满足条件则派发。

8. **分支‑汇合任务约束（第二阶段）**
根任务完成之后，分支任务才允许派发；全部分支任务成功交付，汇合任务才允许调度；存在未完成前驱，汇合任务跳过不派发。

## 6 资源约束

1. 每个节点最大并发：不超过 max_concurrency，used_concurrency 不能大于 max_concurrency。
2. 同一个 task_id 不允许同时多次 start 派发。
3. 一个任务无论重试多少次，result 结果**只能交付一次**。
4. 评测环境限制：单 CPU，192MiB 内存；单次 step 响应时间≤4 秒；输入输出不超过 64KiB。禁止读取外部文件、硬编码 case、读取评测脚本，全部依据 event 在线决策。

## 7 调度策略（第三阶段）
支持策略集合：`static` / `random` / `round_robin` / `least_load` / `custom`

- static：候选可用节点，选 node_id 字典序最小。
- random：固定随机种子 42，候选节点中等概率随机选取。
- round_robin：维护全局游标；每成功派发一次游标 + 1；循环选取候选节点。
- least_load：按`used_concurrency / max_concurrency`负载比例升序；负载相同按 node_id 升序。
- custom：自定义策略，需要附带伪代码，时间复杂度，反例说明。

##8 可验证验收条件
### 阶段 1 验收（跑通单次交换）

1. 节点 A、B 完成 register 注册，snapshot.online 节点 ID 升序输出。
2. 提交 math 能力任务，成功派发给可用节点；snapshot.active 包含 task_id。
3. 收到节点 result 回执，输出 result 动作；snapshot.active 变为空；节点并发槽归还。
4. 重复收到同一个 task_id 的回执事件，不会再次产生 result 动作。
5. snapshot 输出字段格式正确；waiting 保持入队顺序。

> 
> 验证命令：`python demo.py --baseline --trace`；`python run_public_tests.py`

### 阶段 2 验收（故障并发边界）

1. 节点正在执行任务时 offline 下线，任务进入等待队列改派；旧回执到达被忽略；任务最终由另一节点完成交付。
2. 匹配节点全部满载，新任务进入 waiting 队列；任务完成释放并发后，等待队列任务自动被调度派发。
3. cancel 事件：运行中任务被取消，释放并发，等待队列后继任务可以调度。
4. expire 到期事件，任务丢弃，不会交付结果；同一时刻事件顺序：expire 优先处理。
5. 分支汇合任务：前驱未完成，汇合任务不会被派发。

### 阶段 3 验收（调度策略实验）

1. 五种调度策略均可切换运行；random 策略固定 seed=42，仿真结果可复现。
2. 4 张实验图表可复现：到达率‑按时完成率；节点数‑平均时延；故障比例‑完成率；策略‑单位成功成本。
3. 每组实验固定 seed 与输入业务，原始数据可复现图表结果。