# 实验结果与复现

在项目根目录运行：

```powershell
python results/run_experiments.py
```

脚本固定随机种子并调用教师提供的 `simulator.simulate`，分别运行 `static`、`random`、`round_robin`、`least_load` 与 `custom` 五种策略。运行后重新生成 `results/data/` 下四个 JSON 原始数据文件和下列四张图（每个实验点取 3 个种子 1、2、3 的均值，图中曲线为均值）。

| 图 | 文件 | 横轴 | 纵轴 | 控制变量 |
|---|---|---|---|---|
| 图1 | `fig1_arrival_rate_vs_completion.png` | 到达率 0.25–8 请求/秒（对数轴） | 按时完成率 % | 请求业务固定为 200 个、节点 10 个；缩放到达时间并把截止时间同步平移，保持每个任务允许时长不变 |
| 图2 | `fig2_nodes_vs_latency.png` | 节点数 4/8/16/32 | (a) 成功任务平均服务时延 s（交付时刻−到达时刻）；(b) 成功率 % | 业务 300 请求、到达率 2 请求/秒、允许时长 12–60 s，节点为固定顺序生成的前 N 个 |
| 图3 | `fig3_failure_ratio_vs_completion.png` | 故障节点比例 0–50% | 按时完成率 % | 业务 300 请求、节点 20 个；固定故障时刻 10 s，按种子固定选择 k 个节点下线 |
| 图4 | `fig4_strategy_cost.png` | 策略 | 单位成功任务成本（总派发费用/按时成功数） | 教师 `simulator.scenario(1..8, seed=1,2,3)` 共 24 组场景取均值；无成功任务标 N/A |

原始数据文件：

- `data/exp1_arrival_rate.json`：每行含 arrival_rate、seed、mode 与仿真器指标（rate、latency、cost、fairness、blocked、throughput、utilization、avg_service_s、success、requests）
- `data/exp2_node_count.json`：每行含 nodes、seed、mode 与指标
- `data/exp3_failure_ratio.json`：每行含 failure_ratio_pct、seed、mode、fault_time_s 与指标
- `data/exp4_strategy_cost.json`：每行含 group、seed、mode 与指标

## 主要实测结论（3 个种子均值）

- 图1：到达率升到 8 请求/秒时，`custom` 按时完成率 88.0%，四种基线约 76.8–77.0%；到达率 ≤1 请求/秒时各策略均接近 100%。
- 图2：节点从 4 增到 16 时 `custom` 成功任务平均服务时延由 17.89 s 降至 5.79 s、成功率由 74.4% 升至 100%；节点 4 时 `static` 策略时延更低（16.36 s）但成功率只有 67.2%，说明 `custom` 为完成更多任务付出了排队等待。
- 图3：50% 节点在 10 s 故障时，`custom` 完成率 97.1%，四种基线 95.2–95.3%；故障 25% 及以下 `custom` 与 least_load 均为 100%。
- 图4：24 组场景平均，`custom` 单位成功成本 5.15，低于四种基线的 6.15–6.34；平均按时完成率 88.6%，基线 84.3–84.7%。

所有指标由仿真器在同一实现上实际运行得到，可直接重跑脚本复现。
