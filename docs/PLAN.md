# 开发计划

个人项目，按“先规格与验收、再核心协议、再算法调优、再界面与实验、最后报告与提交”的顺序推进。

## 里程碑

| 阶段 | 目标 | 主要产物 | 验收命令 |
|---|---|---|---|
| M0 规格 | 明确对象、状态、动作、边界与验收条件 | `docs/SPEC.md`、`docs/PLAN.md` | 文档自检：每条 AC 均对应可执行验证 |
| M1 协议 | 实现 `Switch.step()` / `snapshot()`，通过 30 个公开用例 | `student.py` | `python run_public_tests.py` → 30/30 |
| M2 边界与自测 | 覆盖 tick、旧回执、下线重排、取消、并行汇合、可行性过滤；保留两次失败→通过证据 | `student_tests/`、`student_tests/evidence/` | `python -m unittest discover -s student_tests -v` |
| M3 算法 | 实现并调优 `custom`；在 8 类场景、多随机种子上验证 `P` | `student.py`、`results/data/exp4_*.csv` | `python results/run_experiments.py` |
| M4 操作台 | 真实 `Switch` 驱动的本地网页，支持请求、上下线、拓扑、队列、结果与日志 | `frontend/` | `python frontend/app.py` 后访问 `http://127.0.0.1:8000` |
| M5 实验 | 完成四组对照实验、原始数据、参数与图表 | `results/` | `python results/run_experiments.py` |
| M6 报告与提交 | 使用学校模板撰写 Word 报告，整理 AI 记录与验收记录，提交开放 PR | `report/REPORT.docx`、`docs/AI_LOG.md`、`docs/ACCEPTANCE.md` | 按 `docs/ACCEPTANCE.md` 清单逐项核对 |

## 任务拆分

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| T1 需求梳理与电话交换映射 | 阅读 PRD、PROTOCOL、SCORING、PPT | `docs/SPEC.md` | 人工核对评分点覆盖 | 已完成 |
| T2 状态机与事件处理骨架 | T1 | `student.py` | `python run_public_tests.py` | 已完成 |
| T3 节点注册/发现/上下线 | T2 | `student.py` | 公开用例 01–08、27–30 | 已完成 |
| T4 请求去重、拒绝、排队与释放 | T2 | `student.py` | 公开用例 09–20、28–29 | 已完成 |
| T5 依赖图与并行汇合 | T4 | `student.py` | 公开用例 21–24 | 已完成 |
| T6 到期、取消、旧回执与唯一交付 | T4 | `student.py` | 公开用例 25–26、30 | 已完成 |
| T7 `custom` 策略设计与调参 | T2–T6 | `student.py`、`results/run_experiments.py` | 8 类场景多种子对比 `P` | 已完成 |
| T8 自拟测试与失败→通过证据 | T3–T6 | `student_tests/` | `python -m unittest discover -s student_tests -v` | 已完成 |
| T9 本地网页操作台 | T2 | `frontend/` | `python frontend/app.py`；HTTP/API 冒烟测试 | 已完成 |
| T10 四组对照实验与图表 | T7 | `results/` | `python results/run_experiments.py` | 已完成 |
| T11 AI 协作与验收记录 | T8–T10 | `docs/AI_LOG.md`、`docs/ACCEPTANCE.md` | 证据路径与提交编号齐全 | 已完成 |
| T12 Word 报告与开放 PR | T10–T11 | `report/REPORT.docx` | 渲染逐页检查；`git push` 后核对 PR 版本 | 报告已完成；PR 待推送 |

## 关键设计决策

1. **等待队列与故障回收**：等待队列按任务原始到达序号排序；节点下线时其执行中任务保留原 `seq` 回队，从而排在后来任务之前，符合先到先服务并减少改派时延。
2. **旧回执防护**：`done` 同时校验任务状态、`task.node` 与 `done.agent`；不匹配直接返回 `[]`，不释放任何并发位。
3. **到期处理**：`tick` 即使不带 `id` 也扫描全部 `deadline ≤ now` 的任务，按入队顺序批量 `expire`，随后在同一响应中派发已释放资源可承载的任务。
4. **`custom` 的可行性过滤**：只允许 `now + delay < deadline` 的节点，避免“启动即注定超时”的无效占用与费用。
5. **公平性优先于微小成本收益**：节点评分以累计利用率预测为主项；成本、时延只作为小权重 tie-break，避免为省成本把负载压到少数节点导致 Jain 公平性骤降。
6. **任务优先级**：`deadline + 3 × arrival` 在集中到达（H4/H5）时近似 EDF，显著提高 H5 完成率；在到达分散时趋近 FIFO，减轻 H4 中归一化时延恶化。

## 风险与回退

| 风险 | 应对 |
|---|---|
| `custom` 参数过拟合本地种子 | 使用 5–10 个种子均值选择；验证集上各配置差异 < 0.003 时选择更简单的配置 |
| 响应超时或超出 64 KiB | 每事件动作数受容量限制；`O(节点数 + 等待数)` 复杂度，H2 2000 请求实测单事件远低于 4 秒 |
| 修改 `student.py` 破坏公开用例 | 每次改动先跑 `run_public_tests.py` 与自拟测试；git 分阶段提交可回退 |
| 报告图表与原始数据不一致 | 报告数字全部引用 `results/data/*_summary.csv` 并由 `run_experiments.py` 重新生成 |
