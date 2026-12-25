# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|核对协议字段、事件动作与基准行为|已克隆仓库并切到 `my-switch`|`PROTOCOL.md`、`public_cases.py`、`baselines.py`|`python demo.py --baseline --trace`|已完成|
|编写系统规格与开发计划并提交|完成协议核对|`docs/SPEC.md`、`docs/PLAN.md`|`git add docs/SPEC.md docs/PLAN.md && git commit -m "说明交换协议与验收条件"`|已完成|
|跑通初始公开测试框架|规格与计划已提交|`student.py`、`run_public_tests.py`|`python run_public_tests.py`|已完成|
|实现节点注册、能力查询、指定节点派发与唯一交付|完成协议核对|`student.py`|`python run_public_tests.py`|已完成|
|实现 `Switch.snapshot()` 快照接口|基础注册与派发逻辑完成|`student.py`|`python run_public_tests.py`|已完成|
|实现等待队列与空位释放后调度|完成基础派发与快照|`student.py`|`python run_public_tests.py`|已完成|
|实现节点下线改派、旧回执忽略与重试计费|完成队列与调度|`student.py`|`python run_public_tests.py`|已完成|
|实现重复请求去重、取消释放及动作顺序|完成基础任务状态管理|`student.py`|`python run_public_tests.py`|已完成|
|实现依赖、并行分支与汇合任务控制|完成基础状态机|`student.py`|`python run_public_tests.py`|已完成|
|实现同刻事件顺序：到期→完成→其他输入|完成状态机与截止时间判断|`student.py`|`python run_public_tests.py`|已完成|
|实现前端操作台：拓扑、路径、负载、队列、结果、上下线与请求|`Switch.snapshot()` 与事件日志可用|`frontend/`|按前端启动命令本地运行并核对真实快照|已完成|
|编写至少3个自拟测试并保留2个先失败后通过记录|核心状态机基本完成|`student_tests/`|运行自拟测试并保存真实记录|已完成|
|实现 `static`、`random`(seed=42)、`round_robin`、`least_load`、`custom` 策略|公开测试核心逻辑通过|`student.py`|`python demo.py --group 1 --size 20 --seed 42 --trace`|已完成|
|完成 `custom` 策略伪代码、复杂度与反例说明|完成五种策略实现|`docs/SPEC.md` 或报告|人工核对文档与代码一致|已完成|
|编写对照实验脚本并采集原始数据|完成策略实现|`results/`|运行复现脚本并检查原始数据与种子|已完成|
|生成四张对照图：到达率-完成率、节点数-时延、故障率-完成率、策略-单位成本|原始数据采集完成|`results/`|检查图表坐标轴、单位、图例及趋势解释|已完成|
|整理 AI 协作与验收记录|各阶段开发与测试记录留存|`docs/AI_LOG.md`、`docs/ACCEPTANCE.md`|核对命令、证据路径与提交编号|已完成|
|完成学校模板 Word 报告|实验数据、图表与架构说明齐全|`report/REPORT.docx`|按模板核对封面、承诺书、正文与图表|已完成|
|最终公开测试与 PR 提交|全部文件与报告完成|仓库根目录|`python run_public_tests.py` 后按要求提交 PR|已完成|