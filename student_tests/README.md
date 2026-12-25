# 自拟测试

共 6 个用例（`student_tests/test_switch.py`，标准库 `unittest`，不依赖公开测试文件），运行方式（项目根目录）：

```bash
python -m unittest discover -s student_tests -v
```

|用例|检查点|
|---|---|
|`test_cancel_running_releases_and_dispatches_waiting`|取消运行中任务先返回 `cancelled`，再派发等待任务并释放并发位|
|`test_offline_requeues_in_order_and_ignores_old_receipt`|节点离线后原任务按原入队序回到等待队列；旧执行者回执被忽略|
|`test_reregister_preserves_busy_with_new_capacity`|重复注册保留已有占用，缩容后仍按新容量限流|
|`test_deadline_tick_precedes_same_time_completion`|完成时刻等于截止时刻不算按时交付，先过期后忽略回执|
|`test_custom_prefers_urgent_waiting_task`|custom 在等待队列中温和偏向截止更早任务，且快照 waiting 保持入队序|
|`test_custom_skips_dispatch_that_cannot_finish_before_deadline`|custom 不启动必然过期任务，不产生无效费用|

## 先失败后通过的证据

- 首次运行（提交 f72fd4b 的代码）：6 项中 2 项失败（`test_custom_prefers_urgent_waiting_task`、`test_custom_skips_dispatch_that_cannot_finish_before_deadline`），完整输出与退出码见 `docs/evidence/run_tests_fail.txt`。
- 修复后（提交 75c55d1 的代码）：6 项全部通过，完整输出与退出码见 `docs/evidence/run_tests_pass.txt`。
