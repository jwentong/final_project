# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开测试 30 项|30/30|30/30，基础功能 50.00/50|python run_public_tests.py|3b91da7|
|自拟测试 3 项|全部通过|Ran 3 tests OK|python -m unittest discover -s student_tests|3b91da7|
|四策略仿真|无协议错误|四策略输出完成率、成本、公平性|python demo.py --group 1 --size 20 --seed 42|3b91da7|
|四组实验|生成数据与 4 图|results/data.json 与 fig1–fig4|python results/run_experiments.py|3b91da7|

## 先失败后通过记录

1. 阶段 2 公开测试：用例 25 tick、26 cancel 失败；阶段 3 实现后 30/30（python run_public_tests.py）。
2. 阶段 4 自拟测试：test_recover_reschedules_waiting 失败，register 返回 [] 而非 [["start","x","A"]]；修复后 3 项全部通过（python -m unittest discover -s student_tests）。

## 剩余问题

- 报告正文待填写，PR 3b91da7。
