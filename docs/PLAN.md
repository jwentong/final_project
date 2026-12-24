# 开发计划

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| 读懂 PRD、协议与评分规则 | 无 | — | 阅读 PRD.md / PROTOCOL.md / SCORING.md | 完成 |
| 实现注册、能力索引与单次派发 | 协议 | student.py | python run_public_tests.py | 完成 |
| 实现并发、排队、依赖、取消与超时 | 上一步 | student.py | python run_public_tests.py | 完成 |
| 实现故障改路与旧回执忽略 | 上一步 | student.py | python run_public_tests.py | 完成 |
| 设计 custom 策略并调优 | 基准策略 | student.py | python results/evaluate.py | 完成 |
| 对照实验与四张图 | custom 稳定 | results/experiments.py | python results/experiments.py | 完成 |
| 交互式操作台 | Switch | frontend/console.py | python frontend/console.py | 完成 |
| 自拟测试 | Switch | student_tests/test_switch.py | python student_tests/test_switch.py | 完成 |
| 过程文档与报告 | 全部实现 | docs/、report/ | 人工核对 | 完成 |
