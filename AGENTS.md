# AgentSwitch 本地开发规范

- 教师原版 main 作为基线。只在本地 my-switch 工作，先提交 docs/SPEC.md 与 docs/PLAN.md。保留对照测试的原始输出。仓库不向远端写入，不增加个人身份信息、凭据或签名。
- student.py 为唯一评测入口，Python 3.12 标准库和 baselines.choose。不得读取用例或未来事件，不改教师测试、仿真器、工作进程、工作流。stdout 仅用于协议。
- frontend/ 放终端操作台、使用说明及其回放示例。student_tests/ 放 test_*.py、验证脚本及 evidence/ 下的运行记录。results/ 放实验脚本和固定输入、逐次指标、图表与说明。docs/ 放计划、规格和可复核记录。report/REPORT.docx 基于学校原件，正文从第二页开始，实验分析后以普通正文归纳 AI 协作和独立验证，按教师五列格式记录日志。
- 文件名尽量使用小写英文与下划线，文字用 UTF-8。根目录执行 python run_public_tests.py 和 python -m unittest discover -s student_tests -v，并用原版模拟器检查全部 8 类公开生成场景。保留版本、种子、失败和通过证据。
- 临时脚本留在仓库外的工作区 work，不入压缩包。不删除文件。完成前核验 Word 结构与数据对应关系，不渲染。发布、推送、开 PR 需要另行授权。
