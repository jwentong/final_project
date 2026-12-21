# 自拟测试

在项目根目录运行：

```bash
python -m unittest discover -s student_tests -t . -v
```

|文件|检查内容|
|---|---|
|`test_first_exchange.py`|第一阶段验收：查询能力、指定节点派发、回执只交付一次|
|`test_failover.py`|任务书图 2 的正常路径与故障路径|
|`test_stale_receipt.py`|节点下线又恢复后的旧回执，以及恰好在截止时刻到达的回执|
|`test_dependency.py`|前驱失败后，后继逐级拒绝，释放出的并发位马上给别的任务|
|`test_random_events.py`|随机混合注册、下线、取消、改容量、指定节点，逐步核对规格第 5 节的约束|
|`test_console.py`|操作台与交换机状态一致，日志可重放，HTTP 接口正常|
|`test_scenarios.py`|8 类场景、五种策略在教师仿真器中都合法，且结果可重复|

`logs/` 按时间顺序保存运行输出。输出里的本机绝对路径换成了相对路径，其余内容未改动。
