# 系统规格

## 用户需求与交换对象
AgentSwitch 接收节点注册、能力发现、任务请求、回执、取消、超时和故障事件，在能力匹配的在线节点间建立任务交换。任务是最小交换对象，节点并发位是话路资源。

## 状态与接口
Switch 保存在线节点、等待队列、执行中任务、已成功任务和轮询游标。step(event) 接收协议事件并返回动作列表，snapshot() 返回在线节点、等待任务和执行中任务。

状态转换包括注册或重复注册、下线与改路、无路由拒绝、满载排队、前驱等待、成功交付、超时释放、取消释放和重复请求忽略。

## 资源约束
节点 capacity 限制同时执行任务数；任务最多占用一个并发位；节点下线后执行中任务退回等待队列；只有全部前驱成功才能派发；到 deadline 前未交付时到期。

## 路由策略
static 选择 ID 最小且空闲的节点；least_load 按 busy/capacity 最小再按 ID 排序；round_robin 在候选表上循环；random 使用固定种子 42；custom 综合负载、耗时、成本和 ID。

## 验收条件
python run_public_tests.py 应通过 30/30；python -m unittest student_tests.test_switch -v 应通过三项自拟测试；demo 和 experiment 脚本应可重复执行且不产生非法调度。
