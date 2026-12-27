# 自拟测试

从仓库根目录运行：

```bash
python -m unittest discover -s student_tests -p "test_*.py" -v
```

测试覆盖：

1. 节点故障改路、旧回执失效与唯一交付（`test_fault_reassignment_and_unique_delivery`）。
2. 前驱依赖、并行分支与汇合（`test_dependency_parallel_join`）。
3. 排队、取消动作顺序与释放后重新派发（`test_cancel_release_order_and_requeue`）。
4. `custom` 的截止时间可行性过滤与多任务同时过期（`test_custom_deadline_filter_and_multi_expire`）。
5. 重复注册保留占用并正确处理容量变化（`test_reregister_preserves_busy_and_capacity`）。

## 先失败后通过的记录

`evidence/` 保存实现前（student.py 仍为初始空实现）和实现后的真实运行日志：

- `pre_implementation_20261221.txt`：初始 stub 返回 `None`，5 个测试全部失败。
- `post_implementation.txt`：完成实现后 5 个测试全部通过。

每个日志都记录了运行命令、Git 提交和输出。
