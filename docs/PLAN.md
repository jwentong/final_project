# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|解析协议并建立状态机|阅读 PROTOCOL.md|student.py|python run_public_tests.py|已完成|
|实现等待、依赖、超时、取消和故障改路|基础状态机|student.py|python run_public_tests.py|已完成|
|实现可交互操作台|student.py|frontend/app.py frontend/index.html|python frontend/app.py|已完成|
|添加容量、依赖和故障自拟测试|状态机完成|student_tests/test_switch.py|python -m unittest student_tests.test_switch -v|已完成|
|生成四类对照指标和原始数据|公开仿真入口可用|results/run_experiment.py|python results/run_experiment.py 100 42|已完成|
|填写报告、验收与协作记录|实验完成|report/REPORT.docx docs/*.md|人工核查及公开测试|已完成|
