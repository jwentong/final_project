# 实验结果与复现

P3 自定义策略开发和验证结果在 p3/ 下。详见 docs/CUSTOM_POLICY.md 和docs/archive/README_阶段3.md。

- development_raw.csv / development_summary.csv：开发集，3 种子，8 类公开场景，8 种候选（包含最低负载基线）。
- selection.json：开发集选型参数冻结记录，含核心 SHA-256。
- validation_raw.csv / validation_summary.csv / validation_by_group.csv：独立验证，4 种子，8 类场景，4 策略。
- p3_policy_study.py（上一级）：可复现开发/独立验证，验证阶段不修改权重。
- p3_worker_check.py（上一级）：真实 JSON worker 协议和可选 Linux 资源限制检查。

上述为阶段性算法验证，不是 PRD 要求的四项正式控制变量对照实验；P5 正式数据另见下文。

## P5 正式四组控制变量实验

运行前设计：docs/P5_DESIGN.md；实测趋势与反例：docs/P5_FINDINGS.md。

```bash
python results/p5_experiments.py
python results/p5_verify.py
python results/p5_plot.py
```

前两项仅 Python 标准库；最后一项需要 matplotlib 与支持中文的字体，例如 Noto Sans CJK SC（运行核心代码及网页不需要 matplotlib）。

- p5/metadata.json：种子、变量、节点参数、指标定义、源码哈希。
- p5/input_events.jsonl.gz：85 套完整输入事件序列和 SHA-256，重复基准条件保留对应标识。
- p5/event_trace.jsonl.gz：按 run_id、seq 保存真实事件和 Switch 返回动作，含 reset、内部 tick/done。
- p5/task_results.csv.gz：每个任务的到达/截止/终态、实际成功时延、派发次数及费用；gzip 文件可解压查看。
- p5/runs.csv：340 次运行的每次统计与教师仿真指标，latency 列是教师归一化评分指标，mean_success_latency_s 才是实际时延。
- p5/summary.csv：68 个条件-策略汇总行，按合并分子/分母计算真实时延、成本和完成率。
- p5/figures：四张正式实验图，PNG 适合插入 Word，SVG 可用于矢量排版。
- p5_verify.py：从已保存的输入和事件记录独立复算全部任务与汇总结果。
- 使用 --out 指定其他目录复现实验、--data 指定验证/绘图读取目录。重复计算的数据文件逐字节一致（Python 3.12.16、本地相同环境）。证据见 docs/evidence/p5_reproducibility.txt。

## PPT 第 18 页的补充统计

运行 `python results/p5_evidence.py`，从事件日志生成 `results/p5/ppt_metrics.csv`，每次运行一行。按 run_id 与 runs.csv 对齐。先运行 `python results/p5_verify.py` 可核对核心和教师仿真器的版本、输入及费用。

- first_wait_s 为首次持续正时间的等待起点，无等待留空。peak_waiting 是持续正时间的队列峰值，queue_task_seconds 为队长随时间的积分。同秒内立即消除的排队不算积压。
- interrupted_tasks 按任务去重，retry_starts 按追加派发次数计，recovered_success 是遭遇中断后最终按时完成的任务数，不代表与禁用重试相比的全网净增量。
- delivered_attempt_cost 只计按时成功的最后一次派发。wasted_cost 是总费用减去这部分费用，包括中断和过期产生的无效派发。extra_per_success 用无效费用除以成功数，零成功留空。合并种子时先分别求和再相除。E4 未设置故障，分析故障重试费用应同时查看 E3。

## 故障改派配对对照

运行 `python results/p5_retry_ablation.py`。该脚本使用原版仿真器、E3 输入和冻结权重的 Custom，为六个离线规模各运行五组配对。关闭改派的版本只禁止再次派发故障中断任务，它们保留到原截止时刻。每对均核对输入哈希，开启时的成功数与总成本逐轮对照原 E3 结果，无故障对照两组完全一致。另可使用 `--out` 指定独立复跑目录。

- `p5_retry_ablation/paired_runs.csv` 记录每对种子的成功、费用、单组独有成功及输入哈希。
- `p5_retry_ablation/task_outcomes.csv` 记录 14,400 条配对任务的终态和中断标记。
- `p5_retry_ablation/summary.csv` 汇总六种离线规模的净交付数、净百分点和种子间极值。

每组的净交付增量为开启改派时成功数减关闭改派时成功数。在 12 个节点离线时，开启组有 47 个中断后成功的任务，但全体成功数从 2,019 增至 2,027，净增 8 个。原始 E3 数据仍存于 `p5/`。
