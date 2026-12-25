# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开协议测试|30/30 通过|30/30，基础功能 50.00/50|`python run_public_tests.py`；`docs/evidence/public_tests_30.txt`|6b9b9a1（当前 HEAD ef351e1 复跑一致）|
|常规场景 group 1|四种策略可运行|rate 1.0，custom 完成率 1.0、成本 4.20|`python demo.py --group 1 --size 20 --seed 42 --trace`；`docs/evidence/demo_group1_trace.txt`|ef351e1|
|混合业务 group 8|600 请求无协议异常|四策略均输出指标；custom rate 0.985、cost 3.69|`python demo.py --group 8 --size 600 --seed 42`；`docs/evidence/demo_group8.txt`|ef351e1|
|自拟测试（v1 先失败）|至少 3 个测试|7 项中 2 过 5 败：故障改路、前驱、取消/完成后调度、游标递增缺失|`python student_tests/test_switch.py`；`student_tests/logs/fail_before_v1.txt`|203f60a|
|自拟测试（v2 后通过）|全部通过|7/7 通过|`python student_tests/test_switch.py`；`student_tests/logs/pass_after_v2.txt`|6b9b9a1|
|操作台启动|显示拓扑/队列/结果|`http://127.0.0.1:8000` 正常加载；T1 派 B，推进 5s 完成；A 下线后 T2 派 B（1/2）|`python frontend/server.py`；`frontend/README.md`|ef351e1|
|对照实验四图|到达率-完成率、节点数-时延、故障比例-完成率、策略-成本|四图与 CSV 已生成；custom 成本 3.22 对基线 4.73–4.79|`python results/run_experiments.py`；`results/README.md`|ef351e1|
|报告正文|使用学校模板，含四图与 AI 记录|REPORT.docx 正文另起一页，5 图 4 表；封面已填学号/姓名/日期，正文已写受测版本 25.68/30 自测|`python report/fill_report.py`；`report/REPORT.docx`|6b9b9a1（student.py 受测版本）|

## 两次先失败后通过的真实过程

1. **公开协议测试（骨架 → v1 → 最终）**：初始占位 `student.py`（`step()` 返回 None）运行 `python run_public_tests.py` 为 0/30；v1 初版实现注册/发现/转发/基础排队/超时后为 23/30（第 30 项“过期回执”第 4 步 offline 预期 `[["start","x","B"]]` 实际 `[]`，说明故障未改路）；最终实现修复后 30/30。
2. **自拟测试（v1 → v2）**：v1 提交 `203f60a` 运行 `python student_tests/test_switch.py` 为 2/7，5 项失败（故障改路/取消顺序/旧回执、前驱并行与汇合、满载排队与释放调度、发现/轮询/随机种子、取消等待与执行中任务）。失败日志保存在 `student_tests/logs/fail_before_v1.txt`。修复后提交 `6b9b9a1` 运行同一命令为 7/7，日志 `student_tests/logs/pass_after_v2.txt`。

## 剩余问题与说明

- 公开版本不附手写签名或签名扫描件；`report/REPORT.docx` 保留第 1–2 页封面与诚信承诺书原样，正文从第 2 页后新起一页。
- 实验 3 的故障节点不恢复（区别于 `simulator.scenario(6)` 的离线后 20 秒恢复），因此故障比例高时完成率下降更明显，已在 `results/README.md` 与报告中注明。
- 自拟测试复用公共辅助函数 `public_cases.agent/event/register/request/task`，仅用于构造测试输入，不参与 `student.py` 运行。
