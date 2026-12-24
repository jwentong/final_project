# 系统规格（SPEC）

## 1. 用户需求

在有限并发容量下，为 AI 智能体任务建立一台应用层交换机：按能力或节点 ID 寻找服务节点、转发任务、处理故障与取消，并用数据解释调度策略。

## 2. 交换对象与状态

任务经历以下状态：等待（waiting）、执行（running）、已交付（completed）、已拒绝（rejected）、已到期（expired）、已取消（cancelled）。交换机内部维护注册表 nodes、每节点已占并发 load、运行中任务 running、等待队列 waiting、已完成集合 completed 与已提交集合 submitted。

## 3. 事件与动作

输入事件：register、offline、discover、request、done、cancel、tick。输出动作：found、start、result、expire、reject、cancelled。一次事件先返回终态动作，再调度已就绪的等待任务。

## 4. 资源约束

节点容量为最大并发位数；每次 start 占用一个并发位并立即计费；任务必须在 deadline 之前交付；只有所有前驱成功后才能派发子任务；单任务最多交付一次。核心代码仅使用 Python 3.12 标准库与 baselines.py。

## 5. 模块接口

- `Switch.step(event) -> list[action]`：在线决策，返回动作列表，无动作返回 []。
- `Switch.snapshot() -> dict`：返回 `{"online": [...], "waiting": [...], "active": {...}}`。

## 6. 验收条件

- `python run_public_tests.py` 输出 30/30。
- `python student_tests/test_switch.py` 全部通过。
- `python results/experiments.py` 生成四张图与原始数据。
- 全规模仿真（8 类场景、多组种子）无协议错误。
