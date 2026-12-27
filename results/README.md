# 实验脚本、原始数据与图

全部报告数值来自最终 `student.py` 的实际运行。复现环境为 Windows 11、Python 3.12.14；核心只用标准库。原始数据采集只用教师提供的 `channel.py`、`worker.py`、`simulator.py`、`public_cases.py` 和标准库。画图另需 Matplotlib（本机用系统 `python` 的 3.11.2 绘制；Bundled 3.12没有安装 Matplotlib，因此采集与绘图分成两步）。

## 复现

在项目根目录（含 `student.py`）执行：

```bash
python results/experiment.py          # 152次独立 Channel 子进程仿真，约39秒
python results/plot_results.py        # 只读 results/data，重画四张 PNG
python results/counterexample.py      # 重跑自定义策略的DAG反例，约4次仿真
```

`experiment.py` 每次实验点都新建 `RecordingChannel`→教师 `Channel`→`worker.py`→独立 `Switch`；`simulate()` 返回的 `rate、latency、cost、fairness、blocked、throughput、utilization` 原样存入 CSV。成功率 `rate` 是按时成功数/请求数；`latency` 是公开定义的归一化时延均值（越大越差），不是成功任务原始耗时。另由实际 `result` 动作时刻减实际 `request` 到达时刻，对成功任务取算术均值，保存为 `service_latency_mean_s`。`p_score` 用`SCORING.md`的公开综合公式由原值计算，并未替代模拟器原指标。`cost` 在无成功任务时为 `null`，CSV留空，绘图脚本按约定显示“无可用数据”。

课程仓库在2026-12-25更新了隐藏评测相对分规则：单组得分`1.5+1.5P+0.75Q`，其中`Q=min(1,max(0,0.5+5(P−B)))`，`B`为同组教师三基准的平均`P`。`P`的公式未变。`Q`是相对量，不能从单个运行行独立算出；本目录原始CSV只记录每行可独立核验的实测指标与`P`，不再生成旧版的绝对参考分，也不声称取得任何隐藏分。

## 四个主实验

|图|原始 CSV|点×策略|变量与不变量|
|---|---|---|---|
|图1 到达率→按时完成率|`data/arrival_rate_raw.csv`|11×4|教师 `scenario(1,42,400)`；仅将每个请求时间除以倍率1,2,4,6,8,12,16,24,32,40,48，截止时刻平移保持原允许时长；节点及注册不变。实测到达率=(n−1)/(末−首)请求/秒。|
|图2 节点数→成功任务平均服务时延|`data/node_count_raw.csv`|9×4|固定同一批600个请求（种子42；5种能力均匀、到达率参数2.4、窗口25～60秒）。节点同构，均支持5种能力、容量2、时延5秒、费用4；仅节点数取2,3,4,5,6,8,10,12,16。同时保存成功率`rate`。|
|图3 故障比例→按时完成率|`data/fault_fraction_raw.csv`|9×4|教师 `scenario(6,42,500)` 的初始20节点、500请求；到达时刻压缩4倍形成压力，窗口不变。固定故障时刻15秒，按种子7的固定随机顺序令前k个节点永久离线，k=0,2,…,16即0%～80%。本曲线不注入恢复。|
|图4 策略→单位成功成本|`data/strategy_cost_raw.csv`|4策略|教师 `scenario(8,42,600)` 原样，40节点、600请求。成本为总派发费用/按时成功数，失败与重试照计。另参考成本值4来自评分公式，不是成功阈值。|

原始列说明：`mode`策略；`requests`请求数；`successes`成功数；`service_latency_mean_s`成功任务实际耗时均值（秒）；`cost`单位成功任务成本；`fairness`Jain公平指数；`blocked`主动拒绝请求比例；其余为模拟器原值。`data/experiment_metadata.json`记录运行时间、Python/平台、最终`student.py`的SHA-256（`eb12ad71…`）、种子、参数、测量口径与行数。

## 补充核对

- `data/official_groups_raw.csv`：教师 `scenario(g,42,默认规模)`，g=1..8、规模100/2000/400/400/500/300/400/600的原始指标，四策略共32次。它只用于补充核对，不替代四张主图；其中H8各项与图4一致。
- `data/counterexample_raw.csv` 与 `counterexample_traces.json`：自定义策略的实测反例。三节点分别为 A0（容量1、时延1秒、费用10）、A1（容量1、时延3秒、费用5）、A2（容量3、时延8秒、费用1）；一个窗口40秒的根任务及两个依赖根、截止6秒的分支。custom把根给A2，t=8才完成，两分支已在t=6超时，R=1/3、P=0.283333；least_load/round_robin把根给A0，随后在t=2与t=4交付两分支，R=1、P=0.756737。random在该种子下也选A2。原始动作见追踪文件。

## 图与内部调参

`figures/fig1_arrival_rate.png`、`fig2_node_count_latency.png`、`fig3_fault_fraction.png`、`fig4_unit_cost.png`为300 dpi、白底。图1纵轴从82%起以看清高负载差异，低负载四策略均为100%；图2纵轴0起，节点数≥6时四策略点重合，图上只露出最上层线条；原始数值以CSV为准。绘制顺序、标记与配色均在`plot_results.py`。

开发中曾用不随报告提交的内部脚本比较多个公平权重和成本权重，在教师八类基础场景多种子与自设异构快慢/贵贱、突发、故障回归、并行汇合等压力场景上筛选，最终固定`latency_weight=0.25, cost_weight=0.60, cost_floor=4.0, fair_weight=2.50`并冻结核心。报告只引用最终代码由`experiment.py`重新产生的正式结果；自设压力场景不是教师隐藏用例，不能外推为隐藏得分。公开题面与原始数据、图表、最终代码保持同一版本关系。
