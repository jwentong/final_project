# results —— 实验脚本、原始数据与图

全部结果由 `student.py`（含 custom 策略默认参数 W_DELAY=1.0, W_COST=0.35, W_LOAD=0.3, W_UTIL=12.0）实际运行得到。
在 `final_project` 目录下执行（`PYTHONPATH` 中要能导入 matplotlib）：

```bash
python results/experiments.py        # 生成 exp1~exp3 的 CSV 与 fig1~3
python results/group_benchmark.py    # 8 类场景×5 策略×5 种子 → group_scores*.csv, exp4_cost.csv, fig4~5
python results/tune_round1.py        # custom 权重第一轮网格（约 4 分钟）
python results/tune_round2.py        # custom 权重第二轮（加大 W_UTIL）
```

## 文件清单

| 文件 | 内容 |
|---|---|
| `experiments.py` | 三组对照实验 + 作图（到达率、节点数、故障比例） |
| `group_benchmark.py` | 8 类同构场景（simulator.scenario）×5 策略×5 种子，计算 P、成本等 |
| `tune_round1.py` / `tune_round2.py` | custom 权重网格调参脚本 |
| `exp1_arrival_rate.csv` | 到达率 1.0–15.0 请求/秒（11 档）×5 策略；rate_on_time |
| `exp2_node_count.csv` | 节点数 4–60（9 档）×5 策略；成功任务平均服务时延 raw_delay、成功率 |
| `exp3_failure.csv` | 故障节点比例 0–0.9（10 档，t=30s 离线）×5 策略；completion_rate |
| `exp4_cost.csv` | 各策略的单位成功任务成本（8 组×5 种子平均，含标准差） |
| `group_scores.csv` / `group_scores_summary.csv` | 8 类场景 ×5 策略 ×5 种子的逐项指标与均值（rate/latency/cost/fairness/blocked/P） |
| `fig1_arrival_rate.png` … `fig5_group_scores.png` | 报告四张必需图 + 8 类场景 P 对比图 |
| `tuning_round1_log.txt` / `tuning_round2_log.txt` | 调参终端输出（含全部组合的 sumP） |
| `tuning_round1.json` / `tuning_round2.json` | 调参结果（JSON） |
| `experiments_log.txt` / `group_benchmark_log.txt` | 运行日志 |

## 关键结果（摘要）

**8 类场景 × 5 种子的平均（group_scores_summary.csv）**

| 策略 | 平均 P | 按时完成率 R | 平均单位成本 C | 平均 Jain J |
|---|---|---|---|---|
| static | 0.7178 | 0.8717 | 5.61 | 0.643 |
| random | 0.7393 | 0.8699 | 5.66 | 0.833 |
| round_robin | 0.7398 | 0.8693 | 5.64 | 0.832 |
| least_load | 0.7393 | 0.8734 | 5.59 | 0.777 |
| **custom** | **0.8023** | **0.9076** | **5.12** | **0.935** |

**custom 在 8 类的 P（5 种子平均）**：H1 0.903、H2 0.917、H3 0.897、H4 0.320、H5 0.749、H6 0.913、H7 0.859、H8 0.860。

**exp1**（seed 42，20 节点 / 300 请求）：到达率 15 请求/秒时 custom 仍 100% 按时，static 0.943 / least_load 0.940 / random 0.930 / round_robin 0.940。

**exp2**（seed 42，300 请求）：节点数 4 时 custom 成功率 0.693 > 其它 0.637，平均时延 12.66 s；节点数≥12 后各策略成功率均≈1。节点数=12 时 custom 平均时延 3.81 s（static 3.33 s），为 custom 的较差情形之一。

**exp3**（seed 42，4 请求/秒，t=30s 离线）：故障比例 0.5 时 custom 0.903 vs 其它 0.880–0.883；0.8 时 0.640 vs 0.610–0.620；0.9 时 0.617 vs 0.597–0.610。

**exp4（单位成功任务成本，8 组×5 种子）**：custom 5.12±0.77；static 5.61±1.03；random 5.66±0.91；round_robin 5.64±0.90；least_load 5.59±0.95。
