# 开发计划

|顺序|前置和工作|产物|验收方法|
|---|---|---|---|
|1|核对协议、运行教师示例、提交规格|docs/SPEC.md、PLAN.md|python demo.py --baseline --trace 与 python run_public_tests.py|
|2|按规格编写边界测试，保留未实现时的输出|student_tests、docs/evidence|python -m unittest discover -s student_tests -v|
|3|实现注册表、时限、故障与五种策略|student.py|再次运行上述两套测试，核对快照和动作次序|
|4|接入真实事件，演示取消、改路与交付|frontend|python frontend/console.py --demo|
|5|用同一组输入改变负载、规模、故障数|results|python results/experiment.py；复算成本与成功率，核对四图|
|6|分析局限，记录证据与版本，填写学校模板|docs、report/REPORT.docx|核查日志、表图数值和打印分页|

实际完成情况随验证记录写入 ACCEPTANCE.md。
补充迭代已完成。按课堂评分项增加架构图、正常与故障时序、重派成本拆分、配对验证和现场演练。新版受测标识与证据见 ACCEPTANCE.md。
