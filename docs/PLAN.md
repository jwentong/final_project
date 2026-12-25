# 开发计划
|阶段|前置条件|产物|验收方式|
|---|---|---|---|
|1 设计|阅读协议、运行原始演示|SPEC、PLAN|初始 0/30，单独提交设计|
|2 测试|明确状态转换|student_tests|python -m unittest discover -s student_tests -v，保存未实现时的失败输出|
|3 核心|边界测试就绪|student.py|重跑自拟测试及 python run_public_tests.py，逐事件核对|
|4 仿真|协议通过|results|固定输入，扫描到达率、规模、故障与策略；检查数据复现|
|5 操作台|接口稳定|frontend|提交、故障改派、排队与交付演示|
|6 交付|实测记录齐全|ACCEPTANCE、AI_LOG、报告|核对受测版本、图表、模板与打印布局|

进度和提交号以后续 ACCEPTANCE.md 为准。