# 系统规格

## 用户需求与交换对象

本系统面向课程学生与教师：学生用本地模拟节点验证交换算法，教师用公开用例与仿真器评估正确性和调度质量。交换对象是任务请求（task），每个请求有唯一 id、能力 skill、绝对截止时间 deadline、前驱列表 deps 与可选指定节点 target。服务节点（agent）有 id、skills、capacity、delay、cost。交换机只依赖 Python 3.12 标准库和教师提供的 baselines.py，不访问网络、不读取评测文件、不硬编码答案。

## 状态与事件

Switch 维护：注册表（每个节点的能力、容量、delay、cost 与已占用并发位）、任务表（技能、截止时间、前驱、入队序号、状态 waiting/active/ended）、等待队列（按入队顺序）、活动映射 active（任务→执行节点）、已完成任务集合、round_robin 游标（初始 0）、固定种子 42 的随机数发生器。事件由 step(event) 逐个处理：register 更新或新增节点并保留占用；offline 移除节点并把其执行中的任务放回等待队列；discover 按能力与可选 target 返回在线节点（含忙节点）的升序列表；request 遇到重复 id 直接忽略，无匹配节点立即 reject；done 只接受与当前执行节点匹配的回执；cancel 撤销未结束任务；tick 使所有 deadline ≤ 当前时间的未结束任务过期。时间为仿真秒，同一时刻按仿真器入队顺序处理：超时优先级最高，其次完成，最后其他输入。

## 动作

动作列表元素均为 [动作名, 任务编号] 或 [动作名, 任务编号, 节点]：["found",["A","B"]] 表示查询结果；["start","T1","A"] 表示在 A 上占用一个并发位并开始执行；["result","T1"] 表示成功交付并释放；["expire","T1"] 表示到达截止时间释放占用；["reject","T1"] 表示无匹配节点时拒绝；["cancelled","T1"] 表示确认取消。没有动作时必须返回 [] 而不是 None。一次事件可返回多个动作：先返回终态动作（result/expire/cancel），再返回由空位触发的 ["start",...]。snapshot() 返回 {"online": [...], "waiting": [...], "active": {...}}，online 按 id 升序、waiting 按入队顺序、active 映射任务到节点。

## 资源与约束

节点容量 capacity 是该节点可同时执行的任务数，busy 达到 capacity 即满载；满载不再派发该节点但节点仍在 discover 结果中。每个 start 立即产生 cost，任务在 now+delay 完成，必须在 deadline 之前交付（now+delay < deadline）。同一任务最多交付一次，旧节点离线后其迟到回执必须忽略。前驱未完成的任务留在等待队列；所有前驱成功后子任务才可派发。节点中断后其任务回到等待队列，可立即改派给其他可用节点。策略由事件 mode 指定：static 选可用节点中 id 最小者；random 用种子 42 从可用节点中随机选；round_robin 从游标 0 开始，每成功派发一次游标递增；least_load 比较 busy/capacity 再按 id；custom 自行定义排序。标准输出只留给协议，调试信息写 sys.stderr。单次响应不超过 64 KiB，处理时间不超过 4 秒。

## 验收标准

（1）python run_public_tests.py 输出 30/30，完成度 50/50。（2）自拟测试至少三个，python -m pytest student_tests -q 全部通过，其中至少两个保留先失败后通过的真实记录。（3）自定义策略在仿真器 8 组基础场景中无协议错误，能按时完成尽可能多任务、单位成功成本低、负载均衡。（4）results 目录有可复现脚本、原始数据、固定种子与至少四张对照图：到达率—按时完成率、节点数—平均服务时延（附成功率）、故障节点比例—完成率、策略—单位成功任务成本。（5）docs 下 SPEC、PLAN、AI_LOG、ACCEPTANCE 完整；frontend 提供基于同一 Switch 快照与真实日志的操作台；report/REPORT.docx 基于学校模板完成并注明 PR 链接与提交版本。
