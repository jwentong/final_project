# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|梳理协议与验收场景|阅读 PRD.md、PROTOCOL.md、public_cases.py|docs/SPEC.md|阅读并列出事件/动作/快照|已完成|
|实现注册、发现、转发、回执|理解事件→动作语义|student.py|`python run_public_tests.py` 用例 1–13 通过|已完成|
|实现并发、排队、释放再调度|活动会话 active 与 busy 计数|student.py|用例 18–24 通过|已完成|
|实现故障改路与旧回执忽略|offline 把活动任务退回 waiting|student.py|用例 27、30 通过|已完成|
|实现超时、取消、前驱、汇合|tick 到期、cancel 释放、completed 前驱约束|student.py|用例 22–26 通过|已完成|
|自定义策略 custom|评分公式 P 的分解|student.py::_custom_pick|`python demo.py --group 8 --size 600` 无协议错误且成本低于基准|已完成|
|交互操作台|snapshot 与事件日志|frontend/console.py|`python frontend/console.py` 手工注册/下线/请求/回执|已完成|
|自拟测试（含两次 TDD）|核心功能就绪|student_tests/test_cases.py|`python student_tests/test_cases.py` 全 PASS|已完成|
|对照实验与四张图|results/run_experiments.py|results/|`python results/run_experiments.py` 生成数据与图|已完成|
|撰写报告与提交 PR|全部交付物就绪|report/REPORT.docx|PR 标题 `现代交换期末-陈俊呈-2024280216`|已完成|
