# 自拟测试（student_tests）

`test_switch.py` 包含 8 个 self-designed unittest 用例（> PRD 要求的至少 3 个）：

| 用例 | 覆盖点 |
|---|---|
| test_01_normal_delivery_once | 正常交付一次；重复回执忽略 |
| test_02_offline_redispatch_and_stale_receipt | 节点下线改派 + 旧回执忽略 |
| test_03_cancel_running_and_waiting | 取消运行中任务释放容量并调度等待任务；取消等待任务 |
| test_04_tick_expires_and_schedules | tick 到期先 expire 再 start |
| test_05_dependency_join | 依赖等待与完成后调度（串行唤醒） |
| test_06_custom_skips_infeasible_start | custom 策略对不可行节点不派发 |
| test_07_discover_sorted_and_includes_busy | discover 结果升序、包含忙节点、target 过滤 |
| test_08_duplicate_request_ignored | 重复请求编号忽略 |

## 运行方法

在 `final_project` 目录下：

```bash
python -m unittest discover -s student_tests -v
```

## 先失败后通过的证据

- 原始 stub（未实现）上运行：8 个测试全部失败（`FAILED (failures=8)`）
  → `docs/evidence/student_tests_before.txt`
- 实现 student.py 后运行：`Ran 8 tests ... OK`
  → `docs/evidence/student_tests_after.txt`
