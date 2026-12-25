# 验收记录

验收环境：Windows，Python 3.12（`E:/software/Python312/python.exe`），项目根目录 `final_project/`。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开测试 30 项|全部通过|通过 30/30，基础功能 50.00/50|`python run_public_tests.py`；`docs/evidence/run_public_tests.txt`|75c55d1|
|自拟测试首轮（custom 尚无截止倾斜与可行性过滤）|暴露 2 处缺陷|6 项中 2 项 FAIL，退出码 1|`python -m unittest discover -s student_tests -v`；`docs/evidence/run_tests_fail.txt`|fd69e9a（测试）/ f72fd4b（被测代码）|
|自拟测试修复后|全部通过|6 项全部 OK，退出码 0|同上；`docs/evidence/run_tests_pass.txt`|75c55d1|
|演示：并发、排队与故障改路|A 下线后 T1 改派 B，旧回执被忽略，四个任务全部按时完成|demo 后 waiting=[T1]、active={T2:B,T3:C,T4:D}；推进到 t=10 全部 done，T1 路径 A→B|`POST /api/action {"op":"demo_tasks"}` 后 `{"op":"advance","dt":10}`；`frontend/README.md`|2962944|
|八类场景泛化|custom 综合分不低于基线|H1、H2、H3、H5、H6、H7、H8 领先；H4 瓶颈场景四种策略完成率均约 44%–45%，custom 略低 0.25 个百分点|`python results/run_experiments.py`；`results/data/exp5_eight_groups.csv`、`figures/fig5_p_score_by_group.png`|2962944|

## 先失败后通过的过程

1. 在提交 `f72fd4b` 的实现上编写 6 个自拟测试并运行，`test_custom_prefers_urgent_waiting_task` 与 `test_custom_skips_dispatch_that_cannot_finish_before_deadline` 失败，失败输出与测试一起提交为 `fd69e9a`。
2. 在 `75c55d1` 中为 custom 增加 `now+delay<deadline` 可行性过滤与 `0.2×deadline+0.8×arrival` 等待优先度，重跑自拟测试 6/6 通过，保存 `run_tests_pass.txt`。

## 剩余问题与限制

- H4（资源严重不足的瓶颈场景）下 custom 相对 least_load 无优势（P 0.3476 对 0.3501），提升空间受限于总容量；该场景作为算法反例写入报告。
- 工作负载为独立指数到达，不含相关性与重尾；custom 权重在公开场景上调参，对私有场景存在过拟合风险。
- 网页操作台为单进程内存状态，服务重启即清空，不提供持久化；仅面向本地演示。
