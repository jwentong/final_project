# AI 协作记录

工具：DeepSeek Harness（DeepSeek 模型），用于协议梳理、代码建议、测试设计与文字整理。所有关键逻辑均经人工逐项核对。

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|请阅读 PROTOCOL.md 与 public_cases.py，说明 Switch 应维护哪些状态、step 各事件返回什么动作。|维护 nodes/waiting/active/completed/submitted；事件先返回终态动作再调度等待任务。|采纳，与 30 个公开用例逐条吻合。|`python run_public_tests.py` 30/30|见 PR head SHA|
|offline 时执行中任务如何处理？|把该节点上的活动任务退回等待队列并立即 `_reschedule` 改路。|采纳，对应"故障改路"与"过期回执"用例。|用例 27、30 通过|见 PR head SHA|
|custom 策略如何按评分公式 P=0.40R+0.25(1-L)+R[0.20min(1,4/C)+0.15J] 设计？|先筛"能在截止前完成"的节点再取成本最低，否则取延迟最短；负载比作公平性平局判据。|采纳；但拒绝"纯成本最低"的第一版——极端高负载下会集中到便宜节点、公平性与完成率下降。|`python demo.py --group 8 --size 600 --seed 42`，custom 成本显著低于基准|见 PR head SHA|
|节点重复注册时是否保留占用？|保留 busy，只更新 skills/capacity/delay/cost。|采纳，符合"重复注册更新能力并保留占用"。|用例 2、8 通过|见 PR head SHA|
|如何保证"同一任务最多交付一次"与"旧回执忽略"？|done 仅当 active[id]==agent 才 result；offline 后该节点的回执自然失配。|采纳。|用例 30 通过|见 PR head SHA|
