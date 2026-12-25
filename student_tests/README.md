# 自拟测试

运行：

```bash
python student_tests/test_switch.py
```

覆盖公开用例之外的五个协议边界：依赖与并行汇合、故障改路与旧回执忽略、取消后释放并调度、发现含忙节点与重复请求忽略、热点突发场景无协议错误。

两次“先失败后通过”的真实记录见 `docs/ACCEPTANCE.md`。
