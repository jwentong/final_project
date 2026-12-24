# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|T1 协议规格与验收设计|阅读 PROTOCOL.md、public_cases.py|docs/SPEC.md、docs/PLAN.md|人工检查四节完整并提交|进行中|
|T2 自拟测试（先失败）|T1 完成分支 my-switch|student_tests/test_my_case.py|python -m pytest student_tests -q（预期先失败并保存日志）|待开始|
|T3 注册/发现/摘挂与基础派发|T2|student.py|python run_public_tests.py（目标 30/30）|待开始|
|T4 排队、依赖、取消与超时|T3|student.py|python demo.py --group 1 --size 20 --seed 42 --trace|待开始|
|T5 故障改路、旧回执、重复请求|T4|student.py|python run_public_tests.py|待开始|
|T6 custom 策略设计与调参|T5|student.py|python results/run_experiments.py|待开始|
|T7 对照实验与四张图|T6|results/ 脚本、原始数据、PNG|重新运行脚本复现四张图|待开始|
|T8 操作台|T3-T6|frontend/|启动本地网页并用真实事件验证|待开始|
|T9 Word 报告|T7-T8|report/REPORT.docx|渲染检查模板与正文|待开始|
|T10 AI_LOG/ACCEPTANCE 与提交|T9|docs/AI_LOG.md、docs/ACCEPTANCE.md|git push 到 Fork 并开 PR|待开始|
