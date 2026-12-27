# 开发计划（PLAN）

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|读协议、写规格与计划|无|docs/SPEC.md、docs/PLAN.md|人工核对 PROTOCOL.md|完成|
|节点注册/查询/在线表|规格|student.py|`python run_public_tests.py` 中 01–08 用例|完成|
|派发、排队与释放再调度|01–08|student.py|公开用例 09–13、18–21|完成|
|前驱依赖与并行汇合|排队|student.py|公开用例 22–24|完成|
|超时、取消、离线改路与旧回执|排队/依赖|student.py|公开用例 25–30|完成|
|四种基线策略 + custom 策略|custom|baselines.py、student.py|`python demo.py --group 1 --size 20 --seed 42`|完成|
|终端操作台|student.py|frontend/console.py|`python frontend/console.py --demo`|完成|
|6 个自拟测试（TDD）|接口|student_tests/test_switch.py|`python -m unittest student_tests.test_switch -v`|完成（先 6 失败后 6 通过）|
|四组对照实验与四张图|custom|results/experiment.py|`python results/experiment.py`|完成|
|Word 报告|全部实验|report/REPORT.docx|打开检查|完成（13 页）|
|提交 PR|全部|仓库|PR #33：https://github.com/jwentong/final_project/pull/33|完成|

关键节点：
- 第 1 阶段：注册、查询、单次派发（公开用例 01–13）；
- 第 2 阶段：并发排队、依赖汇合、故障与取消（14–30）；
- 第 3 阶段：custom 策略调优、操作台、四组对照实验、报告。
