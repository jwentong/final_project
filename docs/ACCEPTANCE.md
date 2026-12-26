# 验收记录（ACCEPTANCE）

## 1. 验收矩阵

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开测试（原始 stub）|失败|0/30|`python run_public_tests.py` → docs/evidence/public_stub_before.txt|v0 stub|
|公开测试（实现后）|30/30|**30/30**，基础功能 50.00/50|`python run_public_tests.py` → docs/evidence/public_after_impl.txt|v1.0|
|自拟测试（原始 stub）|失败|8 failures（8 tests）|`python -m unittest discover -s student_tests -v` → docs/evidence/student_tests_before.txt|v0 stub|
|自拟测试（实现后）|8/8|**OK（8 tests）**|同上 → docs/evidence/student_tests_after.txt|v1.0|
|正常交付一次|result 只一次|pass（test_01）|unittest|v1.0|
|故障改路 + 旧回执忽略|offline→start 新节点；旧 done 忽略|pass（test_02）|unittest|v1.0|
|取消运行/等待任务|先 cancelled，再 start 等待任务|pass（test_03）|unittest|v1.0|
|超时 + 调度|expire 后 start|pass（test_04）|unittest|v1.0|
|依赖 / 汇合|前驱完成才 start|pass（test_05）|unittest|v1.0|
|custom 不可行不派发|返回 []，tick 过期|pass（test_06）|unittest|v1.0|
|discover（含忙节点、排序）|found 升序|pass（test_07）|unittest|v1.0|
|重复请求|忽略|pass（test_08）|unittest|v1.0|
|终端操作台 demo|可显示拓扑/负载/队列/路径/结果|正常退出 0|`python frontend/app.py --demo` → docs/evidence/frontend_demo.txt|v1.2|
|8 类场景 × 5 策略 × 5 种子|custom 优于基线|自定义平均 P=0.8023；基线 0.7178–0.7398|`python results/group_benchmark.py` → results/group_scores_summary.csv|v1.1|
|四组对照实验|生成 CSV 与 4 张图|已完成|`python results/experiments.py` → results/exp1~4 及 fig1~4|v1.1|

## 2. 两次“先失败后通过”的过程

### 2.1 公开测试：0/30 → 30/30

- 初始 `student.py` 的 `step()` 返回 `None`。在未改动前运行 `python run_public_tests.py`，
  30 个用例全部 FAIL，输出“通过 0/30，基础功能 0.00/50”。
  证据：`docs/evidence/public_stub_before.txt`（原始 stub 另存于 `docs/evidence/student_stub_before.py`）。
- 完成 `student.py` 后重跑同一命令：输出“通过 30/30，基础功能 50.00/50”。
  证据：`docs/evidence/public_after_impl.txt`。

### 2.2 自拟测试：8 failures → 8 OK

- 自拟测试 `student_tests/test_switch.py`（8 个 unittest）写好后，先用原始 stub 运行：
  `Ran 8 tests … FAILED (failures=8)`，失败原因是 `AssertionError: None != [['start', 'x', 'A']]` 等。
  证据：`docs/evidence/student_tests_before.txt`。
- 实现 `student.py` 后再运行：`Ran 8 tests … OK`。
  证据：`docs/evidence/student_tests_after.txt`。

## 3. 复现命令（在 final_project 目录下）

```bash
python run_public_tests.py
python -m unittest discover -s student_tests -v
python frontend/app.py --demo
python results/experiments.py
python results/group_benchmark.py
```

## 4. 剩余问题 / 已知局限

1. 隐藏场景（H1–H8 的进阶/挑战参数）不可见，本实现只按公开协议与基础场景调参；对更紧的截止时间/更大的异构性可能仍有改进空间。
2. H4 热点业务（80% 请求集中在一个能力）严重过载：custom 的平均 P 仅约 0.32，与其它策略一样都被容量限制。
3. 在节点充足、负载较低时，custom 的成功任务平均时延有时略高于 static（实验 2 中节点数=12：custom 3.81 s vs static 3.33 s）。
4. 权重 W_* 在 seed 42 上网格搜索，并用 seed 43–45 复核（sumP 6.37–6.56，仍是 custom 最优），但不能排除对基础分布的过拟合。
5. 前端为终端界面；未实现网页版。
6. 只做了基于规则的 custom；未尝试 DQN 等学习型调度。
