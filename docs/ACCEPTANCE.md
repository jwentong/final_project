# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开用例|30/30，基础功能 50/50|通过 30/30|`python run_public_tests.py`|见 PR head SHA|
|故障改路+旧回执|offline 后改派 B，A 的旧回执被忽略，B 的回执交付一次|PASS|`python student_tests/test_cases.py`|见 PR head SHA|
|满载排队+释放再调度|x 派 A、y 排队，x 完成后 y 立即派 A|PASS|同上|见 PR head SHA|
|并行汇合+前驱约束|根任务完成后两分支并发，两分支完成才派发汇合任务|PASS|同上|见 PR head SHA|
|对照实验|生成 experiment_data.json 与四张图，custom 成本低于基准|数据与图已生成，custom 成本约 3.53、基准约 5.37–5.64|`python results/run_experiments.py`；results/*.png、results/experiment_data.json|见 PR head SHA|
|大规模仿真|group 8、600 请求无协议错误|四种模式均正常返回指标|`python demo.py --group 8 --size 600 --seed 42`|见 PR head SHA|
|交互操作台|可注册、下线、请求、回执、取消并查看快照|命令行逐项操作正常|`python frontend/console.py`|见 PR head SHA|

## 两次测试先失败后通过的过程及剩余问题

TDD 一（故障改路+旧回执）：先编写 `student_tests/test_cases.py` 中该场景的断言，在 student.py 未实现（step 返回 None）时运行，得到 `TypeError: 'NoneType' object is not subscriptable`（第 3 步 request 时期望 `[["start","x","A"]]`，实际 None），测试 FAIL；实现 step 的 offline 改路与 done 失配忽略逻辑后重跑，PASS。

TDD 二（满载排队+释放再调度）：同样先写断言，在未实现时运行，第 4 步 done 期望 `[["result","x"],["start","y","A"]]`，实际 None，测试 FAIL；实现 waiting 队列与 `_reschedule` 后重跑，PASS。

剩余问题：custom 在极高到达率（8 请求/秒）下因成本优先导致局部排队，按时完成率略低于 least_load；当节点费用差异悬殊且任务高度并发时，公平性 J 有所下降。这两点已在报告中说明，作为成本与完成率/公平性之间的权衡，留待期末演示中解释。
