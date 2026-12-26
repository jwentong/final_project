# 系统规格

## 用户需求
在有限并发下按 ID 或能力把任务送到节点；支持注册、上线、下线、容量排队、前驱依赖、重复请求、超时、取消、故障改路；调度策略可解释。

## 交换对象映射
| 电话交换 | 本系统 |
|---|---|
| 号码 | 节点 ID、任务 ID |
| 信令 | 事件 register/request/done/cancel/offline/tick/discover；动作 found/start/result/expire/reject/cancelled |
| 接续 | 选路并 start |
| 话路 | 节点并发位 capacity |
| 释放 | done→result、cancel→cancelled、tick 到期→expire、offline 回收 |
| 话单 | 事件日志、每任务 cost、到达与交付时间 |

## 状态与转换
- 节点：offline ↔ online（空闲/繁忙）。
- 任务：已接收 → 排队（FCFS）→ 执行中 → 已交付 / 已取消 / 已超时 / 已拒绝。
- 前驱未完成不得派发；下线时执行中任务回等待队列并立即尝试改路，旧回执失效。
- 同一任务最多交付一次；重复请求编号忽略。

## 资源约束
- 单节点并发 ≤ capacity；须在 deadline 前交付。
- 单次响应 ≤ 64 KiB、≤ 4 秒；仅 Python 3.12 标准库；标准输出只输出协议消息。

## 模块接口
- Switch.step(event) -> list，Switch.snapshot() -> dict，字段见 PROTOCOL.md。
- 选路调用 baselines.choose(candidates, mode, cursor, rng)；候选先过滤离线、能力不匹配、满载。
- 公开场景等待队列 FCFS，跳过前驱未完成任务；无匹配立即 reject，满载 queued。
- static 取可用节点最小 ID；least_load 取 busy/capacity 最小再按 ID；round_robin 游标从 0 起每次成功派发递增；random 种子 42；custom 自行设计。

## 验收条件
- 公开测试 30 项全过（任一步动作或快照不符即失败）。
- 隐藏评测 H1–H8 无协议错误，按时完成率、成本、公平性达标。
- 操作台状态取自同一运行中 Switch。
- 四张性能图可由 results 脚本复现。
