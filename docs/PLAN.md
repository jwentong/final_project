# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|核对事件、动作及评分要求|无|`PROTOCOL.md`、`SCORING.md`、`simulator.py`|逐项对照协议与仿真器|完成|
|实现交换状态机与路由|协议规格|`student.py`|`python run_public_tests.py`|完成，30/30|
|补充自拟回归测试|交换机实现|`student_tests/test_switch.py`|`python -m unittest discover -s student_tests -v`|完成|
|实现可观察的交互操作台|交换机接口|`frontend/console.py`|`python frontend/console.py`|完成|
|实现可重复的策略实验|交换机与仿真器|`results/run_experiments.py`、`results/generated/`|`python results/run_experiments.py --seed 42`|完成|
|撰写实验报告与验收记录|实验输出|`report/REPORT.docx`、`docs/ACCEPTANCE.md`|检查报告引用与生成数据一致|完成；封面个人信息待本人填写|
|核实交付与工作区|前述各项|README、相关说明|公开测试、自拟测试、仿真及 diff 检查|完成|

实验数据使用固定种子 42，所有策略比较使用同一事件序列。图表使用 SVG 和 Python 标准库绘制，无需安装额外依赖。验收记录只填写本次实际运行结果；没有创建 Git commit 或 PR。
