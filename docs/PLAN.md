# 开发计划（PLAN）

三周排期，按"规格 → 核心正确性 → 策略 → 界面 → 实验与报告"推进。每项完成后填写提交编号与验收结果。

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|T0 环境与仓库：克隆课程仓库，建 `my-switch` 分支，跑通基准演示与初始测试|无|—|`python demo.py --baseline`、`python run_public_tests.py`（0/30）|已完成|
|T1 编写系统规格 SPEC 与开发计划 PLAN|T0|`docs/SPEC.md`、`docs/PLAN.md`|人工评审 + 提交|已完成|
|T2 交换机骨架：状态结构、事件分发、快照|T1|`student.py`|`python run_public_tests.py`|已完成|
|T3 注册/发现/转发/结果/快照（用例 1–14、29）|T2|`student.py`|公开用例 1–14、29 通过|已完成|
|T4 排队、容量、释放再调度（用例 18–21）|T3|`student.py`|公开用例 18–21 通过|已完成|
|T5 依赖、串行唤醒、并行汇合（用例 22–24）|T4|`student.py`|公开用例 22–24 通过|已完成|
|T6 超时、取消、故障改路、重复请求、过期回执（用例 25–28、30）|T5|`student.py`|公开用例 25–28、30 通过，总计 30/30|已完成|
|T7 四种对照策略与 custom 初始实现|T6|`student.py`|`python demo.py --group 1 --size 20 --seed 42 --trace`|已完成|
|T8 自拟测试：至少 3 个，其中 2 个先失败后通过|T3 起可并行|`student_tests/`|`python -m unittest discover -s student_tests`|已完成|
|T9 custom 权重调优：8 类场景 × 多种子网格搜索|T7|`student.py`、`results/tune_custom.py`|`results/raw/tune_custom.json`，记录最优权重|已完成|
|T10 操作台：后端事件接口 + 前端拓扑/队列/日志/回放|T7|`frontend/`|`python frontend/server.py` 人工核验，按 `frontend/README.md` 操作|已完成|
|T11 四组对照实验：到达率、节点数、故障比例、策略成本|T9|`results/`|`python results/run_experiments.py`，生成 `results/raw/*.json` 与 `results/figures/*.png`|已完成|
|T12 报告：按评分项撰写并写入 `report/REPORT.docx`|T11|`report/REPORT.docx`|对照评分细则自查|已完成|
|T13 验收与 AI 记录：补全 `docs/AI_LOG.md`、`docs/ACCEPTANCE.md`|T6–T12|`docs/`|逐项命令可复现，记录提交编号|已完成（含课堂 PPT 核对后的架构图/时序图与操作台时钟修复）|
|T14 提交 PR：推送 `my-switch`，标题"现代交换期末-姓名-学号"（英文半角连字符），保持开放|T12、T13|—|GitHub PR 页面与机器人评论版本号|待办（需本人 GitHub 账号操作，并填写姓名与完整学号）|
|T15 展示准备：演示 + 2 分钟答辩脚本（现场改容量/下线节点）|T14|`docs/PRESENTATION.md`|按脚本预演计时|已完成脚本（3 分钟精简版 + 6 分钟加长版，均经 Console 预演；待本人计时演练）|

## 依赖关系

```
T0 → T1 → T2 → T3 → T4 → T5 → T6 → T7 → T9 → T11 → T12 → T14 → T15
                    └→ T8          └→ T10
T6–T12 → T13 → T14
```

## 风险与对策

- **协议细节偏差**：严格按 `PROTOCOL.md` 与 `simulator.py` 校验逻辑实现，公开用例逐步比对；每个边界写入 `student_tests/`。
- **custom 过拟合公开种子**：权重在 8 类场景、多个种子上取均值，不只针对单一 seed。
- **性能**：候选扫描 O(N)，2000 请求毫秒级；若 `done` 释放位后调度耗时增长，用按技能分组的候选索引优化。
- **提交合规**：PR 标题与目标分支核对，签名页不进入仓库。
