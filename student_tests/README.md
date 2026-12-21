# 黑盒测试

从项目根目录运行 `python -m unittest discover -s student_tests -v`。用例独立构造事件，不读取教师用例。测试同时限、定向重连旧回执、容量缩减、依赖失效、取消与编号复用、快照隔离、成本与时限冲突，以及多任务改派。

evidence/ 的 before 文件对应教师未实现接口，after 文件对应提交后的实现。失败记录保留原始状态，未以测试补丁替代。完整运行顺序和版本见 docs/ACCEPTANCE.md。
