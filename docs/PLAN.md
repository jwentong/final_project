# 开发计划

按依赖先后排列。每项先写验收命令，再写实现。

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|1 规格与计划|读完任务书、协议、评分公式|`docs/SPEC.md`、`docs/PLAN.md`|人工核对|完成|
|2 自拟测试|1|`student_tests/`|`python -m unittest discover -s student_tests -v`，实现前应失败|未开始|
|3 注册、发现、转发、回执|2|`student.py`|`python run_public_tests.py`|未开始|
|4 排队、依赖、取消、到期、改路|3|`student.py`|公开测试 30/30|未开始|
|5 custom 策略|4|`student.py`|`python results/score_custom.py`|未开始|
|6 操作台|4|`frontend/`|`python frontend/console.py`|未开始|
|7 四组对照实验|5|`results/`|`python results/run_experiments.py`|未开始|
|8 验收记录与报告|1–7|`docs/ACCEPTANCE.md`、`report/REPORT.docx`|对照 SPEC 第 7 节逐项检查|未开始|

## 顺序上的考虑

- 先把协议做对再调策略。协议错误会让整组得 0，策略只影响性能分。
- custom 的参数在一组种子上确定，用另一组没参与调参的种子检查，避免只对见过的数据有效。
- 实验脚本固定种子和输入，图和报告里的数字都从 `results/` 的原始数据生成。
