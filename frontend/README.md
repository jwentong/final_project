# 操作台

终端版交互操作台，使用同一个 Switch 实例驱动，展示事件动作与快照。

启动：`python frontend/console.py`

命令：
- `register <id> <skill> <capacity> <delay> <cost>` 注册节点
- `offline <id>` 节点下线
- `request <id> <skill> <deadline> [target]` 发起请求
- `done <id> <agent>` 回执到达
- `cancel <id>` 取消任务
- `tick [time]` 推进时钟并触发到期检查
- `snapshot` 查看当前状态，`quit` 退出
