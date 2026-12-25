# 对照实验与复现

在根目录使用 Python 3.12。核心、操作台、场景与核算只需标准库，绘图另需 Matplotlib 和中文字体（如微软雅黑）。绘图环境在本机使用 Matplotlib 3.11.2。

```text
python results/experiment.py
python results/audit.py
python results/scenarios.py
python frontend/console.py --demo
python -m pip install matplotlib==3.11.2
python results/figures.py
```

- experiment.py 用原版 simulator.simulate 运行 23 个实验点 × 4 个策略。每组重置 Switch，随机策略固定 42。summary.csv 每行代表一次运行。raw.jsonl.gz 每行 JSON 含 summary 和 trace，trace 中每项是 [事件, 动作列表]。用 gzip.open(path, "rt", encoding="utf8") 可流式读取。
- audit.py 不加载学生核心或仿真器，按事件复核请求输入一致性、回执归属、唯一终态、成功率、时延、费用与重派。成功任务 mean_s 为交付减到达，单位秒。latency 为全量归一化时延，超时等记 1。cost 为 bill/success，无成功则空白。rate 为 0 到 1 之间的按时完成率。starts 包含改派。时间均为仿真秒。
- 每个实验点 480 个请求，无依赖和指定目标。以种子 42 顺序抽取四种能力之一和 8 至 35 秒的整数时限。第 i 个请求到达于 i/λ，deadline 同步平移。节点按四种能力循环，每个容量为 2，每层四个节点使用同一组耗时与费用，详见 workload 内 pairs。
- 固定条件是每秒 6 个请求、20 个节点、无故障。rate 只改到达率，nodes 从同一有序节点表截取前缀，offline 在第 24 秒按独立种子 42 打乱的 ID 前缀依次下线，不恢复。cost 采用固定条件。四图同名，paths.png 读取 student_tests/evidence/paths.jsonl 的 normal 与 failover 路径。
- scenarios.py 单独使用原始 Channel、worker、scenario 和 simulate，取公开默认规模，种子 42 至 51，得到 scenarios.csv。每组的 10 次结果按算术平均汇总，不代表教师隐藏成绩。性能计时随主机变化。
