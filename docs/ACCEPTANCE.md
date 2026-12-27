# 验收记录

> 所有命令均在仓库根目录运行；时间均为 2026-12-21，Python 3.12.14。受测 `student.py` 版本为 `99178ab`；后续文档/报告提交不影响该文件，最终 PR 头部提交以本人 push 后的 PR 页面为准。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开协议测试|30/30，通过即基础功能 50/50|通过 30/30，基础功能 50.00/50|`python run_public_tests.py`；`docs/evidence/public_tests.txt`|99178ab（student.py）；日志随最终文档提交|
|自拟测试（5 个）|5/5 通过|5/5 通过|`python -m unittest discover -s student_tests -p "test_*.py" -v`；`student_tests/evidence/post_implementation.txt`|e4adfb9（测试与初始失败）、b52b35d（通过证据）|
|故障改路 / 旧回执 / 唯一交付|A 下线后 T1 改派 B；A 的旧 done 被忽略；B 的 done 只交付一次|通过；`test_fault_reassignment_and_unique_delivery`|同上；`student_tests/test_switch.py`、`pre_implementation_20261221.txt`、`post_implementation.txt`|e4adfb9、b52b35d|
|前驱依赖、并行分支与汇合|根完成后两条分支并发；汇合任务等两条分支都成功后才启动|通过；`test_dependency_parallel_join`|同上；自拟测试第 2 项|e4adfb9、b52b35d|
|取消 / 排队 / 容量释放|取消先返回 cancelled，再派发就绪等待任务；完成释放后再调度|通过；`test_cancel_release_order_and_requeue`|同上；自拟测试第 3 项|e4adfb9、b52b35d|
|custom 截止过滤与多任务同刻过期|`now + delay ≥ deadline` 不启动；一个 tick 按 seq 清理多个到期任务|通过；`test_custom_deadline_filter_and_multi_expire`|同上；自拟测试第 4 项|e4adfb9、b52b35d|
|重复注册保留占用|在线重复注册保留 busy；容量降低后不应超额派发|通过；`test_reregister_preserves_busy_and_capacity`|同上；自拟测试第 5 项|e4adfb9、b52b35d|
|多种子稳健性|custom 在公开生成器 8 类 × 10 种子上优于三个基准|80/80 组 P 不低于最优基准；平均 P custom=0.7835，random=0.7333、round_robin=0.7332、least_load=0.7300|`python results/validate_seeds.py`；`results/data/seed_validation_summary.csv`、`seed_validation_notes.json`|b4e7baa|
|公平项消融（反例）|去掉公平项会降低成本但降低公平性和 P|平均 C 5.3227→4.7461、J 0.9685→0.7659、P 0.7835→0.7725；已写入报告 4.3 节|`python results/ablate_custom.py`；`results/data/custom_ablation_summary.csv`|b4e7baa|
|操作台|同一 Switch、真实事件/快照；支持请求、上下线、容量、拓扑、路径、队列、结果|启动成功；API 场景测试通过；截图见 `report/figures/console.png`（t=2.0, D 离线, T1/T2→C, T4→B, T6→A, T3 等待, T5 已交付）|`python frontend/server.py`；`frontend/README.md`；报告图 4|b668703|
|四组对照实验与图表|四张图可由原始数据复现|四组 CSV 与图 5–8 生成成功；图 6 为左右两个面板；fig2 已按最终版重绘|`python results/run_experiments.py`；`python results/plot_results.py`；`results/data/`、`results/figures/`|b4e7baa|
|Word 报告|保留学校答题纸/诚信承诺书，正文从第 2 页开始，含原理比较、架构/协议、算法、四图、AI 协作；签名留空|生成 17 页；封面信息、页脚 PAGE/NUMPAGES、图表与签名页已检查；未附签名扫描件|`python report/build_report.py`；`report/REPORT.docx`；LibreOffice Kit 全页渲染检查|最终报告提交（见 PR）|

## 两次测试先失败后通过的过程

1. **实现前（faec002 工作树，测试在 e4adfb9 提交）**：`student.py` 仍是返回 `None` 的初始 stub；运行 5 个自拟测试全部 FAIL（`AssertionError: None != []`）。日志：`student_tests/evidence/pre_implementation_20261221.txt`。其中 `test_fault_reassignment_and_unique_delivery` 与 `test_dependency_parallel_join` 的失败直接证明测试不是实现后补写的。
2. **实现后（student.py 99178ab）**：5 个测试全部 OK（`Ran 5 tests ... OK`）。日志：`student_tests/evidence/post_implementation.txt`；证据文件于 b52b35d 提交。

## 剩余问题与诚实说明

- `report/REPORT.docx` 首页信息表的“PR 链接”目前为占位符；正式 PR 创建后由本人补入。受测 `student.py` 版本固定为 `99178ab`，最终 PR 头部提交以 push 后页面为准。
- 隐藏评测使用教师私有种子，本仓库只使用公开生成器的 seed=42 与 seed=1–10；80/80 组的结果不能保证隐藏分数。
- H4 热点场景受总并发容量限制（seed=42 时约 3 个 s0 节点、339/400 个 s0 请求），custom 只能小幅改善，不可能突破物理容量；报告 4.3 节已说明。
- 操作台是本地教学演示，节点为预置的 A/B/C/D，不连接真实 AI Agent、模型服务或外部网络；它的价值在于复用同一 Switch 验证真实事件/快照链路。
- 自测日志中保留了运行当时的 PowerShell 错误包装和中文输出，未做美化或篡改；原始结果（5 FAIL → 5 OK）以日志正文为准。
