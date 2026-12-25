# 自拟测试

在项目根目录执行：

```
python -m unittest discover -s student_tests -v
```

共有 14 项：10 项交换协议测试，4 项操作台同实例集成测试。覆盖到期与完成同刻、容量调低后保留占用、取消先确认再派发、离线等待恢复、同节点重试旧回执过滤、并行汇合、快照隔离、无路由及重复 ID、自定义策略等待快速节点、随机种子重置、网页演示计费和非法输入。

`results/logs/student_tests_before.txt` 是原版未实现 student.py 下的 10 个真实失败；`results/logs/student_tests_after.txt` 是最终 14 项通过。重点对照 `test_deadline_tie_and_release` 和 `test_reregister_preserves_occupancy`，失败及修复版本见 Git 提交 c2cba70、65581fd；最终策略 c7429c4。不修改教师公开用例。
