# 开发计划（PLAN）

## 1. 目标与原则

- 以 `docs/SPEC.md` 为验收基线，完成 `student.py` 并使公开测试达到 30/30。
- 核心逻辑全部放在 `student.py`（教师只提取此文件），仅使用 Python 3.12 标准库和 `baselines.py`。
- 每个阶段按“实现 → 自测 → 记录证据 → 提交”推进；每次提交同步更新 `docs/AI_LOG.md` 和 `docs/ACCEPTANCE.md`。
- 先保证协议正确和公开用例，再优化 `custom` 策略性能，最后完成操作台、实验、报告和 PR。

## 2. 当前状态（2026-12-23）

- 仓库：`C:\Users\MECHEVO\Desktop\现代交换原理\final_project`，`origin` 指向 `github.com/dengzhuofeng/final_project.git`，当前分支 `my-switch`。
- 本机：Git 2.56.0；Python 3.12.10 已安装并用于复验（另有 Python 3.13.17）。
- 已完成：fork、clone、切到 `my-switch`；SPEC/PLAN；`student.py` 实现与公开测试 30/30；6 个自拟测试及先失败后通过证据；四张实验图、原始数据与脚本；`report/REPORT.docx`（13 页）；`frontend/` 操作台（2026-12-23，Edge 无头交互验证）；PR #8 已创建并对 `d2787393` 收到 30/30 机器人评论（后续提交自动更新 PR）。
- 待完成：截止前最终核对与纸质报告；`custom` 调优可结合 `results/` 数据继续。

## 3. 里程碑（建议日程）

按任务书建议的三周周期排期；D0 为开始日，实际截止日期以课程通知为准，可按比例压缩。每个里程碑结束前执行该阶段验收并提交。

| 里程碑 | 目标 | 建议时间 | 主要交付 | 通过条件 |
|---|---|---|---|---|
| M0 环境与基线 | 安装 Python 3.12，跑通初始演示 | D0 | 环境确认 | `py -3.12 --version`；初始 `run_public_tests.py` 为 0/30 |
| M1 规格与计划 | 冻结协议和验收条件 | D1 | `docs/SPEC.md`、`docs/PLAN.md` | 本提交已推送 |
| M2 单次交换 | 注册、查询、转发、回执、基本选路 | D2–D4 | `student.py` | 公开用例 01–17 PASS |
| M3 并发与故障 | 容量、队列、依赖、超时、取消、下线、重复请求 | D5–D8 | `student.py` | 公开用例 18–30 PASS，合计 30/30 |
| M4 策略与性能 | 五种策略、`custom` 初版与调优 | D8–D11 | `student.py` | 四种模式在多组场景下合法运行；记录指标 |
| M5 操作台 | 交互操作台 | D10–D13 | `frontend/` | 支持 PRD 要求的功能并给出启动说明 |
| M6 自测与验收记录 | 至少 3 个自拟测试、失败→通过记录 | D4–D13 | `student_tests/`、`docs/ACCEPTANCE.md` | 测试全通过，记录含命令、证据与提交号 |
| M7 实验 | 脚本、原始数据、四张图 | D12–D17 | `results/` | 同输入/种子下四种策略可复现；四图齐全 |
| M8 报告 | 学校模板报告 | D18–D20 | `report/REPORT.docx` | 覆盖评分点，注明 PR 与受测提交 |
| M9 提交检查 | 最终验证与开放 PR | D21 | 全仓库/PR | 30/30、PR 目标与标题正确、保留开放 |

## 4. 任务拆分

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| T1 确认 fork、分支 `my-switch` 与远端 | GitHub fork 完成 | — | `git branch --show-current`；`git remote -v` | 已完成 |
| T2 安装 Python 3.12，跑通基线 | T1 | — | `py -3.12 --version`；`py -3.12 demo.py --baseline --trace`；`py -3.12 run_public_tests.py`（当前 30/30） | 已完成（Python 3.12.10） |
| T3 编写 SPEC/PLAN 并首次提交推送 | T1、T2 的协议阅读 | `docs/SPEC.md`、`docs/PLAN.md` | `git log -1 --stat`；`git push` | 已完成（2026-12-21） |
| T4 节点注册、更新、下线、恢复与 discover | T2、T3 | `student.py` | `run_public_tests.py` 中 01–08 PASS | 已完成 |
| T5 请求转发、回执关联、五种选路初版 | T4 | `student.py` | 09–17 PASS；`demo.py --group 1 --size 20 --seed 42 --trace` | 已完成 |
| T6 容量、等待队列、释放再调度与取消 | T5 | `student.py` | 18–21、26 PASS | 已完成 |
| T7 前驱依赖、串行唤醒与并行汇合 | T5 | `student.py` | 22–24 PASS | 已完成 |
| T8 超时、故障改路、重复请求、快照与过期回执 | T5–T7 | `student.py` | 25、27–30 PASS；`run_public_tests.py` 30/30 | 已完成 |
| T9 轮询游标、随机种子与 `custom` 调优 | T5、T8 | `student.py` | 8 组场景四种模式合法运行；记录 rate、latency、cost、fairness | 部分完成（初版已实现并验证；调优依据见 `results/`） |
| T10 协议与性能自检 | T8、T9 | `student.py` | 标准输出无调试内容；重复运行一致；`group 2 --size 2000`、`group 8 --size 600` 无超时/超限 | 已完成 |
| T11 自拟测试（≥3，其中 2 个先失败后通过） | T8 | `student_tests/` | `py -3.12 -m unittest discover -s student_tests -v` | 已完成（6 个测试） |
| T12 操作台 | T8 | `frontend/` | 按 `frontend/README.md` 启动并演示上下线、请求、拓扑、路径、队列、结果 | 已完成（2026-12-23） |
| T13 实验脚本与原始数据 | T9 | `results/run_experiments.py` | `py -3.12 results/run_experiments.py` 生成 CSV/JSON，固定种子与参数 | 已完成（2026-12-23） |
| T14 四张图与趋势分析 | T13 | `results/plot_results.py`、`results/figures/` | `py -3.12 results/plot_results.py`；坐标轴、单位、图例、无数据说明完整 | 已完成（2026-12-23） |
| T15 AI 记录与验收证据（持续） | T4–T14 | `docs/AI_LOG.md`、`docs/ACCEPTANCE.md` | 每次 AI 建议记录采纳/拒绝与验证；含两次失败→通过记录 | 进行中 |
| T16 报告 | T14、T15 | `report/REPORT.docx` | 学校模板五部分完整，附 PR 链接与受测提交号 | 已完成（2026-12-23，13 页） |
| T17 最终提交与 PR 检查 | T10、T14、T16 | 全仓库 | `run_public_tests.py` 30/30；`git log -1 --oneline`；PR 保持开放且目标/标题正确 | 待开始 |

## 5. 实验计划（在 `results/` 中复现）

| 编号 | 实验 | 自变量（横轴） | 因变量 | 控制变量 | 产出 |
|---|---|---|---|---|---|
| E1 | 到达率 | 到达率（请求/秒） | 按时完成率（%） | 固定节点数与种子；缩放到达时间并同步平移 deadline，保持每个任务允许时长 | 图 1 + 原始数据 |
| E2 | 节点数 | 节点数（个） | 平均服务时延（秒）与成功率（%） | 固定业务请求与种子；成功任务时延 = 交付时刻 − 到达时刻 | 图 2 + 原始数据 |
| E3 | 故障节点比例 | 故障节点比例（%） | 完成率（%） | 固定请求、节点数与故障时刻，改变离线节点数量 | 图 3 + 原始数据 |
| E4 | 策略对比 | 策略名称 | 单位成功任务成本 | 固定场景与种子，比较 random、round_robin、least_load、custom；总派发费用 ÷ 按时成功数，无成功任务标“无可用数据” | 图 4 + 原始数据 |
| E5 | 辅助调参 | 场景/种子 | R、L、C、J、P | 8 类场景 × 4 种策略，用于 `custom` 调优与反例分析 | `results/raw/` 数据 |

实验要求：每个实验点保存参数、种子和原始指标；默认种子为 42，若取多个种子求均值，使用 42–46 并在脚本中注明；所有图标明坐标轴、单位和图例，并引用至少一组实测数据解释趋势。实验脚本需打印或保存受测提交号。

## 6. 风险与应对

| 风险 | 迹象 | 应对 |
|---|---|---|
| Python 版本不符 | `py -3.12` 不可用 | 先安装 3.12；可用 3.13 临时自测，但最终必须用 3.12 复验 |
| 协议语义误判 | 公开用例在第一个差异事件失败 | 以 `PROTOCOL.md`/`public_cases.py`/`simulator.py` 为准，从失败事件逐步对照 |
| 性能或内存超限 | 大规模场景响应超 4 秒或内存占用高 | 避免整状态深拷贝和重复全量扫描；维护索引；必要时优化候选筛选与队列扫描 |
| 自定义策略过拟合 | 某些场景成功率或公平性差 | 保留四种基线对照；用 8 类场景与多种子验证；记录反例 |
| 失败任务浪费费用 | 单位成功成本偏高 | `custom` 优先可按时完成的节点；记录每次重派与费用，分析失败来源 |
| GitHub 推送失败 | HTTPS TLS/凭据报错 | 配置 Git 凭据和证书；推送失败时保留本地提交、测试输出和提交号，排查后再同步 |
| PR 状态错误 | 目标分支或标题不符、PR 被关闭 | 提交前检查 `remote -v`、分支和 PR 页面；每次更新继续推到同一分支 |

## 7. 完成定义（Definition of Done）

- [ ] `student.py` 只使用标准库和 `baselines.py`，`run_public_tests.py` 为 30/30。
- [ ] 8 类场景四种模式无非法调度、无协议错误、无超时，固定种子可复现。
- [ ] 五种策略齐全；`custom` 有伪代码、复杂度、反例和实测依据。
- [ ] 至少 3 个自拟测试，其中 2 个有真实的失败→通过记录。
- [ ] `frontend/` 可演示节点上下线、请求、拓扑、动态路径、负载、队列和结果。
- [ ] `results/` 含原始数据、参数、种子、复现脚本及四张对照图。
- [ ] `report/REPORT.docx` 使用学校模板，覆盖评分点并注明 PR 链接和受测提交。
- [ ] `docs/AI_LOG.md`、`docs/ACCEPTANCE.md` 完整，证据可追溯到命令和提交。
- [ ] PR 目标为 `jwentong/final_project` 的 `main`，标题格式正确，保持开放并推送最新提交。

## 8. 提交与分支约定

- 始终在 `my-switch` 分支开发；每次提交前用 `git status --short` 核对，只暂存本次相关文件。
- 提交信息使用中文动词短语，例如“明确交换协议和验收场景”“实现队列与故障改路”“补充策略实验与图表”“完成操作台与自测”“提交报告”。
- 每次推送后如收到机器人评论，核对评论中的版本号与 `git log -1 --oneline`；后续修改继续推送到同一分支，保持 PR 开放。
- 首次提交后，后续每次提交同步更新验收证据，避免最后补记录。
