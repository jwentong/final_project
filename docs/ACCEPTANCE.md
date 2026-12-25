# 最终验收与复现

受测实现为 7d25e72535fad24ae6ef6624199759060b8563ba。项目根目录下使用 Python 3.12.14。以下为最终本地结果，后附各阶段原始记录，阶段记录中的待办状态仅对应当时版本。

| 命令 | 结果 | 证据（docs/evidence/） |
|---|---|---|
| python run_public_tests.py | 30/30 | final_public.txt |
| python -m unittest discover -s student_tests | 35/35 | final_tests.txt |
| node frontend/test_frontend_logic.js | 通过 | final_ui.txt |
| python results/p5_verify.py | 340 次运行，163200 条任务和 331009 条事件核对通过 | final_verify.txt |
| python frontend/server.py | Edge 已验证故障改派、协作、五策略重放与拓扑自适应 | 见 AI_LOG.md 的 Edge 复测记录 |

前后对照见 review_before.txt、review_after.txt（同节点重接及缩容），另有 p1_before.txt、p1_after.txt 与 p2_before.txt、p2_after.txt。原始异常中的本机目录已略去。阶段性私有评测估计不代表教师端成绩。正式报告见 report/REPORT.docx。

# 验收记录

| 场景 | 预期 | 实际 | 命令及证据路径 | 被测版本 |
|---|---|---|---|---|
| P0 环境 | Python 3.12，Git 可用 | Python 3.12.16，Git 2.56.1 | `python --version`, `git --version`；docs/evidence/stage01_initial.txt | 7bb6e888d0072e0faebaa9e9fa257f0972ebf1b8 |
| P0 教师基准演示 | 两节点八请求，完成真实演示 | 三种策略均 87.5%；单位成功成本 random 4.86、round_robin 4.29、least_load 5.43 | `python demo.py --baseline --trace`；docs/evidence/stage01_initial.txt | 同上 |
| P0 初始测试 | 尚未实现，允许 0/30 | 0/30；register 返回 None，符合初始桩行为 | `python run_public_tests.py`；docs/evidence/stage01_initial.txt | 同上 |

取自本人 fork 的 main，教师代码文本文件逐一核对 Git blob SHA。当前本地直接 git 访问因证书校验失败，保留校验；改由 GitHub 接口读取同一提交的原始文件，使用原版 Python 测试运行。未修改教师程序。后续自拟测试的失败/修复证据另行附加。

## P1、P2 独立验证（本地，未提交 GitHub）

| 验收项 | 预期 | 实际 | 证据路径 |
|---|---|---|---|
| P1 自拟测试（目标路由、回执归属、更新保留占用） | 先失败，核心功能实现后通过 | 0/2 → 2/2 | docs/evidence/p1_before.txt, p1_after.txt |
| P1 教师公开测试 | 单次交换正确，未实现边界项暂未通过 | 23/30（38.33/50）；7 项失败集中于队列唤醒、终态与故障 | docs/evidence/p1_after.txt |
| P2 自拟边界测试（五项） | 先失败，补齐后通过 | 0/5 → 5/5 | docs/evidence/p2_before.txt, p2_after.txt |
| P2 自拟全量回归 | 7 项均通过 | 7/7 | docs/evidence/p2_after.txt |
| P2 原版公开测试 | 30/30 | 30/30（50.00/50，按本地公开评分公式） | docs/evidence/p2_after.txt |
| P2 小规模仿真 | 四种对照策略均执行完毕，无协议异常 | group 1，20 任务，seed=42，正常退出 | docs/evidence/p2_small_demo.txt |
| P2 八类公开仿真 | 默认规模共 8 类 × 4 策略，合法结束 | 32 次均正常退出（seed=42）；最大 2000 请求 | docs/evidence/p2_scenario_smoke.txt |

版本 P1：student.py SHA-256 abffec7e5cd9913f1cbc58b0d80abd39946828bcfb6003dc0e83643f9176d956；版本 P2：8241ea29669f9d2504e94178ff6968eaa117e6593c84a0c6ccd4b44850c63601。未生成远程提交编号。初始设计先在阶段一压缩包保存；用户要求暂不提交 GitHub。

当前 custom 仍暂用 least_load，八类公开仿真仅验证协议与基本调度，不是私有评测或最终对照实验。尚未验证评分环境资源限制、可视化及优化算法。

教师运行文件的 Git blob SHA 已再次核对：与初始仓库树一致，见 docs/evidence/teacher_files_check.txt；公开评分代码没有改动。

## P3 自定义调度验收（公开生成器，本地证据）

| 验收项 | 实际 | 证据路径 |
|---|---|---|
| 新增策略自拟用例 | 2/5 → 5/5（3 个真实失败后修复） | docs/evidence/p3_before.txt, p3_after.txt |
| 全量自拟、公开回归 | 12/12，30/30（50/50） | docs/evidence/p3_after.txt |
| 开发集选型 | 192 次；fair_a 模拟综合分最高 26.6437/30 | results/p3/development_raw.csv, development_summary.csv, selection.json；docs/evidence/p3_development.txt |
| 独立验证 | 128 次均合法；custom 模拟分 26.0666/30；相对 least_load 25.1764/30 提升 0.8902；32 组逐组综合分均提高 | results/p3/validation_raw.csv, validation_summary.csv, validation_by_group.csv；docs/evidence/p3_validation.txt |
| 本地真实 worker | H2 2000 与 H8 600 请求，1 CPU/192 MiB RLIMIT_AS；原版 Channel 4 秒/64 KiB 未触发，子进程峰值 RSS 14080 KiB | docs/evidence/p3_worker_check.txt |

P3 学生核心 SHA-256：21ff821152d3caa9522e5671268782d1f9048962d37289c20715f2e47b1f8e3d。算法及反例详见 docs/CUSTOM_POLICY.md。公开模拟分不等于实际隐藏评分；本地地址空间与 CPU 限制不等同教师 Docker 容器。后续剩余交互操作台、四项正式对照实验和最终报告/验收。

## P4 交互操作台验收（本地证据）

| 验收项 | 实际 | 证据路径 |
|---|---|---|
| 原版公开测试 | 30/30（50/50） | docs/evidence/p4_backend_tests.txt |
| 全部独立自拟用例 | 18/18，含 P4 六项 | docs/evidence/p4_backend_tests.txt |
| HTTP 与应用 JavaScript 联动 | 默认拓扑、手动事件、故障改路、取消、协作、自动推进、日志导出均通过 | docs/evidence/p4_frontend_logic.txt |
| 真实会话证据 | 单请求 T001 由 A02 转至 A01，旧回执过滤、仅交付一次、两次派发合计费用 7 | docs/evidence/p4_frontend_session.json，p4_topology_failover.svg |
| 实际拓扑 SVG | 从实际 app.js 与 HTTP 会话生成；独立渲染为 PNG，非全网页截图 | docs/evidence/p4_topology_initial.svg、p4_topology_failover.svg 及对应 PNG |
| 浏览器真实操作与排版 | 当前 Chromium 本体缺失，测试未实际运行，需在有 Chromium 或常用浏览器的电脑继续确认 | docs/evidence/p4_browser_tests.txt、frontend/test_ui.py |

核心代码 SHA-256 与 P3 完全一致，教师文件未改动。操作台可本机启动，无第三方运行依赖；本阶段未进行提交。剩余 P5 四项对照实验及 P6 报告与最终验收。

## P5 正式对照实验验收（真实公开仿真）

| 验收项 | 实际结果 | 证据 |
|---|---|---|
| 四组正式实验设计 | 固定 5 个业务种子、四种策略同输入；340 次合法运行，280 个不同输入-策略组合 | docs/P5_DESIGN.md、results/p5/metadata.json、runs.csv |
| 原始记录 | 85 套输入（包括相同基准重复），163200 条逐任务及 331009 条事件日志 | results/p5/input_events.jsonl.gz、task_results.csv.gz、event_trace.jsonl.gz |
| 独立日志复算 | 全部输入 SHA、外部事件序列、终态、真实时延和费用验证通过；68 条汇总行交叉核对 | results/p5_verify.py、docs/evidence/p5_log_verification.txt |
| 实验复现 | 重新运行相同脚本，六个数据文件逐字节一致 | docs/evidence/p5_reproducibility.txt |
| 四组图 | 四张 PNG 和对应 SVG（图2含实际服务时延与成功率），检查了图例与单位 | results/p5/figures、docs/evidence/p5_plot.txt |
| 核心回归 | 教师公开 30/30、自拟 22/22（新增四项口径测试） | docs/evidence/p5_regression.txt |
| 原文件校验 | 教师运行文件 7 个与初始 Git blob 一致；student.py 与 P3/P4 完全相同 | docs/evidence/p5_teacher_file_check.txt |

实测高负载及故障下 Custom 的按时完成率较高，基准业务单位成功成本高于其余策略，不能宣称所有指标均最优。详见 docs/P5_FINDINGS.md；五种子合成控制实验不代表教师私有评分或真实网络。P4 浏览器真实排版仍待本地检查，P6 Word 报告与最终验收尚未执行；未向 GitHub 提交。

## PPT 复查版本

保留上文历史记录。当前代码和实验版本见 results/p5/metadata.json。运行 python -m unittest discover -s student_tests 和 python run_public_tests.py，结果为 25/25 和 30/30。docs/evidence/review_before.txt、review_after.txt、review_public.txt、review_worker.txt、review_ui.txt、review_replay.txt 分别记录新增用例初测、全量自测、公开测试、进程通信、前端逻辑和数据复核。补充统计见 results/README.md。未执行私有评测、浏览器排版验收、报告撰写或提交。

## GitHub 公开评测

[PR #22](https://github.com/jwentong/final_project/pull/22) 首次公开评测版本 0a66c0e3766e63ed60fba07a85ed6480d0cd7ddc，[机器人反馈](https://github.com/jwentong/final_project/pull/22#issuecomment-7977834743) 为 30/30，基础功能 50.00/50。后续补充报告与记录，student.py 未变。最新评测以 PR 中对应当前提交的反馈为准。
