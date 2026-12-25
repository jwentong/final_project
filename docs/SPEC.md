# 系统规格

## 目标与范围

AgentSwitch 在本地仿真多个有能力标签、并发容量、服务时延和处理成本的 Agent。交换机按任务技能或指定节点选择服务者，维护并发占用和先到先服务的等待队列，并处理完成、取消、截止时间和节点故障。实现使用 Python 3.12 标准库；教师提供的 `baselines.py` 只用于基准选路。

本交付包括协议实现 `student.py`、交互式终端操作台 `frontend/console.py`、公开及自拟测试、可复现实验脚本和报告材料。操作台与实验均通过同一 `Switch` 接口，不伪造教师仿真器的测量结果。

## 对象与状态

- **Agent**：唯一 ID、技能集合、并发容量、服务时延与单位执行成本。重复注册更新能力，已执行任务继续占用容量。
- **Task**：唯一 ID、所需技能、绝对截止时间、前驱 ID 列表及可选目标 Agent。
- **Task 状态**：`waiting`、`active`，或终态 `completed`、`expired`、`cancelled`、`rejected`。同一任务最多交付一次。
- **Switch 状态**：在线节点表、任务表、执行归属表、已成功任务集合、轮询游标与固定随机数生成器。
- **Action**：`found`、`start`、`result`、`expire`、`reject` 或 `cancelled`。一次事件可先产生终态动作，再产生已就绪的 `start`。

## 状态转换与调度

1. 注册或恢复节点后，尝试派发等待队列中已满足全部前驱且有可用容量的任务。
2. 新请求无在线匹配节点时拒绝；有路由但容量不足、或前驱未完成时排队。
3. 派发时过滤技能、目标和空闲容量；静态策略选 ID 最小节点，其他三种基准策略调用 `baselines.choose`，自定义策略按负载、时延和成本评分。
4. 成功回执只释放当前执行归属并交付任务，然后唤醒可运行的后继任务。
5. 节点下线会释放该节点的占用并将其执行任务放回原入队位置，随后尝试改路。旧节点回执不改变新的执行归属。
6. tick 到达截止时间后终止所有到期任务并释放占用；调度器不会启动 deadline 已到的等待任务。取消同样释放资源。终态任务不再进入队列。

等待任务按首次入队顺序维护。未满足依赖或暂时无可用容量的任务允许被跳过，以便派发其他可运行任务。快照中的在线节点、等待任务均按稳定顺序返回。

## 模块接口

```text
Switch.step(event: dict) -> list
Switch.snapshot() -> {"online": list[str], "waiting": list[str], "active": dict[str, str]}
```

事件字段和动作约束以根目录 `PROTOCOL.md` 为准。`worker.py` 负责 JSONL 进程接口；操作台通过 `Switch` 驱动模拟时钟和回执；`simulator.py` 独立维护评分用的执行记录、成本和指标。

## 资源与运行约束

- 核心交换机仅用 Python 3.12 标准库和教师提供的 `baselines.py`。
- 每次处理根据在线节点和等待任务即时决策，不读取隐藏测试文件或预填结果。
- 协议输出仅包含 JSON 可序列化动作；调试信息写入终端或标准错误，不混入 worker 标准输出。
- 模拟时间以秒计，任务必须在其绝对 deadline 前成功。

## 验收条件

1. `python run_public_tests.py`：30/30 通过，50/50。
2. `python -m unittest discover -s student_tests -v`：自拟回归用例全部通过。
3. `python frontend/console.py`：可注册、发现、提交、取消、下线及恢复节点，并推进仿真时钟查看快照和动作历史。
4. `python results/run_experiments.py --seed 42`：生成含配置/种子的原始 CSV、四张带轴标签的 SVG 图，以及可供报告引用的数据。
5. `python demo.py --group N --seed 42`（N 为 1 至 8）：四种策略均遵守仿真协议。
