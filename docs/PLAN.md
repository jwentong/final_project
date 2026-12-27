# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|梳理事件、动作和状态转换|阅读 PROTOCOL.md 和 public_cases.py|docs/SPEC.md|人工复核|已完成|
|实现节点注册、发现、请求、回执|状态与接口定义|student.py|python run_public_tests.py|已完成|
|实现等待、前驱、容量、取消、超时|基础调度|student.py|公开用例 18-26|已完成|
|实现故障改路和旧回执失效|节点上下线逻辑|student.py|公开用例 27、30|已完成|
|实现四种调度策略|baselines.py|student.py|python demo.py --group 8 --size 600 --seed 42|已完成|
|实现本地操作台|student.Switch|frontend/server.py|python frontend/server.py|已完成|
|编写自拟测试|核心实现稳定|student_tests/test_switch.py|python -m unittest discover -s student_tests -p "test_*.py" -v|已完成|
|运行对照实验|四种策略可用|results/experiment.py|python results/experiment.py|已完成|
|填写验收和报告|实验结果与测试记录|docs/ACCEPTANCE.md、docs/AI_LOG.md、report/REPORT.docx|提交前复核|已完成|
