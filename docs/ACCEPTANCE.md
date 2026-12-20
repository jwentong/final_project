# 验收记录

本地环境：Windows，Git Bash，解释器 `F:\anaconda\python.exe`（Python 3.13.9，代码只使用 3.12 兼容语法）；评测环境为 Python 3.12。分支 `my-switch`，基线提交 `57291f3`（课程仓库 main 快照，因网络限制以 tarball 导入）。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|初始公开测试（未实现）|0/30|通过 0/30，基础功能 0.00/50|`python run_public_tests.py`；终端输出（提交 57291f3 工作区）|57291f3|
|基准演示|三策略按时完成率 87.5%|random 87.5% / 单位成本 4.86；round_robin 87.5% / 4.29；least_load 87.5% / 5.43|`python demo.py --baseline`|57291f3|
|公开用例 30 项|30/30|通过 30/30，基础功能 50.00/50|`python run_public_tests.py`，终端输出 01–30 全 PASS|e209bdc|
|8 类仿真场景|四策略均无协议错误|group 1–8、seed 42 下 random/round_robin/least_load/custom 均返回完整指标；custom 在 group 4/7/8 的按时完成率分别为 0.87/0.98/0.99，高于对照策略|`python demo.py --group g --seed 42`（g=1..8）|e209bdc|
|公开用例 25 超时|static 不做过期可行性过滤，先 start 再 expire|PASS|`python run_public_tests.py` 第 25 项|e209bdc|
|公开用例 27、30 故障改路与过期回执|下线立即改派，旧回执返回 `[]`，最终 active 为空|PASS|`python run_public_tests.py` 第 27、30 项|e209bdc|

## 先失败后通过记录

待 T8 自拟测试补充（至少两项，需保留失败与通过两次提交编号及终端输出）。

## 剩余问题

- custom 策略的 Jain 公平指数在 group 1/2/7 低于 random 或 least_load，待 T9 权重调优。
- 尚未 Fork 仓库到 GitHub 账号、尚未推送与创建 PR（本地无 `gh`，git 直连 github.com 不稳定，tarball 方式导入）。
