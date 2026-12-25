# 独立验证

在项目根目录用 Python 3.12 运行。

- `python -m unittest discover -s student_tests -v` 检查 7 个自拟边界场景，预期全部通过。相同测试在核心实现前后的输出见 logs/red.txt 和 logs/green.txt。
- `python student_tests/replay.py` 通过真实操作台重放定向、正常和故障路径，断言结果、耗时与费用，覆盖写入 logs/target.jsonl、normal.jsonl、failover.jsonl。每行含输入、动作、快照和累计费用。
- `python run_public_tests.py` 走教师 Channel 子进程协议。其余日志的命令及版本见 docs/ACCEPTANCE.md。
