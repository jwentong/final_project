# 系统规格

## 用户需求与交换对象
本项目面向 AI Agents 任务交换场景，实现一台应用层智能交换机 AgentSwitch。请求方提交带能力需求（skill）、截止时间（deadline）、前驱依赖（deps）和可选指定节点（target）的任务；交换机负责注册管理、能力发现、任务路由、并发位管理、故障改路、超时取消与结果唯一交付。

电话交换中的“号码/信令/话路/释放/话单”在本系统中分别对应：节点 ID 与能力索引、register/discover/request/done 等协议消息、执行节点并发位占用、result/expire/cancelled 释放资源、每次 start 的费用以及按时完成率/时延/成本统计。底层分组网络只负责消息传输，应用层交换机决定谁执行、何时执行以及失败后怎么办。

## 状态转换与资源约束
- 节点状态：在线/离线；在线节点按 capacity 提供并发位，busy 记录当前占用。
- 任务状态：waiting（排队，含等待前驱或满载）、active（执行中）、completed（成功交付）、rejected（无匹配节点）、cancelled（取消）、expired（到期）。
- 约束：每次 start 立即计费 cost；完成时刻 = 当前时间 + delay；必须在 deadline 之前交付；单个任务最多交付一次。
- 同一时刻依次处理超时、完成、其他输入；同类按入队次序。
- 节点离线后旧回执失效，原 active 任务回到 waiting 并立即尝试改路；已发起的计算仍计费。
- 节点重新注册或能力/容量变化后，立即重新调度 waiting 队列，避免等待任务因目标节点恢复而滞留。
- 只有全部前驱 completed 后才能派发子任务。
- 重复任务 ID 忽略；无匹配节点立即 reject；有匹配但满载时进入 waiting。

## 模块接口
- `Switch.step(event)`：处理单个事件，返回动作列表（found/start/result/expire/reject/cancelled），无动作返回 `[]`。
- `Switch.snapshot()`：返回 `{"online": [...], "waiting": [...], "active": {...}}`，online 升序，waiting 按入队顺序。
- 标准输出保留给协议消息，调试信息写入 `sys.stderr`。
- 允许导入教师提供的 `baselines.py`，核心代码仅使用 Python 3.12 标准库。

## 调度策略与算法分析
- static：取可用节点中 ID 最小者。
- random：固定随机种子 42，从可用节点中随机选择。
- round_robin：游标从 0 开始，每次成功派发后递增。
- least_load：按 busy/capacity 最小选择，相同则按 ID 排序。
- custom：自定义综合评分贪心策略。

### custom 选路依据
对每个可用候选节点计算：

    score = delay + 2.0 * (busy / capacity) + 0.2 * cost

跳过预计完成时刻 `now + delay >= deadline` 的候选；在剩余候选中取 score 最小者，ID 作为二级排序键。该策略优先选择时延低、负载轻、费用低的节点，并在预计赶不上截止时间时避免无效派发。

### 时间复杂度
设 W 为 waiting 队列长度，N 为在线节点数。一次 `_schedule` 最多遍历 W 个等待任务，并为每个任务扫描 N 个节点，故单次调度为 O(W*N)；custom 的候选评分本身为 O(N)。在 H2（100 节点、2000 请求）或 H3 突发场景下事件密集、W 增大，需保证单次响应在 4 秒内完成。

### 可能表现较差的场景
热点能力叠加低容量便宜节点（H4/H5）时，custom 会反复选择 delay 与 cost 较低、但容量较小的少数节点，导致同能力组利用率不均，Jain 指数偏低。另一个较差场景是所有候选节点的预计完成时刻都晚于截止时间，此时 custom 会放弃派发并等待到期，完成率下降。

## 验收条件
- 公开测试 30/30 通过，基础功能 50/50。
- 至少 3 个自拟测试，其中 2 个保留“先失败、后通过”的真实记录。
- results/ 保存实验脚本、固定种子、原始数据和四张图：到达率-按时完成率、节点数-平均服务时延、故障比例-完成率、策略-单位成功成本。
- frontend/ 提供可启动的交互操作台，展示节点、拓扑、转发路径、队列、负载、故障和结果，状态来自实际 Switch 实例。
- docs/AI_LOG.md 记录 AI 建议、采纳或拒绝理由、修正过程与验证证据。
- docs/ACCEPTANCE.md 记录命令、证据路径与提交编号。
- 使用学校模板完成 report/REPORT.docx，公开版本不附手写签名或签名扫描件。
- PR 标题为“现代交换期末-孙国权-2024280136”，目标为 jwentong/final_project 的 main，保持一个开放 PR。
