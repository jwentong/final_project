# AI 协作记录

AI 辅助工具：WorkBuddy（对话式编码助手，负责需求梳理、代码草稿、测试与实验脚本）。所有建议均经本地运行公开测试、自拟测试或仿真数据核对后才保留。

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|先写规格再实现：要求根据 PROTOCOL.md 与 public_cases.py 输出 SPEC（事件、状态、动作、验收）与 PLAN（阶段拆分）|列出 8 类事件、5 种策略、同刻顺序（到期→完成→其他）和快照不变量，拆为 6 个开发任务|采纳；同时逐条对照 `public_cases.py` 校正字段名（`mode`、`deps`、`on_time` 等），删去 AI 猜测但协议中不存在的字段|文档与公开测试字段一致，后续实现未出现字段错误|aa64a76|
|实现完整交换机：注册、能力发现、请求排队、依赖、取消、离线改派、截止与回执去重|给出逐事件处理与 `_dispatch_waiting` 草稿|采纳主体结构；拒绝“在 snapshot 中返回内部 task 全量状态”的建议，保持快照仅含 `online/waiting/active` 三个字段，避免与协议不符|`run_public_tests.py` 30/30，输出见 `docs/evidence/run_public_tests.txt`|f72fd4b|
|custom 选路打分：初版权重 latency=1.0、load=0.6、util=0.8、cost=0.08|给出线性加权打分公式与候选过滤思路|部分采纳：公式结构保留；初版权重经多种子网格扫描后拒绝，改为 latency=1.0、load=0.2、util=18.0、cost=0.5，使历史利用率成为主导项|八类场景 10 种子下 custom 综合分 P 在 7/8 类领先，见 `results/data/exp5_eight_groups.csv`|75c55d1|
|custom 等待队列是否用纯 EDF|建议按 `deadline` 升序派发|部分采纳：纯 EDF 会让后到急任务持续抢占早到任务，改为 `0.2×deadline + 0.8×arrival` 的温和倾斜，并保留 snapshot 的原始入队顺序|自拟测试 `test_custom_prefers_urgent_waiting_task` 通过，快照顺序断言不变|75c55d1|
|是否把“到达即派发但必然超时”的任务也启动|AI 初版未过滤 `now+delay>=deadline`|拒绝；新增可行性过滤，custom 不占用并发位执行必然过期任务，过期由 `tick` 收敛|首轮自拟测试 2/6 失败（`docs/evidence/run_tests_fail.txt`），修复后 6/6 通过（`run_tests_pass.txt`）|fd69e9a → 75c55d1|
|网页操作台任务状态来源|建议前端自行维护任务状态并据动作更新|拒绝：演示“节点 A 下线改派”时 T1 在界面残留为 running@A，与 Switch 快照 `waiting=[T1]` 不一致；改为每次事件后用 `Switch.snapshot()` 对账（`_reconcile`），离线任务回到等待态|接口实测：demo 后 `waiting=[T1]`、`active={T2:B,T3:C,T4:D}`；推进至 t=10 四个任务全部 done，T1 路径 A→B|2962944|
|对照实验脚本与种子|建议每点单种子、四张图|部分采纳：脚本结构与四张图采纳；拒绝单种子，实验 1 与实验 3 用 3 种子、实验 5 泛化检验用 8 类×10 种子，并补充 H4 瓶颈反例说明|`python results/run_experiments.py` 可复现；原始数据在 `results/data/`，图在 `results/figures/`|2962944|
|自拟测试与证据留存|建议先写测试再补功能，保留失败输出|采纳；先提交失败日志与测试（fd69e9a），再提交修复（75c55d1），形成可核对的“先失败后通过”两段历史|`docs/evidence/` 两组日志的退出码分别为 1 与 0|fd69e9a、75c55d1|
