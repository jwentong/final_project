# 学生自拟测试

从项目根目录执行（Python 3.12）：

```bash
python -m unittest discover -s student_tests -v
```

- test_p1_single_exchange.py：指定接收端、忙节点发现、错误回执、唯一交付、能力更新和占用保留。
- test_p2_boundaries.py：取消释放与跳过未就绪依赖、同刻到期优先、多任务排队、故障改路、动态扩容、并行汇合。

在编写相应功能之前真实执行测试，保留 docs/evidence/p1_before.txt、p2_before.txt；实现后保留 p1_after.txt、p2_after.txt。教师原始公开测试请另运行 `python run_public_tests.py`。

P3 新增 test_p3_custom_policy.py：不可行节点过滤、等待可行节点、截止时间相等及静态基准不变、指定目标约束、并列可重复性。初始失败记录与通过记录见 docs/evidence/p3_before.txt 和 p3_after.txt。

P4 新增 test_p4_console.py：实际 Switch 的演示状态、能力查询和指定节点、故障改路及旧回执隔离、到期及取消、协作与动态节点、HTTP 响应和会话导出。全部测试结果见 docs/evidence/p4_backend_tests.txt。另有 frontend/test_frontend_logic.js（真实 HTTP + DOM 桩）和 frontend/test_ui.py（可选浏览器测试）。

P5 test_p5_experiment.py 新增四项：业务序列/时限控制变量、排队时延计入实际服务时延、中断派发费用计入成本、无成功时延和成本为空值。完整回归记录见 docs/evidence/p5_regression.txt。

最终回归命令为 python -m unittest discover -s student_tests。test_review.py、test_priority.py 和 test_medium.py 补充重接、缩容、旧事件过滤、分项选路、动态服务发现、依赖失败与会话重放等检查。
