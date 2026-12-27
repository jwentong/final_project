# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|M0 研读任务书、协议与公开用例，固化规格|教师仓库 main 分支|docs/SPEC.md、docs/PLAN.md|人工核对 PROTOCOL.md、public_cases.py|完成（faec002）|
|M1 实现注册、发现、请求接纳、并发位、等待队列|M0|student.py|`python run_public_tests.py` 基础功能 30/30|完成（11ede73）|
|M2 实现完成回执、超时、取消、节点下线改路、前驱依赖|M1|student.py|run_public_tests.py 第 10、19–30 项|完成（11ede73）|
|M3 实现 static/random/round_robin/least_load 与 custom|M2|student.py|公开测试 30/30；`python demo.py --group 8 --size 600 --seed 42`|完成（11ede73，最终权重 99178ab）|
|M4 自拟测试与失败—通过证据|M1、M2|student_tests/、docs/ACCEPTANCE.md|`python -m unittest discover -s student_tests -p "test_*.py"`|完成（e4adfb9、b52b35d）|
|M5 操作台：发起请求、上下线、拓扑、路径、负载、队列、结果|M2|frontend/|`python frontend/server.py`，浏览器/接口自测|完成（b668703）|
|M6 对照实验脚本与原始数据|M3|results/|`python results/run_experiments.py`|完成（b4e7baa）|
|M7 四张图表与实验分析|M6|results/|`python results/plot_results.py`|完成（b4e7baa）|
|M8 撰写 Word 报告（含架构图、时序图、四张实验图）|M3–M7|report/REPORT.docx|打开报告与模板逐项核对；渲染检查|完成（report/REPORT.docx，待最终提交）|
|M9 AI 日志、验收记录与最终回归|全部|docs/AI_LOG.md、docs/ACCEPTANCE.md|30/30 + 自拟测试 + 实验复现|完成（最终提交见 PR）|

## 关键决策与风险

1. **基准策略与公开用例一致**：公开场景“超时”要求 `static` 在无法于截止前完成时仍按协议返回 `start`，因此截止可行性过滤只用于 `custom`，基准策略保持字面协议行为。
2. **重注册保留占用**：节点的 `busy` 在重复注册时保留；离线后重新注册按新节点从 0 开始。若丢失该差异，仿真器会报非法调度。
3. **过期与完成同刻**：由 `tick` 一次性清理到期任务，先输出终止动作，再开始等待任务；严格使用 `< deadline`。
4. **队列顺序**：故障改路的任务保留首次入队序号并排回队列，保证快照与调度顺序可复现。
5. **性能**：核心只存必要状态；每次调度只扫描等待任务与匹配候选，按场景规模满足单次响应限制。
6. **证据优先**：自拟测试在实现前运行并保存真实失败日志，实现后保存通过日志；报告中的图表只引用 `results/` 的实测数据。
7. **自定义策略的代价**：公平项提高平均 P，但会提高部分成本/时延；`results/ablate_custom.py` 保留消融数据，报告 4.3 节给出反例。
