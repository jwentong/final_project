# 自拟测试

运行：`python student_tests/test_cases.py`

三个场景，每个场景从全新 Switch 开始：
1. 故障改路 + 旧回执忽略；
2. 满载排队 + 释放再调度；
3. 并行汇合 + 前驱约束。

其中前两个保留先失败后通过的真实记录，见 docs/ACCEPTANCE.md。
