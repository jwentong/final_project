# 开发计划

| 任务 | 前置条件 | 实现文件 | 验收命令 | 完成情况 |
|---|---|---|---|---|
| 阅读协议与写规格计划 | 无 | docs/SPEC.md, docs/PLAN.md | git log | 已完成，代码与文档待提交 |
| 实现注册/发现/路由/结果交付 | SPEC | student.py | python run_public_tests.py | 已完成，30/30，待提交 |
| 实现排队/容量/故障改路/取消/依赖/同刻优先级 | 基础实现 | student.py | python run_public_tests.py | 已完成，30/30，待提交 |
| 修正上线重调度、浮点时间兼容 | 基础实现 | student.py | python run_public_tests.py | 代码已完成，待替换后验证 |
| 跑通仿真演示与 custom 策略调优 | student.py | student.py | py -3.12 -B demo.py --group 1 --size 20 --seed 42 --trace | 已跑通 H1/H6/H7/H8，待写入 results/ |
| 自拟测试 T1：目标节点恢复后立即派发 | 修正上线重调度 | student_tests/ | 直接运行测试脚本 | 待做，作为先失败后通过记录 |
| 自拟测试 T2：浮点时间戳推进 | 修正时间解析 | student_tests/ | 直接运行测试脚本 | 待做，作为先失败后通过记录 |
| 自拟测试 T3：旧回执与唯一交付 | 基础实现 | student_tests/ | 直接运行测试脚本 | 待做，常规通过记录 |
| 实现前端操作台 | student.py | frontend/ | 启动命令写入 frontend/README.md | 待做 |
| 编写对照实验脚本并生成四张图 | simulator.py | results/ | python results/experiment.py | 待做 |
| 填写 AI 日志与验收记录 | 以上完成 | docs/AI_LOG.md, docs/ACCEPTANCE.md | 检查文件 | 待做 |
| 填写学校 Word 报告 | 以上完成 | report/REPORT.docx | 检查文件 | 待做 |
| 提交 PR | 全部完成 | Git 仓库 | Compare & pull request | 待做 |
