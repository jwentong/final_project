# 验收记录

2026-12-25，Windows，Python 3.12.10，Git 2.56.0.windows.2。以下命令在包含 student.py 的仓库根目录执行。基线 b964412，核心 9606d8b，综合复验版本 128421d95f4878908744d51f85d69bec1b84ce08，Word 报告 8474f95。下表 logs/ 均位于 student_tests/。

|场景|预期|实际|命令及证据路径|版本|
|---|---|---|---|---|
|教师演示|2 节点、8 请求，满载拒绝|三种基准均 7/8，T7 被拒|python demo.py --baseline --trace，logs/baseline.txt|b964412，日志 d39029d|
|初始公开测试|接口未实现|0/30，首步返回 None|python run_public_tests.py，logs/initial.txt|b964412，日志 d39029d|
|自拟边界|先记录未实现时的失败，再原样复测|失败 7 项 → 通过 7 项|python -m unittest discover -s student_tests -v，logs/red.txt、green.txt|d39029d → 9606d8b|
|逐事件公开测试|正确动作和快照|30/30，基础功能 50/50|python run_public_tests.py，logs/public.txt|9606d8b|
|定向接续|逆序注册，发现有序，定向 B|执行前后 active 为空，中间 T1→B，花费 2 点|python student_tests/replay.py，logs/target.jsonl|75553e3|
|正常与中断|1 秒开始，5 秒正常交付或 7 秒恢复交付|正常 6 点，恢复 8 点。旧回执返回 []，T1 仍在 B|python student_tests/replay.py，logs/normal.jsonl、failover.jsonl|75553e3|
|交互终端|可输入上下线、查询、请求、取消与推进|通过标准输入批量发送命令，终端显示路径、占用、排队、结果、费用|python frontend/console.py，步骤见 frontend/README.md|75553e3|
|小规模跟踪|四种策略完整执行|custom 20/20，单位成功费用 4.55|python demo.py --group 1 --size 20 --seed 42 --trace，logs/small.txt|9606d8b，日志 75553e3|
|混合业务|可完成仿真，无非法动作|custom 595/600，成本约 4.0975|python demo.py --group 8 --size 600 --seed 42，logs/mixed.txt|9606d8b，日志 75553e3|
|对照与公开生成器|每点配对，统计成功时间和全部派发|228 次对照、32 次场景运行|python results/experiment.py，results/events.jsonl.gz、runs.csv、summary.csv、groups.csv|49f1002|
|独立校验|输入一致，时长不变，费用与交付可复算|57 组输入与 76 行聚合全部通过|python results/verify.py，logs/audit.txt|49f1002|
|图表|有横纵轴、单位、图例，时序有真实来源|四张性能图和双路径时序图|python results/plot.py，results/ 下 arrival、nodes、failure、cost、sequence 五张 PNG|49f1002|
|反例与零成功|检验贪心局限和缺失值|custom 1/2，轮询 2/2。零成功成本与时延为 None|python student_tests/counterexample.py，logs/counterexample.txt|128421d|
|报告|学校模板、正文、五图、版本和协作说明|Word 导出 A4 共 8 页，承诺书与签名空栏保留|report/REPORT.docx，打印 PDF 在仓库外层 AgentSwitch.pdf|8474f95|

## 两项先失败后通过的证据

1. test_expire_batch_before_refill 在第 4 秒让活动任务 a、等待任务 b 同时到期，另有 c 排队。初始返回 None。实现先按截止时间与入队顺序清理，再扫描队列，实际为 `[["expire","a"],["expire","b"],["start","c","A"]]`。同一时刻后续 tick 无动作。
2. test_cancel_skip_dependency 取消 root，child 依赖 root，other 已就绪。初始返回 None。实现先释放且不把取消项计为成功，再跳过 child，实际为 `[["cancelled","root"],["start","other","A"]]`。child 保持等待，重复取消无动作。

两项都以未实现的接口为起点。可用 `git diff d39029d 9606d8b -- student_tests/test_switch.py` 检查原始断言未被修改。另有重复注册保留占用、同 ID 恢复、分叉汇合、严格截止时间、定向唯一交付测试。

## 验证范围

复跑实验后，原始压缩日志与各 CSV 相对 49f1002 均无差异。另用教师 Channel 逐组调用 simulate，公开生成器 1 至 8 组取默认规模与种子 42，custom 的全部返回指标与 groups.csv 一致。

本地复验未运行教师私有种子或远程评分，未在教师的限额容器内测量内存和 CPU。协议没有派发代次，若同节点两次执行在完全同一时刻回执，交换机不能区分两者来源，但仅交付一次。custom 使用固定经验权重，热点能力不足和紧急请求晚到均可能使任务超时。当前仅保存本地提交，无远程推送或 PR。
