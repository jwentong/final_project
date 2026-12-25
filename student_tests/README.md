# 自拟测试

## 运行方法（在项目根目录，Python 3.12）

~~~bash
python student_tests/run_tests.py     # 30 个自拟测试
python student_tests/regress.py       # 先失败后通过的回归证据
~~~

只依赖标准库与课程提供的 `public_cases.py`、`simulator.py`。

## 测试内容（run_tests.py）

| 类别 | 用例 | 检查点 |
|---|---|---|
| 协议边界 | cancel_running_task_releases_slot_and_reschedules | 取消运行中任务先返回 `cancelled` 释放并发位，同一响应内派发等待任务 |
| 协议边界 | stale_receipt_after_reroute_is_ignored_and_delivery_is_single | 节点下线改派后旧回执返回 `[]`，新回执只交付一次 |
| 协议边界 | expiry_wins_when_deadline_equals_completion_time | 截止时刻等于完成时刻时到期优先，之后回执不再交付 |
| 协议边界 | custom_does_not_start_a_task_that_cannot_be_delivered_in_time | custom 不为必然超时的任务付费 |
| 协议边界 | tick_without_id_expires_every_due_task | 不带 id 的 tick 扫描全部到期任务 |
| 协议边界 | predecessor_expiry_rejects_waiting_dependents | 前驱到期后两级后继任务在同一响应内被 `reject` |
| 协议边界 | running_predecessor_expiry_releases_slot_and_rejects_dependents | 运行中前驱到期释放并发位并派发其他就绪任务 |
| 协议边界 | cancel_of_dependent_uses_reject_not_cancelled | 取消事件只能对被取消任务返回 `cancelled`，后继用 `reject` |
| 协议边界 | duplicate_request_is_never_redispatched | 重复编号在运行中、完成后都不再派发 |
| 协议边界 | reregistration_updates_capacity_but_keeps_occupancy | 重复注册更新容量、保留占用、不超订 |
| 协议边界 | discover_includes_busy_nodes_and_honours_target | 查询含忙节点；target 无能力或离线返回空 |
| 协议边界 | no_match_rejects_and_offline_target_task_waits | 无匹配立即拒绝；指定节点离线时任务回到队列末尾等待恢复 |
| 协议边界 | request_that_is_already_expired_and_cancel_of_unknown_task | 到达即到期的请求返回 `expire`；取消/下线未知对象返回 `[]` |
| 协议边界 | depends_on_failed_predecessor_is_rejected_on_arrival | 前驱已失败的后继任务到达时即被拒绝 |
| 协议边界 | release_wakes_other_skill_on_shared_node | 释放多能力节点后立即调度另一能力的排队任务 |
| 协议边界 | last_predecessor_wakes_join_on_idle_node | 最后一个前驱完成时唤醒其他能力组上的汇合任务 |
| 协议边界 | cancel_and_expiry_remove_only_due_waiters | 取消、插入更早的截止时间和分批到期后，剩余队列顺序正确 |
| 协议边界 | reregistration_updates_waiting_routes | 指定节点变更能力后不再匹配，恢复能力时立即调度 |
| 策略 | custom_zero_cost_queue | 零费用节点连续处理两个任务，按时完成率为 100%，单位成本为 0 |
| 策略 | last_slot_strict_deadline_and_recheck | 只统计能严格早于截止时刻完成的并发位，新增节点后重新考虑早截止请求 |
| 策略 | last_slot_honours_target | 争用最后一个空位时仍遵守指定节点约束 |
| 策略 | custom_never_pays_for_a_task_that_cannot_finish_in_time | 仿真器记录的派发费用为 0 |
| 策略 | custom_splits_simultaneous_tasks_over_identical_nodes | 同一时刻的两个任务分散到两个相同节点 |
| 策略 | custom_keeps_fast_node_for_urgent_task | 快节点空出时先给只有在它上面才能按时完成的紧迫任务 |
| 策略 | custom_prefers_cheaper_node_without_starving_others | 成本 9/9/1 的节点组：C 低于 4 且 J 高于 0.6 |
| 策略 | custom_prefers_faster_node_when_costs_are_equal | 成本相同时归一化时延低于均分水平 |
| 策略 | random_mode_is_reproducible | 固定种子 42 的 random 模式两次运行结果一致 |
| 策略 | baseline_modes_match_public_semantics | static / least_load / round_robin 的选节点规则 |
| 仿真器集成 | all_eight_groups_run_without_protocol_errors | 8 类场景 × 3 种子无协议错误，custom 的 P 不低于 least_load |
| 仿真器集成 | response_size_stays_far_below_64_kib | 大规模场景单次响应远小于 64 KiB |

## 先失败后通过的记录（regress.py）

`regress.py` 把 `student.py` 复制到临时目录并注入缺陷，再运行对应测试。三个变体都应失败，正式代码应通过。输出示例：

~~~text
[预期失败] 初始骨架版本（课程仓库 7bb6e88）
    FAILED (failures=1)
[预期失败] 缺陷 A：done 事件不核对当前执行者（旧回执被当作有效回执）
    FAILED (failures=1)
[预期失败] 缺陷 B：利用率只统计已累积占用，看不到同一时刻刚派发的任务
    FAILED (failures=1)
[正式代码通过] 以上测试在当前 student.py 上
    OK
回归证据完整
~~~

- 初始骨架版本：`git show 7bb6e88:student.py`，`step()` 返回 `None`，公开测试 0/30，自拟测试失败。
- 缺陷 A 与缺陷 B 都是开发过程中真实出现、后来被修复的问题；这里以可复现的方式重新注入，证明对应的自拟测试能够捕获它们。
