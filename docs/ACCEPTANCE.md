# 验收记录

本地环境：Windows，Git Bash，解释器 `F:\anaconda\python.exe`（Python 3.13.9，代码只使用 3.12 兼容语法）；评测环境为 Python 3.12。分支 `my-switch`，基线为上游 `main` 提交 `7bb6e88`（因 git 直连 github.com 不稳定，先以 tarball 导入再变基接到真实历史，树内容与上游一致）。远程 `origin` 指向 Fork `https://github.com/lio-Granna/final_project`，仓库本地配置了 `http.proxy=http://127.0.0.1:7897`（本机 Clash 混合端口）以完成 fetch/push。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|初始公开测试（未实现）|0/30|通过 0/30，基础功能 0.00/50|`python run_public_tests.py`；终端输出（提交 7bb6e88 工作区）|7bb6e88|
|基准演示|三策略按时完成率 87.5%|random 87.5% / 单位成本 4.86；round_robin 87.5% / 4.29；least_load 87.5% / 5.43|`python demo.py --baseline`|7bb6e88|
|公开用例 30 项|30/30|通过 30/30，基础功能 50.00/50|`python run_public_tests.py`，终端输出 01–30 全 PASS|1f61f86|
|8 类仿真场景|四策略均无协议错误|group 1–8、seed 42 下 random/round_robin/least_load/custom 均返回完整指标；custom 在 group 4/7/8 的按时完成率分别为 0.87/0.98/0.99，高于对照策略|`python demo.py --group g --seed 42`（g=1..8）|1f61f86|
|公开用例 25 超时|static 不做过期可行性过滤，先 start 再 expire|PASS|`python run_public_tests.py` 第 25 项|1f61f86|
|公开用例 27、30 故障改路与过期回执|下线立即改派，旧回执返回 `[]`，最终 active 为空|PASS|`python run_public_tests.py` 第 27、30 项|1f61f86|

## 先失败后通过记录

待 T8 自拟测试补充（至少两项，需保留失败与通过两次提交编号及终端输出）。

## 剩余问题

- custom 策略的 Jain 公平指数在 group 1/2/7 低于 random 或 least_load，待 T9 权重调优。
- 尚未创建 PR：需在 GitHub 打开 `https://github.com/lio-Granna/final_project` 的 Compare & pull request，目标 `jwentong/final_project` 的 `main`，标题格式“现代交换期末-姓名-完整学号”（需填写本人姓名与学号）。
- `my-switch` 已推送到 `origin`，后续修改继续推送到同一分支并保持 PR 开放。
