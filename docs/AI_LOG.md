# AI 协作记录（AI_LOG）

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|阅读 PRD、PROTOCOL 与公开用例，梳理事件/动作与状态机|把任务建模为 waiting/running/终态，`step()` 只依据当前事件做决策，不读取未来事件|采用；符合“按当前事件在线决策”的要求，禁止读取评测文件|30/30 公开用例通过|5e03aa9|
|实现排队与释放：满载任务进入等待队列，完成/取消/超时后调度|维护按到达序号排序的 waiting 列表，交给 baselines.choose 选节点|采用；与协议“先到先服务，跳过前驱未完成”一致|公开用例 18–21 通过|5e03aa9|
|超时与旧回执：同一时刻先到期再完成|用最小堆按 (deadline, seq) 保存到期时间，`step()` 开头统一 expire；done 只接受与当前 active 节点一致的 agent|采用；heap 避免每事件 O(任务数) 扫描，20 场景时间开销很小|公开用例 25、30 通过；G2 2000 请求 0.2 秒|5e03aa9|
|节点下线后任务改派|把 offline 节点上的 running 任务放回 waiting 并按到达序号重排；旧 done 因 active 不匹配被忽略|采用；保证不重复交付、仍计两次费用|公开用例 27、30，自拟 test_offline_requeue_and_stale_done 通过|5e03aa9|
|custom 策略设计|先试“延迟 + 成本 + 负载”加权，再用仿真对比 random/round_robin/least_load/custom|采纳多轮调参：加入 EDF 排序与截止期可行性过滤，最终采用公平项权重 16（按累计利用率偏差）|8 组 × 3 种子平均 P 从 0.749 提升到 0.773；H8 单组 P 0.883 vs least_load 0.774|5e03aa9|
|custom 公平性项最初用瞬时 (busy+1)/capacity|对比发现低容量节点长期闲置、J≈0.5；改为累计 usage/cap_time 的利用率偏差|原方案被否决，改为时间平均利用率|G1 J 从 0.706 升至 0.8+（随种子），P 提升约 0.01–0.02|5e03aa9|
|一次只改一个模块并做验证|先写 6 个 unittest（此时全部失败），再实现 student.py 使它们通过|采用 TDD；失败输出保存在 results/test_fail_before.txt，通过输出在 results/evidence/unit_tests_after.txt|6 个测试从 6 failed 变为 6 passed|5e03aa9|
|操作台|用终端 REPL，复用同一个 Switch 的 snapshot 与动作日志，支持 reg/off/on/req/done/cancel/adv/discover/show/trace/demo|采用；满足“终端或本地网页”与“同一实例”的要求|`python frontend/console.py --demo` 输出故障改路路径|5e03aa9|
|四组对照实验|写 results/experiment.py 生成 CSV 与四张 PNG；到达率用时间缩放并平移 deadline，节点数取同一组节点前缀，故障实验记录故障时刻与离线节点清单|采用；控制变量与报告图口径一致|exp1–exp4 数据与图已生成，图与讲义一致（H8 随机/least_load 均 561 成功，least_load 便宜约 0.45）|5e03aa9|
|报告撰写|按学校模板 report/REPORT.docx 撰写：原理比较、架构与协议（含成功/故障时序图）、算法（含伪代码、复杂度、反例）、对照实验、AI 协作|采用|report/REPORT.docx 已生成（13 页）|5e03aa9、8f17564|
|是否需要补充对 custom 不利的场景|在 400 个随机场景未找到反例后，改用低负载构造搜索，找到 20 节点、λ=0.15、种子 686 的 P=0.867 < round_robin 0.898，原因是公平项在低负载下区分度不足|采纳并如实写入报告与 results/counterexample.py|表 3 与 results/data/counterexample.csv|8f17564|
|提交：Fork、推送与 PR|Fork jwentong/final_project 到 yzs2024280127，推送 my-switch 分支并创建 PR #33，标题按“现代交换期末-姓名-学号”|采用|PR #33 已创建；受测代码版本 5e03aa9|5e03aa9、8f17564|
