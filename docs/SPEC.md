# AgentSwitch 系统规格

## 1. 目标与边界

`student.Switch` 是一台应用层任务交换机。请求方只提交“需要什么能力、最晚何时完成、依赖哪些前序任务”，交换机负责找到在线节点、决定由谁执行、占用和释放执行节点的并发位，并把有效回执交付给请求方。

底层分组网络只传送事件与动作，不在本实现中模拟分组转发。仿真时钟、节点计算、成功判定和计费由课程 `simulator.py` 独立维护；`Switch` 只处理已经到达的事件，不读取未来事件。

核心约束：仅 Python 标准库和 `baselines.py`；每个场景新建 `Switch`；标准输出留给协议；一次响应是动作列表；不修改课程提供的 `worker.py`、`baselines.py`、`simulator.py`。

## 2. 交换对象与状态

| 对象 | 表示 | 说明 |
|---|---|---|
| 节点 | `_Node` | `id、skills、capacity、delay、cost、busy`。`busy` 是当前已占并发位数 |
| 任务 | `_Task` | `id、skill、deadline、deps、target、seq、state、agent、finish` |
| 等待队列 | `waiting: list[id]` | 按任务原始入队序号 `seq` 排列；包含资源不足和依赖未就绪的任务 |
| 活动会话 | `active: dict[id, _Task]` | 任务到当前执行节点的绑定；一次派发占用一个并发位 |
| 成功集合 | `completed: set[id]` | 只有按时交付的任务进入该集合 |
| 已出现编号 | `seen: set[id]` | 用于永久忽略重复请求，包括已终结任务的重发 |
| 策略状态 | `cursor、rng` | 轮询游标从 0 开始；随机数发生器固定种子 42 |

`capacity` 是最大并发任务数，不是执行速率。每次 `start` 令 `node.busy += 1`；`result、expire、cancelled、offline` 导致任务离开活动状态时都必须归还占用。节点重复注册只更新能力与报价，保留已有 `busy`；在途任务保留 `start` 时确定的预计完成时刻。

## 3. 事件处理契约

每个事件带 `type、time、mode`。`step(event)` 的固定顺序是：

1. 按入队序号结算所有 `deadline <= time` 的未终态任务并释放占用；
2. 处理本事件；
3. 按等待队列顺序扫描所有可运行任务，为每个成功派发追加 `["start", task, node]`。

终态动作先于本轮新派发出现。`snapshot()` 返回新对象：`online` 按 ID 升序，`waiting` 按入队顺序，`active` 是任务到节点的映射。

| 输入 | 状态变化与返回动作 |
|---|---|
| `register` | 新 ID 建节点；已有 ID 更新报价并保留占用。随后可能派发等待任务。 |
| `offline` | 移除节点；把该节点执行中的任务按原 `seq` 放回等待队列，保留原入队优先级；当轮即尝试改派。目标限定为该节点的任务不能被派给其他节点。 |
| `discover` | 返回 `["found", [在线且具备skill且匹配可选target的ID…]]`，按 ID 升序，包含忙节点。若时间推进导致到期，先返回 `expire`，查询结果之后仍补派。 |
| `request` | 新编号且 `deadline > time` 才可能入池。无在线能力匹配节点（或指定目标不可用）立即返回 `reject`；否则入队。编号已出现则忽略。到达时已到期返回 `expire`。 |
| `done` | 仅当任务是活动状态、回执节点等于当前执行者且 `time >= finish` 时返回 `result`，释放占用并把编号加入 `completed`。早于预计完成时刻或来自旧执行者的回执忽略。成功只交付一次。 |
| `cancel` | 未终结任务释放占用并以 `["cancelled",id]` 确认；未知或已终结编号忽略。先列终态动作，再派发被释放槽位可运行的任务。 |
| `tick` | 到期检查已经在第 1 步执行，随后补派。若上一条到期动作清空多个到期任务，按 `seq` 依次返回 `expire`。 |

派发条件：任务在等待队列、全部前驱都在 `completed` 中；存在在线节点满足目标与能力；节点 `busy < capacity`。前驱被取消、拒绝、超时或永久等待时，后继不会就绪。没有匹配的已入队任务不立即撤销；它保留到目标恢复或自身到期，这使 `random offline and recovery` 场景在恢复后仍能继续。新请求的“无匹配立即拒绝”只在准入时判断。

`custom` 额外过滤 `time + node.delay >= task.deadline` 的候选，因为这样的派发必然付费却不能按时交付。其余四种策略严格在协议定义的基本可用节点上选择，用于公平对照；`static` 也按固定排序工作。

## 4. 选路策略

| 策略 | 选择规则 |
|---|---|
| `static` | 可用候选中 ID 最小 |
| `random` | 对可用候选按 ID 排序，用 `random.Random(42)` 调用 `baselines.choose` |
| `round_robin` | 候选按 ID 排序；取 `pool[cursor % len(pool)]`，每次成功派发后游标加一 |
| `least_load` | 最小化 `busy / capacity`，比值相同取 ID 最小 |
| `custom` | 见下式；得分相同时取 ID 较小者 |

对任务 \(T\)、当前时刻 \(t\)、候选节点 \(i\)：

```text
W = deadline(T) - t
Cref = max(1, 累计派发费用 / 已按时交付数)
score(i) = 1.0 * delay_i / W
         + 0.20 * cost_i / Cref
         + 0.80 * busy_i / capacity_i
choose argmin score(i)
```

第一项惩罚占用较长允许时长的慢节点，窗口越紧权重越大；第二项在已观测的单位成功成本约束下比较报价；第三项偏好当前负载比例低的节点，为后续任务留出容量。权重在开发种子上网格选择，再用未见种子与更紧期限、快贵/慢便宜的合成压力场景检查。它只使用当前状态和当前任务字段。

单次派发扫描的朴素复杂度为 `O(|Wq|·|N|)`，其中 `|Wq|` 为等待任务数、`|N|` 为在线节点数；每次事件到期检查为 `O(|L|)`，`|L|` 为未终结任务数。空间为 `O(|N|+|L|)`。课程最大场景 H2 只有 100 个节点、2000 个请求。

## 5. 验收条件

| 编号 | 可观察验收 |
|---|---|
| A1 | 初始 `student.py` 公开测试 0/30；本实现 `python run_public_tests.py` 输出 30/30、50.00/50 |
| A2 | 自拟 `python -m unittest discover -s student_tests -v` 8/8 通过 |
| A3 | 注册、重复注册、下线、恢复、按 ID/能力查询的结果与排序符合表 3 |
| A4 | 一次请求只有一次 `result`；旧执行者、同 ID 恢复前旧回执不得释放或交付 |
| A5 | 满载排队、释放后按序补派、取消先终态后补派、依赖跳过与并行汇合正确 |
| A6 | 重注册保留占用；在途任务不被新 `delay` 改写完成时刻 |
| A7 | 操作台通过同一 `Switch` 的 `snapshot()` 和真实动作显示拓扑、路径、负载、队列与结果 |
| A8 | `results/experiments.py` 可从固定种子重现原始 JSON；`plot_results.py` 生成四张图与汇总 CSV |

对应运行证据与提交编号见 `ACCEPTANCE.md`。
