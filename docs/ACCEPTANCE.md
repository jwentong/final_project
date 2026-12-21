# 验收记录

本地环境：Windows，Git Bash，解释器 `F:\anaconda\python.exe`（Python 3.13.9，代码只使用 3.12 兼容语法）；评测环境为 Python 3.12。分支 `my-switch`，基线为上游 `main` 提交 `7bb6e88`（因 git 直连 github.com 不稳定，先以 tarball 导入再变基接到真实历史，树内容与上游一致）。远程 `origin` 指向 Fork `https://github.com/lio-Granna/final_project`，仓库本地配置了 `http.proxy=http://127.0.0.1:7897`（本机 Clash 混合端口）以完成 fetch/push。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|初始公开测试（未实现）|0/30|通过 0/30，基础功能 0.00/50|`python run_public_tests.py`；终端输出（提交 7bb6e88 工作区）|7bb6e88|
|基准演示|三策略按时完成率 87.5%|random 87.5% / 单位成本 4.86；round_robin 87.5% / 4.29；least_load 87.5% / 5.43|`python demo.py --baseline`|7bb6e88|
|公开用例 30 项|30/30|通过 30/30，基础功能 50.00/50|`python run_public_tests.py`，终端输出 01–30 全 PASS|1f61f86|
|8 类仿真场景|四策略均无协议错误|group 1–8、seed 42 下 random/round_robin/least_load/custom 均返回完整指标；custom 在 group 4/7/8 的按时完成率分别为 0.87/0.98/0.99，高于对照策略|`python demo.py --group g --seed 42`（g=1..8）|1f61f86|
|公开用例 25 超时|static 不做过期可行性过滤，先 start 再 expire|PASS|`python run_public_tests.py` 第 25 项|1f61f86|
|公开用例 27、30 故障改路与过期回执|下线立即改派，旧回执返回 `[]`，最终 active 为空|PASS|`python run_public_tests.py` 第 27、30 项|1f61f86|
|自拟测试首次运行（修复前）|5 通过 2 失败，记录 custom 公平性缺陷|5 通过 2 失败：group 1/2/7（seed 1）custom 平均 J=0.6892，低于 random 0.8671；异构场景 5 个任务全部派给 A，B 饿死|`python -m unittest discover -s student_tests -v`；`student_tests/evidence/2026-12-21_fail_before_fix.txt`|0c8c159|
|自拟测试修复后|7/7 通过|7/7 通过（0.86s），公开用例仍 30/30，group 1–8 四策略无协议错误|`python -m unittest discover -s student_tests -v`；`student_tests/evidence/2026-12-21_pass_after_fix.txt`|20143a9|
|custom 公平性修复（seed 42）|饥饿场景 B 参与分担，Jain 上升|group 1 J 0.542→0.748，group 7 0.512→0.775，group 8 0.559→0.785；group 2 成本 4.72→5.99、P 0.861→0.826（待 T9 多种子复验）|`python demo.py --group g --seed 42`（g=1..8）|20143a9|
|T9 权重调优与留出验证|custom 在 8 类场景上 mean P 高于对照策略|调优种子 1–4：custom (1.0,0.1,0.5,1.5) mean P 0.7699 排名 1/36，round_robin 0.7265；留出种子 7/13/42：custom 0.7717，round_robin 0.7277、random 0.7248、least_load 0.7241、static 0.7008；权重保持不变|`python results/tune_custom.py`；`results/raw/tune_custom.json`、`results/README.md`|687fbd3|
|T10 操作台|交互页可发起请求/取消/查询、节点上下线、推进时钟；拓扑显示动态路径与负载；回放可用|`python frontend/server.py` 启动后浏览器实测：4 个示例节点渲染；提交 math 请求 → `start T1 B`；+5s 后日志出现 `done T1@B → result T1`，统计费用 2、按时率 100%、平均交付 4.00s；下线 B 后节点卡片变离线；切到轨迹回放可逐事件/拖动/播放，group1 末尾显示 rate=1、latency=0.0926、cost=5.05、fairness=0.6723|`python frontend/server.py --port 8766`；API 用 curl 验证 `/api/state`、`/api/request`、`/api/advance`、`/api/node/offline`、`/api/traces`；说明见 `frontend/README.md`|d1f5657|
|T11 四组对照实验|四张图 + 原始数据 + 可复现脚本，横纵轴/单位/图例齐全|图1：到达率 0.1–0.75 请求/秒均 100%，4.0 时 custom 90.7% vs static 88.3%；图2：custom 时延 24.07→3.37s（2→30 节点），8 节点起成功率 100%；图3：custom 完成率 96.1%→74.8%（0→50% 故障）；图4：custom 成本 5.54 vs round_robin 6.15、random 6.17、least_load 6.19、static 6.34；四组共 35s 跑完|`python results/run_experiments.py`、`python results/plot_experiments.py`；`results/raw/exp1_arrival_rate.json`、`exp2_nodes.json`、`exp3_failure_ratio.json`、`exp4_strategy_cost.json`、`results/figures/fig1–fig4.png`、`results/README.md`|69e74a8|
|T12 报告|report/REPORT.docx 含封面+承诺书+正文，覆盖评分五项，四张图与实测数据一致，注明 PR 链接与受测版本|已生成 365 KB docx：正文约 1.15 万字、6 张表、4 张图；封面与承诺书原样保留；受测版本 student.py 20143a9，分支 head e75d790；PR 链接暂填 fork 地址，待创建后回填|`python report/build_report.py`；`report/REPORT.docx`、`report/build_report.py`、`report/template_cover.docx`|83fa816|
|T15 展示准备|3 分钟演示脚本与 2 分钟答辩准备可照做，每步结果可预期|`docs/PRESENTATION.md`：12 步演示表（Console 后端预演：T1→B、offline B→start T1 A、T3→D/T4→B/T5→A/T6 排队/T7→C/T8 排队、+1s 后 T6→D、cancel T6→cancelled 后 start T8 D、B 容量 2→3 后 T9→B、static T1→A vs custom T1→B）、回放 group6 指标、算法口播 6 点、16 个问答、应急兜底与评分自查|`docs/PRESENTATION.md`；预演用 `frontend/server.py` 的 `Console` 类执行|d2601e1|
|T13 PPT 核对与图示补充|报告含架构图、成功接续时序图、故障恢复时序图；原理比较按寻址/接续/控制/统计；时延口径说明；展示含 6 分钟版|`report/REPORT.docx` 640 KB：7 张图（图 A 架构、图 B 成功时序、图 C 故障时序、图 1–4 实验图）、6 张表；表 1 按四维度；4.1 节写明图 2 口径与归一化时延不同；`docs/PRESENTATION.md` 增加 2.2 节六分钟版与第 7 节 PR/截止核对清单|`python results/plot_diagrams.py`；`python report/build_report.py`；`docs/PRESENTATION.md`|本轮提交|
|操作台时钟修复（done 触发二次派发）|由 done 事件触发的 start 也预约 done，链式任务能继续完成|修复前 fork-join 场景 T2/T3 启动后无回执（results=1）；修复后 t=6 done T3、t=7 done T2→start T4 B、t=11 done T4，4/4 交付、费用 12、平均交付 7.00s；三分钟脚本重放预期不变；六分钟版 discover、target/reject、deadline 过滤、依赖汇合均按文档输出|`python frontend/server.py`（Console 预演）；`docs/PRESENTATION.md` 第 2.2 节|本轮提交|
|PR 创建与回填|PR 开放，目标 main，标题含姓名学号，报告 5.5 节填 PR 链接，封面填姓名学号|PR #7：https://github.com/jwentong/final_project/pull/7，标题“现代交换期末-陈泓帆-2023280241”，state=open，base jwentong:main ← head lio-Granna:my-switch，39 个变更文件均为交付物；报告 5.5 节已回填链接，封面已填学号 2023280241、姓名 陈泓帆，专业年级与签名日期留空|GitHub API `/repos/jwentong/final_project/pulls/7`；`python report/build_report.py`|本轮提交|
|操作台界面布局修正|各视口无溢出、无文字重叠、无截断，回放页正常两栏布局|1920×1000 与 1366×768：文档宽高等于视口（无滚动条），左侧四张卡片输入框全部在卡片内，拓扑节点文字均在卡片矩形内（nid 左对齐、技能右对齐、d/c 与负载分列左右），活动任务标签在 SVG 内，日志无横向溢出；回放 group7（30 节点）卡片宽 119px、无文字溢出，末尾指标 rate=1、latency=0.229039、cost=5.725、fairness=0.660626|无头 Edge + CDP 量测脚本（临时，未入库）；`frontend/index.html`、`app.js`、`style.css`|4be6d83、本轮提交|

## 先失败后通过记录

1. 失败：提交 `0c8c159`（新增 `student_tests/test_switch.py`，当时 `student.py` 为 `7d8ce45` 版本）。运行 `python -m unittest discover -s student_tests -v`，7 项中 5 项通过、2 项失败，输出保存在 `student_tests/evidence/2026-12-21_fail_before_fix.txt`：
   - `test_custom_shares_load_between_heterogeneous_nodes`：A（delay 1, cost 1）与 B（delay 5, cost 5）场景下 5 个任务全部派给 A，B 未被使用。
   - `test_custom_fairness_not_below_baselines`：group 1/2/7（seed 1）custom 平均 Jain = 0.6892，低于 random 的 0.8671。
2. 通过：提交 `20143a9`（`_score` 的 util 改为当前累计占用/在线时间比值，权重标定为 1.0/0.1/0.5/1.5）。同一条命令 7/7 通过，输出保存在 `student_tests/evidence/2026-12-21_pass_after_fix.txt`；公开用例仍 30/30。

## 剩余问题

- H4 热点与 H5 异构高负载场景本身过载（到达率超过服务能力），custom 与对照策略的 P 都明显偏低（约 0.34 / 0.65），custom 仅略优于对照；若需进一步提升可考虑在 custom 模式下按截止时间优先选择等待任务（需评估与“先到先服务”约定的兼容性）。
- PR 已创建并保持开放：https://github.com/jwentong/final_project/pull/7（标题“现代交换期末-陈泓帆-2023280241”，目标 `jwentong/final_project` 的 `main`），报告 5.5 节已回填链接；后续推送会自动更新 PR，截止前确认机器人评论的 `student.py` 版本与最新提交一致。
- 报告封面学号（2023280241）与姓名（陈泓帆）已由 `report/build_report.py` 填写，专业年级、签名与日期留空由本人手写；纸质版按课程通知 A4 双面打印提交，不将签名扫描件上传仓库。
- `my-switch` 已推送到 `origin`，后续修改继续推送到同一分支并保持 PR 开放。
