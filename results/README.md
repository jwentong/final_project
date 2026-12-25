# 结果与对照实验

运行（项目根目录，Python 3.12 + matplotlib）：

```bash
python results/run_experiments.py
```

脚本用 `simulator.simulate` 与进程内真实 `student.Switch`，每个实验点固定业务输入与种子，分别运行 random、round_robin、least_load、custom 四种策略。

## 文件

| 路径 | 内容 |
|---|---|
| `results/run_experiments.py` | 可复现实验脚本（四组实验 + 五张图） |
| `results/data/exp1_arrival_rate.csv` | 实验 1 原始数据：到达率 0.5–10 请求/秒，20 节点，400 请求，seed=42 |
| `results/data/exp2_nodes_latency.csv` | 实验 2 原始数据：节点数 4–20，300 请求，seed=42 |
| `results/data/exp3_fault_ratio.csv` | 实验 3 原始数据：故障节点 0–18/20（0%–90%），300 请求，seed=42 |
| `results/data/exp4_cost.csv` | 实验 4 原始数据：单位成功任务成本（来自实验 1、2） |
| `results/figures/fig1_arrival_rate.png` | 图 1 到达率与按时完成率 |
| `results/figures/fig2_nodes_latency.png` | 图 2 节点数量与平均服务时延（按成功任务 交付时刻-到达时刻 计算，右轴报告成功率） |
| `results/figures/fig3_fault_ratio.png` | 图 3 故障节点比例与完成率 |
| `results/figures/fig4_cost_per_success.png` | 图 4 各策略单位成功任务成本（到达率实验） |
| `results/figures/fig4b_cost_nodes.png` | 图 4b 各策略单位成功任务成本（节点数实验） |

无成功任务时 `cost` 为 `None`，CSV 留空、图中标注“无可用数据”，不参与折线绘制。

## 实验变量控制

1. **到达率 → 按时完成率**：固定 20 个窄域节点（5 种能力各 4 节点，时延 8–18s，容量 1–2），将基准请求序列的到达时间按 `rate/2` 缩放，截止时间随到达时间平移，保持每个任务允许时长 20–45s 不变。按 `simulator` 口径统计按时完成率。
2. **节点数 → 平均服务时延**：固定 300 请求，依次启用前 4/6/8/10/12/14/16/20 个节点；对每个成功任务记录 `交付时刻 - 到达时刻`（仅 `result` 回执的 `done` 事件记入），同时对同一模拟运行统计成功率（右轴）。
3. **故障比例 → 完成率**：固定 20 节点、300 请求，用固定种子选出 0/2/…/18 个节点，在仿真活跃期（1–80s）随机时刻发送 `offline`（不恢复），记录完成率。
4. **单位成功任务成本**：总派发费用 ÷ 按时成功任务数（含改路重试费用），数据取自实验 1 与实验 2；无成功任务时标记无可用数据。

## 主要结论与反例

- **图 1**：到达率 0.5 req/s 时四策略均约 100% 完成；升到 10 req/s 时 random 降至 32.2%、round_robin 31.8%、least_load 32.5%，而 custom 为 48.0%。custom 优先选择时延短、成本低的节点，单位成功成本均值 3.22，对照策略约 4.73–4.79。**反例**：在 0.5–1 req/s 低负载时 custom 的 Jain 公平性为 0.62–0.79，低于 least_load 的 0.73–0.86 与 random/round_robin 的 0.89–0.95——因为它总把任务送往便宜/快的节点，热点节点利用率偏高；高负载时排队抹平差异，各策略公平性都收敛到 0.985 以上。
- **图 2**：节点数从 4 增至 20，成功任务平均服务时延从 26.15s 降至 8.6s，同时成功率从 28.3% 升至 98.7%。**不能只看时延下降**：节点少时大量任务被拒绝/超时，剩下的多是排队较短的任务；成功率同步上升才说明时延下降是容量增加带来的。
- **图 3**：故障比例 0%→60% 时完成率基本维持在 93%–96%（每能力 4 节点冗余 + 故障任务退回队列改路），80% 降至约 88%–90%，90% 时约 82%–84% 且各策略差距缩小；custom 全程略高约 1–3 个百分点。
- **图 4**：custom 平均成本 3.22 明显低于基线（random 4.79、round_robin 4.77、least_load 4.73），因为基线的调度不感知费用，least_load 只按占用比例选节点。**反例**：custom 的成本/时延加权在“所有候选都昂贵但时延接近”的场景优势消失；高负载下 custom 会集中使用便宜节点形成热点，公平性下降。

## 评分口径自测

`python results/self_score.py` 按 `SCORING.md` 隐藏评测公式（8 类场景 × 10 个种子、mode=custom）计算：
得分 = 合法完成 1.5 + 2.25 × min(1, max(0, P))，P = 0.40R + 0.25(1−L) + R×[0.20 min(1,4/C) + 0.15J]。
结果保存于 `results/data/self_score.csv` 与 `self_score_summary.csv`；本机近似总分 **25.68 / 30.00**（每类 10 种子均值）。
其中热点组（H4，math 仅 3 节点、333/400 请求为 math）得分最低 2.28，其余 7 组 3.01–3.50；最大单步响应 1.51 ms（限制 4 s）。
