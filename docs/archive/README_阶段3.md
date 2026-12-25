# AgentSwitch 阶段三：核心代码与 Custom 自定义调度算法

本包为当前阶段可直接解压运行的代码。已实现全部核心功能与五种调度策略，尚未完成可视化控制台、四项正式对照实验、报告及最终提交。按照用户要求，未创建远程分支、推送或提交 PR。阶段一设计先在本地保存，教师要求的远程先提交设计尚未完成，后续须如实记录。

## 快速运行（Python 3.12）

在解压后 final_project 目录运行：
```bash
python run_public_tests.py
python -m unittest discover -s student_tests -v
python demo.py --group 8 --size 600 --seed 42
```

Windows 如果 python 命令不可用，使用 py -3.12。无需安装第三方库。

## P3 算法验证复现

```bash
python results/p3_policy_study.py --phase development
python results/p3_policy_study.py --phase validation --selected fair_a
python results/p3_worker_check.py
```

Linux 可使用 python results/p3_worker_check.py --linux-limits 做本地 1 CPU/192 MiB 地址空间检查。该限制不等于教师 Docker 环境。实验脚本不修改学生核心代码。

## 关键文件

- student.py：核心交换机及已冻结的 Custom 权重。
- docs/CUSTOM_POLICY.md：调度公式、参数含义、伪代码、复杂度及反例。
- results/p3_policy_study.py：开发集、独立验证集仿真脚本。
- results/p3/：公开生成器原始 CSV、汇总与选型记录。
- results/p3_worker_check.py：原版 worker/Channel 检查脚本。
- student_tests/：独立自拟测试。
- docs/evidence/：实际测试和运行日志；原版教师文件未修改。

## 本地验收

原版公开测试 30/30，自拟 12/12，P3 开发集 192 次与独立验证集 128 次均完成。按公开生成器及评分公式，Custom 独立验证综合模拟分为 26.0666/30，最低负载为 25.1764/30；不是教师私有评测结果。
