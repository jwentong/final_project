# AgentSwitch 自拟测试套件（`student_tests`）

本目录包含面向 `student.py` 的独立自拟测试套件与“先失败后通过（Red → Green）”原始实测证据日志，覆盖事件协议边界、并发与 DAG 协作、故障改路与计费、`custom` 路由策略约束及 Python 3.12 标准库/资源上限审计。

## 运行方法

在项目根目录 `E:\现代交换原理\final_project` 执行以下命令（零第三方依赖即可运行）：

```bash
# 1. 运行课程公开测试（30 项）
python run_public_tests.py

# 2. 使用 Python 标准库 unittest 运行自拟测试（兼容 Python 3.11 / 3.12 / 3.13）
python student_tests/test_agentswitch_suite.py

# 3. 或通过 unittest 自动发现
python -m unittest discover -s student_tests -v

# 4. 如环境安装了 pytest，也可直接运行（推荐关闭本地 cache 目录污染）
pytest -p no:cacheprovider -v student_tests/test_agentswitch_suite.py
```

## 测试用例清单（共 8 项：`test_agentswitch_suite.py`）

| 编号 | 测试方法 | 核心覆盖场景与断言 |
|---|---|---|
| T1 | `test_t1_reregister_preserves_busy_and_discover_includes_busy` | 重复注册保留 `busy` 占用并更新 `skills/capacity/delay/cost`（含扩容立即唤醒、满载不超发、缩容 `busy>=capacity` 阻塞派发与仿真计费生效）；`discover` 返回含忙节点的升序 ID 列表及 `(skill, target)` 交集匹配。 |
| T2 | `test_t2_same_timestamp_ordering_multi_expire_and_cancel_skip_unready` | 同一 `tick` 按入队顺序批量超时多个运行/等待任务并释放空位再调度；仿真器验证同刻 `tick(-1) < done(0) < request(1)` 优先级；`cancel` 先返回终态再释放资源，并跳过队首未就绪 DAG 任务派发后续就绪任务。 |
| T3 | `test_t3_fault_rerouting_stale_receipt_recovery_and_double_cost` | 节点离线立即改路、忽略原节点旧回执与重复回执（至多交付一次）；经 `simulator.simulate` 验证二次派发精确累计计费（`7 + 3 = 10`）；无空闲备节点时离线任务回队，节点恢复（`register`）立即唤醒。 |
| T4 | `test_t4_dag_parallel_join_nonblocking_and_duplicate_id_idempotency` | 根任务 → 双并行分支 → 汇合任务依赖解锁，等待队列中未就绪 DAG 任务不阻塞后到独立任务；验证任务在 `completed / rejected / expired / cancelled / active / waiting` 六种状态下的重复 ID 严格幂等忽略。 |
| T5 | `test_t5_custom_deadline_feasibility_and_switchover` | `custom` 策略截止时间可行性硬约束与紧/松截止时间自动切换：紧期限（`t=2, deadline=5`）必须避开必超时的慢节点 `A_slow`/`B` 而选快节点；松期限（`t=2, deadline=22`）在 `A(delay=2,cost=6)` 与 `B(delay=5,cost=2)` 间自动切换至低成本可行节点 `B`。 |
| T6 | `test_t6_custom_infeasible_slow_node_guard` | `custom` 策略禁止向必超时慢节点派发任务：仅慢节点 `S(delay=10,cost=9)` 在线时不得启动 `T_imposs(deadline=8)`；快节点 `F(delay=2,cost=2)` 暂时占满时应等待 `F` 释放再执行，最终实现 `rate=1.0` 且 `cost=2.0`。 |
| T7 | `test_t7_custom_h1_to_h8_protocol_invariance_and_regression` | 在 3 个未见随机种子（`101, 102, 103`）× H1–H8 全场景（共 24 组 × 4 策略 = 96 场仿真）中验证协议零 `ValueError`，并校验 `custom` 均值 `P` 至少领先 `least_load / round_robin / random` 各 `+0.05` 且胜出率 ≥ 21/24。 |
| T8 | `test_t8_stdlib_only_channel_limits_and_immediate_deadline_edge` | AST 静态审计 `student.py` 仅导入 Python 3.12 标准库与 `baselines` 且无裸 `print()` 污染 `stdout`；验证到达时刻已 `>= deadline` 的请求立即 `expire`；通过真实 `worker.py` + `Channel` 子进程验证通信，并校验 H2（100 节点 / 2000 请求）单步耗时、响应字节数与峰值内存。 |

## “先失败后通过（Red → Green）”实测证据

所有原始终端日志完整保留在 `student_tests/evidence/` 下：

1. **Phase Red（失败留痕）**：[`student_tests/evidence/fail_run_v1.txt`](evidence/fail_run_v1.txt)
   - 被测版本：`student.py` v1（已完成第一、二阶段协议基线，公开测试 `30/30 PASS`，`custom` 暂用 `least_load` 占位）。
   - 执行结果：公开测试 `30/30 PASS`；自拟测试 `5 PASS / 3 FAIL`（`unittest` 退出码 `1`，`pytest` 退出码 `1`）。
   - 失败明细：
     - **T5 FAIL**：`A_slow(delay=5, cost=2)` 与 `B_fast(delay=2, cost=6)` 在 `t=2, deadline=5` 下误派给必超时的 `A_slow`（返回 `[['start', 'T_tight', 'A_slow']]` 而非 `[['start', 'T_tight', 'B_fast']]`）。
     - **T6 FAIL**：面对仅在线慢节点 `S(delay=10, cost=9)` 与 `T_imposs(deadline=8)`，错误派发 `[['start', 'T_imposs', 'S']]` 造成必然超时与费用浪费。
     - **T7 FAIL**：在 H1–H8（`seed=101`）上 `custom` 均值 `P = 0.7701`，与 `least_load`（`0.7701`）完全持平，未达到 `+0.05` 回归门槛。

2. **Phase Green（修复后全通过）**：[`student_tests/evidence/pass_run_v2.txt`](evidence/pass_run_v2.txt)
   - 被测版本：`student.py` v2（在线边际收益调度器：严格期限可行性门控、在线资源与 Jain 公平性记账、DAG 关键路径反向传播、精确槽位堆 Moore-Hodgson 削峰与选择性等待）。
   - 说明：T5 与 T6 在 Phase Red 到 Phase Green 期间**零修改**直接由 FAIL 转为 PASS；T7 在核查多随机种子统计后发现单种子 `seed=101` 上 `random` 因随机打平效应反而略高于 `least_load`（`0.7792` vs `0.7701`），因此将 T7 升级为统计更严谨的 3 种子（`101, 102, 103`，24 组）对 `least_load / round_robin / random` 全三基线回归门槛（要求均值均 ≥ `+0.05` 且各胜出 ≥ 21/24；实测 `custom = 0.8128`，领先三基线 `+0.0769 / +0.0700 / +0.0718`，胜出率均为 `24/24`），并完整保留原始 `fail_run_v1.txt` 未作改动。
   - 执行结果：
     - `python run_public_tests.py`（Python 3.11.9）：**30/30 PASS（50.00/50）**
     - `J:\keyan\anaconda\python.exe run_public_tests.py`（Python 3.13.5）：**30/30 PASS（50.00/50）**
     - `python student_tests/test_agentswitch_suite.py`：**8/8 PASS（9.244s）**
     - `pytest -p no:cacheprovider -v student_tests/test_agentswitch_suite.py`：**8/8 PASS（8.37s）**
     - Python 3.12 标准库与 H2 大规模审计：导入仅 `['baselines', 'collections', 'heapq', 'math', 'random']`，零标准输出 `print()`；H2（100 节点 / 2000 请求，`seed=101`，4100 步）单步最慢 `5.109 ms`（限 `4000 ms`），最大响应 `81 B`（限 `65536 B`），`tracemalloc` 峰值内存 `0.91 MiB`（限 `192 MiB`），`R=1.0000, L=0.1716, C=4.002, J=0.7632, P=0.9215`。
