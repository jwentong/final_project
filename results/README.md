# 对照实验

在项目根目录用 Python 3.12 执行。前三个命令依次生成原始记录、复核记录和安装绘图依赖。已有四图可直接查看，交换核心与数据仿真无需第三方包。

~~~text
python results/experiment.py
python results/check.py
python -m pip install matplotlib==3.11.2
python results/plot.py
~~~

绘图需微软雅黑、黑体或 Noto Sans CJK SC 等中文字体。输入和输出固定覆盖本目录同名文件。复算时不要用 -O。

- inputs.jsonl 每行一个实验点的完整输入。种子 42 生成节点，43 生成请求，44 生成故障序列。每次新建 Switch，random 的独立种子为 42。四策略逐点复用同一输入，仿真器原版 simulate 负责时序、合法性检查、费用和指标。
- 每点 600 个请求，首个在 0 秒。将 599 个指数间隔的累计时间线性缩放至 600/到达率 秒，保留 6 位小数；截止时间等于到达加原有允许时长（12 至 40 秒）。能力在 s0 至 s3 均匀抽取。节点按编号循环分配四种能力，每节点容量 1 至 3，服务时间 2 至 10 秒，费用 1 至 9，均为整数均匀抽取。
- rate.png 固定 20 节点无故障，2 至 12 请求/秒；nodes.png 固定每秒 6 请求，取同一节点池前 8 至 28 个；failure.png 固定 20 节点和每秒 6 请求，在第 30 秒下线 0 至 12 个节点，此后不恢复。cost.png 取 failure-60，分开列出成功任务最后一次费用和其他全部派发费用。19 个实验点中三条序列都包含同一基准配置，不作独立重复样本。
- tasks.csv 每行一个任务。point 为组名，arrival 与 end 为仿真秒，outcome 为终态，starts 按顺序记录节点@派发秒，paid 为所有尝试费用。summary.csv 记录策略、参数、成功数、费用总额、成功平均时延 mean_seconds（秒）与仿真器返回值。rate 为比例，latency 为全请求归一化时延，cost 为每成功项费用，fairness 为 Jain 指数，blocked 为拒绝率，throughput 为每秒成功数，utilization 为容量时间利用率。无成功时成本和平均时延留空。
- check.py 不导入 student 或 simulator，从逐条输入和派发路径核对收费、成功完成时刻、截止、完成率和成功时延。公开生成器八组的另一次检查见 docs/evidence/groups.txt，采用公开种子，不能代表隐藏评分。

## 课堂问题和追加复核

- peak_queue 为每次事件处理后等待任务数的最大值，包含暂时没有可行节点的任务。报告用峰值 20 作描述性阈值，课程没有设定此阈值。
- retried 为发生两次或以上派发的任务数，rescued 为其中按时成功的任务数。useful_paid 汇总成功任务最后一次派发的费用，lost_paid 为总派发费用减去 useful_paid。check.py 从任务路径和原始节点价格重新计算这四列。
- python results/compare.py 用公开 scenario 的默认规模做配对验证。每类 10 个种子，开发集 42 至 51，验证集 20261 至 20270。comparison.csv 保留两版合计 320 条场景结果。旧策略复用现有状态机，覆写排序为 7083da8 的公式。该脚本在同一进程直接调用原版 simulate，八组单种子的另一次测试通过原版 Channel 运行。两者均未接触隐藏输入。
- python results/paths.py 用两个新实例重放故障和正常路径，写出 paths.json。python results/diagrams.py 读取此文件，生成 normal.png、recovery.png 及 architecture.png。需要和 plot.py 相同的绘图环境。
