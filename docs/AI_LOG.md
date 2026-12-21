# AI 协作记录

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|AgentSwitch 基础调度，实现 register、offline、discover、request、done、cancel、tick 事件|给出 Agent、Task 数据结构，事件处理流程与状态维护思路|采纳，结构符合协议文档要求|基础流程跑通，后续补充边界逻辑| 08a41fb |
|实现 static、round_robin、least_load、custom 调度策略|按在线、技能匹配、剩余容量筛选候选 Agent，给出各策略选择逻辑|采纳，逻辑匹配项目评分标准|公开测试 05、14、15、16、17 全部 PASS| 08a41fb |
|任务带 deps 依赖，前驱完成后再调度后继任务|增加依赖就绪检查，前驱完成时唤醒等待的后继任务|采纳，支持串行与多前驱汇合|公开测试 22、23、24 PASS| 08a41fb |
|处理超时、取消、Agent 下线故障改路、重复请求、过期 done 回执|增加任务状态标记、去重校验、下线后任务重调度|采纳，规避异常回执与残留任务|公开测试 25、26、27、28、30 PASS| 08a41fb |
|Agent 容量上限、任务排队、任务释放后重新调度排队任务|区分 active 运行任务与等待队列，释放容量后尝试调度排队任务|采纳，控制负载上限|公开测试 18、19、20、21 PASS| 08a41fb |
|项目交付准备，需要 AI_LOG.md、ACCEPTANCE.md 文档模板|提供两份 Markdown 模板，按指定表格格式调整 AI 协作记录|采纳，文档直接放入 docs 目录使用|文档格式符合要求，可直接提交| 08a41fb |
|自拟测试脚本报 `ModuleNotFoundError: No module named 'simulator'`、`ImportError: cannot import name 'Simulator'`|定位到自拟测试是按一套不存在的接口写的（`Simulator()`、`AgentSwitch`、`on_event`、`snapshot()["tasks"]`），而真实接口是 `Switch` + `step(event)` + `snapshot()` 返回 online/waiting/active；同时脚本直接运行时 `sys.path` 只有 `student_tests/`|采纳：按真实协议重写 5 个用例，并在每个文件顶部把项目根目录加入 `sys.path`|`python student_tests/run_all.py` 5/5 通过；`run_public_tests.py` 仍 30/30| 08a41fb |
|取消"排队中"的任务时 `step()` 返回 `[]`，仿真器抛 `ValueError("未处理回执、超时或取消")`|协议要求 cancel 必须显式确认；旧实现只在任务处于 active 时回 `cancelled`|采纳，改为"任务仍在活动或等待队列中就必须回 cancelled，已交付/超时/已取消则静默"|新增 `student_tests/test_cancel_waiting.py`，修复前 FAIL、修复后 unit+e2e 双 PASS| 08a41fb |
|节点下线后重新 register，等待队列里的任务不再被派发，一直躺到超时|`offline` 会把任务退回队列，但 `register` 只更新能力、不触发调度|采纳，`register` 处理完节点信息后追加一次 `_dispatch_waiting`|新增 `student_tests/test_reregister_wakes_queue.py`，修复前 FAIL、修复后 PASS| 08a41fb |
|希望按评测公式 `P = 0.40R + 0.25(1−L) + R·[0.20·min(1,4/C) + 0.15·J]` 调 custom 策略|指出 `min(1,4/C)` 在单位成本 ≤4 时已封顶，继续压价没有收益，反而拉低 Jain 公平指数|采纳，custom 排序改为"可行性 → 成本是否已达标(≤4) → 负载比例 → 费用 → 耗时 → ID"|`results/strategy_cost.csv`：R 0.920→0.938、J 0.495→0.611，C 2.37→2.74 仍在封顶线下，代公式 P 由 0.752 升到 0.783| 08a41fb |
|对照实验缺少可复现脚本与四张图（PRD 第三阶段）|给出 `results/sim_run.py`：固定种子构造事件、按 PRD 口径统计端到端时延、输出 csv 与四张带坐标轴/单位/图例的图|采纳，并用"节点池嵌套"避免节点数实验重新抽样、用轮转能力分配避免"无路由"掩盖差异|`python results/sim_run.py` 产出 4 个 csv + 4 张 png；趋势与结论写入 `results/README.md`| 08a41fb |
|需要终端操作台，支持发起请求、节点上下线、展示队列与负载|给出 `frontend/console.py`：单实例 Switch + 自推进时钟，读 `snapshot()` 渲染节点表，打印协议动作|采纳（纯标准库，避免引入前端依赖），并用 `--demo` 固化一次故障改路演示|`python frontend/console.py --demo` 复现"下线退回队列 → 改派 → 尾部任务超时"，输出留档 `frontend/demo_output.txt`| 08a41fb |
|首次整理实验数据时，四条策略曲线几乎重合（完成率都在 68% 左右、时延完全相同）|诊断为实验设计问题：能力未覆盖全部请求技能（恒定拒绝）、节点耗时远小于允许时长（选谁都能完成）、容量过宽（候选集只剩一个节点）|采纳，改为轮转能力分配 + 收紧允许时长/容量，使"选谁"真正影响结果|重跑后 custom 与其余策略在完成率上拉开 10–20 个百分点，结论可解释| 08a41fb |
