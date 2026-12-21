# 自拟测试

使用标准库 `unittest`，在项目根目录运行：

```powershell
python -m unittest discover -s student_tests -v
```

`test_switch.py` 覆盖完成后释放容量并按队列唤醒、节点下线改路并忽略旧回执、取消后释放容量、deadline tick 过期和后续资源复用。`test_console.py` 验证离线后同一节点恢复重试时，旧的同节点回执不会误完成新执行。测试直接驱动真实 `Switch` 或操作台，不依赖隐藏用例。
