# 本地验收记录
环境为 Windows、Python 3.12.16。教师仓库 jwentong/final_project 基线 b964412。设计 1f1299a，测试 e8a0481，核心 1d49b12，界面与实验 4b36d8f。所有命令在项目根目录运行。

|场景|预期与实测|命令及证据|版本|
|---|---|---|---|
|原始框架|step 和 snapshot 未实现，公开 0/30|python run_public_tests.py|b964412|
|五项自拟测试|未实现时 4 个 FAIL 和 1 个 ERROR，完成后 5 项 OK|python -m unittest discover -s student_tests -v，student_tests/before.txt 与 after.txt|e8a0481 → 1d49b12|
|公开用例|30/30，基础功能 50/50|python run_public_tests.py，student_tests/public.txt|1d49b12|
|定向与故障|发现 A/B，定向 B 完成后 active 为空。改派示例总费用 8，交付一次|python student_tests/replay.py，student_tests/trace.txt|4b36d8f|
|反例|两个连续任务，custom 完成 1 个，static 完成 2 个|同上，trace.txt 末尾|4b36d8f|
|交互操作台|浏览器选择故障示例，推进至第 3 秒忽略旧回执，第 6 秒交付。A 上线后连发三项数学任务，T4 等待|python frontend/app.py，报告图 8 及 frontend/README.md|4b36d8f|
|四策略对照|24 组设置 × 3 种子 × 4 策略 = 288 次，输出四图|python results/run.py 和 python results/plot.py，见 results/README.md、raw.csv 与 means.csv|4b36d8f|

## 从失败到通过
1. test_two_expire_before_done 在空实现中返回 None。实现时先按到达顺序清理全部到期任务，再核对 done 并调度。复测得到 expire x、expire y、start z A。
2. test_stale_then_cancel 起初也返回 None。实现 active 归属核对、取消释放与队列调度后，旧回执不再影响 B，实际返回 cancelled x 后 start y B。
3. test_snapshot_isolation 初始访问 None 引发异常。snapshot 返回独立映射后，外部清空快照不改变活动任务。初始记录仅将工作目录替换为 <root>，未修改结果。

## 验收范围
本地进程运行，未使用教师私有种子或云端资源隔离。协议仅提供任务和节点 ID，若同一任务重派到恢复后的同名节点，单靠这两个字段无法区分两代回执；教师仿真器按完成时刻过滤过期事件。GitHub 与纸质交付待本人审阅。