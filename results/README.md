# 结果

可复现脚本、原始数据与四张性能图。交换机与实验脚本只依赖标准库；绘图脚本另需 matplotlib。

## 复现命令（在项目根目录，Python 3.12）

~~~bash
python run_public_tests.py                               # 公开用例 30/30
python demo.py --group 8 --size 600 --seed 42            # 四种策略在 H8 上的指标
python results/evaluate.py --json results/data/evaluate_10seeds.json
python results/compare_versions.py                      # 对比原版 cd2af9d 与当前实现，需 Git 历史
python results/run_experiments.py                        # 四个对照实验，写入 results/data/exp1–4.csv
python results/plot_figures.py                           # 读取 CSV 绘制 results/figures/ 下的四张图
~~~

## 文件

| 文件 | 内容 |
|---|---|
| `evaluate.py` | 进程内评测：把事件直接送给 `student.Switch`，调用原版 `simulator.simulate`，按 SCORING.md 计算 P 与得分 |
| `compare_versions.py`、`data/comparison.csv` | 同一事件序列下交替测试原版和新版 custom，默认种子 42 和 1–9，复测 101–110 |
| `run_experiments.py` | 四个对照实验，固定业务输入与随机种子，四种策略各跑一遍 |
| `plot_figures.py` | 读取原始数据绘制四张图 |
| `data/params.json` | 种子 (42–46)、策略、到达率缩放、节点数、故障数等参数 |
| `data/evaluate_10seeds.json`、`data/evaluate_10seeds.txt` | 每类 10 个种子，五种策略共 400 组数据及终端输出 |
| `data/exp1.csv` | 到达率 – 按时完成率（H1 业务 200 请求，到达时间缩放 0.5–16 倍，允许时长不变） |
| `data/exp2.csv` | 节点数 – 平均服务时延（2–20 个节点，业务固定；含未归一化时延与成功率） |
| `data/exp3.csv` | 故障节点比例 – 完成率（第 30 秒让 0–8 个节点下线并保持离线） |
| `data/exp4.csv` | 8 类默认场景 × 5 个种子下四种策略的 R、L、C、J、P、得分、总费用等 |
| `figures/fig1_arrival_rate_vs_on_time.png` | 图 1 |
| `figures/fig2_nodes_vs_latency.png` | 图 2 |
| `figures/fig3_failure_ratio_vs_completion.png` | 图 3 |
| `figures/fig4_cost_per_success.png` | 图 4 |

## 实测结果

默认 80 组以每类 10 个种子的未舍入得分均值相加，最高 30 分。原版 custom 得到 26.46 分，本版 26.61 分，最佳单一基准 random 为 25.28 分。本机进程内调用 `simulate` 的累计耗时由 7.62 秒降至 2.80 秒，不计场景构造和文件输出。复测组原版与本版分别为 26.52、26.67 分。运行时间受机器负载影响，评分依据见 `SCORING.md`。

下表采用种子 42–46，和默认组的取样不同。

| 实验 | 结果与限制 |
|---|---|
| 到达率 | 每组从仿真时刻 0 到最后一次到达计算请求数除以时长，再按缩放倍数取均值。2.37 和 4.74 请求/秒时，custom 的按时完成率分别为 99.6%、97.0%。最高到达率下三种基准为 91.9%–92.2%。 |
| 节点数 | 2 个节点只覆盖 2 种能力，成功率为 40.1%，成功任务平均耗时 2.59 秒。20 个节点下四种策略成功率均为 100%，custom 用时 6.01 秒，least_load 用时 4.83 秒。 |
| 节点故障 | 第 30 秒下线 20%、40%、60%、80% 的节点，custom 完成率依次为 99.6%、99.4%、80.1%、43.1%。下线顺序固定，部分能力可能失去全部节点。 |
| 单位成功成本 | 先按每组总派发费用除以成功数，再对 40 组取均值。random 为 5.66、round_robin 为 5.63、least_load 为 5.59、custom 为 4.92。 |
