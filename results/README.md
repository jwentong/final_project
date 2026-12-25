# 实验结果

## 复现

在项目根目录依次运行。除画图外只用标准库，画图需要 matplotlib。

```bash
python results/run_experiments.py                          # 生成 raw.csv、summary.csv
python results/latency_check.py > results/latency_check.txt
python results/counterexample.py > results/counterexample.txt
python results/score_custom.py                             # 生成 score.json
python results/ablation.py > results/ablation.txt
python results/run_limits.py > results/limits.txt
python results/plot_figures.py                             # 生成四张图
```

|文件|内容|
|---|---|
|`raw.csv`|每次运行一行，共 2000 次，含种子和全部参数|
|`summary.csv`|每个实验点 20 次运行的均值，`_ci95` 列为均值 95% 置信区间的半宽|
|`fig1_arrival_rate.png`|到达率与按时完成率|
|`fig2_node_count.png`|节点数与平均服务时延，下半幅为同一批运行的按时完成率|
|`fig3_failure_ratio.png`|故障节点比例与完成率|
|`fig4_unit_cost.png`|各策略单位成功任务成本|
|`latency_check.txt`|拆分平均时延的来源、派发时就已来不及完成的次数，以及同种子逐对比较|
|`counterexample.txt`|custom 不如 least_load 的反例|
|`score.json`|8 类场景、五种策略、两组种子各 20 个的得分|
|`ablation.txt`|分别去掉时延、费用、公平三项后的得分|
|`limits.txt`|单次响应时间、响应大小、内存峰值|

## 参数

|项目|取值|
|---|---|
|种子|42–61，每个实验点 20 次。同一种子下各策略收到完全相同的事件|
|请求|400 个，4 种能力，允许时长 12–60 秒均匀取整数|
|节点|默认 16 个，容量 1–4，耗时 1–12 秒，费用 1–10，与教师 `simulator.scenario` 的取值范围相同|
|到达率|默认 4 请求/秒，到达间隔服从指数分布|
|故障|默认 0 个。故障时刻在整段到达时间的 20%–60% 内随机，之后不恢复|

## 变量怎么控制

- 到达率：到达时刻整体除以到达率，截止时刻跟着平移，每个任务的允许时长不变。
- 节点数：先生成 32 个节点，再取前 n 个，所以增加节点时原来的节点不变。
- 故障比例：先定好 16 个节点的故障顺序和各自的故障时刻，再取前 k 个，比例增大时只增不换。
- 成本：总派发费用除以按时成功数，改派和超时的派发也计费。没有成功任务时留空。

`raw.csv` 中没有出现成功数为 0 的运行。
