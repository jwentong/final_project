# 自拟测试

在根目录运行 `python -m unittest discover -s student_tests -v`。测试独立构造事件，比较动作顺序和快照，不读取公开答案。

- 110de44 保留 8 项测试与空接口。evidence/red.txt 是这版的真实失败输出。f55b8e4 实现后见 green.txt。
- 8c1f58c 增加小数秒截止测试，fraction_red.txt 仅该项失败。73f6bfb 直接用预计完成时刻比较后，final_green.txt 的 9 项均通过。
- public_before.txt、public_after.txt 分别是初始及最终公开测试。baseline.txt、small.txt、mixed.txt 对应教师演示。paths.jsonl 为操作台三条路径的事件、动作、快照和累计费用。
- scenarios.txt 是 8 类公开生成场景的本机运行记录。详细对照原始数据与复算脚本在 results 目录。
