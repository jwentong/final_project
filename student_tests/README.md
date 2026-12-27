# 自拟测试与回归证据

本目录包含 7 个针对公开用例之外边界条件的单元测试，以及两次“先失败、后通过”的真实回归日志。

## 运行方法

在项目根目录执行：

~~~bash
python -m unittest discover -s student_tests -p "test_*.py" -v
~~~

预期输出 `Ran 7 tests ... OK`；完整通过日志见 `evidence/student_tests_all_pass.txt`。

## 用例清单

| 用例 | 验证点 |
|---|---|
| `test_tick_without_id_expires_all_due_tasks` | `tick` 不带 `id` 时也要检查所有到期任务，按入队顺序 `expire`，并在同一响应中派发因此释放的任务 |
| `test_stale_receipt_ignored_and_result_delivered_once` | 节点下线改派后，旧执行者的 `done` 必须返回 `[]`，不得释放新执行者；有效回执只交付一次 |
| `test_offline_requeues_in_arrival_order_and_redispatches` | 下线节点的执行中任务按原到达顺序回到等待队列，排在后来等待任务之前；空位释放后按序改派 |
| `test_cancel_releases_slot_then_starts_next` | 取消运行中任务先返回 `cancelled` 再派发已就绪任务；重复取消已终态任务返回 `[]` |
| `test_dependency_diamond_runs_branches_in_parallel_and_joins` | 根任务完成后两条分支并行启动；汇合任务必须等两条分支都成功后才启动 |
| `test_custom_never_starts_task_that_cannot_finish_before_deadline` | `custom` 在慢节点无法于截止前完成时选择快节点，避免无效派发与费用 |
| `test_discover_lists_busy_nodes_and_filters_target` | `discover` 返回忙节点、按 ID 升序，并支持 `target` 过滤与能力不匹配返回空列表 |

## 失败 → 通过证据

两次证据均为真实运行输出：先对 `student.py` 注入对应缺陷运行目标用例并保存失败日志，再恢复修复后的实现重新运行并保存通过日志。

| 证据 | 缺陷（失败原因） | 失败日志 | 通过日志 |
|---|---|---|---|
| A：`tick` 无 `id` | `_tick` 只处理带 `id` 的任务，`event("tick", 1)` 返回 `[]`，未回收到期任务 | `evidence/fail_tick_without_id.txt` | `evidence/pass_tick_without_id.txt` |
| B：旧回执 | `_done` 只检查任务状态、不核对当前执行节点，旧执行者 `A` 的 `done` 被误收为 `result` 并释放 `B` | `evidence/fail_stale_receipt.txt` | `evidence/pass_stale_receipt.txt` |

公开测试 30/30 的完整输出见 `evidence/public_tests_30_of_30.txt`。
