# AI 协作记录（AI_LOG）

> 说明：本项目使用 DeepSeek 辅助需求理解、设计、编码、测试、实验与文字整理。下表“提交编号”一栏记录对应的受测代码版本代号（v1.0 核心实现 → v1.1 custom 调参 → v1.2 最终版）；受测代码的 SHA-256 见 `docs/evidence/student_sha256.txt`。每次建议均经过实际运行验证，未采纳的建议也列出理由。

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|“按 PROTOCOL.md 把事件与状态机写出来”|用 nodes/load/tasks/waiting/active/completed/seen 七个容器；每个事件处理后统一调用 `_dispatch` 生成 start 动作|采纳：结构清晰，便于处理多动作与后续调度|python run_public_tests.py → 30/30|v1.0|
|“tick 只带一个任务 id，要不要只处理该任务？”|tick 时扫描所有 `deadline <= now` 的 waiting/running 任务，按入队 seq 返回 expire；同刻先后交给仿真器优先级（tick=-1）|采纳：覆盖“tick 不带 id”的情况，不依赖单一 id|公开 case 25 超时；自测 test_04|v1.0|
|“节点 offline 后，它上面的任务怎么处理？”|把 active 中属于该节点的任务放回 waiting 队首（按原 seq），load 置 0，再调用 dispatch 立即改派|采纳：符合“原执行中任务回到等待队列，允许立即改路”|公开 case 27/30；自测 test_02|v1.0|
|“旧节点的 done 回执怎么判定？”|仅当 `active[tid] == event.agent` 才返回 result，否则返回 []；交付后从 active 移除，最多交付一次|采纳：防止重复交付/错执行者回执|公开 case 30；自测 test_01/02|v1.0|
|“自定义 custom 选路依据如何定？”|先做可行性过滤 `now+delay<deadline`；候选评分 `W_DELAY·delay/rem + W_COST·cost/4 + W_LOAD·(load+1)/cap`；任务按 EDF 选|采纳：兼顾时延、成本、均衡与紧迫度|8 类场景 P 提高；见 results/group_scores_summary.csv|v1.1|
|“公平性 J 一直偏低（0.54–0.83），怎么改？”|增加时间加权累计利用率项 `W_UTIL·usage/cap_time`，并把它调大|采纳：加入 W_UTIL 后 5 种子平均 J=0.935，P 0.8023（原 0.7398 级别）|结果见 group_benchmark 汇总|v1.1|
|“W_UTIL 取多大？”|粗网格后继续 W_UTIL ∈ {4,6,8,12,16,24,48}；选 12（seed 42 的 sumP 6.464，43–45 验证与 24 相当）|采纳 12；拒绝继续加到 24 以上（收益递减，验证集差异≤0.01）|results/tuning_round1.txt、tuning_round2.txt|v1.1|
|“要不要修改 simulator.py / public_cases.py 让分数更高？”|拒绝：修改评测端无效也不合规，评测只提取 student.py；只能优化 student.py 的合法策略|拒绝修改评测文件；只在 student.py 内实现|git diff 仅 student.py 等学生文件|v1.2|
|“非 custom 模式要不要重新实现一套策略？”|直接调用教师提供的 `baselines.choose`，保证与公开用例期望一致（static/random/round_robin/least_load）|采纳：避免对游标/随机语义产生分歧|公开 30/30；case 15/16 轮询、最小负载通过|v1.0|
|“取消等待中的任务是否要返回 cancelled？”|要：等待中的任务也在 live 中，取消请求必须返回 `cancelled`；同时从 waiting 移除|采纳|自测 test_03；case 26|v1.0|
|“界面用网页还是终端？”|用 Python 标准库写终端操作台（frontend/app.py），直接持有同一个 Switch，用 snapshot()+事件日志刷新|采纳：无外部依赖、可现场演示（--demo/交互）|`python frontend/app.py --demo` 输出见 docs/evidence/frontend_demo.txt|v1.2|
|“报告的四张图怎么设计？”|到达率→按时完成率；节点数→成功任务平均时延（并报告成功率）；故障节点比例→完成率；策略→单位成功任务成本；额外 8 类场景 P 对比|采纳：严格按 PRD 指定的横纵轴和控制变量|CSV 与图片见 results/|v1.2|
|“如何保留先失败后通过的证据？”|先用原始 stub 跑公开测试与自拟测试（应失败），再实现后重跑|采纳：证据存 docs/evidence/（public_stub_before、public_after_impl、student_tests_before/after）|stub 0/30、8 failures → 实现后 30/30、OK|v1.0|
