# 自拟测试说明（student_tests）

本目录包含 5 项覆盖协议关键边界与 `custom` 调度行为的自拟测试，位于 [test_switch.py](test_switch.py)，均仅依赖 Python 3.12 标准库与仓库自带模块。

## 运行方法

在项目根目录（含 `student.py`）执行：

```bash
python student_tests/test_switch.py
```

## 测试用例清单

| 编号 | 测试名称 | 覆盖的协议与调度边界 | 迭代验证情况 |
|---|---|---|---|
| 01 | `test_01_reregister_capacity_and_recovery_dispatch` | 重复注册扩容保留原并发占用并立即唤醒等待队列；故障节点离线后恢复上线自动接管等待任务 | 初版 `5e2c230` 失败 → 修复后通过 |
| 02 | `test_02_custom_tight_deadline_feasibility_and_zero_waste` | 异构快贵/慢便宜节点下紧截止任务强制选快节点按时交付；必超时任务不付费派发以保护成本 $C$ | 初版 `5e2c230` 失败 → 修复后通过 |
| 03 | `test_03_same_timestamp_expire_cancel_and_stale_done` | 同刻 `tick` 超时先终态后调度、`cancel` 释放占用先返 `cancelled` 后 `start`、过期与已取消任务的延迟 `done` 静默忽略 | 首次即通过 |
| 04 | `test_04_dag_parallel_join_and_parent_failure_isolation` | 4 节点 DAG（根 → 双并行分支 → 汇合）正常并行及单一分支被取消后汇合任务严格阻塞直至安全超时 | 首次即通过 |
| 05 | `test_05_cascading_offline_and_multi_stale_receipts` | 级联故障（A 下线改路 B → B 下线排队 → C 上线接管）及多份过期回执过滤与唯一交付 | 初版 `5e2c230` 失败 → 修复后通过 |

## 失败与修复证据文件

- [fail_before_fix.log](fail_before_fix.log)：提交 `5e2c230`（交换机初版 v1）运行 `python student_tests/test_switch.py` 的真实失败输出（2/5 通过，测试 01、02、05 失败）。
- [pass_after_fix.log](pass_after_fix.log)：修复 `register` 唤醒调度、离线恢复等待及 `custom` 截止期可行性门控后运行 `python student_tests/test_switch.py` 的完整通过输出（5/5 通过）。
