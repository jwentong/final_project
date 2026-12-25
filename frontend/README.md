# AgentSwitch 交互式操作台（P4）

## 启动

解压 ZIP 后，在 final_project 项目根目录打开 PowerShell、CMD 或终端：

```bash
python frontend/server.py
```

Windows 若 python 不可用，可试 `py -3.12 frontend/server.py`。建议 Python 3.12。
保持终端运行，在浏览器地址栏输入 **http://127.0.0.1:8765/**；Ctrl+C 停止。
仅运行本机操作台，无需联网或安装第三方库。若默认端口被占用，执行
`python frontend/server.py --port 8888` 并打开对应地址。
加入 `--empty` 参数则启动时仅注册四个节点。数据保存在本地服务进程内存中，关闭服务后不保留；可在关闭前导出会话 JSON。

## 操作与演示

- 默认演示：四个节点、六个请求；显示实际 5 个运行会话、1 个等待请求。
- 点击重置，保留预置节点并清空会话；输入 math、截止时长，点击查询能力或提交请求，可指定节点。
- 提交单个 math 请求后推进 1 秒，在节点表对其当前执行节点点击下线，会看到新的实际派发节点及失效旧会话。继续点击下一事件，旧回执被过滤，任务最多成功交付一次。
- 可恢复节点、调整容量、注册其他节点、取消任务、切换策略、创建四任务并发协作流程。
- 拓扑使用实际状态：实线高亮表示正在执行的路径，虚线表示离线，浅色表示无任务。路径标签如 T002+1 表示该节点正在执行 T002 和另一个任务；悬停节点可见全部 ID。
- 单步或下一事件推进的是模拟时间，不是服务器真实时间。“自动推进”每约 650 毫秒推进 1 个模拟秒，任务终止后可停止。
- 任务详情记录派发、失效和结果；成本按全部 start 记账，成功平均时延按实际交付时刻计算。
- 导出 JSON 包含完整事件日志、任务派发历史、费用、节点与 Switch 快照。界面仅展示最近事件以便演示。

## 测试与证据

```bash
python run_public_tests.py
python -m unittest discover -s student_tests -v
node frontend/test_frontend_logic.js
```

第三条需可用 Node.js；它使用最小 DOM 桩和真实本地 HTTP 后端测试实际 app.js，不能代替浏览器排版或截图验收。前两项仅需 Python。

可选的真实浏览器测试（需已安装对应浏览器和 Playwright；此项不是运行操作台的依赖）：

```bash
python -m pip install playwright
python -m playwright install chromium
python frontend/test_ui.py
```

P4 阶段 Chromium 启动失败的原始记录见 docs/evidence/p4_browser_tests.txt。后续使用 Edge 实测了任务提交、节点下线、改派、依赖图、策略切换与重放，复核五种宽度下的拓扑布局。
实际 app.js 生成的拓扑 SVG 及真实 HTTP 会话已保留在 docs/evidence；SVG/其 PNG 渲染图不是浏览器截图。

## 服务发现、协作图和策略重放

查询结果随节点变化刷新，事件日志保留查询时的结果。点击协作任务的“添加示例”后，可在依赖图查看并行、汇合及失败根因。更换策略不会抢占执行中的任务，也不会单独触发调度。

点击“对比五种策略”可重放当前会话已经提交的全部请求。各策略独立运行，保留原节点变化、请求时刻、前驱、指定节点、截止时间及取消操作。若任务在重放时已经结束，对它的取消不再生效。尚未发生的外部操作不作预测。已取消请求仍计入提交总数。结果为本次会话的仿真值，与 results/ 中的正式控制实验分开。
