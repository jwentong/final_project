# 结果

可复现脚本与原始数据：

```bash
python results/experiments.py   # 生成 figures/ 下四张图与 data/ 下四份原始数据
python results/evaluate.py      # 8 类场景 × 多组种子，比较四种策略并计算 P
python results/analyze.py       # 按组别聚合 metrics.csv
python results/hidden_probe.py  # 用“快而贵/慢而便宜、截止更紧”的生成器做稳健性探针
```

产物：

- `figures/`：任务书要求的四张对照图。
- `data/`：四张图的原始数据。
- `metrics.csv`：`evaluate.py` 生成的逐次实验指标。
