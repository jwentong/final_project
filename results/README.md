# 对照实验与复现

在仓库根目录依次执行。实验及复核仅需 Python 3.12 标准库，绘图另需 matplotlib（实测 3.11.2）和中文字体，如微软雅黑。核心交换机无绘图依赖。

```text
python student_tests/replay.py
python results/experiment.py
python results/verify.py
python results/plot.py
```

- experiment.py 使用原版 simulator.simulate，经 send 将当前输入交给新建的 Switch。runs.csv 含 228 次运行中各自的指标，events.jsonl.gz 每行对应一次运行，trace 为按时间排列的 [事件,动作列表]。groups.csv 另含教师公开生成器 8 组默认规模、种子 42 的 32 次运行。
- 每个对照点在种子 42、73、101 上分别生成相同的四策略输入。random 内部始终用 42。每次 480 项，按 12 项一批到达，能力均匀抽自 s0 至 s3，允许时长均匀取整数 10 至 26 秒，独立无前驱。每 12 台节点由四组能力各 3 台组成，容量均为 2，(耗时秒,费用点) 分别为 (2,8)、(5,4)、(8,2)。
- arrival.png 固定 24 台，批次 j 的到达时刻为 12j/r，r 取 3、4、6、8、12、16、24 请求/秒。截止时间等量平移。nodes.png 固定 12 请求/秒，节点数 12 至 60，步长 12，无故障。failure.png 固定 24 台、12 请求/秒，第 13 秒按同一种子洗牌序列的前 k 台下线至结束，k 从 0 到 18，步长 3。cost.png 使用该组 k=6 的同一批记录。sequence.png 从正常与故障回放绘制。
- summary.csv 每行合并三个种子，共 1440 项。requests、success、starts、retries 分别为请求数、成功数、派发数、重复派发数。bill 为所有派发的总费用点数。seconds 为成功任务从请求到交付的累计秒数。rate_pct、mean_s、unit_cost 分别为成功百分比、成功任务平均秒数和每成功项费用。无成功时后两列留空。runs.csv 的 rate 为小数，latency 为含失败惩罚的归一化值，cost 为单位成功成本。
- verify.py 独立读取压缩日志，检查四策略输入相同、时间缩放、每项允许时长不变、回执匹配、终态唯一、重试与费用以及三种子汇总。请保持 Python 默认断言开启。
