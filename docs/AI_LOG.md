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

## 4. 实验数据采集与参数扫描

- 问题：需要验证 `custom` 在 8 类公开场景下的完成率、归一化时延、成本与公平性，并生成 PRD 要求的四张对照图。
- AI 建议：编写 `results/run_experiments.py` 采集 8 类 × 5 策略原始指标，再编写 `results/run_param_experiments.py` 做到达率、节点数、故障比例的参数扫描；到达时间缩放时同步平移截止时间以保持允许时长不变。
- 采纳理由：符合 PRD 对四张图的控制变量与指标计算要求；全部指标来自 `simulator.py` 和真实 `Switch` 实例。
- 验证结果：
  - 8 类 × 5 策略共 40 条记录写入 `results/raw_metrics.json`，无协议错误；
  - `custom` 在 G1、G2、G4、G5、G6、G7、G8 的 P 值最高，G3 与 `random` 基本持平；
  - 四张图生成 PNG/SVG 与 `figures.html`，写入 `results/param_results.json`；
  - 图4 加权单位成功成本 `custom=5.54` 最低，`least_load=5.82`，`static=5.90`，`round_robin=5.97`，`random=5.99`。
- 提交：`ff067e0` 采集8类场景5种策略的原始实验数据；`45a22db` 完成四张对照实验图与参数扫描数据。

## 5. 前端操作台

- 问题：需要用同一个 `Switch` 实例的快照和真实事件日志更新界面，支持发起请求、节点上下线与展示拓扑/队列/负载/结果。
- AI 建议：在 `frontend/app.py` 中用 Python 标准库 `ThreadingHTTPServer` 实现本地网页服务，直接导入 `student.Switch`，维护单个 `Engine` 实例与事件定时器；前端只通过 `/api/state` 的 `snapshot()` 和真实 `step(event)` 日志渲染。
- 采纳理由：不伪造数据、不复制调度逻辑；可在无第三方依赖下运行。
- 验证结果：浏览器打开 `http://127.0.0.1:8000`，运行 PRD 正常路径与故障改路均与协议一致，故障改路时 A 红色离线、旧回执返回 `[]`、t=7 由 B 交付 `["result","T1"]`。
- 提交：`43782f6` 实现本地网页操作台并接入真实Switch快照与事件日志。

## 6. Word 报告与 PR 提交

- 问题：需要保留学校答题纸与承诺书，从第二页起生成正文、插入四张对照图，并填写真实 PR 链接。
- AI 建议：用 `python-docx` 在 `results/generate_report.py` 中恢复原模板后追加正文与图片；PR 创建后将真实链接回填并重新生成 `report/REPORT.docx`。
- 采纳理由：保留第 1 页模板原样，正文与图表可重复生成，公开 PR 不包含手写签名。
- 验证：
  - `python -X utf8 results\generate_report.py` 生成 10 页 `report/REPORT.docx`；
  - 第 10 页已写入 PR 链接 `https://github.com/jwentong/final_project/pull/17`；
  - 公开 PR 标题为 `现代交换期末-肖昶烨-2024280243`，保持开放。