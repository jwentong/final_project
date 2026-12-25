# 验收记录

## 版本与环境

姓名：王真珍；学号：2024221047；专业年级：24级通信工程。

教师基线：7bb6e888d0072e0faebaa9e9fa257f0972ebf1b8。核心受测提交：c7429c45694e5584e710296dd5042e78c0dfefe8。student.py 的 SHA-256 见 results/code_version.json，与 results/experiments.json 一致。验证环境 Python 3.12.16，Linux 云执行环境；尚未在学生 Windows 桌面环境复验。

|验收|实际结果|命令与证据|
|---|---|---|
|教师公开测试|30/30；按公开公式折算 50/50，仅指本地公开功能|python run_public_tests.py；results/logs/public_after.txt|
|自拟测试|14/14|python -m unittest discover -s student_tests -v；results/logs/student_tests_after.txt|
|先失败后通过一|截止与回执同刻，先 expire 再派发 next|test_deadline_tie_and_release；before/after 两份日志|
|先失败后通过二|重复注册降低容量，保留原两项占用，不超发|test_reregister_preserves_occupancy；before/after 两份日志|
|阶段一|发现 A/B，指定 A 发送，最终 active 为空；前后快照已保存|python results/capture_acceptance.py；results/acceptance_traces.json 的 phase_one|
|正常与故障对照|T1 在 t=1 派 A；故障 t=3 改派 B；t=5 旧回执 []；t=7 result|acceptance_traces.json；正常费 6，故障费 8|
|公开生成的八类性能场景|五策略、额外种子共 120 次，无协议中断|python results/compare_strategies.py --split validation；validation.csv/json|
|受限 worker|24 场景通过；1 CPU，192 MiB 地址空间上限；VmHWM 9436 kB，最慢通道约 0.108 秒|python results/verify_runtime.py；runtime_verification.json|
|四组控制变量实验|45 个固定输入 × 5 策略 = 225 次|python results/run_experiments.py；raw.csv、inputs/、success_latencies/、figures/|
|操作台后端与接口|4 项 Engine 集成、HTTP 200、故障和汇合场景、JavaScript 语法检查通过|console_verification.json；student_tests/test_frontend.py|
|浏览器视觉与 Windows 本机|尚未完成，需学生本机打开 http://127.0.0.1:8000 核对|云浏览器和执行环境的 localhost 不互通，本机浏览器待复验|
|报告|使用学校模板，含四图、算法反例、实测分析和 AI 披露|report/REPORT.docx；最终渲染记录|

## 复现顺序

```
python --version
python run_public_tests.py
python -m unittest discover -s student_tests -v
python demo.py --group 1 --size 20 --seed 42 --trace
python demo.py --group 8 --size 600 --seed 42
python results/capture_acceptance.py
python results/compare_strategies.py --split validation
python results/run_experiments.py
python frontend/server.py
```

只有实验绘图需要 matplotlib。核心、公开/自拟测试、界面均使用标准库。verify_runtime.py 的资源上限检查依赖 Linux 的 resource/prlimit，不要求 Windows 执行。额外种子不是教师隐藏测试，不把本地 P 估计写成隐藏得分。
