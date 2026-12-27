# 验收记录

环境：Windows，Python 3.12.14（工作区捆绑运行时），课程仓库 `my-switch` 本地分支。基线导入提交 `31e38d7ecdf51a89a7b012be568bcd360e0f5386`；被测实现提交 `600173f3739bc6fee2563b3dbcbc7fa82108b62c`。`student.py` 的 SHA-256 写在每份 `results/raw/*.json` 的 `code` 字段中。

## 逐项记录

| 场景 | 预期 | 实际 | 命令及证据路径 | 提交编号 |
|---|---|---|---|---|
| 初始基线 | 未实现接口，0/30 | 0/30，每个事件返回 `None` | `python run_public_tests.py`；`docs/evidence/公开测试_初始_0of30.txt` | `31e38d7`（上游原样） |
| 初版协议实现 | 30/30 | 29/30；仅第 24 项并行汇合失败：t=0 派给 delay=2 的节点，t=3 的合法晚到回执被“必须等于 finish”误拒 | `python run_public_tests.py`；`docs/evidence/公开测试_初版_29of30.txt` | 开发中间态，见 `docs/AI_LOG.md` 第 2 条 |
| 回执条件修正（第一次先失败后通过） | 当前执行者、非早于预计完成时刻的回执应交付 | 旧条件自拟测试失败 `[] != [["result","T1"]]`；改为 `time < finish` 才拒绝后通过 | 旧规则复现 `docs/evidence/自测_回执回归_修复前.txt`；最终 `自测_最终_8of8.txt` 与 `公开测试_最终_30of30.txt` | `600173f` |
| 查询时到期的补派（第二次先失败后通过） | `t=5` 的 `discover` 遇到 T1 到期，应返回 `expire T1`，再 `found [A]`，再 `start T2 A` | 修复前只有 `expire, found`，T2 仍等待；改为所有事件结算后统一派发，8/8 通过 | `python -m unittest discover -s student_tests -v`；`docs/evidence/自测_修复前_7of8.txt`、`自测_修复后_8of8.txt` | `600173f` |
| 旧回执与同 ID 恢复 | 早于当前预计完成时刻的旧回执不得交付；当前回执只交付一次 | 自拟第 3 项通过；公开第 30 项通过 | `student_tests/test_switch.py`；`docs/evidence/自测_最终_8of8.txt` | `600173f` |
| 重注册保留占用 | 新报价生效、原在途 T1 仍按 delay=4 在 t=4 完成；第二个任务可用新增并发位 | 自拟第 4 项通过 | 同上 | `600173f` |
| 取消、队列、依赖 | `cancelled` 先于补派；失败前驱阻止汇合；全部节点下线后任务保留 | 自拟第 5–8 项通过；公开第 18–26 项通过 | 同上；`docs/evidence/公开测试_最终_30of30.txt` | `600173f` |
| 最终公开功能 | 30/30，50.00/50 | 30/30，50.00/50 | `python run_public_tests.py`；`docs/evidence/公开测试_最终_30of30.txt` | `600173f` |
| 四策略课程演示 H8 seed42 | 四个模式均合法完成并输出指标 | random/round_robin/least_load/custom 均完成；关键值见下表与 `results/derived/fig4_cost_summary.csv` | `python demo.py --group 8 --size 600 --seed 42`；`docs/evidence/课程demo_H8_seed42.txt` | `600173f` |
| 受控实验与原始数据 | 四组共 640 次运行成功结束，逐次费用分解守恒 | 640 次均正常返回；观测器断言每次成功计数、总费用和三项费用分解一致 | `python results/experiments.py`；`docs/evidence/实验运行日志.txt`；`results/raw/*.json` | `600173f` |
| 四张图与汇总表 | 固定数据重绘可重现，坐标轴/图例/单位齐全 | 生成 4 张 PNG：1800×1100、1800×1160、1800×1100、1800×1100；人工逐图查读 | `python results/plot_results.py`；`results/figures/`、`results/derived/` | `600173f` |
| 操作台 | 同一 Switch、发起请求、节点上下线、显示路径/负载/队列/结果 | 通过 HTTP 提交 9 项并单步；B 下线后 T1 第二次派到 A、T6 改派 C，费用 38→51；B 恢复后在线且无重复交付 | `python frontend/server.py --no-browser`；`docs/evidence/操作台_API验收.txt`；`frontend/README.md` | `600173f` |
| 代码卫生与可导入性 | 仅标准库/`baselines`；语法正确；不输出协议外 stdout | `student.py` 无调试输出；`py_compile` 通过；`app.js` Node 语法检查通过 | `docs/evidence/操作台_API验收.txt`、`公开测试_最终_30of30.txt`、`自测_最终_8of8.txt` | `600173f` |

## H8 / seed42 最终实测

| 策略 | 按时成功/600 | 派发次数 | 按时完成率 R | 归一化时延 L | 单位成功成本 C | Jain J | 本地 P |
|---|---:|---:|---:|---:|---:|---:|---:|
| random | 561 | 587 | 0.9350 | 0.3871 | 5.9323 | 0.7606 | 0.7600 |
| round_robin | 544 | 578 | 0.9067 | 0.3769 | 5.9449 | 0.7683 | 0.7449 |
| least_load | 561 | 583 | 0.9350 | 0.3316 | 5.4866 | 0.6881 | 0.7739 |
| custom | 593 | 597 | 0.9883 | 0.2352 | 4.1990 | 0.6845 | 0.8763 |

L、C、J 与 P 按课程 `SCORING.md` 的口径；P 是本地公式计算，不是教师隐藏评测得分。原始值见 `results/raw/official_benchmark.json`。

## 保留的失败→通过证据

1. **回执过严**：公开初版 `29/30`；为隔离问题，自拟“晚到回执仍应交付”并在旧 `time != finish` 条件下复现失败（`自测_回执回归_修复前.txt`），改为只拒绝 `time < finish` 后该测通过，公开回到 30/30。本记录不把复现日志说成最初那一次运行；最初运行是公开初版的 29/30。
2. **查询跳过了到期后的调度**：自拟测试在最终候选实现上实际失败一次（`自测_修复前_7of8.txt`），删除 `kind != "discover"` 的限制后通过（`自测_修复后_8of8.txt`）。

## 剩余问题与未完成的外部动作

- 本地已建立 `my-switch` 分支与 `origin=https://github.com/alvin11vct11/final_project.git` 配置，但尚未认证、推送或发起公开 PR。报告中的 PR 链接只能由本人推送后在 GitHub 取得并回填；不得编造。
- 纸质报告需本人检查打印效果、A4 双面打印；诚信承诺书必须本人手写签名和日期，电子档不附签名。未在打印店实机打印。
- 操作台已通过 API、状态与动作验证，前端 JS/CSS 语法通过。当前受控桌面里的 Edge 渲染窗口对本机最小静态 HTML 探针也只显示空白，因此没有把浏览器像素级截图当作已验证证据；这不等于已发现页面显示缺陷，但真实图形界面观感仍待本人在正常浏览器打开确认。
- 隐藏评测没有运行，也不可用本地 seeds 的结果推断其分数。自定义策略在部分场景并不优于基线，详见报告反例。
