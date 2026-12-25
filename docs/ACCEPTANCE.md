# 验收记录（ACCEPTANCE）

## 1. 公开测试

- 命令：`python run_public_tests.py`
- 预期：30/30，基础功能 50.00/50
- 当前结果：通过
- 受测版本：`6a4a3bb` 及 custom 修改后的本次提交
- 证据：终端输出（本地可复现）

## 2. 自拟测试：先失败

- 命令：`python student_tests\test_custom.py 2>&1 | Tee-Object -FilePath student_tests\evidence\custom_before.txt`
- 预期：3 项 FAIL
- 实际：`Ran 3 tests ... FAILED (failures=3)`
- 证据路径：`student_tests/evidence/custom_before.txt`
- 受测代码版本：`6a4a3bb`

## 3. 自拟测试：后通过

- 命令：`python -X utf8 student_tests\test_custom.py 2>&1 | Tee-Object -FilePath student_tests\evidence\custom_after.txt`
- 预期：3 项 OK
- 实际：`Ran 3 tests ... OK`
- 证据路径：`student_tests/evidence/custom_after.txt`
- 受测代码版本：custom 修改后的本次提交

## 4. 关键验收点

- 注册与重复注册：通过
- 发现包含忙节点、按 ID 升序：通过
- 指定派发、无路由拒绝：通过
- 满载排队、释放再调度、容量为二、释放归属：通过
- 等待前驱、串行唤醒、并行汇合：通过
- 超时、取消、故障改路、重复请求、运行快照、过期回执：通过
- 旧回执忽略、任务只交付一次：通过
- custom：能按时完成优先、低负载优先、无可用节点不盲目派发：通过自拟测试

## 5. 复现命令汇总

```powershell
cd C:\Users\53490\final_project
python run_public_tests.py
python -X utf8 student_tests\test_custom.py

```
## 6. 对照实验与图表

- 命令：
  - `python -X utf8 results\run_experiments.py --groups 1 2 3 4 5 6 7 8 --seeds 42`
  - `python -X utf8 results\run_param_experiments.py`
- 数据文件：`results/raw_metrics.json`（40 条记录）、`results/param_results.json`
- 图表文件：
  - `results/fig1_arrival_rate.png` / `.svg`
  - `results/fig2_node_latency.png` / `.svg`
  - `results/fig3_offline_rate.png` / `.svg`
  - `results/fig4_strategy_cost.png` / `.svg`
  - `results/figures.html`
- 受测代码版本：`ff067e0`、`45a22db`
- 结论：8 类场景无协议错误；`custom` 在 7 类 P 值第一、G3 持平；加权单位成功成本 5.54 最低。

## 7. 前端操作台

- 启动命令：`python -X utf8 frontend\app.py`
- 地址：`http://127.0.0.1:8000`
- 验证：正常路径 t=1 `start A`，t=5 `result T1`；故障路径 t=3 改派 B，t=5 旧回执忽略，t=7 `result T1`，快照最终 `online=["B"]`、`active={}`、已交付 `["T1"]`。
- 受测代码版本：`43782f6`

## 8. PR 与最终交付

- PR 链接：`https://github.com/jwentong/final_project/pull/17`
- 目标分支：`jwentong/final_project:main`
- 源分支：`cheese-odtcn/final_project:my-switch`
- 标题：`现代交换期末-肖昶烨-2024280243`
- 最终公开测试：`通过 30/30，基础功能 50.00/50`
- 说明：公开 PR 不含手写签名或签名扫描件；签名页留存并按课程通知另行提交。