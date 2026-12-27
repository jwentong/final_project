# 结果

运行：

```bash
python results/run_experiment.py 100 42
```

脚本固定种子，遍历 simulator 的八个场景和四种策略，保存 raw_metrics.csv；每种策略生成到达规模、节点规模、故障场景和单位成本四类 SVG 图。修改第一个参数可改变规模，修改第二个参数可改变随机种子。
