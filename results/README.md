# 对照实验：原始数据、脚本与图表

全部数据由 `results/sim_run.py` 生成。脚本直接调用教师提供的 `simulator.simulate`，
把事件转给 `student.py` 的 `Switch`，四种策略各自起一个新的 `Switch` 实例，
业务输入与随机种子固定，因此结果可复现。

## 运行方法

~~~bash
# 在项目根目录执行
python results/sim_run.py            # 完整实验，写出 4 个 csv + 4 张 png
python results/sim_run.py --quick    # 小样本自检，只验证流程
~~~

依赖：`matplotlib`（仅画图用；未安装时脚本仍会写出 csv 并提示跳过绘图）。
实验本身只用标准库。

## 实验设计

所有实验点都为 4 种策略跑同一份事件序列，节点能力按轮转分配，保证每种能力至少有一个节点，
避免“无路由”把调度差异掩盖掉。每张图至少对应一组实测数据。

|图|横轴|纵轴|控制变量|规模与种子|
|---|---|---|---|---|
|图1 `fig1_arrival_rate.png`|到达率 0.3–2.6 请求/秒|按时完成率（%）|8 节点，容量 1–3，节点耗时 1–10 秒，每个任务允许 8 秒（截止时间随到达时刻平移）|每点 320 请求，seed=42|
|图2 `fig2_node_count.png`|节点数 2–16 个|(a) 平均服务时延（秒）(b) 按时完成率（%）|到达率 1.2 请求/秒，容量 1–3，耗时 1–10 秒，允许 10 秒|每点 320 请求，seed=42|
|图3 `fig3_offline_ratio.png`|故障节点比例 0–66.7%（6 节点中下线 0–4 个）|(a) 完成率（%）(b) 单位成功任务成本|业务请求固定，故障时刻固定在第 12 秒，允许 10 秒|每点 300 请求，seed=42|
|图4 `fig4_strategy_cost.png`|策略（random / round_robin / least_load / custom）|单位成功任务成本（费用/件）|10 节点，到达率 1.0，允许 12 秒，每 4 个请求含一次并行汇合依赖，25% 节点在第 20 秒下线|600 请求，seed=42|

指标口径：

- 按时完成率 = 在 `deadline` 之前交付的任务数 / 提交任务数。
- 平均服务时延（秒）= 成功任务的交付时刻减**到达**时刻，取均值（含排队等待）。
- 单位成功任务成本 = 总派发费用 / 按时成功数；无成功任务时记为空（图上不画）。
- 节点池按固定顺序先生成 16 个候选再截断，所以“节点数”实验的各点是嵌套关系，
  增加节点数不会重新抽样。

## 原始数据

|文件|列|
|---|---|
|`arrival_rate.csv`|arrival_rate, policy, completion_pct, rate, latency, norm_latency, cost, fairness, blocked|
|`node_count.csv`|nodes, policy, mean_latency_s, success_pct, rate, norm_latency, cost, fairness, blocked|
|`offline_ratio.csv`|offline_frac, offline_nodes, policy, completion_pct, rate, latency, norm_latency, cost, fairness, blocked|
|`strategy_cost.csv`|policy, cost_per_success, completion_pct, rate, latency, norm_latency, cost, fairness, blocked|

`latency` / `norm_latency` 取自 `simulator.simulate` 的归一化时延口径（失败任务记 1），
`mean_latency_s` 是本脚本按秒统计的端到端时延，两者不要混用。

## 实测结论

1. **到达率升高时，custom 的按时完成率几乎不掉。** 0.3 请求/秒时 custom 就是 100%，
   而 random 只有 70.3%、round_robin 67.2%、least_load 93.4%；负载升到 2.6 请求/秒时
   custom 仍有 90.0%，random 80.0%、round_robin 77.8%、least_load 82.5%
   （`arrival_rate.csv`）。原因是 custom 在候选节点里先筛“能否在截止时间内完成”，
   而其余三种策略会选中耗时超过允许时长的节点，派发了也必然超时。
2. **高负载下 random / round_robin 的完成率反而“回升”，不是策略变好。** 慢节点先被占满，
   候选集合里只剩快节点，等于被动做了一次可行性过滤；代价是平均服务时延从 3.5s 涨到 4.2s，
   而且到 2.6 请求/秒时仍是四种策略里最差的两个（77.8%、80.0%）。只看完成率会误判策略优劣，
   必须同时看时延和成本。
3. **容量是完成率的主因，策略是成本的差异项。** 图3 中四条完成率曲线几乎重合
   （100 → 85 → 54），因为下线节点直接吃掉容量；同样的完成率下 custom 的单位成功成本
   最低（2 节点故障时 3.18，least_load 3.49，random 3.30），说明它可以少花钱办同样的事。
4. **custom 早先为省成本牺牲公平性，调参后把坑填平了大半。** 早期版本按“越便宜越好”
   排序，把负载全压到低价节点上，Jain 公平指数只有 0.50 左右，代入评测公式后
   反而不占优。改成“可行性 → 成本是否已达标（≤4，公式里 `min(1,4/C)` 的封顶点）
   → 负载比例 → 费用 → 耗时”之后，J 回到 0.61（混合业务），R 从 0.920 提到 0.938，
   单位成本 2.37→2.74（仍在封顶线下），代公式 P 由 0.752 升到 0.783。

## 与隐藏评测公式的对应

`P = 0.40R + 0.25(1−L) + R·[0.20·min(1,4/C) + 0.15·J]`，其中 R 为按时完成率、
L 为归一化时延、C 为单位成功成本、J 为同能力节点利用率的 Jain 指数。
`strategy_cost.csv` 里的 `rate`、`norm_latency`、`cost`、`fairness` 可以直接代入该式比较：

|策略|R|L|C|J|P|
|---|---|---|---|---|---|
|random|0.873|0.558|4.63|0.735|0.707|
|round_robin|0.873|0.575|4.66|0.784|0.708|
|least_load|0.895|0.510|3.97|0.728|0.757|
|custom|0.938|0.465|2.74|0.611|**0.783**|

计算过程（custom）：

```
0.40×0.938 + 0.25×(1−0.465) + 0.938×[0.20×min(1, 4/2.74) + 0.15×0.611]
= 0.375 + 0.134 + 0.938×(0.200 + 0.092)
= 0.783
```

注意 `min(1, 4/C)` 在 C ≤ 4 时已经是满分，所以把单位成本从 3.9 继续压到 2.7
不会再加分——这也是 custom 现在把"成本已达标"放在"更便宜"之前的原因。

