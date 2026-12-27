# AgentSwitch 本地操作台

启动（在项目根目录执行）：

```powershell
python frontend/server.py
```

然后浏览器打开 <http://127.0.0.1:8060>（可用 `python frontend/server.py 9000` 换端口）。

功能：

- **节点注册表**：显示每个在线节点的能力、负载条（busy/capacity）、时延、费用；可点「下线」发送 `offline`，点「改能力」重新 `register`（保留占用），底部表单可注册新节点。
- **发起任务**：填能力、允许时长（自动换算绝对 `deadline`）、可选指定节点与前驱列表，发送 `request`。
- **推进逻辑时间**：点击「推进 +1 s/+5 s/+10 s」时，服务器按协议自动在 `start 时刻 + 节点 delay` 注入 `done`、在任务到期时注入 `tick`（同刻先 tick 后 done），并真实调用同一个 `Switch.step`。
- **拓扑与动态路径**：中间是 AgentSwitch，左侧为等待队列与活动任务，右侧为在线节点，活动任务到节点用虚线表示实际派发路径。
- **等待队列 / 活动任务 / 结果**：来自 `Switch.snapshot()` 与真实事件日志中的动作，支持对活动任务「取消」。
- **事件日志**：逐步记录事件与返回动作；顶栏可切换 `static / random / round_robin / least_load / custom` 策略。

界面只通过 `frontend/server.py` 的标准库 HTTP 服务与 `student.Switch` 交互，不修改教师框架，也不读评测文件。
