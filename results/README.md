# 结果

本目录保存四张对照实验图、原始数据和固定参数。

## 复现实验

在项目根目录执行：

~~~bash
py -3.12 -B results/experiment.py
~~~

输出文件：

- `arrival_rate.svg`：到达率与按时完成率
- `node_count.svg`：节点数量与平均服务时延（附成功率）
- `fault_ratio.svg`：故障节点比例与完成率
- `strategy_cost.svg`：各策略单位成功成本
- `raw_data.csv`：每次运行的原始指标
- `params.json`：随机种子与各实验规模

SVG 图可直接用浏览器打开，横纵轴与单位已在图中标明。四种策略使用相同事件序列和固定种子 42。
