# AI 协作记录

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|通读 PRD、PROTOCOL.md、simulator.py、public_cases.py，构思整体框架|三层架构：`student.py` 纯状态机（事件→状态→终态动作→调度）、custom 四因子加权评分、前端回放、四组对照实验|采纳。评分只提取 `student.py`，隐藏评测用 custom，先保证协议正确性再调策略|人工核对协议与仿真器校验逻辑|92eab18|
|按 SPEC 实现 `Switch` 骨架：节点表、任务表、等待队列、活动会话、已完成集合，事件统一走"更新状态→终态动作→调度"|用字典存节点与任务，`waiting` 始终按到达序号排序，`step()` 按事件类型分发到 `_on_*` 处理函数，调度循环单遍扫描等待队列并跳过阻塞任务|采纳。结构直接对应 SPEC 第 5、6 节，改派与取消只需复用 `_release` 和 `_schedule`|`python run_public_tests.py` 30/30，基础功能 50.00/50；`demo.py --group 1..8 --seed 42` 四策略均正常返回指标|1f61f86|
|是否给 static/random/round_robin/least_load 也加"现在开始赶不上截止就不派发"的可行性过滤|不加，只在 custom 中过滤|拒绝。公开用例 25 要求 static 把 `deadline=1, delay=2` 的任务照样 start 到 A，再在 tick 过期；四种对照策略必须与 `baselines.choose` 行为一致|公开用例 25 PASS；custom 用例 17 PASS|1f61f86|
|tick 事件到达时只过期该事件指定的任务，还是过期全部 `deadline <= now` 的任务|过期全部到期任务（按到达序号升序返回 `expire`）|采纳。仿真器只对 live 任务投递 tick，同刻到期任务各有 tick，提前在同一事件内统一过期不违反协议，且避免遗漏|公开用例 25 PASS；group 1–8 无协议错误|1f61f86|
|节点下线后执行中任务回到等待队列的插入位置|按任务原到达序号插回，保持等待队列整体按到达序号升序|采纳。符合 SPEC 6.5 与先到先服务，公开用例 27、30 通过|公开用例 27、30 PASS|1f61f86|
|T8 自拟测试：如何获得真实的先失败后通过记录|先写 5 个协议边界用例 + 2 个 custom 公平性性质用例，对当前 `student.py` 运行，保留失败输出后再修|采纳。5 个边界用例直接通过，2 个公平性用例真实失败（饥饿与 Jain 低于对照），不是人为构造的失败|`python -m unittest discover -s student_tests -v` 5 通过 2 失败，证据 `student_tests/evidence/2026-12-21_fail_before_fix.txt`|0c8c159|
|custom 公平性失败：只调大 W4 能否修复慢节点饿死|不能，只调权重不够；需把 `_score` 的 util 从“预估完成后的利用率”改为“当前累计利用率”，再重标权重为 (1.0, 0.1, 0.5, 1.5)|拒绝仅调权重的方案。旧公式 `(busy_time + d)/(online_time + d)` 把 delay 计入分子分母，慢节点空闲时预估利用率反而更高（B 为 5/7 > A 为 2/3），即使 W4=2.5 仍选 A；改为 `busy_time/online_time` 后 B 被选中，Jain 0.5→0.988|自拟测试 7/7 通过；公开用例 30/30；group 1–8 无协议错误；均值 P 0.7371→0.7461，均值 J 0.7657→0.9159（seed 1、2）|20143a9|
|T9：custom 权重是否需要替换为网格搜索的最优值|编写 `results/tune_custom.py`，在 8 类场景 × seed 1–4 上搜索 36 组权重，再在留出种子 7/13/42 上验证默认权重与最优权重|采纳当前权重 (1.0, 0.1, 0.5, 1.5)，不替换。它在调优种子排名 1/36（mean P 0.7699，第二名 (1.0, 0.25, 1.0, 2.5) 为 0.7691，差距在噪声内），留出种子 mean P 0.7717 高于 round_robin 0.7277；换权重无收益且会改变已通过公平性测试的行为|`python results/tune_custom.py`；`results/raw/tune_custom.json`（调优种子、留出种子、分场景 P 均完整记录）|687fbd3|
|T10：操作台如何与同一个 Switch 联动、是否引入前端构建链|用标准库 `http.server` 写后端，持有一个 `Switch`；每个操作构造真实事件调 `step()` 并写日志；前端只读 `snapshot()` 与日志；内置与 `simulator.py` 一致的时钟（tick -1 / done 0 / 其他 1，丢弃旧回执）；回放用 `record_trace.py` 驱动教师 simulator 录制同一个 Switch|采纳零依赖方案，拒绝引入 Node/构建工具。隐藏评测只看 `student.py`，操作台用于报告与演示，标准库足够且教师环境无需安装；时钟与仿真器同规则保证演示与评分一致|浏览器实测：4 个示例节点渲染、提交请求 T1 → `start T1 B`、+5s 后 `done T1@B` → `result T1` 且统计正确（费用 2、按时率 100%、平均交付 4.00s）、下线 B 后卡片变离线、回放 group1 逐事件到末尾显示仿真指标|d1f5657|
