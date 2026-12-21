# 自拟测试

运行方法（在项目根目录）：

```bash
python -m unittest discover -s student_tests -v
```

## 用例说明

`test_switch.py` 共 7 个用例，直接驱动 `student.Switch` 或通过 `simulator.simulate` 驱动同一个实例：

| 用例 | 验收点 |
|---|---|
| `test_first_stage_exchange_delivers_once` | 注册 A/B、查询 math、向 B 发 T1，回执只交付一次，前后快照正确 |
| `test_fault_reroute_ignores_stale_receipt` | 第 1 秒派给 A，第 3 秒 A 下线改派 B，第 5 秒旧回执返回 `[]`，第 7 秒只交付一次 |
| `test_cancel_releases_then_dispatches_waiter` | 取消先返回 `cancelled`，再派发等待任务 |
| `test_reregister_preserves_occupancy_and_updates_capacity` | 重复注册保留占用并应用新容量 |
| `test_finish_at_deadline_expires_instead_of_result` | 完成时刻等于截止时刻时先过期，迟到回执忽略 |
| `test_custom_shares_load_between_heterogeneous_nodes` | custom 不应让空闲的慢节点完全饿死，Jain 指数 ≥ 0.9 |
| `test_custom_fairness_not_below_baselines` | group 1/2/7（seed 1）上 custom 平均 Jain 指数不低于最好的对照策略 |

## 先失败后通过的记录

`evidence/` 保存两次运行的真实终端输出：

- `2026-12-21_fail_before_fix.txt`：首次提交测试（提交 `0c8c159`，当时 `student.py` 仍为 `7d8ce45` 版本）时，5 项通过、2 项 custom 公平性用例失败：饥饿场景只用了 A（J=0.5 未断言到），group 1/2/7 的 custom 平均 J=0.6892，低于 random 的 0.8671。
- `2026-12-21_pass_after_fix.txt`：提交 `20143a9` 修改 custom 评分（累计利用率改为当前比值、重新标定权重）后 7 项全部通过，公开用例仍 30/30。
