# AgentSwitch 阶段二：核心交换机阶段检查点

本包为可直接解压运行的本地代码，不是最终提交版。用户要求暂不提交 GitHub；未创建分支、推送或提交 PR。阶段一设计文件已单独保存，但教师要求的远程设计提交尚未完成。请在最终交付前如实记录这一情况。

## 运行

在解压后含 student.py 的目录打开终端，Python 3.12：

```bash
python run_public_tests.py
python -m unittest discover -s student_tests -v
python demo.py --group 1 --size 20 --seed 42 --trace
python demo.py --group 8 --size 600 --seed 42
```

Windows 若找不到 python，可用 `py -3.12` 替换。无需安装第三方库。

## 文件说明

- student.py：核心代码，节点注册、发现、选路、并发占用、队列、依赖、取消、超时、故障改路、回执关联与快照。
- 教师原版运行文件：baselines.py、channel.py、demo.py、public_cases.py、run_public_tests.py、simulator.py、worker.py；本阶段未修改。
- student_tests/：7 个自拟测试。
- docs/：规格、计划、AI 协作与验收记录；evidence/ 含真实运行日志。

## 已验收

公开 30/30、自拟 7/7；8 类公开仿真各 4 策略，seed=42，均正常结束。尚未正式运行隐藏评测。当前 custom 为 least_load 占位，后续将优化自定义策略及验证资源指标。

后续为自定义策略性能优化、可视化前端、对照实验和最终报告；本包不包含完成版界面、最终实验图或报告。
