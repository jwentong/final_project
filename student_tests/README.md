# 自拟测试

共 6 个 `unittest` 用例，覆盖：

- 注册、查询、指定节点交付与重复回执忽略；
- 容量排队、释放后重新调度与取消；
- 节点下线改派与旧回执忽略；
- 前驱依赖与并行汇合；
- 截止超时、重复请求与迟到回执；
- 重复注册保留占用、容量变化后调度等待任务。

## 运行

在项目根目录执行：

```powershell
py -3.12 -B -m unittest discover -s student_tests -v
```

## 先失败后通过记录

- 实现前代码版本：`1aa8ac1`（`student.py` 为初始占位实现）。
- 实现后代码版本：`7ff78d3`。
- 同一组测试在 `1aa8ac1` 的 `student.py` 上全部失败，在 `7ff78d3` 上全部通过。
- 完整输出见 `student_tests/evidence/before_1aa8ac1.txt` 与 `student_tests/evidence/after_7ff78d3.txt`。

其中两项重点回归：

- `test_basic_exchange_and_duplicate_receipt`
- `test_offline_reroute_and_stale_receipt_ignored`
