# 开发计划与进度

基线 b964412。原始计划与规格见首次设计提交 fb87013。以下按实现依赖列出实际完成情况。命令从仓库根目录运行。

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|记录基准，明确交换对象与验收条件|Python 3.12、my-switch|docs/SPEC.md、PLAN.md|python demo.py --baseline --trace 和 python run_public_tests.py|初始 0/30，先提交设计 fb87013|
|固定期望与失败记录|阅读协议|student_tests/test_switch.py|python -m unittest discover -s student_tests -v|7 项初始失败 d39029d|
|实现单次接续、容量与五种策略|已定义测试|student.py|python run_public_tests.py|30/30，自拟 7/7，9606d8b|
|跟踪两种规模，重放定向、正常和故障路径|可运行核心|frontend/、student_tests/replay.py|python student_tests/replay.py 和 python frontend/console.py|三条回放验收通过，75553e3|
|对照试验、独立复算与绘图|固定核心及业务|results/|python results/experiment.py、python results/verify.py、python results/plot.py|228 次对照和 32 次公开场景运行，49f1002|
|构造调度反例及无成功场景|复用仿真包装|student_tests/counterexample.py|python student_tests/counterexample.py|两种策略成功数分别 1 与 2，128421d|
|报告与证据|固定代码和数据|report/REPORT.docx、docs/|复跑测试、在 Word 中导出 PDF 并核对图表和分页|8 页 A4，报告 8474f95，保留本地版本|
