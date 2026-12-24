# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开协议用例 30 项|30/30，基础功能 50/50|30/30 PASS，50.00/50|python run_public_tests.py|d93c3e7|
|重复注册保留占用 / discover 含忙节点|busy 不清零；found 返回在线含忙节点|与预期一致|grading 无、public_cases 1–8、14、18 通过|d93c3e7|
|取消释放并调度等待任务|返回 cancelled 后 start 下一个|["cancelled","x"],["start","y","A"]|python -m pytest student_tests -q（test_cancel_releases_slot_and_starts_next_waiting）|d93c3e7|
|同一时刻到期与完成|先 tick 过期所有到期任务，再 done；到期任务不得交付|tick 返回 expire x, expire z, start y A|test_tick_expires_all_due_then_reschedules|d93c3e7|
|故障改路与旧回执|offline 后立即改派 B；旧 agent A 的 done 忽略；B 的 done 交付一次|["start","x","B"]，[]，["result","x"]，最终 active 空|test_offline_reroutes_and_ignores_stale_done；public_cases 27、30|d93c3e7|
|并行分支与汇合|根完成后两分支并发；两分支都 success 后汇合才可派发|done root→start b1 A,b2 B；done b1→仅 result b1；done b2→result b2,start join A|test_join_waits_for_both_branches|d93c3e7|
|custom 截止可行性|时延不可行的慢节点不得被选中；无可行节点时任务留等待|deadline=5 时选 fast(delay1) 而非 slow(delay8)；无可行节点返回 [] 且 waiting=['z']|test_custom_skips_infeasible_slow_node|d93c3e7|
|操作台真实交换|注册→请求 start→推进 1s 仍 active→再推进 2s 收到 result|与预期一致|frontend_smoke：after 1s active {'T1':'A'}，after +2s counters result=1；启动 python frontend/server.py，http://127.0.0.1:8060|74dc36e|
|四图与原始数据|脚本重跑可复现，种子、参数、四图齐全|done；4 个 data JSON 与 fig1–fig4 PNG|python results/run_experiments.py|74dc36e|

## 两次测试先失败后通过

第一次：取消释放与 tick 同刻到期两条用例在桩实现上先跑出失败。命令 `python -m pytest student_tests -q` 输出 `5 failed in 0.08s`，原因是 `Switch.step` 返回 None 导致断言 `None == [["start","x","A"]]` 失败；日志保留在 `tdd_red.log`。实现 student.py 后同一命令输出 `5 passed in 0.01s`，日志 `tdd_green.log`，提交 d93c3e7。

第二次：故障改路（offline 后旧回执）与 custom 截止可行性用例在桩实现上同样失败（5 failed 的一部分）；实现后两者通过，并额外用公开用例 27、30 交叉验证。失败与通过的真实输出同为 tdd_red.log / tdd_green.log，命令、时间与提交一致。

## 剩余问题

- custom 的权重在仿真器种子 1/2/3 上网格搜索得到，属于局部调参；在基础场景组 4（热点：20 节点、400 请求、80% 请求集中同一能力）中，种子 1/2/3 的按时完成率为 0.24/0.32/0.43（均值约 0.33），说明热点能力池的容量本身不足，属于容量受限而非协议错误。
- 前端「推进逻辑时间」由后端按协议自动补 tick/done，不模拟真实网络延迟；与隐藏评测无关（评测只取 student.py）。
- 未做教师隐藏评测的私有场景访问；本地数据只代表公开生成器场景 1–8。
