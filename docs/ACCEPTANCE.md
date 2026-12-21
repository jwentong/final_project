# 验收记录

受测版本：`student.py` 最后一次改动在提交 `99573a6`，之后的提交只增加操作台、实验和文档。
环境：Windows 11，Python 3.12.8。命令都在项目根目录运行。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|A1 公开测试|30 项全部通过|30/30|`python run_public_tests.py`，`docs/public_tests.txt`|99573a6|
|A2 指定节点完成一次交换|T1 派给 B，回执交付一次，重复回执无动作，`active` 为空|一致|`student_tests/test_first_exchange.py`|99573a6|
|A3 正常路径与故障路径|与任务书图 2 逐步一致，故障路径派发两次|一致，费用 3 + 2 = 5|`student_tests/test_failover.py`、`test_console.py`|99573a6、71682dc|
|A4 同一节点的旧回执|第 5 秒旧回执无动作，第 8 秒交付|一致|`student_tests/test_stale_receipt.py`|68f0d36|
|A5 前驱失败|后继逐级拒绝，释放的并发位马上派给其他任务|一致|`student_tests/test_dependency.py`|68f0d36、3f4865f|
|A6 8 类场景合法|五种策略都不触发协议错误，同一输入结果相同|40 组全部合法|`student_tests/test_scenarios.py`|99573a6|
|A6 随机事件|规格第 5 节的约束逐步成立|五种策略各 60 个随机序列全部通过|`student_tests/test_random_events.py`|99573a6|
|A7 资源限制|单次响应低于 4 秒和 64 KiB，内存低于 192 MiB|最慢 17.5 毫秒，最大 238 字节，峰值 13.9 MiB|`python results/run_limits.py`，`results/limits.txt`|99573a6|
|A8 操作台|状态来自同一个 Switch|日志重放后动作和快照逐条相同|`student_tests/test_console.py`|71682dc|

自拟测试全部通过的完整输出在 `student_tests/logs/07-with-console.txt`，共 15 项。

## 先失败后通过的记录

### 1 同一节点的旧回执

- 场景：A 执行 T1 时下线，恢复后 T1 又派给 A。第一次执行的回执在第 5 秒到达，任务编号和节点编号都对得上。
- 失败：第一版只比较节点编号，把旧回执当成结果交付。公开测试第 26、30 项都已通过，没有覆盖这种情况。输出在 `student_tests/logs/02-basic-implementation.txt`，提交 `ddba87c`。
- 修改：派发时记下预计完成时刻，早于这一时刻的回执不接受。
- 通过：提交 `68f0d36`。

### 2 前驱失败后的后继任务

- 场景：root、left、join 依次依赖，取消 root。
- 失败：第一版只取消 root，left 和 join 一直留在等待队列，直到各自超时。输出同在 `02-basic-implementation.txt`。
- 修改：建立前驱到后继的索引，任务以"已交付"以外的结局结束时，逐级拒绝后继。提交 `68f0d36`。
- 修改带来的新问题：父子任务同一时刻到期时，子任务先被拒绝，随后又被当作到期任务处理，触发 `KeyError`。补了测试确认，输出在 `03-same-time-expiry.txt`。
- 通过：`04-all-pass.txt`，提交 `3f4865f`。

### 3 耗时为 0 的节点

- 场景：随机事件测试里出现耗时为 0 的节点。
- 失败：全组利用率都是 0 时，公平指数的分母为 0，24 个随机序列触发 `ZeroDivisionError`。输出在 `05-random-events.txt`，提交 `d31c961`。
- 通过：`06-random-events-pass.txt`，提交 `99573a6`。

## 剩余问题

- 协议的回执没有派发序号，旧回执靠预计完成时刻识别。节点如果可能提前完成，这个办法就不成立，需要在 start 和 done 里带上派发序号。
- 没有在教师的 Docker 环境（1 CPU、192 MiB、禁网）里运行，资源数据来自本机 Windows。
- `results/score.json` 的得分用公开生成规则和自选种子算出，隐藏评测使用私有种子，实际得分会有出入。
- custom 在中高负载下平均时延高于对照策略，节点中途下线时可能不如 least_load，见 `results/latency_check.txt` 和 `results/counterexample.txt`。
