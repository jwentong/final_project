# 结果

运行：

```bash
python results/experiment.py
```

脚本固定种子 42，通过 `simulator.simulate` 对四种策略进行对照，
保存原始指标 `raw_metrics.csv` 和四张 SVG 图：
`arrival_rate.svg`、`node_latency.svg`、`fault_completion.svg`、`strategy_cost.svg`。
