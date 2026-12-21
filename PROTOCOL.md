# AgentSwitch 事件与动作协议

每组场景从新的 Switch 实例开始。实现 student.py 中的 step(event) 和 snapshot()。允许把辅助类写在同一文件，并导入教师提供的 baselines.py。Python 3.12 标准库，标准输出留给协议。一次响应限 64 KiB，4 秒。时间单位为仿真秒。一次调度返回一个动作列表，空列表表示没有动作。

## 输入

所有业务事件含 type、time、mode。mode 为 static、random、round_robin、least_load、custom。隐藏场景使用 custom。reset 与 snapshot 由 worker.py 转接。

|type|附加字段和语义|
|---|---|
|register|agent 含 id、skills 列表、capacity、delay、cost。重复注册更新能力并保留占用。|
|offline|id 为节点编号。移除节点，原执行中任务回到等待队列，允许立即改路。已发起的计算仍计费。|
|discover|skill、target。按能力和可选目标查询在线节点，包括忙节点。|
|request|task 含唯一 id、skill、绝对截止时间 deadline、前驱编号列表 deps、指定节点 target 或 null。重复编号忽略。|
|done|id 为任务编号，agent 为执行节点。仅接受当前匹配的执行回执。|
|cancel|id 为任务编号。撤销尚未结束的任务，释放资源。|
|tick|检查所有到期任务。仿真器可附带触发时钟的任务 id。|

示例输入

~~~json
{"type":"request","time":2,"mode":"custom","task":{"id":"T1","skill":"math","deadline":15,"deps":[],"target":null}}
~~~

示例响应为 `[["start","T1","A"]]`。一次事件可以触发多个动作，先返回终态动作，再调度已就绪的等待任务。

|动作|含义|
|---|---|
|["found",["A","B"]]|按 ID 升序返回匹配列表，无匹配返回空列表|
|["start","T1","A"]|在 A 上占用一个并发位并开始执行|
|["result","T1"]|对应 done 回执，成功交付并释放资源|
|["expire","T1"]|到达截止时间，释放占用|
|["reject","T1"]|拒绝尚未执行的任务|
|["cancelled","T1"]|确认取消|

snapshot() 返回示例 `{"online":["A","B"],"waiting":["T2"],"active":{"T1":"A"}}`。节点升序，等待队列按入队顺序。公开场景采用先到先服务，跳过前驱未完成的任务。无匹配立即拒绝，满载排队。static 取可用节点中 ID 最小者，least_load 按已用容量比例最小再按 ID，轮询游标从 0 开始，每次成功派发递增。可调用 baselines.choose，random 使用固定随机种子 42。custom 自行设计。

每次 start 立即支付 cost，完成时刻为当前时间加 delay。必须在 deadline 之前交付，同一时刻依次处理超时、完成、其他输入，同类按入队次序。节点中断后旧回执失效。只有所有前驱成功后才能派发子任务。仿真器按子任务统计。协作场景采用一个根任务、两个并行分支、一个汇合任务。对单个任务最多交付一次。

完整例子见 public_cases.py。演示界面应使用同一 Switch 实例，通过 snapshot 和事件日志展示节点、路由、队列、故障与性能。
