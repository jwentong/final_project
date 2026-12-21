# AI 协作记录（AI_LOG）

## 0. 使用原则

- AI 只用于理解需求、辅助设计、写测试、编码和调试；
- 不读取隐藏评测文件，不硬编码公开测试答案，不绕过调度直接返回结果；
- 所有结论均通过本地命令和提交记录验证。

## 1. 环境与仓库准备

- 问题：初始 `student.py` 未实现，公开测试 0/30。
- AI 建议：先确认 Python 3.12、Git、Fork 和分支，再写 `SPEC.md`、`PLAN.md`，不要直接改代码。
- 采纳理由：符合 PRD 要求“先写规格，再实现两个接口”。
- 验证：`python run_public_tests.py` 显示 `通过 0/30`，属于初始正常状态。
- 提交：`60572b8` 说明交换协议与验收条件。

## 2. 基础交换实现

- 问题：需要实现 `Switch.step(event)` 和 `Switch.snapshot()`，覆盖注册、发现、派发、回执、队列、容量、依赖、超时、取消、故障改路和旧回执。
- AI 建议：按 `PROTOCOL.md` 和 `public_cases.py` 实现事件分派，先维护节点表、任务表、等待队列、活动映射和已交付集合；同一事件先返回终态动作，再调度等待任务。
- 采纳理由：公开用例会精确比较动作和快照，且 `before` 未列出的中间事件必须返回 `[]`。
- 拒绝：不采用硬编码公开测试输出、不绕过交换逻辑直接返回结果。
- 验证：运行 `python run_public_tests.py`，得到 `通过 30/30，基础功能 50.00/50`。
- 提交：`6a4a3bb` 实现基础交换与故障改路，通过公开测试 30 项。

## 3. custom 策略与自拟测试

- 问题：当前 `custom` 退化为按 ID 最小选择，没有体现截止时间、负载和成本的权衡。
- AI 建议：先写 3 个自拟测试，保留“先失败后通过”记录，再修改 `student.py` 的 `_choose`：
  1. 过滤当前时间加节点执行时延仍小于截止时间的候选节点；
  2. 按已用容量比例、执行时延、费用、节点 ID 排序；
  3. 若无节点能按时完成，则不盲目派发，保持等待直到超时或出现可用节点。
- 采纳理由：与隐藏评测指标 R、L、C、J 一致，且不违反公开协议。
- 先失败验证：修改前运行 `python student_tests\test_custom.py`，3 项全部 FAIL；证据 `student_tests/evidence/custom_before.txt`，对应受测版本 `6a4a3bb`。
- 修改后验证：
  - `python -X utf8 student_tests\test_custom.py` → `Ran 3 tests ... OK`；证据 `student_tests/evidence/custom_after.txt`；
  - `python run_public_tests.py` → `通过 30/30，基础功能 50.00/50`。
- 说明：测试中的中文在 PowerShell stderr 下显示乱码，不影响断言和结果；证据文件保留原始输出。
