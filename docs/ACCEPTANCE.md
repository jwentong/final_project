# 验收记录（ACCEPTANCE）

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开用例 30 项|30/30，基础功能 50/50|30/30，基础功能 50.00/50|`python run_public_tests.py`，结果见 results/evidence/public_tests.txt|5e03aa9|
|自拟测试 6 项|实现前全部失败、实现后全部通过|实现前 6 failed（None != 预期），实现后 6 passed|`python -m unittest student_tests.test_switch -v`；失败 results/test_fail_before.txt，通过 results/evidence/unit_tests_after.txt|5e03aa9|
|TDD 记录一：下线改路与旧回执|A 下线后 x 在 B 重新 start；A 的旧 done 被忽略；B 的 done 返回 result；最终无活动任务|通过；test_offline_requeue_and_stale_done 由失败变通过|同上，失败输出第 1 条 traceback 显示 `None != [['start','x','A']]`，通过输出为 OK|5e03aa9|
|TDD 记录二：custom 跳过不可行节点|A 慢（delay=30）不能按时完成，custom 必须选 B|通过；test_custom_skips_infeasible_node 由失败变通过|同上，测试断言 `[['start','x','B']]`|5e03aa9|
|取消后释放并派发等待任务|返回 `[['cancelled','x'],['start','y','A']]`|通过|test_cancel_frees_slot，`python -m unittest` 输出 OK|5e03aa9|
|截止时刻超时|tick 在 deadline 返回 `[['expire','z']]`，释放占用|通过|test_deadline_expire|5e03aa9|
|操作台|能注册/上下线/请求/取消/查询/推进时间/显示拓扑与路径|`--demo` 输出 t=1 在线 1 节点、T1 改派 B，t=3 交付 T1|`python frontend/console.py --demo`|5e03aa9|
|四组对照实验|生成 CSV、参数 JSON 与四张图|已生成；exp4：random 561/600（5.932）、round_robin 544/600（5.945）、least_load 561/600（5.487）、custom 591/600（4.765）|`python results/experiment.py`，数据 results/data/，图 results/figures/|5e03aa9|
|低负载反例|验证 custom 不一定优于基线|20 节点、λ=0.15、种子 686：custom P=0.867 < round_robin 0.898（J 0.190 低于 0.678）|`python results/counterexample.py`，results/data/counterexample.csv|8f17564|
|Word 报告|按模板填写姓名、学号，正文含原理、架构、算法、实验与 AI 协作|report/REPORT.docx 已完成（14 页，封面+承诺书+正文+参考文献+附录）|`python report/build_report.py`（由 REPORT_template.docx 重建）|5e03aa9、8f17564|
|PR 提交|开放 PR，标题“现代交换期末-姚智烁-2024280127”，目标 main|PR #33 已创建，分支 my-switch|https://github.com/jwentong/final_project/pull/33|5e03aa9、8f17564|

## 两次先失败后通过的过程

1. **`test_offline_requeue_and_stale_done`**：实现前运行 `python -m unittest student_tests.test_switch -v`
   时 `student.Switch.step()` 返回 `None`，断言 `None != [['start','x','A']]` 失败；实现下线
   重排与 active 校验后重跑通过。原始失败输出保留在 `results/test_fail_before.txt`。
2. **`test_custom_skips_infeasible_node`**：同一批失败中该用例因 `None != [['start','x','B']]`
   失败；在 custom 策略加入 `now + delay < deadline` 过滤后通过，输出见
   `results/evidence/unit_tests_after.txt`（6 passed）。

## 剩余问题

- 隐藏评测只在评测端运行，本机只能按公开 8 类场景调参；不同分布的隐藏场景可能让
  custom 的优势缩小（例如所有节点同质时公平项作用很小）。
- 操作台为终端界面，未实现图形拓扑图；“动态路径”通过 `trace` 的事件日志展示。
- 报告以纸质版提交，PR 与签名页按课程通知另行提交。
