# 开发计划

分支 `my-switch`。先提交规格与计划，再实现 `student.py`，随后做实验、界面与报告。每个任务完成后回填"完成情况"并写明证据位置。

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
| 1 跑通基准演示与初始测试|Python 3.12、Git、克隆课程仓库|—|`python demo.py --baseline`；`python run_public_tests.py`（初始 0/30）|已完成：2026-12-21 基准演示三种策略均为 87.5%；初始公开测试 0/30|
| 2 编写规格与计划|任务 1|docs/SPEC.md、docs/PLAN.md|阅读并逐条核对协议 PROTOCOL.md|已完成：SPEC 列出事件、状态、动作次序、边界条件与验收条件 A1–A6（1c06615）|
| 3 实现协议层与四种基准策略|任务 2|student.py|`python run_public_tests.py` → 30/30（A1）|已完成：30/30（ac1084b）|
| 4 对照课堂参考数据|任务 3|—|`python demo.py --group 8 --size 600 --seed 42`，核对 A2|已完成：三种基准策略的完成率与成本与课堂参考值完全一致|
| 5 实现并调优 custom 策略|任务 3|student.py、results/evaluate.py|`python results/evaluate.py`，核对 A3、A4|已完成：8 类 × 10 种子无协议错误，新版 custom 合计 26.61 分，最佳单一基准 random 为 25.28 分|
| 6 自拟测试|任务 3、5|student_tests/run_tests.py、student_tests/regress.py|`python student_tests/run_tests.py`（A5），`python student_tests/regress.py`|初版 23 项（cc21c98），本次补充 7 项。30 项全部通过，三个缺陷变体均按预期失败|
| 7 操作台|任务 3|frontend/console.py|按 frontend/README.md 启动并操作（A6）|已完成：标准库网页，演示故障改路（7ea635c）|
| 8 对照实验与四张图|任务 5|results/run_experiments.py、results/plot_figures.py、results/data/、results/figures/|`python results/run_experiments.py`、`python results/plot_figures.py`|初版 56aab43。本次按种子计算到达率并重跑全部实验，新增 comparison.csv|
| 9 报告与过程记录|任务 4–8|report/REPORT.docx、docs/AI_LOG.md、docs/ACCEPTANCE.md|按 ACCEPTANCE 表逐项回读证据|已完成|
| 10 提交与 PR|任务 9|—|推送分支；向 `jwentong/final_project` 的 main 发起一个 PR，标题 `现代交换期末-范睿恒-2024271068`|初次提交已完成，fork 为 fruin6767/final_project，分支 my-switch 已推送；PR https://github.com/jwentong/final_project/pull/11（标题 `现代交换期末-范睿恒-2024271068`），机器人公开评测评论为「通过 30/30，基础功能 50.00/50」|
