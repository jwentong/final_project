# 测试

从根目录运行 python -m unittest discover -s student_tests -v。原七项测试使用自己构造的事件，覆盖取消补位、截止边界、指定目标恢复、忙时重注册、跳过阻塞与汇合、严格可完成性、快照隔离。实现前后输出分别见 docs/evidence/red.txt 与 green.txt。

运行 python student_tests/trace.py，核对按目标接续、重复回执和原节点快速恢复后的过期回执。每行一个 JSON 对象，含动作与完整快照。请在正常模式运行，不要用 -O 关闭断言。

新增 test_custom.py 验证两个空闲节点历史工作量不同时的选择、同一对节点在不同期限下的选择以及完整的根、两分支、汇合执行。与原七项合计十项，见 docs/evidence/retest.txt。python student_tests/groups.py 可通过教师 Channel 运行八组默认场景。
