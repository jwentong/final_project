# AgentSwitch 开发计划（PLAN）

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| T1 环境与基准演示 | Python 3.12、Git、Fork 仓库 | — | `python demo.py --baseline`；`python run_public_tests.py` | 已完成：基准三策略可运行，初始公开测试 0/30 |
| T2 规格与计划 | T1 | `docs/SPEC.md`、`docs/PLAN.md` | 人工核对协议字段与验收条件 | 已完成并首先提交 |
| T3 注册表、发现与单次转发 | T2 | `student.py` | `python run_public_tests.py` 用例 1–13 | 待实现 |
| T4 容量、排队与调度策略 | T3 | `student.py` | 公开用例 14–21 | 待实现 |
| T5 依赖、并行汇合、超时、取消 | T4 | `student.py` | 公开用例 22–26 | 待实现 |
| T6 故障改路、旧回执与唯一交付 | T5 | `student.py` | 公开用例 27–30 | 待实现 |
| T7 自拟测试与失败/通过留证 | T3–T6 分阶段 | `student_tests/`、`docs/ACCEPTANCE.md` | `python -m unittest discover -s student_tests -v` | 待实现 |
| T8 custom 策略设计与调参 | T6 | `student.py`、`results/` | 模拟器 8 类场景指标对比 | 待实现 |
| T9 对照实验与四张图 | T8 | `results/run_experiments.py`、`results/data/`、`results/figures/` | `python results/run_experiments.py` | 待实现 |
| T10 网页操作台 | T3–T6 | `frontend/` | `python frontend/server.py` 后访问本地端口 | 待实现 |
| T11 实验报告 | T8–T10 | `report/REPORT.docx` | 打开核验五部分内容与图表 | 待实现 |
| T12 过程记录、推送与 PR | T1–T11 | `docs/AI_LOG.md`、`docs/ACCEPTANCE.md` | 核对 PR 标题、目标分支与机器人评论版本 | 待实现 |
