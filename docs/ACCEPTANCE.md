# 验收记录

环境：Windows + 项目内 `.venv`（Python 3.12.8）。所有命令在项目根目录执行。

## 一、公开用例

|场景|预期|实际|命令及证据路径|
|---|---|---|---|
|初始状态|0/30，说明接口未实现|0/30，基础功能 0.00/50|`python run_public_tests.py`|
|实现后全量|30/30|30/30，基础功能 50.00/50|`python run_public_tests.py`|
|功能完成度|50 分|50.00/50|同上|

## 二、自拟测试（student_tests/run_tests.py）

| 时间 | 场景 | 预期 | 实际 | 命令及证据路径 |
|---|---|---|---|---|
| 第一轮 | T1 同 id 节点恢复后旧回执必须作废 | 第 4 秒 `done` 返回 `[]` | 返回 `[['result','T1']]`，第 6 秒反而静默 → **FAIL** | `python student_tests/run_tests.py` |
| 第一轮 | T2 改路任务不得插队 | 第 5 秒派发 `W` | 派发了 `R` → **FAIL** | 同上 |
| 第一轮 | T3 取消排队任务后队首补位 | 先 `cancelled` 再 `start T3` | 一致 → PASS | 同上 |
| 第一轮 | T4 同刻先到期后完成 | `expire` 且不发 `result` | 一致 → PASS | 同上 |
| 修复后 | 公开用例回归 | 仍 30/30 | 跌到 29/30（用例 24 并行汇合） | `python run_public_tests.py` |
| 最终 | T1~T4 | 4/4 | 4/4，公开用例恢复 30/30 | 两个命令同时跑 |

失败原文（保留在 `student_tests/README.md`）：

    01 同 id 节点恢复后旧回执必须作废  FAIL
         第 4 秒 done 预期 []，实际 [['result', 'T1']]
    02 改路任务不得插队到更早到达的等待任务之前  FAIL
         第 5 秒 done 预期 [['result', 'P'], ['start', 'W', 'F']]，实际 [['result', 'P'], ['start', 'R', 'F']]
    通过 2/4

## 三、仿真与规模

|场景|预期|实际|命令|
|---|---|---|---|
|组 1 小规模|四策略正常返回|random 100%、custom 100%|`python demo.py --group 1 --size 20 --seed 42`|
|组 8 混合|无协议错误|custom 98.2%，unsigned 成本 4.22|`python demo.py --group 8 --size 600 --seed 42`|
|组 2 大规模|2000 请求不超时|四策略约 1 秒/策略|`python demo.py --group 2 --size 2000 --seed 42`|

## 四、操作台

| 场景 | 预期 | 实际 | 证据 |
|---|---|---|---|
| 启动 | 首页 200，静态资源可加载 | 200，`/api/state` 正常返回 JSON | `python frontend/server.py --port 8765` |
| 满载排队 | 第三条请求进入等待队列 | 队列 badge=1，节点显示 1/1、2/2 | 界面截图 |
| 释放再调度 | 同一事件先 result 后 start | 日志同一行两条动作 | 界面截图 |
| 故障改路 | 同任务出现第二次 start | 指向另一节点，原节点不再显示该任务 | 界面截图 |
| 无路由 | 立即 reject | 日志出现橙色 `reject T?`，不排队 | 界面截图 |

## 五、对照实验

| 场景 | 预期 | 实际 | 命令 |
|---|---|---|---|
| 四组实验可复现 | 数据与图一致 | `results/data/*.csv`、`results/figures/*.png` | `python results/experiment.py --experiment all` |
| custom 优于基准 | 成本最低、按时率最高 | 成本 6.75（random 8.87 / rr 9.31 / ll 8.71），按时率 85.1% | 同上 |

## 六、剩余问题

1. custom 的 Jain 公平指数偏低（实验四 0.822，least_load 0.899）：它偏好低费用节点，同能力组内负载不够均衡。评分中 J 占 0.15，属可优化项，但提高负载权重会牺牲成本，未做进一步调参。
2. 回执只按“节点 ID + 不早于预计完成时刻”识别；若同一节点在两次派发间的 delay 被改小，理论上存在误收风险，当前仿真器不会产生该序列。
3. 操作台未提供取消按钮，取消需调用 `POST /api/action {"op":"cancel","id":"T3"}`。
