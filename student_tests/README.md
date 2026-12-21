# 黑盒测试

从项目根目录运行 `python -m unittest discover -s student_tests -v`。用例独立构造事件，不读取教师用例。测试同时限、定向重连旧回执、容量缩减、依赖失效、取消与编号复用、快照隔离、成本与时限冲突，以及多任务改派。

evidence/ 的 before 文件对应教师未实现接口，after 文件对应提交后的实现。失败记录保留原始状态，未以测试补丁替代。完整运行顺序和版本见 docs/ACCEPTANCE.md。

在项目根目录执行 python student_tests/audit.py 重建 evidence/trace.json、counterexample.json 及 sweep.csv。前者包含指定目标、正常接续、故障改派在各事件后的动作与快照。反例让第二个任务只能访问 B。批量审计使用教师公开生成器的 8 类默认规模，各用种子 42 至 51，独立检查前驱、终态、交付时限、响应字节和结束时的资源。该批次不接触教师私有测试。

运行 python student_tests/check_results.py 对照压缩的任务明细复算图表数据。重新运行脚本时用普通解释器模式以保留断言，避免 -O。
