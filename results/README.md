# 可复现实验与原始证据

核心与仿真只需要 Python 3.12 标准库。绘图额外安装 `python -m pip install matplotlib`。

- `python results/run_experiments.py`：默认 seeds=42,43,44，每次 360 请求，四组共 45 个完全相同的输入，各运行五策略，共 225 次。保存 raw.csv、summary.csv、experiments.json、inputs/、每次成功服务时延列表及四张 PNG/SVG。
- `python results/compare_strategies.py --split validation`：冻结核心后在 seeds=101,202,303 上比较 8 类原版公开生成场景，共 120 次。validation.json 包含 P、R、L、C、J 和实际时延。
- `python results/tune_custom.py`：只在开发种子上重现八点公平权重比较，共 192 次。custom_tuning.json 是选参证据。development.json 和 fairness_sensitivity*.json 保存最初分批运行的原始记录；development 中 custom 是初始 0.03 权重，最终权重为 6.4，最终结果以 validation 为准。
- `python results/capture_acceptance.py`：阶段一快照、正常和故障路径的逐事件验收。
- `python results/verify_runtime.py`：Linux 下原版 worker/Channel 的单 CPU、192 MiB 地址空间限制验证；Windows 跳过此项。

四图的点为三种子算术均值，误差棒为样本标准差，不作显著性结论。到达率实验按同一单位指数到达间隔除以目标到达率，平移每个任务 deadline，保持允许时长不变。节点实验固定同一任务输入，独立节点随机流保证少节点是多节点的前缀；能力有 math/code/text 三类。故障实验使用固定业务，20 节点，按同一随机排列的前缀取故障集合，在最后一个请求到达时间的 35% 处统一离线，固定比例为 0/25/50/75%，具体节点和时刻在原始输入中。

单位成本是全部 start 费用除以按时成功数，包括失败、超时及重试；无成功为 JSON null、图中 N/A。图中为逐种子单位成本的均值；summary.csv 另列 pooled_unit_cost 供核对合并费用/成功数的口径。延迟图只统计成功任务的交付减到达，同时给出成功率。教师评分使用全部请求的归一化 L，不能与条件平均秒数混用。

所有策略都调用原版 simulator.simulate；不修改教师验证逻辑。input_sha256 证明同一实验点各策略使用完全相同输入；student_sha256 标记受测代码。完整开发日志在 logs/，源版本见 code_version.json。此处所有场景都是本地公开规则生成，不含教师私有种子。
