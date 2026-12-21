# 本地开发计划

|顺序|前提|改动范围|可复查的完成条件|
|---|---|---|---|
|1 规格|教师协议与任务书|docs/SPEC.md、本计划|先做本地设计提交，保留上游基线|
|2 建立对照|未实现的 student.py|student_tests/|运行 python demo.py --baseline --trace、python run_public_tests.py 和自拟测试，保存失败输出|
|3 核心接续|先有测试|student.py|python run_public_tests.py 及 python -m unittest discover -s student_tests -v，核对每个状态转换|
|4 操作台|固定事件与快照接口|frontend/|用静态路径和断线回放核对结果、费用和最终快照|
|5 实验|完成交换机|results/|固定输入后逐策略运行，按时延、成本等重新汇总，并用八类场景检查合法性|
|6 交付|数据与代码版本冻结|report/REPORT.docx、docs/|复核图表、引用、协作记录、测试版本与压缩包，保留本地，不发 PR|

实际进度、偏差、命令、版本与证据路径见 ACCEPTANCE.md。
