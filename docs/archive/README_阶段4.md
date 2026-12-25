# AgentSwitch 阶段四：交互式操作台与测试

本包是阶段四完整源码，可解压后直接使用。不要求提交或推送 GitHub。P1–P3 核心和自定义策略已经完成，P4 操作台功能完成并通过后端及前端逻辑联动验证；P5 四项正式对照实验、P6 报告及最终验收尚未完成。

## 运行网页

在解压后的 final_project 目录打开终端（建议 Python 3.12）：

```bash
python frontend/server.py
```

Windows 可用 `py -3.12 frontend/server.py`。保持终端打开，在 Edge/Chrome 地址栏访问 http://127.0.0.1:8765/ 。无需第三方运行库，也不需要联网。操作演示和更多选项见 frontend/README.md。

## 验收与复现

```bash
python run_public_tests.py
python -m unittest discover -s student_tests -v
node frontend/test_frontend_logic.js
```

原版公开测试 30/30、自拟测试 18/18，实际 JavaScript + HTTP 联动测试通过。Node.js 仅用于可选逻辑测试。本环境 Chromium 本体缺失，真实浏览器排版、截图尚未验收；可以在自己的电脑运行并截取实际画面。实际拓扑图与会话日志在 docs/evidence/，SVG/PNG 是根据真正返回状态生成的拓扑图，不是完整网页截图。

## 关键文件

- student.py：已冻结的 P3 核心算法，无改动。
- frontend/：本地服务、页面、样式、交互及可选前端测试。
- docs/SPEC.md、PLAN.md、ACCEPTANCE.md、AI_LOG.md：设计和可核验开发记录。
- docs/evidence/：真实测试、拓扑与会话证据。
- results/p3/、results/p3_policy_study.py：阶段三原始数据与复现程序。
- student_tests/：独立测试。

没有修改教师原始评测文件；没有推送/提交任何 GitHub 内容。此前设计在 P0 本地保存，教师要求的远程先提交设计未完成，后续如实记录。
