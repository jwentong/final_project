# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|T1 协议规格与验收设计|阅读 PROTOCOL.md、public_cases.py、SCORING.md|docs/SPEC.md、docs/PLAN.md|人工检查四节完整并提交|完成（0fcaaf0）|
|T2 自拟测试（先失败）|T1 完成分支 my-switch|student_tests/test_my_case.py|python -m pytest student_tests -q（5 failed 保存到 tdd_red.log）|完成（d93c3e7）|
|T3 注册/发现/摘挂与基础派发|T2|student.py|python run_public_tests.py → 30/30，基础功能 50.00/50|完成（d93c3e7）|
|T4 排队、依赖、取消与超时|T3|student.py|python demo.py --group 1 --size 20 --seed 42 → 四种策略与 custom 正常完成|完成（d93c3e7）|
|T5 故障改路、旧回执、重复请求|T4|student.py|python run_public_tests.py 第 27、30 项 PASS；自拟测试 5 passed|完成（d93c3e7）|
|T6 custom 策略设计与调参|T5|student.py|8 组场景×种子 1/2/3：custom 平均 P 0.7511，四种基线 0.6665–0.7054|完成（d93c3e7）|
|T7 对照实验与四张图|T6|results/run_experiments.py、data/*.json、fig1–fig4|python results/run_experiments.py 重跑可复现|完成|
|T8 操作台|T3–T6|frontend/server.py、index.html、README.md|python frontend/server.py → http://127.0.0.1:8060；frontend_smoke 通过|完成|
|T9 Word 报告|T7–T8|report/REPORT.docx|python-docx 重新打开校验章节与图片；渲染检查版面|完成|
|T10 AI_LOG/ACCEPTANCE 与提交|T9|docs/AI_LOG.md、docs/ACCEPTANCE.md|git push 到 Fork 并开 PR|完成|
