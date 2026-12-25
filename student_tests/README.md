# 自拟测试

5 个自拟测试，直接驱动 `student.py` 的 `Switch`（与 `worker.py`、`channel.py` 用的是同一套接口），
其中 2 个保留了"先失败、修复后通过"的真实运行记录。

## 运行方法

在**项目根目录**执行（测试文件自己会把项目根目录加入 `sys.path`，所以不在根目录也能跑）：

```bash
python student_tests/run_all.py            # 一次跑完 5 个用例
python student_tests/test_cancel_waiting.py # 单跑某一个
```

`run_all.py` 会逐个打印 PASS/FAIL，最后汇总 `自拟测试 n/5 通过`，
任一用例失败时退出码为 1。

## 用例清单

|文件|验证什么|协议依据|状态|
|---|---|---|---|
|`test_priority_expire.py`|deadline 到达时先返回 `expire`，同一时刻的过期 `done` 必须静默丢弃、不重复交付|"同一时刻依次处理超时、完成、其他输入"|通过（回归）|
|`test_join_deps.py`|汇合任务必须等**全部**前驱 `delivered` 才派发；部分前驱完成时仍留在等待队列；后到的 `done` 里先回 `result` 再 `start` 后继|"只有所有前驱成功后才能派发子任务"|通过（回归）|
|`test_agent_capacity_queue.py`|容量 1 时第二个任务进等待队列，`done` 释放后同一事件内完成"回执 + 唤醒"|"满载排队，空位释放后调度"|通过（回归）|
|`test_cancel_waiting.py`|取消**排队中**的任务也必须返回 `cancelled`；单元级 + `simulate()` 端到端两级验证|"cancel 撤销尚未结束的任务并从等待队列释放"|先失败，修复后通过|
|`test_reregister_wakes_queue.py`|唯一节点下线后任务退回队列，节点重新 `register` 时必须重新派发|"offline 后允许立即改路；register 更新能力"|先失败，修复后通过|

## 先失败、修复后通过的真实记录

两个用例最初都是**对着真实缺陷**写的，先在未修复的代码上跑出失败，再改 `student.py`：

```text
student_tests/run_before_fix.txt   # 回退两处修复后运行，3/5 通过
student_tests/run_after_fix.txt    # 修复后运行，5/5 通过
```

修复前的输出（摘录）：

```text
[test_cancel_waiting]
test_cancel_waiting: FAIL - 排队任务取消必须回 cancelled，实际 []
[test_reregister_wakes_queue]
test_reregister_wakes_queue: FAIL - 节点恢复后未唤醒等待任务，实际 []
自拟测试 3/5 通过
```

修复后的输出：

```text
[test_cancel_waiting]
  unit: 排队任务取消 -> [cancelled]  PASS
  e2e: simulate() 未抛 ValueError，x 正常交付  PASS
test_cancel_waiting: PASS
[test_reregister_wakes_queue]
test_reregister_wakes_queue: PASS
自拟测试 5/5 通过
```

## 两处缺陷的实际影响

1. **取消排队任务不回 `cancelled`。** 旧实现只在任务正在执行时返回 `cancelled`，
   排队中的任务被静默移出队列。`simulator.simulate` 对 `cancel` 事件的校验是
   "目标仍在 live 中就必须收到 `cancelled` 动作"，否则抛
   `ValueError("未处理回执、超时或取消")`，整组场景直接判 0 分。
   公开用例第 26 项只覆盖"取消正在执行的任务"，所以没有暴露这个问题。
2. **节点恢复上线不唤醒等待队列。** `offline` 会把执行中的任务退回队列，
   但如果该能力只有这一个节点，任务只能等节点重新 `register`；
   旧的 `register` 只更新能力、不触发调度，任务会一直躺到超时。
   隐藏场景第 6、8 类（随机离线与恢复、混合业务）正好覆盖这条路径，
   直接吃掉按时完成率。

两处修复分别落在 `student.py` 的 `register` 与 `cancel` 分支，
公开测试仍是 30/30，自拟测试 5/5。
