# 结果与对照实验

## 运行

在项目根目录执行：

```bash
python results/experiment.py
```

脚本调用 `simulator.simulate`，对 random、round_robin、least_load、custom 四种策略
运行同一批事件，输出：

| 文件 | 内容 |
|---|---|
| `results/data/exp1_arrival_rate.csv` | 到达率 × 策略的按时完成率等（2 个种子） |
| `results/data/exp2_node_count.csv` | 节点数 × 策略的成功任务平均服务时延与成功率 |
| `results/data/exp3_failures.csv` | 故障节点比例 × 策略的按时完成率 |
| `results/data/exp3_offline_nodes.json` | 每个故障比例下离线节点清单与故障时刻 |
| `results/data/exp4_cost.csv` | 同一业务输入下四种策略的单位成功任务成本 |
| `results/data/params.json` | 各组实验的节点数、请求数、种子、故障时刻等参数 |
| `results/figures/exp1_arrival_rate.png` | 图 1：到达率与按时完成率 |
| `results/figures/exp2_node_count.png` | 图 2：节点数与平均服务时延、成功率 |
| `results/figures/exp3_failures.png` | 图 3：故障节点比例与完成率 |
| `results/figures/exp4_cost.png` | 图 4：四种策略的单位成功任务成本 |

## 实验口径

- 到达率实验：20 节点、5 种技能、300 个请求；先按 1 请求/秒生成到达序列，
  再按比例缩放到达时间，deadline 平移保持每个任务的允许时长不变；种子 42、1。
- 节点数实验：请求固定（300 个、到达率 2、种子固定），节点取同一组节点的前
  10/20/30/40/60 个；服务时延只对成功任务计算（交付时刻 − 到达时刻），同时给出成功率。
- 故障实验：20 节点、300 请求、到达率 4、故障时刻 10 秒，依次让 0/20/40/60/80%
  的节点离线，离线节点清单见 json。
- 成本实验：直接使用 `simulator.scenario(8, 42)`（H8 混合业务，40 节点、600 请求），
  单位成功成本 = 总派发费用 ÷ 按时成功数。

## 主要观察

- 图 1：到达率超过约 8 请求/秒后，三种基线策略的按时完成率明显下降（90 请求/秒时约
  87%），custom 依靠 EDF 排序与截止期可行性筛选，在相同负载下保持约 99.7%。
- 图 2：节点数从 10 增加到 20，平均服务时延明显下降、成功率从约 89% 升到 100%；
  节点更多时时延继续下降，但收益递减。
- 图 3：故障比例 0–40% 时完成率基本不降；60% 以后无节点可用的技能组开始超时，
  80% 故障时基线降到约 62–64%，custom 约 70%。
- 图 4：同一 H8 输入上 random 与 round_robin 成本和完成率接近，least_load 单位成本
  5.487，custom 为 4.765，且 custom 按时完成率 98.5%（基线约 90.7–93.5%）。

## 复现说明

所有脚本只依赖 Python 标准库、matplotlib 与仓库自带模块，种子与参数都写在
`results/data/params.json` 和 `experiment.py` 中，重复执行可得到同样的曲线与数值
（浮点计时相关的只有模拟器内部的时间，事件都是确定的）。
