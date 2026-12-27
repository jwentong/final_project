# 验收记录（ACCEPTANCE）

本文件记录 AgentSwitch 项目从初始基线、协议核心实现、自拟边界测试暴露缺陷与修复、自主算法基准评测、交互操作台实测到四组对照实验的全链路验收证据。

## 一、全阶段验收汇总表

| 场景 | 预期 | 实际 | 命令及证据路径 | 提交编号 |
|---|---|---|---|---|
| 初始空桩基线复现 | `demo.py --baseline` 正常输出三基线结果；初始 `student.py` 公开测试 `0/30` | `random` 93.50% / `round_robin` 90.67% / `least_load` 93.50%；初始公开测试 `0/30`（`0.00/50`） | `python demo.py --baseline`；`python run_public_tests.py` | `c933e66` |
| 交换机初版公开测试 | 通过全部 30 项公开用例（`50.00/50`），覆盖发现、排队、取消、超时、重复请求、前驱依赖、故障改路及四种基准策略 | 公开测试 `30/30` 通过（`50.00/50`），协议 0 违例 | `python run_public_tests.py` | `5e2c230` |
| 自拟 5 项边界测试（修复前） | 暴露初版在扩容唤醒、故障恢复及紧截止门控上的缺陷 | 实际通过 `2/5`；`test_01`、`test_02`、`test_05` 真实失败 | `python student_tests/test_switch.py`；证据：`student_tests/fail_before_fix.log` | `5e2c230` |
| 自拟 5 项边界测试（修复后） | 修复 `register` 唤醒调度、离线恢复排队与 DUM-Sched 截止期门控后全部通过，且不回归公开用例 | 自拟测试 `5/5` 全通过；公开测试保持 `30/30`（`50.00/50`） | `python student_tests/test_switch.py`；`python run_public_tests.py`；证据：`student_tests/pass_after_fix.log` | `0026116` |
| H8 混合业务四策略对比（`seed=42, size=600`） | `custom` 在按时完成率、归一化时延、单位成本、公平性上全面优于基线平均水平 | `custom`：完成率 `98.67%`、成本 `4.34`、时延 `0.2524`、公平性 `0.8978`（$P=0.8965$ vs 基线均值 $B=0.7596$，$Q=1.0000$） | `python demo.py --group 8 --size 600 --seed 42`；证据：`results/exp4_cost_by_strategy.csv` | `0026116` |
| H1–H8 全 8 类标准场景全景评测 | 全部 8 类场景协议 0 错误且 `custom` 综合分 $P$ 均高于三基线均值 $B$ | H1–H8 全部胜出（$Q \in [0.5489, 1.0000]$，均值 $0.7935$），其中 H5（突发）完成率 `90.6%` vs 基线 `78.2%` | `python results/run_experiments.py`；证据：`results/exp_h1_h8_summary.csv` | `faed6b6` |
| 本地可视化交互操作台实测 | 接入真实 `Switch()` 实例，支持发起请求、取消、节点上下线、动态扩容、切换 5 种策略并实时可视化拓扑与队列 | 本地服务 `127.0.0.1:8765` 正常响应全部 API；实测节点扩容唤醒等待队列、节点离线即时改路并渲染实时 SVG 拓扑与事件日志 | `python frontend/server.py`；说明文档：`frontend/README.md` | `0026116` |
| 四组控制变量对照实验与图表 | 一键可复现生成原始 CSV/JSON 及 4 张对照图，无报错且趋势合理 | 7 份 CSV/JSON 与 4 张 SVG/PNG 全部生成，人工逐图核验坐标、图例、文字无重叠 | `python results/run_experiments.py`；证据：`results/fig1`–`fig4` 及 `results/README.md` | `faed6b6` |

## 二、测试“先失败后修复通过”的完整迭代记录

在初版 `student.py`（提交 `5e2c230`）已经拿到公开测试 `30/30` 满分后，运行自拟边界测试 `python student_tests/test_switch.py` 暴露了三项真实缺陷（其中包含两类核心机理缺陷），完整失败现场保存于 `student_tests/fail_before_fix.log`，修复后通过日志保存于 `student_tests/pass_after_fix.log`。

### 记录 1：`register` 扩容与故障恢复上线未唤醒等待队列（`test_01` 与 `test_05`）

- **测试场景**：
  - `test_01_reregister_capacity_and_recovery_dispatch`：节点 A 初始容量为 1 且正在执行 T1，任务 T2 进入等待队列；随后 `t=2` 节点 A 重复注册扩容至 `capacity=2`，预期立即返回 `[["start", "T2", "A"]]`；此外节点离线后恢复注册，预期立即接管等待中的任务。
  - `test_05_cascading_offline_and_multi_stale_receipts`：节点 A、B 级联离线使任务 X 暂时处于无在线节点状态而留在等待队列，随后新节点 C 注册上线，预期立即返回 `[["start", "X", "C"]]` 并过滤来自 A、B 的过期 `done` 回执。
- **修复前失败现象（提交 `5e2c230`）**：
  - `test_01` 断言失败：`扩容重复注册后未唤醒排队任务 T2，实际返回 []`。
  - `test_05` 断言失败：`C 新注册后未接管等待任务 X：[]`。
- **根因定位**：初版 `step()` 的 `register` 分支仅更新了 `self.nodes[aid]` 的元信息便直接 `return []`，忘记触发 `_dispatch_ready(now, mode)`；同时在等待任务触发重路由时，若某能力因级联故障暂时无在线节点，交换机未将其保留等待后续节点恢复或新节点注册。
- **修复措施（提交 `0026116`）**：
  1. 在 `register` 分支完成节点表与能力池更新后统一调用 `return self._dispatch_ready(now, mode)`，确保扩容、新节点上线或故障恢复时立即以当前时间片疏通等待队列。
  2. 维护历史注册能力集合 `_ever_skills` 与节点集合 `_ever_nodes`，保证从未注册过的未知能力仍立即 `reject`（符合协议），而因故障暂时全部离线的已知能力允许进入 `waiting` 等待恢复。
- **修复后验证**：`test_01`、`test_05` 均变为 `[PASS]`，且 `run_public_tests.py` 仍保持 `30/30` 通过。

### 记录 2：`custom` 策略缺少严格截止期可行性门控导致紧截止超时与无效计费（`test_02`）

- **测试场景**：`test_02_custom_tight_deadline_feasibility_and_zero_waste` 设置快贵节点 A（`delay=2, cost=8`）与慢便宜节点 B（`delay=10, cost=1`），在 `t=0` 下发紧截止任务 `T_tight`（`deadline=5`）和不可行任务 `T_impossible`（`deadline=2`，任何节点均满足 `0 + delay >= 2`）。
- **修复前失败现象（提交 `5e2c230`）**：
  - `test_02` 断言失败：`紧截止任务 T_tight 应选择快节点 A 按时完成，实际完成率 0.0`。
- **根因定位**：初版 `student.py` 中 `custom` 分支临时回退为普通 `least_load` / 低成本贪心，既没有检查 `now + node["delay"] < task["deadline"]` 严格可行性约束（把 `T_tight` 错派给 10s 的慢节点 B 导致必超时），也会对注定超时的 `T_impossible` 盲目发起 `start` 产生无谓计费。
- **修复措施（提交 `0026116`）**：
  1. 在 `_dispatch_custom` 中建立严格的截止期可行性门控 `free_feasible = [n for n in eligible if n["busy"] < n["capacity"] and now + n["delay"] < task["deadline"]]`，杜绝对不可达节点或注定超时任务发起付费派发。
  2. 实现基于目标函数 $P$ 精确一阶边际增量的 DUM-Sched 评分器，在可行集合内自动为紧截止任务优先选快节点，为宽松任务选低价节点并兼顾同能力池 Jain 公平性。
- **修复后验证**：`test_02` 变为 `[PASS]`；在 H8（`seed=42, size=600`）实测中，`custom` 对最终失败任务的无效花费总额降至 **0**（同期 `random` / `round_robin` / `least_load` 分别浪费 138 / 208 / 128 仿真成本单位）。

## 三、剩余问题与已知局限

1. **短视保守等待在突发故障下的弱点**：当空闲节点昂贵、低价忙节点即将释放且截止期看似充裕时，DUM-Sched 的 `_should_defer_for_cheaper` 会选择暂缓派发以节约成本。若该低价节点在等待窗口内突发离线且随后涌入紧截止突发流（见反例 `results/exp5_counterexample.json`），延迟派发会导致队列短暂堆积，使该对抗场景下 `custom` 完成率（`75.00%`）低于立即派发的 `least_load`（`100.00%`）。
2. **极度过载场景的绝对吞吐上限**：在严重超载（如 H4 持续高到达率且资源严重不足）时，尽管 `custom` 通过零浪费门控与优先调度高松弛效率任务仍能优于三基线（完成率 `49.75%` vs 基线 `47.25%–47.50%`），但受物理并发容量与“不得提前拒绝对未来可能释放资源的合法任务”的协议契约限制，提升幅度相对温和（$Q = 0.5489$）。
3. **无跨场景先验故障率建模**：当前算法出于严格在线、无泄露原则，未针对节点历史失效率做贝叶斯可靠性降权；若某测试场景存在“反复闪断的不可靠低价节点”，未来可增加基于在线 `offline` 计数的指数退避惩罚项进一步提升鲁棒性。
