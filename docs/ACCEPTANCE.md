# 验收记录

环境：Windows 11，Python 3.12.15，课程仓库 `jwentong/final_project` 的 fork `fruin6767/final_project`，分支 `my-switch`，PR：https://github.com/jwentong/final_project/pull/11 。所有命令在项目根目录执行。

## 验收条件逐项核对

|场景|预期|实际|命令及证据路径|版本或原始证据|
|---|---|---|---|---|
|A1 公开用例|`通过 30/30`|本地 `通过 30/30，基础功能 50.00/50`；GitHub 机器人（Docker，python:3.12-slim）对提交 0346d522 的评论同为「通过 30/30，基础功能 50.00/50」|`python run_public_tests.py`；PR #11 的机器人评论|本版|
|A2 基准模式与课堂参考值一致（H8，种子 42）|random 93.5% / 5.93；round_robin 90.67% / 5.94；least_load 93.5% / 5.49|random 0.935 / 5.932；round_robin 0.9067 / 5.945；least_load 0.935 / 5.487，全部一致|`python demo.py --group 8 --size 600 --seed 42`|本版|
|A3 custom 在 8 类场景无协议错误|0 次非法调度 / 非法终态 / 未处理回执|8 类 × 10 个种子（42、1–9）全部 0 次协议错误|`python results/evaluate.py`；原始数据 `results/data/evaluate_10seeds.json`|本版|
|A4 custom 的 P 不低于三种基准策略|每类场景 custom 均值最高|默认 10 个种子分别得到 H1 3.556、H2 3.572、H3 3.479、H4 2.355、H5 3.194、H6 3.558、H7 3.456、H8 3.439。未舍入均值合计 26.61，最佳单一基准 random 为 25.28|`results/data/evaluate_10seeds.json`|本版|
|A5 边界行为（取消、重复请求、过期回执、前驱失败、到期与完成同刻等）|符合 SPEC 第 5 节|30 个自拟测试全部通过，包括跨能力唤醒、过载筛选和零成本|`python student_tests/run_tests.py`|本版|
|A6 操作台|能发起请求、切换节点上下线，显示拓扑、路径、负载、队列、结果，数据来自真实 Switch|本版操作台的四节点演示中，A 下线后 T1 改派给 D，只交付一次。报告中的双节点示例使用 A 和 B。|`python frontend/console.py`，说明见 `frontend/README.md`|本版|
|响应长度与耗时|单次响应 < 64 KiB、< 4 s|H2（2000 请求）单次响应最大 < 8 KiB（自拟测试）；本次 custom 单组进程内仿真最长约 0.23 s|`student_tests/run_tests.py`、`results/data/evaluate_10seeds.txt`|本版|
|可复现性|同一输入两次运行结果一致|random 模式两次运行动作序列完全一致；H8 种子 42 三次运行均为 3.549 分|`student_tests/run_tests.py`、`results/evaluate.py --group 8 --seeds 42`|本版|

## 先失败后通过的记录

`python student_tests/regress.py` 把 `student.py` 复制到临时目录并注入缺陷，再运行对应测试（本版复跑输出）：

~~~text
[预期失败] 初始骨架版本（课程仓库 7bb6e88）
    FAILED (failures=1)
[预期失败] 缺陷 A：done 事件不核对当前执行者（旧回执被当作有效回执）
    FAILED (failures=1)
[预期失败] 缺陷 B：利用率只统计已累积占用，看不到同一时刻刚派发的任务
    FAILED (failures=1)
[正式代码通过] 以上测试在当前 student.py 上
    OK
回归证据完整
~~~

1. 公开测试：初始骨架版本 `step()` 返回 `None`，`run_public_tests.py` 输出 `通过 0/30`；实现协议层后输出 `通过 30/30`。
2. 缺陷 A 对应自拟测试 `test_stale_receipt_after_reroute_is_ignored_and_delivery_is_single`：注入后 A 的旧回执被当作有效回执，测试失败；正式代码返回 `[]`，通过。
3. 缺陷 B 对应自拟测试 `test_custom_splits_simultaneous_tasks_over_identical_nodes`：注入后同一时刻的两个任务被压到同一个节点，测试失败；正式代码各占一个节点，通过。

## 性能对照与局限

- `python results/compare_versions.py` 对原提交 `cd2af9d` 和当前实现交替回放相同场景。原始数据保存在 `results/data/comparison.csv`。默认 80 组用时从 7.62 秒降至 2.80 秒，得分从 26.458 升到 26.609。复测种子 101–110 的 80 组用时从 8.15 秒降至 2.84 秒，得分从 26.524 升到 26.672。耗时含仿真器，受本机负载影响。
- H4 的按时完成率仍为 45.275%，归一化时延从 0.823 降至 0.751。相同技能的空位数量限制了吞吐量。H2 的单位成功成本从 5.34 降至 4.63，公平指数从 0.993 降至 0.896。
- 所有分数均按公开场景生成规则计算。种子用于开发和回放，不能据此推断私有种子的确切得分。PR 机器人的历史记录只对应注明的提交。
