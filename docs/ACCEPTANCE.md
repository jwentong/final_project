# 期末项目验收记录

本地环境为 Windows、Python 3.12.10、Git 2.56.0。教师基线 7bb6e88，受测代码 73f6bfb021daad2c2ee0ee0a54221f63cdcd719d。命令均在项目根目录运行。下表日志文件名相对 student_tests/evidence/，数据路径相对根目录。

|场景|预期|实际|命令与证据|版本|
|---|---|---|---|---|
|基线|教师演示能运行，空接口失败|三种演示各完成 7/8，初始测试 0/30|python demo.py --baseline --trace，baseline.txt 与 public_before.txt|7bb6e88|
|指定节点|发现 A、B，T1 仅交付一次，前后快照可查|第 4 秒成功，费用 3，active 为空|python frontend/console.py --demo，paths.jsonl 第 1 行|0fb0987|
|正常和改派|无故障第 5 秒成功，故障第 7 秒成功|第 3 秒下线，第 5 秒旧回执无动作，第 7 秒成功，费用从 3 增到 9|同上，第 2、3 行|0fb0987|
|取消补位|取消先于新的 start，跳过缺前驱的任务|最初返回 None，完成后返回 cancelled 和 start，旧回执被忽略|python -m unittest discover -s student_tests -v，red.txt 与 green.txt|110de44 → f55b8e4|
|故障去重|下线立刻改路，旧消息不能释放活动会话|最初返回 None，修复后绑定 B、仅交付一次|同上，test_failover_stale_then_duplicate|110de44 → f55b8e4|
|分数秒边界|完成时刻等于截止时刻时 custom 不派发|额外测试先失败后通过，最终 9/9|同上，fraction_red.txt 与 final_green.txt|8c1f58c → 73f6bfb|
|公开协议|30 个用例全部通过|30/30，对应 50/50|python run_public_tests.py，public_after.txt|73f6bfb|
|仿真|小样本可追踪，混合场景协议合法|四策略均完成，本次混合 custom 成功 597/600|python demo.py --group 1 --size 20 --seed 42 --trace，small.txt。python demo.py --group 8 --size 600 --seed 42，mixed.txt|73f6bfb|
|界面|真实快照、队列和路由随操作更新|浏览器观察 A 下线后 B 接手，旧回执不交付。取消定向 T1 后 T2 立即补位|python frontend/console.py --open，步骤见 frontend/README.md 和报告图 2|0fb0987、fa50bcf|
|四策略|同组输入相同，成功与费用可复算|92/92 一致，60% 故障下 custom 重派 13 次|python results/experiment.py 和 python results/audit.py，results/raw.jsonl.gz、summary.csv 与 audit.txt|73f6bfb、95babe7|
|八类场景|每次运行合法，结束无活动或等待任务|公开生成器 8 类各 10 次，本机均满足，热点组平均成功率仅 46.925%|python results/scenarios.py，results/scenarios.csv 与 scenarios.txt|73f6bfb、95babe7|
|报告|答题纸、时序图、实测数据、引用与分析齐全|Word 预览 A4 共 8 页，签名和日期空白|python results/figures.py，report/REPORT.docx|95babe7、fa50bcf|

## 局限

公开生成场景使用自选种子 42 至 51，并未复现教师私有输入或容器限额。热点能力的容量不足、未知未来请求以及估计时延偏差均可能影响结果。若同一任务在同一节点重启，协议没有执行轮次编号。本实现按当前归属和本轮最早完成时刻过滤，在教师固定时延模型下有效，通用网络还应加入轮次号。正式 PR 创建后才有实际链接。
