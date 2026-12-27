# 系统规格

## 用户需求与场景
请求方（一个 AI Agent 或操作台）只声明任务所需的能力，不指定由谁执行；AgentSwitch 作为应用层交换机，依据节点能力、并发容量与截止时间选择执行节点，追踪执行过程，把结果唯一地交回请求方。典型场景：两个数学节点 A、B，A 快而贵、B 慢而便宜，任务带绝对截止时间，交换机需要在"等待快节点"与"立即交给慢节点"之间决策；若节点中途下线，由其余节点接手；故障改路产生的重复派发都要计入费用。

## 交换对象与状态转换
交换对象是任务（task），字段为 id、skill、deadline、deps（前驱）、target。任务状态由事件序列驱动：register 建立/更新节点能力表；request 进入等待队列（无匹配立即拒绝，满载排队，前驱未完成则跳过）；start 占用执行节点一个并发位并开始执行；done 回执到达时交付一次并释放；offline 使该节点上执行中的任务退回等待队列并允许改路；cancel 释放资源；tick 到期未交付则过期释放。每个任务至多交付一次，旧回执（已下线节点的回执）忽略。

## 资源约束
每个节点有 capacity 个并发位，同一时刻活动任务数不得超过 capacity；节点按 delay 模拟执行耗时、按 cost 计费，每次 start 立即计费。实现只用 Python 3.12 标准库与教师提供的 baselines.py；标准输出只用于协议消息，调试信息写入 stderr；单次响应限 64 KiB、4 秒，禁网、1 CPU、192 MiB 内存。

## 模块接口
student.py 实现 Switch 类，两个入口：step(event) 接收单个事件返回动作列表（无动作返回 []）；snapshot() 返回 {"online": 节点 ID 升序, "waiting": 任务 ID 入队顺序, "active": 任务→节点}。事件与动作字段见 PROTOCOL.md，动作有 found、start、result、expire、reject、cancelled。五个调度策略 static、random、round_robin、least_load、custom 由事件中的 mode 字段指定，custom 为自行设计的截止时间感知、成本优先策略。

## 可验证的验收条件
1. 运行 `python run_public_tests.py` 得 30/30，基础功能 50/50；2. `python student_tests/test_cases.py` 三个自拟场景全部 PASS；3. `python demo.py --group 8 --size 600 --seed 42` 四种模式无协议错误；4. `python results/run_experiments.py` 生成 experiment_data.json 与四张图（到达率-完成率、节点数-时延、故障比例-完成率、策略-成本），数据可复现；5. `python frontend/console.py` 可交互注册、下线、请求、回执、取消并查看快照。
