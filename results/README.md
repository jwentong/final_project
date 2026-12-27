# 实验结果与复现

本目录保存报告第 5 节四组对照实验的原始数据、脚本、参数和四张图，以及用于报告 4.3 节反例和多种子验证的补充实验。

## 环境

- 运行 `run_experiments.py`、`validate_seeds.py`、`ablate_custom.py` 只需要仓库中的教师 `simulator.py`、`student.py` 和 Python 3.12 标准库。
- `plot_results.py` 需要 `matplotlib`；`report/make_diagrams.py` 也需要 `matplotlib`。核心 `student.py` 本身不依赖第三方包。

## 命令

在仓库根目录运行：

```bash
python results/run_experiments.py      # 重新生成四组实验的原始 CSV
python results/plot_results.py          # 根据原始数据生成四张图
python results/validate_seeds.py        # 8 类 × 10 种子的补充稳健性验证
python results/ablate_custom.py          # 公平项消融（反例/代价）
```

## 四组主实验

所有主实验都使用 `seed=42`，并让四种策略共享完全相同的事件序列和业务输入。

| 实验 | 基础场景 | 固定项 | 扫描变量 |
|---|---|---|---|
| 到达率 | H1：10 节点、5 种能力、300 请求 | 节点与请求内容、每个任务的允许时长 | 请求到达时间乘以 factor；实际到达率 1.25–80 请求/秒；deadline 同步平移 |
| 节点数 | H5：30 节点、9 种能力、500 请求 | 全部请求事件 | 保留注册顺序前 K 个节点，K=9,12,...,30 |
| 故障比例 | H5：30 节点、9 种能力、500 请求 | 全部请求事件 | 前 K 个节点在 t=5 下线、t=35 恢复；K=0,3,...,15（0–50%） |
| 策略成本 | H8：40 节点、11 种能力、600 请求 | 全部事件（含离线与恢复） | random、round_robin、least_load、custom |

到达率实验的实际值、缩放参数和故障节点名单保存在 `data/experiment_metadata.json`；主实验原始数据分别保存在：

- `data/exp1_arrival.csv`
- `data/exp2_nodes.csv`
- `data/exp3_faults.csv`
- `data/exp4_cost.csv`

`avg_service_latency_s` 是“成功任务交付时刻 − 到达时刻”的均值（对应报告图 6 上方面板）；`success_rate_pct` 是全部请求中按时成功的百分比；`cost_per_success` 是全部派发费用除以按时成功数；`P_score` 按教师 `SCORING.md` 的公式计算。`custom` 的最终常量为 delay 系数 1.0、cost 系数 1.0、当前负载系数 2.0、dispatches/capacity 系数 0.5、历史利用率系数 256.0，记录在 `data/experiment_metadata.json` 及报告表 4 中。

四张图：

| 文件 | 内容 | 报告中编号 |
|---|---|---|
| `figures/fig1_arrival_rate.png` | 到达率与按时完成率 | 图 5 |
| `figures/fig2_node_count.png` | 节点数、平均服务时延与按时完成率 | 图 6 |
| `figures/fig3_fault_ratio.png` | 故障节点比例与按时完成率 | 图 7 |
| `figures/fig4_strategy_cost.png` | 策略与单位成功任务成本 | 图 8 |

## 补充验证

- `validate_seeds.py` 在公开生成器的 H1–H8 上使用 seed=1 到 10，共 80 组，保存 `data/seed_validation.csv`、`data/seed_validation_summary.csv`、`data/seed_validation_by_group.csv` 和 `data/seed_validation_notes.json`。报告表 6 的均值来自这里；`seed_validation_notes.json` 记录 custom 在 80/80 组中 P 不低于最优基准。
- `ablate_custom.py` 比较 custom 保留/去掉历史利用率公平项（256 与 0）的结果，保存 `data/custom_ablation.csv` 和 `data/custom_ablation_summary.csv`；这是报告 4.3 节的反例/代价证据，不改变提交的 `student.py` 常量。
- `data/custom_ablation_summary.csv`：最终 custom 平均 P=0.7835、平均成本=5.3227、平均公平性=0.9685；去掉公平项后平均 P=0.7725、平均成本=4.7461、平均公平性=0.7659。

## 复现说明

- `run_experiments.py` 通过进程内 `RecordingSender` 直接调用教师 `simulator.simulate`，不修改教师文件；每张图都可以从本目录的 CSV 重新生成。
- 主实验的 seed 固定为 42；补充验证使用 1–10，不接触任何隐藏评测种子。
- 图表中的中文需要系统安装 `SimHei` 或 `Microsoft YaHei` 字体；若环境缺少字体，`plot_results.py` 仍可运行，但中文可能回退为方块。
- `results/data/` 是生成文件，不是手工填写的分数。
