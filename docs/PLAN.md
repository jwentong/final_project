# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|设计规格与计划|阅读 PRD/PROTOCOL/SCORING|docs/SPEC.md、docs/PLAN.md|git commit 设计文档|待办|
|实现交换机核心|SPEC/PLAN 完成|student.py|python run_public_tests.py|待办|
|公开测试 30/30|核心实现|student.py|python run_public_tests.py|待办|
|八类场景仿真无协议错误|公开测试通过|student.py、demo.py|python demo.py --group 1..8 --size ...|待办|
|自拟测试与失败-通过记录|核心实现|student_tests/|python student_tests/test_switch.py|待办|
|交互操作台（同一 Switch 实例）|核心实现|frontend/|python frontend/server.py（或终端界面）|待办|
|四张对照实验图与原始数据|学生交换机可用|results/|python results/run_experiments.py|待办|
|报告与过程记录|实验完成|docs/AI_LOG.md、docs/ACCEPTANCE.md、report/REPORT.docx|打开文档核对|待办|
