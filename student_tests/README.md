# 自拟测试

## 运行

~~~bash
python -m unittest discover -s student_tests -v
~~~

## 用例

| 用例 | 场景 | 预期 |
|---|---|---|
| test_timeout_releases_capacity | 执行中任务到 deadline，tick 到期 | 返回 expire，释放并发位，快照清空 active |
| test_cancel_waiting_task | 节点满载时取消排队任务 | 返回 cancelled，等待队列清空 |
| test_recover_reschedules_waiting | 节点离线后任务回队列，节点重新 register | 立即返回 start 并占用节点 |

## 先失败后通过记录

1. 超时、取消：阶段 2 运行 python run_public_tests.py，用例 25、26 失败（tick 未返回 expire、cancel 未返回 cancelled）；阶段 3 实现后 30/30。
2. 节点恢复重调度：实现前运行测试，test_recover_reschedules_waiting 失败（register 返回 []，预期 [["start","x","A"]]，失败 1 项）；修复 student.py 后 Ran 3 tests ... OK。
