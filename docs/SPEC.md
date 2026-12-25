# 系统规格（AgentSwitch）

## 1. 用户需求

请求方只描述任务需要的能力（如 `math`）、截止时间与前驱依赖，不知道由哪个节点执行。交换机需要在有限并发容量下完成：

1. 节点上下线与能力注册，按能力或节点 ID 发现服务；
2. 任务转发、回执关联、唯一交付；
3. 满载排队、前驱约束、取消、超时、故障改路；
4. 按策略选择执行节点，并支持自定义调度策略；
5. 通过快照与事件日志向操作台展示拓扑、队列、负载、路由与结果。

## 2. 交换对象与概念映射

| 电话交换概念 | AgentSwitch 中的体现 |
|---|---|
| 号码 | 节点 ID（指定接收端 `task.target`）或能力名 `skill`（按能力选路） |
| 号码分析 / 选路 | 按 `skill` 过滤在线且能力匹配的节点，再由策略选择 |
| 信令 | 事件流：`register/offline/discover/request/done/cancel/tick` |
| 接续 | `request` 触发 `start` 占用节点并发位 |
| 话路 | 活动会话表 `active[task_id] = node_id` |
| 释放 | `result/expire/cancelled/reject` 或切换节点时归还并发位 |
| 话单与计费 | 每次 `start` 立即计费（含失败与改路重试的派发） |

底层分组传输负责把事件与动作可靠送达；应用层交换机负责“由谁执行、何时执行、失败后怎么办”。

## 3. 输入事件与状态转换

| 事件 | 行为 |
|---|---|
| `register` | 新增/更新节点（skills、capacity、delay、cost）；更新后保留已有占用 `busy`；随后尝试调度等待任务 |
| `offline` | 移除节点；其正在执行的任务按入队次序放回等待队列并立即尝试改路；旧执行回执不再匹配 |
| `discover` | 返回 `["found", [...]]`：在线且能力匹配的节点 ID 升序，含忙节点；若有 `target` 则仅保留该节点 |
| `request` | 重复任务 ID 直接返回 `[]`；否则建立任务：无能力匹配节点立即 `reject`；有匹配节点则记录 `waiting` 并尝试派发 |
| `done` | 仅当 `(任务, 执行节点)` 与当前 `running` 一致且任务仍在 `waiting`/活动时返回 `result`，释放并发位后再调度等待任务；否则返回 `[]` |
| `cancel` | 对尚未结束的任务返回 `cancelled`，释放占用（取消执行中任务或移出等待队列），随后调度已就绪等待任务 |
| `tick` | 对到达截止时间的活动或等待任务返回 `expire` 并释放占用；再做等待队列 TTL 过期清理（静默）；随后尝试调度等待任务 |

## 4. 资源约束与调度规则

- 节点并发容量 `capacity`，执行中占用 `busy`；`busy < capacity` 才可派发。
- 每次 `start` 立即计费 `cost`，完成时刻为 `now + delay`，必须在 `deadline` 之前交付。
- 等待队列先到先服务；前驱未全部成功的任务被跳过，不阻塞其后可执行任务。
- 调度优先级：终态动作（`result/cancelled/expire`）先返回，随后按等待队列次序 `start` 已就绪任务。
- 静态/基准策略：`static` 取可用节点中 ID 最小者；`least_load` 按 `busy/capacity` 最小再按 ID；`round_robin` 游标从 0 开始，每次成功派发后递增；`random` 使用 `random.Random(42)` 固定种子。
- `custom` 策略：在可用节点中先过滤 `now + delay >= deadline` 的节点（必不能按时完成）；对剩余节点按加权和 `(finish - submitted)/(deadline - submitted) + cost/4 + (busy + 1)/capacity` 升序，同分按节点 ID 升序选择（权重均匀，参考成本 4）。
- 同一时刻事件顺序：`tick`（到期）优先于 `done`（完成）优先于其他输入。

## 5. 模块接口

- `student.py::Switch.step(event) -> list[action]`：处理单个事件，无动作返回 `[]`；动作格式 `["found",[ids]]`、`["start",task,node]`、`["result"|"expire"|"reject"|"cancelled",task]`。
- `student.py::Switch.snapshot() -> {"online":[ids],"waiting":[ids],"active":{task:node}}`：在线节点升序，等待队列按入队顺序，活动任务映射到执行节点。
- 仅使用 Python 3.12 标准库及 `baselines.choose`；标准输出只留给协议消息。

## 6. 可验证的验收条件

1. `python run_public_tests.py` 通过 30/30。
2. `python demo.py --group 1..8` 在 random/round_robin/least_load/custom 下均无协议异常。
3. 自拟测试覆盖：故障改路与旧回执忽略、取消后先返回 cancelled 再调度等待任务、同刻到期优先于完成、重复注册保留占用、前驱并行汇合、满载排队与释放调度。
4. 操作台通过同一 `Switch` 实例的 `step`/`snapshot` 真实驱动，能发起请求、上下线节点并显示拓扑/路径/负载/队列/结果。
5. results 脚本可复现四张对照图并输出原始数据与种子。
