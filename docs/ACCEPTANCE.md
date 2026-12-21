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
|自拟测试首次运行（修复前）|5 通过 2 失败，记录 custom 公平性缺陷|5 通过 2 失败：group 1/2/7（seed 1）custom 平均 J=0.6892，低于 random 0.8671；异构场景 5 个任务全部派给 A，B 饿死|`python -m unittest discover -s student_tests -v`；`student_tests/evidence/2026-12-21_fail_before_fix.txt`|0c8c159|
|自拟测试修复后|7/7 通过|7/7 通过（0.86s），公开用例仍 30/30，group 1–8 四策略无协议错误|`python -m unittest discover -s student_tests -v`；`student_tests/evidence/2026-12-21_pass_after_fix.txt`|20143a9|
|custom 公平性修复（seed 42）|饥饿场景 B 参与分担，Jain 上升|group 1 J 0.542→0.748，group 7 0.512→0.775，group 8 0.559→0.785；group 2 成本 4.72→5.99、P 0.861→0.826（待 T9 多种子复验）|`python demo.py --group g --seed 42`（g=1..8）|20143a9|

## 先失败后通过记录

1. 失败：提交 `0c8c159`（新增 `student_tests/test_switch.py`，当时 `student.py` 为 `7d8ce45` 版本）。运行 `python -m unittest discover -s student_tests -v`，7 项中 5 项通过、2 项失败，输出保存在 `student_tests/evidence/2026-12-21_fail_before_fix.txt`：
   - `test_custom_shares_load_between_heterogeneous_nodes`：A（delay 1, cost 1）与 B（delay 5, cost 5）场景下 5 个任务全部派给 A，B 未被使用。
   - `test_custom_fairness_not_below_baselines`：group 1/2/7（seed 1）custom 平均 Jain = 0.6892，低于 random 的 0.8671。
2. 通过：提交 `20143a9`（`_score` 的 util 改为当前累计占用/在线时间比值，权重标定为 1.0/0.1/0.5/1.5）。同一条命令 7/7 通过，输出保存在 `student_tests/evidence/2026-12-21_pass_after_fix.txt`；公开用例仍 30/30。

## 剩余问题

- custom 初版权重只在 seed 1、2 上标定；seed 42 的 group 2 出现成本上升、P 略降（0.861→0.826），待 T9 在更多种子上复验并固化 `results/tune_custom.py` 与 `results/raw/tune_custom.json`。
- 尚未创建 PR：需在 GitHub 打开 `https://github.com/lio-Granna/final_project` 的 Compare & pull request，目标 `jwentong/final_project` 的 `main`，标题格式“现代交换期末-姓名-完整学号”（需填写本人姓名与学号）。
- `my-switch` 已推送到 `origin`，后续修改继续推送到同一分支并保持 PR 开放。
