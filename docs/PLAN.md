# 开发计划（PLAN）

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|阅读 PRD、PROTOCOL、公开用例与评测代码|仓库源码|—|`python run_public_tests.py`（stub 基线 0/30）|✅ 0/30 已记录（docs/evidence/public_stub_before.txt）|
|写系统规格：状态机、事件、动作、约束、验收条件|协议|docs/SPEC.md|人工检查 + 对照 PROTOCOL.md|✅|
|拆分开发任务（本表）|SPEC|docs/PLAN.md|—|✅|
|实现核心状态机与事件处理（register/offline/discover/request/done/cancel/tick）|SPEC|student.py|`python run_public_tests.py` → 30/30|✅ 30/30（public_after_impl.txt）|
|自拟测试（8 项：正常交付、故障改路、取消、超时、依赖汇合、custom 可行性、discover、重复请求）|student.py|student_tests/test_switch.py|`python -m unittest discover -s student_tests -v`|✅ stub 8 失败 → 实现后 8/8 OK|
|实现 static/random/round_robin/least_load（复用 baselines.choose）与自定义 custom 策略|核心状态机|student.py `_pick_custom`|公开测试 30/30|✅|
|custom 权重调参（W_DELAY/W_COST/W_LOAD/W_UTIL）|custom 实现|results/tune_round1.py, tune_round2.py|见 results/tuning_*.txt|✅ sumP(seed42) 6.34 → 6.46|
|多随机种子验证权重（43/44/45）|调参完成|results/tuning_round2.txt|同上|✅ 未过拟合|
|四组对照实验（到达率/节点数/故障比例/成本）|实现|results/experiments.py|`python results/experiments.py`|✅ CSV + 图片|
|8 类场景 × 5 策略 × 5 种子的基准对比|实现|results/group_benchmark.py|`python results/group_benchmark.py`|✅ custom 平均 P=0.8023 vs 0.7398|
|终端操作台（发起请求、上下线、拓扑/队列/路径/结果）|student.py|frontend/app.py|`python frontend/app.py --demo`|✅（frontend_demo.txt）|
|写报告（学校模板）|实验数据|report/REPORT.docx|—|✅|
|提交 PR（标题：现代交换期末-吴培立-2024280421）|以上全部|—|GitHub PR|⏳ 待推送|
