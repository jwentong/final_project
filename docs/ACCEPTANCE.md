# AgentSwitch 本地验收

工作目录为含 student.py 的项目根目录，使用 Windows 上的 Python 3.12.16，未接入外部模型服务。上游 jwentong/final_project 基线为 7bb6e888d0072e0faebaa9e9fa257f0972ebf1b8。规格提交 326452f 在实现之前。受测代码版本为 422c7d5c7b8b52a38b1b333fc4a2929dc87c7de9，交换核心从 8e925ef 起未变。报告以 PR #14 的 my-switch 分支当前文件为准。以下 E 代表 student_tests/evidence/。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|教师基准演示|观察满载拒绝与独立计费|三种基准均交付 7/8，单位成本分别为 4.86、4.29、5.43|`python demo.py --baseline --trace`，E/baseline.txt|8ea1ccd|
|初始接口|能暴露空返回值|公开测试 0/30，自拟 0/8|下两行的相同命令，E/public_before.txt、E/unit_before.txt|8ea1ccd|
|原版公开用例|逐步比对动作和快照|30/30，功能项 50.00/50|`python run_public_tests.py`，E/public_after.txt|8e925ef|
|自拟黑盒测试|八个边界行为全部满足|8/8|`python -m unittest discover -s student_tests -v`，E/unit_after.txt|8e925ef|
|小规模与混合仿真|四策略完整运行|混合场景下 custom 成功 596/600|`python demo.py --group 1 --size 20 --seed 42 --trace` 和 `python demo.py --group 8 --size 600 --seed 42`，E/trace20.txt、E/mixed600.txt|8e925ef|
|故障演示与操作台自检|单次交付并正确收费|自检 5/5，改派费用为 7|`python frontend/console.py --demo` 和 `python frontend/console.py --self-test`，E/console_demo.txt、E/console_test.txt|ab27756|
|定向请求、正常与改派|保存前后快照，重复回执无效|定向前后 active 均为空，执行时 T1 指向 A。改派时指向 B|`python student_tests/audit.py`，E/trace.json|ab27756|
|后续定向任务反例|对照策略能重现不同结果|static 2/2，custom 1/2|同上，E/counterexample.json|ab27756|
|公开生成器八类业务|各 10 组有成功且结束后资源归零|80 组通过检查，最大业务动作响应 277 字节|同上，种子 42 至 51，E/sweep.csv|ab27756|
|控制变量实验|按相同输入可复算|39 个工况输入，156 次仿真，保留 74,880 条逐任务记录|`python results/experiment.py --check`，results/README.md、runs.csv、summary.csv|ab27756|
|图表及独立记账|从原始路径重建时延与费用|192 行与 64 行汇总通过，超时任务费用 902 和 5|`python student_tests/check_results.py`，E/cost_check.txt。作图用 `python results/figures.py`，依赖见 results/README.md|2055d10、422c7d5|
|报告|保留模板，图文和日志一致|学校表格、承诺文本、签名空栏、5 幅图、7 个目录跳转和 4 个来源链接通过结构检查|report/REPORT.docx，第 7 节对照 docs/AI_LOG.md|8e8fe48|

## 先失败后通过的两项复查

1. test_cancel_reuses_slot_but_not_id。教师空接口在取消事件返回 None。实现后同一轮依次返回 cancelled first 和 start next A，旧任务的重复请求与回执不会影响 next。
2. test_target_reconnect_rejects_earlier_receipt。初始失败发生在第 3 秒恢复 A 的步骤，期望 start m A，实际为 None。实现后继续检查第 5 秒旧回执与第 7 秒新回执，重复完成也没有第二次交付。该测试直接调用 step，区别于操作台的 A 转 B 回放。

原始失败和通过记录保存在同一证据目录，测试文件从 8ea1ccd 至受测版本未改动。首次失败是教师骨架未实现，并非两次独立的线上缺陷。

## 适用范围

- 仿真由课程原版程序检查协议与计算指标。额外审计检查前驱、截止时间、结果唯一性、响应长度、闲置状态和派发费用。均为本机运行，未使用教师私有种子，未复现教师容器资源限额。
- 同一节点重连后可能复用 ID。协议未携带派发轮次，因此完全同字段、同时刻的回执不能区分来源。实现检查预计完成时刻，操作台还按本地计时器编号识别同名旧事件。
- 已推送至 qq4861261413-code/final_project 的 my-switch 分支，并向教师仓库提交开放的 PR #14（https://github.com/jwentong/final_project/pull/14）。公开报告签名栏留空。报告已补充真实 PR 链接，未进行页面渲染、实物打印或课堂展示。
