# 自拟测试

`test_switch.py` 用 `unittest` 写了 6 个测试，直接调用 `student.Switch` 的真实接口：

```bash
python -m unittest student_tests.test_switch -v
# 或
python -m pytest student_tests -q
```

| 测试 | 发现的问题 |
|---|---|
| `test_queue_and_release` | 满载时任务必须进入等待队列，完成回执释放后按 FCFS 立即调度 |
| `test_offline_requeue_and_stale_done` | 节点下线后执行中任务要回到等待队列并改路；旧节点回执必须忽略 |
| `test_deadline_expire` | 到截止时刻仍未完成的任务必须返回 expire 并释放占用 |
| `test_cancel_frees_slot` | 取消运行中任务要先返回 cancelled，再派发已就绪的等待任务 |
| `test_custom_skips_infeasible_node` | custom 策略不能把任务派给完成时刻晚于截止时间的节点 |
| `test_deps_wait_and_skip` | 前驱未完成的任务留在等待队列，不被错误启动 |

## TDD 记录

- 实现 `student.py` 前先写了这 6 个测试，运行输出见 `results/test_fail_before.txt`：
  6 个全部失败（桩函数返回 `None`）。
- 实现后运行输出见 `results/evidence/unit_tests_after.txt`：6 个全部通过。
- 公开用例：`results/evidence/public_tests.txt`，30/30。
