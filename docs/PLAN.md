# 开发计划

本项目以教师提供的初始版本 7bb6e88 为基础，在 my-switch 分支进行开发。按照先明确系统规格和验收条件，再进行程序实现与测试的顺序完成各项任务。

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| 环境配置及项目初始化 | 安装 Python 3.12 和 Git | 项目仓库 | `git status` | 已完成 |
| 运行教师基准演示 | 完成项目初始化 | demo.py | `py -3.12 demo.py --baseline --trace` | 已完成，三种策略按时完成率均为87.5% |
| 运行初始公开测试 | 完成项目初始化 | run_public_tests.py | `py -3.12 run_public_tests.py` | 已完成，初始测试结果为0/30 |
| 编写系统规格与开发计划 | 阅读项目任务书和交换协议 | docs/SPEC.md、docs/PLAN.md | `git show --stat 033ecd5` | 已完成，提交编号033ecd5 |
| 编写自拟测试 | 已提交系统规格与开发计划 | student_tests/test_switch.py | `py -3.12 -m unittest discover -s student_tests -v` | 已完成，提交编号98d0dba，初始失败记录已保存 |
| 实现节点注册与服务发现 | 完成自拟测试及初始失败记录 | student.py | `py -3.12 run_public_tests.py` | 已完成，提交编号cb5297c |
| 实现任务派发、结果交付与状态快照 | 完成节点注册与服务发现 | student.py、student_tests/check_stage1.py | `py -3.12 -m student_tests.check_stage1` | 已完成，第一阶段专项验收通过 |
| 实现并发控制、等待队列与资源释放 | 完成基本任务接续 | student.py | `py -3.12 run_public_tests.py` | 基本功能已完成，相关自拟测试通过 |
| 实现任务超时、取消、重复请求处理 | 完成任务状态管理 | student.py | `py -3.12 run_public_tests.py` | 已完成，第25、26、28项通过，提交编号5cd756b |
| 实现节点故障改路及过期回执处理 | 完成资源管理 | student.py | `py -3.12 run_public_tests.py` | 基本功能已完成，相关自拟测试通过 |
| 实现任务依赖及并行汇合 | 完成等待队列管理 | student.py | `py -3.12 run_public_tests.py` | 基本功能已完成，公开测试第22至24项通过 |
| 实现五种调度策略 | 完成基本交换功能 | student.py | `py -3.12 demo.py --group 1 --size 20 --seed 42 --trace` | 已实现五种策略，版本ef9e435 |
| 完成公开测试与自拟测试验证 | 完成交换机核心功能 | student.py、student_tests/test_switch.py | `py -3.12 -m unittest discover -s student_tests -v`、`py -3.12 run_public_tests.py` | 公开测试30/30，自拟测试3/3，专项回归6/6，受测版本ef9e435 |
| 开发本地网页操作台 | 核心接口及状态快照可正常使用 | frontend/、student_tests/evidence/frontend_tests.txt | `py -3.12 -m frontend.app`、`py -3.12 -X utf8 -m frontend.check_console` | 已完成。人工核对六个场景的任务、拓扑与事件日志，自动化检查 10/10 通过，版本 9451788 |
| 进行大规模仿真及自定义策略优化 | 完成五种调度策略 | student.py、results/ | `py -3.12 demo.py --group 8 --size 600 --seed 42` | 两组演示及四组对照实验均已完成。保留原权重，记录低容量场景下的局限，见 731b882 |
| 完成调度策略对照实验 | 确定实验参数及控制变量 | results/compare.py、results/charts.py、results/data/、results/figures/ | `py -3.12 -m results.compare --check` | 已完成。21 个实验点共运行 84 次仿真，逐任务记录、汇总表和四张图复现一致，提交 731b882 |
| 整理 AI 协作记录与验收记录 | 根据实际开发过程持续记录 | docs/AI_LOG.md、docs/ACCEPTANCE.md | `git log --oneline` | 已记录至 731b882 的对照实验及本机复现，后续补充报告与提交检查 |
| 完成项目报告及最终提交 | 完成功能实现、测试与实验分析 | report/REPORT.docx 及相关项目文件 | `git status`、`git log -1 --oneline` | 待完成 |

## 一、自拟测试计划

计划设计以下三个测试场景。

1. 满载排队与资源释放测试，验证节点满载时的任务排队及资源释放后的重新调度。
2. 截止时间与完成时刻相同的边界测试，验证超时处理的优先级。
3. 故障改路与旧回执测试，验证节点下线后的重新派发及结果唯一交付。

在交换机程序实现前运行自拟测试，保留至少两个测试先失败后通过的真实记录，并注明运行命令、证据路径和对应提交编号。

## 二、对照实验计划

选择 random、round_robin、least_load 和 custom 四种调度策略进行对照实验。每个实验点使用相同的业务输入和随机种子，确保实验结果具有可比性。

| 实验内容 | 自变量 | 评价指标 |
|---|---|---|
| 不同到达率下的性能比较 | 请求到达率 | 按时完成率 |
| 不同节点数量下的性能比较 | 节点数量 | 平均服务时延及成功率 |
| 不同故障比例下的性能比较 | 故障节点比例 | 完成率 |
| 不同调度策略的成本比较 | 调度策略 | 单位成功任务成本 |

调整到达率时保持每个任务的允许时长不变。计算平均服务时延时仅统计成功任务。故障实验固定业务请求并记录故障发生时刻。单位成功任务成本包含失败及重试产生的费用，无成功任务时标记为无可用数据。

实验提交为 `731b882`。前三组分别设置 8 个到达率、5 个节点数和 7 个故障比例，第四组采用教师的 Group 8 混合业务场景。每个实验点下，四种策略分别处理同一批 600 个请求，固定种子为 42。实验参数及复现方法见 [实验说明](../results/README.md)，本机复现输出保存在 `student_tests/evidence/experiment_check.txt`。

报告中每张图至少引用一组实测数据解释趋势。分析时延时同步比较成功率，并说明 12 个节点下 custom 的时延较短但完成数较少这一现象。

## 三、验收与提交计划

1. 核对全部公开测试结果及自拟测试结果。
2. 验证操作台显示内容与交换机状态及真实事件日志一致。
3. 整理 AI 协作记录、独立验证过程及对应提交编号。
4. 使用学校提供的 Word 模板完成实验报告，包含原理比较、架构与协议、调度算法、对照实验及 AI 协作与独立验证。
5. 向教师仓库 main 分支提交一个开放的 Pull Request，并在报告中注明 PR 链接及受测代码版本。
6. 按课程要求提交 A4 双面打印的纸质报告。
