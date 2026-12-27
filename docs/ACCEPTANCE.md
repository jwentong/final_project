# 验收记录

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|公开用例全套|30 项全部 PASS|初始实现为 0/30；补充容量、前驱、故障、tick 后实际 30/30|`python run_public_tests.py`；本地控制台记录|本地未提交|
|容量排队与释放|满载排队，done 后启动等待任务|PASS，先失败于初版未维护 waiting，修复后通过|`python -m unittest discover -s student_tests -p "test_*.py" -v`；[test_switch.py](../student_tests/test_switch.py)|本地未提交|
|节点下线改路|活动任务回到等待队列并改路|PASS，先失败于初版只删除节点，修复主动重入队后通过|同上|本地未提交|
|前驱依赖与取消|子任务等待前驱，取消释放资源|PASS|同上|本地未提交|
|混合 600 请求仿真|无非法调度且四策略可对比|random 93.5%、round_robin 90.67%、least_load 93.5%、custom 99.0%；初次 5节点实验因 tick 未清全部到期任务而失败，修正为全量到期扫描后通过|`python demo.py --group 8 --size 600 --seed 42`、`python results/experiment.py`；[raw_metrics.csv](../results/raw_metrics.csv)|本地未提交|
|操作台启动|浏览器可查看节点、负载、队列和事件|已启动模板并提供本地 HTTP 服务|`python frontend/server.py`|本地未提交|
