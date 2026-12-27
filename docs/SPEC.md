# 系统规格（SPEC）

## 用户与场景

本项目的用户是课程实验的评测脚本和本地操作台。评测脚本通过 `worker.py` 每行输入一个
JSON 事件、读取一行 JSON 动作；操作台通过终端命令产生同样的事件。场景分为：单节点注册
与查询、按 ID/能力派发、并发与排队、前驱依赖与并行汇合、取消、超时、节点离线改路、
重复请求与过期回执，以及大规模/突发/热点/异构负载/随机离线恢复等仿真场景。

## 交换对象与状态

- 节点：`id`、`skills`（能力列表）、`capacity`（并发位）、`delay`（执行耗时，秒）、
  `cost`（每次派发费用）。交换机为每个节点维护 `busy` 占用数；重复注册更新能力与参数，
  保留已有占用。
- 任务：`id`、`skill`、`deadline`（绝对截止时刻，仿真秒）、`deps`（前驱任务编号列表）、
  `target`（指定节点或 null）。状态为 `waiting` → `running` → `done`，另有
  `rejected`、`expired`、`cancelled` 等终态。
- 动作：`found`、`start`、`result`、`expire`、`reject`、`cancelled`，一次事件返回一个列表，
  终态动作在前，排程动作在后；无动作返回 `[]`。

## 资源约束

每个节点同一时刻最多运行 `capacity` 个任务；任务只能在 `now + delay < deadline` 时启动
（`deadline` 必须严格晚于预计完成时刻），并且必须满足前驱全部完成后才能派发；指定
`target` 时只能派给该节点。节点离线时，其运行中任务回到等待队列并可立即改派，原节点
的旧回执一律忽略且不能重复交付；已发起的计算费用仍计入。

## 模块接口

`student.py` 导出 `Switch`：

- `Switch.step(event)`：处理 register / offline / discover / request / done / cancel /
  tick 事件，返回动作列表。
- `Switch.snapshot()`：返回 `{"online": [...], "waiting": [...], "active": {...}}`；
  `online` 按 ID 升序，`waiting` 按到达（入队）顺序，`active` 为任务到执行节点的映射。

调度策略：`static` 取可用节点中 ID 最小者；`random` 用固定种子 42；`round_robin` 游标
从 0 开始每次成功派发递增；`least_load` 按 `busy/capacity` 最小再按 ID；`custom` 为
自行设计的综合评分策略（见下文）。

## custom 策略

对等待队列中前驱已完成的任务按截止时间升序（EDF）尝试调度；候选节点必须可用且
`now + delay < deadline`。对每个候选节点计算

```
score = 2.0 * delay/window + 0.6 * cost/4 + 0.5 * (busy+1)/capacity
      + 0.5 * delay/10 + 16.0 * (util - mean_util)
```

其中 `window = deadline - arrival`，`util = 累计占用时间 / 累计容量时间`，
`mean_util` 是同技能在线节点的平均利用率。取 score 最小的节点，平手取 ID 小者。
选择依据：EDF 提高按时完成率，截止期可行性过滤避免注定超时的派发，公平项让同技能节点
利用率接近，压低成本项减少单位成功成本。复杂度：每次调度遍历等待队列与候选节点，
O(W·N)，N 通常 ≤100，单次响应远低于 4 秒限制。

## 验收条件

1. `python run_public_tests.py` 通过 30/30（基础功能 50/50）。
2. 自拟测试 6 项全部通过，且保留实现前 6 项失败、实现后通过的记录。
3. `python -m src.run_experiment` 的等价脚本 `python results/experiment.py` 生成四张图与
   原始 CSV；H8 混合业务上四策略按时完成率与单位成功成本可复现实测。
4. 任何时刻不存在重复交付、非法派发、错误回执漏处理或超时未释放资源。
