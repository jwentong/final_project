# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|基准与设计|Python 3.12，my-switch|docs/SPEC.md、PLAN.md|python demo.py --baseline --trace 和 python run_public_tests.py|初始 0/30，设计先提交|
|固定边界期望|协议与基准|student_tests/|python -m unittest discover -s student_tests -v|待保留失败输出|
|注册、接续与快照|测试已定义|student.py|python -m unittest discover -s student_tests -v|待实现|
|并发、故障及策略|单次交换|student.py|python run_public_tests.py|待实现|
|交互与复查|可运行核心|frontend/|python frontend/console.py|待实现|
|小规模跟踪、混合场景和对照|通过功能验证|results/|python demo.py --group 1 --size 20 --seed 42 --trace，再执行组 8 和四图脚本|待实验|
|证据与报告|固定受测提交|docs/、report/REPORT.docx|复跑测试并检查 A4 排版和图表|仅本地，不创建 PR|
