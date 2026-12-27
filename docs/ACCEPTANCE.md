# 验收记录

| 场景 | 预期 | 实际 | 命令及证据路径 | 提交编号 |
| --- | --- | --- | --- | --- |
| 基准演示与初始测试 | 两节点八请求打印三策略指标；初始 0/30 | random/round_robin/least_load 均为 87.5%，成本 4.86/4.29/5.43；初始 0/30 基础功能 0.00/50 | `python demo.py --baseline`、`python run_public_tests.py` | 8c1e0aa（基线） |
| 第一阶段：注册与能力查询 | register A/B 返回 []；discover(math) 返回 `[["found",["A","B"]]]` | 完全一致 | 第一阶段验收脚本（见下方记录）；docs/SPEC.md 第 6.1 节时序图 | e89dcbc |
| 第一阶段：单次派发与回执 | request(T1,target=A) 返回 `[["start","T1","A"]]`；done(T1,A) 返回 `[["result","T1"]]`；重复 done 返回 [] | 完全一致 | 第一阶段验收脚本；公开用例 09、10、11、28 | e89dcbc |
| 第一阶段：前后快照 | 活动期 `active={"T1":"A"}`；结束后 `online=["A","B"], waiting=[], active={}` | 完全一致 | 第一阶段验收脚本；公开用例 29 | e89dcbc |
| 公开测试全集 | 30 个用例逐步动作与快照一致 | 30/30 PASS，基础功能 50.00/50 | `python run_public_tests.py` | e89dcbc |
| 仿真器小规模联调 | 四种策略不触发 ValueError，返回 R/L/C/J 指标 | random/round_robin/least_load/custom 均为 rate=1.0；cost 5.40/5.65/5.30/4.55 | `python demo.py --group 1 --size 20 --seed 42` | e89dcbc |

第一阶段验收脚本输出（本地实跑）：

~~~text
register A         -> []
register B         -> []
snapshot before    -> {'online': ['A', 'B'], 'waiting': [], 'active': {}}
discover math      -> [['found', ['A', 'B']]]
request T1 -> A    -> [['start', 'T1', 'A']]
snapshot active    -> {'online': ['A', 'B'], 'waiting': [], 'active': {'T1': 'A'}}
done T1 A          -> [['result', 'T1']]
snapshot after     -> {'online': ['A', 'B'], 'waiting': [], 'active': {}}
stale done T1 A    -> []
~~~

## 第二、三阶段验收（最终版本）

| 场景 | 预期 | 实际 | 命令及证据路径 |
| --- | --- | --- | --- |
| 教师仓库自动评测 | PR 创建后触发隔离评测并评论结果 | PR #37 评论「公开评测 a025b8f6 · 通过 30/30，基础功能 50.00/50」 | `https://github.com/jwentong/final_project/pull/37` |
| custom 策略隐藏类场景泛化 | 在教师 scenario(1..8) 上不低于三种基准均值 | 种子 42：8 类全部不低于基准均值，平均组得分 3.1701；种子 17：平均 3.1111，7/8 类领先 | `python demo.py --group 1..8 --seed 42` 及本地压测脚本 |
| 操作台状态真实性 | 拓扑、负载、路径、队列、结果来自真实 Switch | GET/POST 实测：注册 4 节点、提交 T1→A、推进得 result、下线 A 后 online 变为 B/C/D | `python frontend/server.py`；`frontend/README.md` |
| 自拟测试与先失败后通过 | ≥3 个自拟测试，2 个保留真实失败→通过记录 | 4 项通过；`fail_then_pass.log` 自动捕获 BrokenOffline 与 BrokenDone 两次真实 AssertionError | `python student_tests/run_tests.py` |
| 四组对照实验与四图 | 到达率、节点数、故障比例、策略成本，保存种子与原始数据 | 种子 42，四张 PNG 与 `raw_data.json`；到达率 0.24→10.00 时完成率 100%→21.7%，故障 0%→60% 时 86.7%→30.7% | `python results/experiment.py` |
| 学校模板实验报告 | 按 `report/REPORT.docx` 模板填写五项证据 | 71 段、8 表、7 图、约 5287 字；姓名关乐宜、学号 2024280203 已填，签名留空；签名页与模板固定格式逐段一致，独立成第 1 节；第 2 节为空白页；第 3 节报告正文页码从 1 起共 9 页（全文 11 页） | `python report/build_report.py`；`report/figures/` |

先失败后通过的真实记录已由 `student_tests/run_tests.py` 生成于 `student_tests/fail_then_pass.log`，详见 `student_tests/README.md`。
