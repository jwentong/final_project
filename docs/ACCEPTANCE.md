# 验收记录

## 1. 验收环境与版本

- 操作系统：Windows 11，Python 3.13.1（兼容 Python 3.12 语法，仅用标准库；实验绘图使用 matplotlib）
- 代码版本：`3fe8168`（`student.py` 最终版）；前端 `c045f5f`；实验 `1274f53`；报告与提交：`864dc9e` 及后续文档提交；PR [#18](https://github.com/jwentong/final_project/pull/18)
- 运行约束自检：`student.py` 单文件约 12.9 KB，导入 `random` 与 `baselines.choose`；无任何 `print`；H2 2000 请求场景单事件响应时间远小于 4 秒、响应体远小于 64 KiB。

## 2. 验收结果总表

| 场景 | 预期 | 实际 | 命令及证据路径 | 提交编号 |
|---|---|---|---|---|
| 公开测试 30 项 | 30/30，基础功能 50.00/50 | 30/30，基础功能 50.00/50 | `python run_public_tests.py`；`student_tests/evidence/public_tests_30_of_30.txt` | `3fe8168` |
| 自拟测试 7 项 | 全部通过 | `Ran 7 tests ... OK` | `python -m unittest discover -s student_tests -p "test_*.py" -v`；`student_tests/evidence/student_tests_all_pass.txt` | `3fe8168` |
| 回归 A：`tick` 无 id | 修复前失败、修复后通过 | 修复前 `[] != [['expire','T1'],...]`；修复后 `ok` | 见第 3 节；`student_tests/evidence/fail_tick_without_id.txt`、`pass_tick_without_id.txt` | `8143365` |
| 回归 B：旧回执 | 修复前失败、修复后通过 | 修复前 `[['result','x']] != []`；修复后 `ok` | 见第 3 节；`student_tests/evidence/fail_stale_receipt.txt`、`pass_stale_receipt.txt` | `8143365` |
| 单次交换演示（示例拓扑） | 注册 A/B/C/D/E，T1/T2/T3 派发，T4 等待前驱 T3，推进后全部交付 | 初始 active `{T1:A,T2:B,T3:C}`、waiting `[T4]`；自动推进到 t=6s 时 4/4 成功，单位成本 3.5 | `python frontend/app.py` 或 `python demo.py --group 1 --size 20 --seed 42` | `c045f5f` |
| 四组对照实验 | 脚本可一键复现，生成原始 CSV、参数 JSON 与 ≥4 张图 | 生成 `results/data/*.csv` 8 个、`parameters.json`、`fig1`–`fig5` | `python results/run_experiments.py`；`results/README.md` | `1274f53` |
| 八类场景 10 种子估计 | 全部合法完成，估算隐藏分尽量高 | 平均 P=0.7975，估算隐藏得分 26.35/30；H1–H8 无协议错误 | `python results/evaluate_hidden_like.py`；`results/hidden_like_eval_10seeds.txt` | `3fe8168` |
| 报告图表一致性 | 报告数字与 CSV 一致 | 图 1–图 5 均由脚本生成，报告引用 `results/data/*_summary.csv` 数字 | `python results/run_experiments.py` 重跑后核对 | `1274f53` |
| Word 报告 | 保留学校答题纸与诚信承诺书，正文 20 页，目录页码与 Word 实际分页一致，封面填写真实信息，附录 B 含 PR 链接 | Microsoft Word 统计 22 页；42 条目录条目与 Word 导出 PDF 实际页码 0 误差；封面为“张志伟 / 2024280016 / 24通信”；附录 B 含 PR #18 链接 | `report/REPORT.docx`、`report/REPORT_preview.pdf`；Word COM 更新域并导出核对 | `711a1a0`、`864dc9e` |
| GitHub 开放 PR | 推送到个人 Fork 的 `my-switch` 分支，向 `jwentong/final_project:main` 创建标题为“现代交换期末-张志伟-2024280016”的开放 PR，机器人公开评测 30/30 | PR [#18](https://github.com/jwentong/final_project/pull/18) 状态 open、mergeable=true；机器人评论“公开评测 864dc9e0 … 通过 30/30，基础功能 50.00/50” | `gh api repos/jwentong/final_project/pulls/18`；机器人评论链接见 PR | `864dc9e` |

## 3. 两次测试先失败后通过的过程

### 3.1 回归 A：`tick` 不带任务 id 时必须检查所有到期任务

- **初始问题**：首版 `_tick` 读取 `event.get("id")`，当 `tick` 不带 `id` 时直接返回 `[]`。公开用例 25 第 3 步期望 `[["expire","x"]]`，实际 `[]`，公开测试 29/30。
- **复现命令**：临时把 `student.py` 的 `_tick` 替换为“只处理带 id 任务”的旧逻辑，执行
  `python -m unittest student_tests.test_switch.SwitchTests.test_tick_without_id_expires_all_due_tasks -v`
- **失败输出**：`AssertionError: Lists differ: [] != [['expire', 'T1'], ['expire', 'T2'], ['start', 'T3', 'A']]`（完整日志 `student_tests/evidence/fail_tick_without_id.txt`，退出码 1）。
- **修复**：`_tick` 扫描所有 `state in (waiting, running)` 且 `deadline <= now` 的任务，按 `seq` 排序后批量 `expire`，释放资源后在同一响应中调度可运行任务。
- **通过输出**：`Ran 1 test ... OK`（`student_tests/evidence/pass_tick_without_id.txt`，退出码 0）；公开测试 30/30。
- **关联提交**：`8143365`（首版实现）、`3fe8168`（最终版保持修复）。

### 3.2 回归 B：下线改派后的旧回执必须被忽略，结果只能交付一次

- **初始问题**：如果 `_done` 只判断“任务处于 running”而不核对当前执行者，旧节点 A 的迟到回执会在 B 执行期间被误收为 `result`，并错误释放 B 的并发位，造成重复交付或资源错乱。
- **复现命令**：临时把 `_done` 改为“只检查任务状态、从 `task['node']` 取节点”的旧逻辑，执行
  `python -m unittest student_tests.test_switch.SwitchTests.test_stale_receipt_ignored_and_result_delivered_once -v`
- **失败输出**：`AssertionError: Lists differ: [['result', 'x']] != []`（完整日志 `student_tests/evidence/fail_stale_receipt.txt`，退出码 1）。
- **修复**：`_done` 要求 `task["state"] == "running"` 且 `task["node"] == event["agent"]`，节点不在线或执行者不匹配均返回 `[]`；有效回执交付后把任务置为终态并释放当前节点并发位。
- **通过输出**：`Ran 1 test ... OK`（`student_tests/evidence/pass_stale_receipt.txt`，退出码 0）；公开用例 30 通过。
- **关联提交**：`8143365`、`3fe8168`。

## 4. 其他关键边界自测

| 自测用例 | 结果 | 证据 |
|---|---|---|
| 下线任务按原到达顺序回队并改派 | 通过 | `student_tests/evidence/student_tests_all_pass.txt` |
| 取消运行中任务先返回 `cancelled` 再派发下一任务 | 通过 | 同上 |
| 根任务→并行分支→汇合任务 | 通过 | 同上 |
| `custom` 不启动无法在截止前完成的任务 | 通过 | 同上 |
| `discover` 包含忙节点且支持 target 过滤 | 通过 | 同上 |

## 5. 已知限制与剩余事项

1. **H4 热点场景得分天然偏低**：80% 请求集中到 1 类能力，该类节点总服务能力有限；按截止期匹配槽位的容量上界计算，实测按时完成率已接近上界，继续调参空间很小。
2. **图 2 低节点数时 `custom` 成功任务平均耗时略高**：因为 `custom` 救回了更多原本会超时的任务（成功率 68.4% vs `least_load` 63.9%），成功集合不同；报告已明确区分“成功任务平均耗时”与评分公式的归一化时延。
3. **个人身份信息与 GitHub 推送**：已完成。`report/REPORT.docx` 封面为张志伟 / 2024280016 / 24通信，附录 B 已写入 PR #18 链接；`my-switch` 已推送至 `z05217464-dotcom/final_project`，开放 PR #18 目标为 `jwentong/final_project:main`。
