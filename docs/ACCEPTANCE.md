# 验收记录

环境：Windows 11 + Python 3.12，仓库分支 `my-switch`。
所有命令都在项目根目录执行；日期为本地时间。

## 一、公开测试

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开测试全套|30 个用例全部 PASS，基础分 50|**30/30 PASS，基础功能 50.00/50**|`python run_public_tests.py`| 08a41fb |
|取消正在执行的任务|返回 `cancelled` 并释放并发位|PASS（用例 26）|同上| 08a41fb |
|故障改路 + 过期回执|下线后改派，旧回执静默丢弃，只交付一次|PASS（用例 27、30）|同上| 08a41fb |

## 二、自拟测试（student_tests/）

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|到期与完成同刻|先返回 `expire`，同一时刻的 `done` 静默|PASS|`python student_tests/run_all.py`| 08a41fb |
|分支汇合|全部前驱完成后才调度后继|PASS|同上| 08a41fb |
|满载排队与释放再调度|容量满则排队，释放后同一事件内唤醒|PASS|同上| 08a41fb |
|**取消排队中的任务**|必须回 `cancelled`，否则仿真器抛 `ValueError`|修复前 FAIL（`实际 []`）→ 修复后 PASS（unit + e2e）|`student_tests/run_before_fix.txt`、`run_after_fix.txt`| 08a41fb |
|**节点恢复上线唤醒队列**|`register` 后重新派发残留等待任务|修复前 FAIL（`实际 []`）→ 修复后 PASS|同上| 08a41fb |
|汇总|5 个用例全通过|**5/5 通过**|`python student_tests/run_all.py`| 08a41fb |

失败与修复的真实输出保存在 `student_tests/run_before_fix.txt`（3/5）与
`student_tests/run_after_fix.txt`（5/5）。

## 三、对照实验（results/）

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|四策略全量实验|产出原始数据、参数、脚本与四张图|4 个 csv + 4 张 png|`python results/sim_run.py`；`results/*.csv`、`results/fig1..4*.png`| 08a41fb |
|到达率 → 按时完成率|custom 在高负载下完成率明显领先|0.3 请求/秒：custom 100%、least_load 93.4%、random 70.3%；2.6 请求/秒：custom 90.0%、least_load 82.5%|`results/arrival_rate.csv`、`fig1_arrival_rate.png`| 08a41fb |
|节点数 → 平均服务时延|节点数增加，时延下降、完成率上升|custom：2 节点 3.91s / 85.6% → 16 节点 3.13s / 100%；同规模下 random 为 5.13s|`results/node_count.csv`、`fig2_node_count.png`| 08a41fb |
|故障比例 → 完成率|故障节点越多完成率越低|0 节点 100% → 4 节点 54%，策略间差异体现在成本|`results/offline_ratio.csv`、`fig3_offline_ratio.png`| 08a41fb |
|策略 → 单位成功成本|custom 最低|random 4.63、round_robin 4.66、least_load 3.97、**custom 2.74**|`results/strategy_cost.csv`、`fig4_strategy_cost.png`| 08a41fb |
|代评测公式比较|custom 的 P 最高|random 0.707、round_robin 0.708、least_load 0.757、**custom 0.783**|`results/README.md` 第四节| 08a41fb |

## 四、操作台（frontend/）

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|脚本演示|展示拓扑、选路、队列、故障改路、超时|3 节点 → 4 任务派发 → A0 下线后 T2/T3 退回队列 → A1 释放后接手 T2 → T3 在第 20 秒超时|`python frontend/console.py --demo`；输出留档 `frontend/demo_output.txt`| 08a41fb |
|交互模式|可手动上下线、发请求、推进时间|命令 `up/down/req/cancel/run/until/show` 均可用，界面读同一 Switch 的 `snapshot()`|`python frontend/console.py`| 08a41fb |

## 五、书面报告

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|报告正文|按学校答题纸模板写满五个评分项：原理比较、架构与协议、算法、对照实验、AI 协作|正文 1–6 章 + 参考资料 + 附录A，含 4 图 4 表，图表数据与 `results/*.csv` 一致|`report/REPORT.docx`|待填 |
|待补私人信息|姓名、学号、专业年级、PR 链接|报告首部 3 行与封面表格 3 个空格、承诺书签名日期留占位，受测版本已写入 commit `08a41fb`|搜索“【待填”|待填 |

## 六、遗留事项

- `report/REPORT.docx` 正文已写完，仍需填写本人姓名、学号、专业年级、PR 链接与承诺书签名日期。
- 填完后需重新提交报告，因为报告的“受测代码版本”指向 commit `08a41fb`。
- GitHub PR 尚未提交（需要推送 `my-switch` 分支后在网页创建 PR）。
- 本地验证均通过，无阻塞缺陷。
