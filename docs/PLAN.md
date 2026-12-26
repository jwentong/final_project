# 开发计划（PLAN）

本项目按“基线确认与规格先行 → 协议核心实现（v1）→ 独立测试红灯复现 → 自主策略优化与绿灯验证（v2）→ 操作台与对照实验 → 报告汇总与版面核查”分阶段推进，在 Fork 仓库 `M10-Z/final_project` 的 `my-switch` 分支分步提交（规格提交 `e2b6569`，核心与实验提交 `5ff7f0b`），并向 `jwentong/final_project` 的 `main` 分支发起 PR #28（`https://github.com/jwentong/final_project/pull/28`）。

## 任务分解表

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| 1. 仓库初始化、分支创建与初始基线记录 | 已安装 Python 与 Git | 本地分支 `my-switch`（不改动教师脚本） | `python demo.py --baseline --trace`；`python run_public_tests.py`（预期 `0/30`） | 已完成（初始 `0/30` 已留痕） |
| 2. 撰写系统规格与开发计划 | 研读 `PRD.md`、`PROTOCOL.md`、`SCORING.md`、`public_cases.py`、`simulator.py` | `docs/SPEC.md`、`docs/PLAN.md` | 人工对照 PRD 与协议逐项核对 AC01–AC12 | 已完成（已同步 v2 算法细节） |
| 3. 实现交换机核心协议 v1（全事件与 4 基准策略 + 初始 `custom`） | 任务 2 | `student.py` | `python run_public_tests.py`（目标 `30/30`，`50.00/50`） | 已完成（双解释器 `30/30`） |
| 4. 编写自拟独立测试并在 v1 上记录红灯失败证据 | 任务 3 | `student_tests/test_agentswitch_suite.py`、`student_tests/evidence/fail_run_v1.txt` | `python student_tests/test_agentswitch_suite.py`（保留 ≥2 项真实 FAIL 原始输出） | 已完成（T5、T6、T7 实测 FAIL 留痕） |
| 5. 优化自主策略 `custom`（v2）、定位反例并完成绿灯回归 | 任务 4 | `student.py`、`student_tests/evidence/pass_run_v2.txt`、`student_tests/README.md` | `python run_public_tests.py`；`python student_tests/test_agentswitch_suite.py`；H1–H8 多随机种子评测 | 已完成（公开 `30/30`、自拟 `8/8`、H2 内存 `0.91 MiB`） |
| 6. 开发本地交互操作台并完成端到端接口与界面截图验证 | 任务 3（终验依赖任务 5） | `frontend/server.py`、`frontend/index.html`、`frontend/style.css`、`frontend/app.js`、`frontend/README.md` | `python frontend/server.py` + 场景预设/上下线/改容量/取消请求接口冒烟测试 | 已完成（零第三方依赖，误差 `< 1e-9`） |
| 7. 绘制架构/时序图与运行全量对照实验（图 1–图 6） | 任务 5（架构与时序图可并行） | `results/generate_diagrams.py`、`results/run_experiments.py`、`results/*.csv`、`results/all_results.json`、`results/*.png`、`results/README.md` | `J:\keyan\anaconda\python.exe results/generate_diagrams.py`；`J:\keyan\anaconda\python.exe results/run_experiments.py` | 已完成（9 图视觉复核，6 份 CSV SHA-256 确定复现） |
| 8. 整理 AI 协作日志与验收记录 | 任务 5、6、7 | `docs/AI_LOG.md`、`docs/ACCEPTANCE.md` | 核对命令路径、实测数字及采纳/拒绝记录与本地证据一致 | 已完成 |
| 9. 基于学校模板撰写最终 Word 报告并完成逐页视觉核查 | 任务 6、7、8 | `report/REPORT.docx` | 导出 PDF 转 PNG 逐页核查首页表格、印刷体签名（无手写扫描件）、图表清晰度、表格分页与文字表述 | 已完成（20 页逐页视觉核查通过，无禁用套话） |
| 10. 全局只读交叉检查（教师文件零改动、无临时垃圾文件） | 任务 9 | 全仓库核查 | `git status`、`git diff`（核对无教师文件改动）及 `python run_public_tests.py` 终检 | 已完成（34 项交付文件核对无误，PR #28 已发起） |

## 关键风险与控制策略

- **接口协议漂移风险**：`custom` 策略优化过程中若改动等待队列顺序或截止期过滤，可能破坏公开用例对 `static`/`round_robin`/`least_load` 的 FIFO 预期。因此所有队列重排与可行性过滤逻辑均严格隔离在 `mode == "custom"` 分支内，每次改动后立即执行 `python run_public_tests.py` 验证 30/30 回归。
- **性能与内存超限风险**：H2 场景包含 100 个节点与 2000 个请求，需避免在每次调度循环中重复全局排序或保存冗长事件历史；所有在线统计量使用 $O(M)$ 增量累加维护，无空位能力组以 $O(K_s)$ 快速跳过，实测峰值追踪内存 `0.91 MiB`、单步最慢 `5.109 ms`。
- **实验指标混淆风险**：PRD 图 2 要求的“平均服务时延”是成功任务的交付时刻减到达时刻（单位：秒），而 `simulator.py` 返回的 `latency` 字段是全体任务的归一化时延 $L$（失败任务计 1）。实验脚本已从事件轨迹单独统计真实成功服务时延并附带成功率，避免把两个指标混用。
- **教师文件误改与提交规范风险**：开发期间仅修改允许交付目录内的文件，不触碰教师脚本与 `.github/`；所有报告构建脚本和视觉核查产物均存放于工作区外临时目录，保持仓库目录整洁。
