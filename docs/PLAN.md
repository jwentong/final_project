# AgentSwitch 开发计划（PLAN）

| 阶段 | 任务 | 前置条件 | 实现 / 交付文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|---|
| 阶段 0 | Fork/建立个人开发分支，跑通基线演示与初始测试（0/30） | Python 3.12、Git | `my-switch` 分支 | `python demo.py --baseline`、`python run_public_tests.py` | 已完成 |
| 阶段 1 | 编写交换协议规格与开发计划并率先提交 | 阅读 `PRD.md`、`PROTOCOL.md`、`SCORING.md` | `docs/SPEC.md`、`docs/PLAN.md` | `git log -1 --stat`（提交 `c933e66`） | 已完成 |
| 阶段 2 | 实现基础交换机核心（注册表、能力索引、会话、排队、前驱、取消、超时、故障改路及四种基线策略） | 阶段 1 完成 | `student.py` | `python run_public_tests.py`（实测 30/30，提交 `5e2c230`） | 已完成 |
| 阶段 3 | 编写自拟边界测试并记录至少两次“先失败后修复通过”的迭代过程 | 阶段 2 完成 | `student_tests/test_switch.py`、`student_tests/README.md`、`fail_before_fix.log`、`pass_after_fix.log` | `python student_tests/test_switch.py`（`2/5` → `5/5`，提交 `5e2c230` → `0026116`） | 已完成 |
| 阶段 4 | 设计与调优 `custom` 在线边际效用调度算法（DUM-Sched），在 H1–H8 与异构紧时限场景基准评测 | 阶段 2–3 完成 | `student.py` | `python demo.py --group 8 --size 600 --seed 42`（$P=0.8965, Q=1.000$，提交 `0026116`） | 已完成 |
| 阶段 5 | 开发基于标准库和真实 `Switch` 实例的可交互可视化操作台 | 阶段 4 完成 | `frontend/server.py`、`frontend/index.html`、`frontend/README.md` | `python frontend/server.py` 并实测全部交互控件（提交 `0026116`） | 已完成 |
| 阶段 6 | 运行四组控制变量对照实验与全 8 类/反例评测，保存原始数据与四张高清图表 | 阶段 4 完成 | `results/run_experiments.py`、`results/*.csv`、`results/*.json`、`results/*.png`、`results/README.md` | `python results/run_experiments.py`（提交 `faed6b6`） | 已完成 |
| 阶段 7 | 补齐 AI 协作日志、验收记录及深圳大学模板 Word 报告并逐页核验排版 | 阶段 2–6 完成 | `docs/AI_LOG.md`、`docs/ACCEPTANCE.md`、`report/REPORT.docx` | `python run_public_tests.py` + `python student_tests/test_switch.py` + PDF 逐页目视核验 | 已完成 |
