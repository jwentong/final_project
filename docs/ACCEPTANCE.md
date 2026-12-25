# 验收记录

## 环境与版本

- 记录日期：2026-12-21；实验结果、报告与操作台更新：2026-12-23。
- Python：3.12.10（python.org 官方 Windows 安装包，数字签名验证有效，`py -3.12 --version` 已确认）。
- Git：2.56.0。
- 代码版本：`student.py` 提交 `7ff78d3`，分支 `my-switch`。
- PR：https://github.com/jwentong/final_project/pull/8 （目标 `jwentong/final_project:main`，状态 Open）。

## 验收结果

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开功能测试|30/30，基础功能 50.00/50|通过 30/30，基础功能 50.00/50|`py -3.12 -B run_public_tests.py`；输出见 `student_tests/evidence/public_30_of_30.txt`|7ff78d3|
|指定节点基本交换与结果去重|注册 A/B 后 `discover math` 得到 A、B；T1 指定 A 启动；回执只交付一次；active 最终为空；前后快照正确|全部符合|`py -3.12 -B -m unittest discover -s student_tests -v` 的 `test_basic_exchange_and_duplicate_receipt`；输出见 `student_tests/evidence/after_7ff78d3.txt`|7ff78d3|
|自测：容量、排队、取消|满载排队；释放后重新调度；取消释放占用|通过|`test_capacity_queue_release_and_cancel`（同上）|7ff78d3|
|自测：故障改派与旧回执|下线后立即改派；旧执行节点回执忽略|通过|`test_offline_reroute_and_stale_receipt_ignored`（同上）|7ff78d3|
|自测：依赖与并行汇合|前驱都成功后才启动汇合任务|通过|`test_parallel_dependencies_join_after_both_complete`（同上）|7ff78d3|
|自测：截止、重复请求、迟到回执|截止时刻到期；重复请求忽略；迟到回执忽略|通过|`test_deadline_duplicate_request_and_late_receipt`（同上）|7ff78d3|
|自测：重复注册保留占用|重复注册不释放占用；查询含忙节点；扩容后调度等待任务|通过|`test_register_preserves_busy_and_queries_include_busy`（同上）|7ff78d3|
|自测全集|至少 3 个，全部通过|6 个，全部通过|`py -3.12 -B -m unittest discover -s student_tests -v`；证据 `student_tests/evidence/after_7ff78d3.txt`|7ff78d3|
|大规模模拟（H2）|100 节点、2000 请求，四种策略无协议错误|全部完成，合计约 4.04 s|`py -3.12 -B demo.py --group 2 --size 2000 --seed 42`|7ff78d3|
|到达率实验（E1）|7 个到达率点 × 4 策略，保留原始数据与图 1|28 行；完成率从 100% 降到约 71–74%，`custom` 在高负载段略优|`py -3.12 -B results/run_experiments.py`；`results/raw/arrival_rate.csv`；`results/figures/fig1_arrival_rate.png`|7ff78d3|
|节点数实验（E2）|10/15/20/25/30 节点，同时记录平均服务时延和成功率，生成图 2|20 行；完成率约 46–48%→78–81%，平均时延约 19.6–20.4→15.0–15.5 秒|`results/raw/node_count.csv`；`results/figures/fig2_node_count.png`|7ff78d3|
|故障比例实验（E3）|0–50% 故障节点，记录 t=10 s 离线后的完成率，生成图 3|24 行；基线约 78%→64%，`custom` 约 81%→66%|`results/raw/failure_ratio.csv`；`results/figures/fig3_failure_ratio.png`|7ff78d3|
|策略成本实验（E4）|四策略单位成功任务成本，生成图 4|4 行；random 5.93、round_robin 5.94、least_load 5.49、custom 4.78|`results/raw/strategy_cost.csv`；`results/figures/fig4_strategy_cost.png`|7ff78d3|
|辅助场景汇总（E5）|8 类场景 × 4 策略|32 行；`custom` 的平均完成率、归一化时延和成本优于基线，公平性介于 random 与 least_load 之间|`results/raw/strategy_summary.csv`|7ff78d3|
|实验产物检查|脚本、参数、种子、原始数据、四张图齐全|`run_experiments.py`、`plot_results.py`、`raw/`、`figures/` 与元数据齐全；元数据记录 `student_code_commit=7ff78d3`、seed=42|`py -3.12 -B results/run_experiments.py`；`results/raw/experiment_metadata.json`|7ff78d3|
|期末报告|使用学校模板，正文从第 2 页开始，覆盖原理比较、架构与协议、算法、对照实验、AI 协作与独立验证，插入四张图|已完成，共 13 页；封面学号/姓名/专业年级已填；正文含 4 张图与 4 张表；保留签名页空白|`report/REPORT.docx`；渲染检查第 1–13 页|7ff78d3|
|操作台（frontend/）|启动本地网页操作台；支持发起请求、节点上下线、容量调整、拓扑/路径/负载/队列/结果和真实事件日志|`server.py` 启动成功；API 冒烟测试和 Edge 无头模式/DevTools 协议验证：连续重置后请求、T1 活动、等待队列取消、节点上下线、容量调整、“下一事件”、自动运行/暂停、重置；页面截图检查布局|`py -3.12 -B frontend/server.py --port 8765`；`frontend/README.md`；`frontend/index.html`、`frontend/style.css`、`frontend/app.js`|7ff78d3|
|PR 检查|目标 main、标题格式正确、保持开放；机器人评论与最新提交一致|PR #8 为 Open，base `jwentong:main`，head `dengzhuofeng:my-switch`，标题符合要求；机器人对 `d2787393` 评论公开评测 30/30（2026-12-23）；后续提交自动更新 PR|https://github.com/jwentong/final_project/pull/8|d278739|

## 先失败后通过记录

这 6 个自测在 `student.py` 实现完成后补充。为保留真实的先失败后通过证据，使用 `git show 1aa8ac1:student.py` 加载实现前的占位版本，再运行与当前相同的测试集：

- 实现前（`1aa8ac1`）：6 tests，6 failures，0 errors；完整输出见 `student_tests/evidence/before_1aa8ac1.txt`。
- 实现后（`7ff78d3`）：6 tests，OK；完整输出见 `student_tests/evidence/after_7ff78d3.txt`。

重点展示的两项：

1. `test_basic_exchange_and_duplicate_receipt`：实现前因 `step()` 返回 `None` 而失败；实现后通过。
2. `test_offline_reroute_and_stale_receipt_ignored`：实现前失败；实现后通过。

## 剩余问题与待办

- [x] `results/` 实验脚本、原始数据、元数据与四张对照图（2026-12-23）。
- [x] `report/REPORT.docx` 报告（2026-12-23，13 页，四图四表）。
- [x] `frontend/` 操作台（2026-12-23；Edge 无头交互验证通过）。
- [ ] 截止前最终核对：推送最新提交、确认 PR 仍 Open、机器人评论版本与最新提交一致、按通知提交 A4 双面纸质报告；签名页按通知另行留存或提交。
- [ ] `custom` 策略调优可继续结合 `results/raw/strategy_summary.csv` 进行，当前初版已验证可用。
