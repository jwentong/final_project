# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开测试全部场景|通过 30/30，动作次序与快照字段一致|30/30 全部通过|`py run_public_tests.py`；终端测试输出|9236350|
|第一阶段基础交换|注册 A、B，查询 math，指定节点派发 T1，结果只交付一次，结束后 active 为空|派发与回执唯一交付正常，前后快照一致|`py run_public_tests.py`；`public_cases.py` 对应场景|9236350|
|故障改路与旧回执|A 下线后任务改派 B，忽略 A 旧回执，B 回执交付一次，两次费用均计入|改派动作 `start T1 B`，旧回执返回 `[]`，B 完成返回 `result T1`，费用累计为两次派发之和|`py student_tests\test_switch_custom.py -v`；`test_fault_reroute_stale_receipt_and_billing`|9236350|
|取消释放后再调度|取消活动任务先返回 `cancelled`，释放占用后立即派发等待任务|返回 `[["cancelled","T1"],["start","T2","A"]]`|`py student_tests\test_switch_custom.py -v`；`test_cancel_releases_then_dispatches_waiting`|9236350|
|并行分支与汇合依赖|根任务完成后分支并发，两条分支都完成后才执行汇合任务|T1 完成后并发启动 T2、T3；T2、T3 都完成后启动 T4|`py student_tests\test_switch_custom.py -v`；`test_parallel_branches_and_join_dependency`|9236350|
|自拟测试整体执行|3 个自拟测试全部通过|3 个测试全部通过|`py -m unittest discover -s student_tests -t . -v`；`student_tests/test_switch_custom.py`|9236350|
|前端操作台|可注册/上下线节点、发起请求、提交回执、取消、tick、发现，并基于真实快照与事件日志展示拓扑、路径、负载、队列、结果|本地启动正常，故障改路后拓扑路径、队列、动作日志同步变化|`py frontend/server.py`；访问 `http://127.0.0.1:8000`；`frontend/README.md`|9236350|
|对照实验与四张图|固定种子 42 对比五种策略，生成原始数据、四张图和趋势总结|已生成 4 个 CSV、4 张 SVG 图及 `EXPERIMENT_SUMMARY.md`|`py results\run_experiments.py`；`results/data/*.csv`、`results/figures/*.svg`、`results/EXPERIMENT_SUMMARY.md`|9236350|

## 两次测试问题与修正过程

1. **测试脚本路径问题**：直接运行 `py student_tests\test_switch_custom.py -v` 时曾报 `ModuleNotFoundError: No module named 'student'`。原因是直接运行子目录脚本时 `sys.path` 不包含项目根目录，随后在测试文件开头加入 `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`，改为通过 `py student_tests\test_switch_custom.py -v` 与 `py -m unittest discover -s student_tests -t . -v` 验证，测试全部通过。
2. **测试发现与输出问题**：早期测试文件名未带 `.py` 后缀且当前终端 `python` 命令静默退出，导致 `unittest discover` 无输出、日志为空。将文件规范命名为 `test_switch_custom.py`，统一使用 `py` 执行，并采用 PowerShell 捕获输出保存到 `student_tests/logs/` 后，测试可正常发现并显示通过结果。

## 剩余问题与说明

- `custom` 策略当前采用“能否按时完成 → 预计完成时刻 → 负载比例 → 费用 → 节点 ID”的静态字典序规则，在极端异构或持续突发场景下尚未根据运行期负载分布自适应调整权重，后续可结合滑动窗口统计进一步优化。
- 前端操作台面向本地单实例演示，采用标准库 `http.server` 与内存状态，适合课程仿真与现场操作演示，未扩展多交换机联机与持久化存储。
- 四组对照实验均固定随机种子 42，原始数据、脚本与图表保存在 `results/`，可重复运行脚本复现；纸质报告签名页按要求另行留存，不随 PR 上传签名或扫描件。
