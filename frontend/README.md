# AgentSwitch 操作台

零第三方依赖的本地网页操作台：后端用标准库 `http.server`，持有一个真实的 `student.Switch` 实例；界面只根据 `Switch.snapshot()` 与真实事件日志更新。

## 启动

在项目根目录执行：

```bash
python frontend/server.py                 # 默认 http://127.0.0.1:8000/ ，策略 custom
python frontend/server.py --port 8080 --mode least_load
```

浏览器打开 `http://127.0.0.1:8000/`（Windows 可用 `py -3.12 frontend/server.py`）。Ctrl+C 停止。

## 交互操作台（默认页签）

| 区域 | 功能 |
|---|---|
| 发起请求 | 填技能、允许时长（截止时刻 = 当前时钟 + 允许时长）、可选前驱依赖和指定节点，提交后向 `Switch.step` 发送真实 `request` 事件 |
| 取消 / 查询 | 对任务发送 `cancel`，对技能发送 `discover`，结果显示在提示行 |
| 节点管理 | 选择已有节点自动填入参数，或新建节点；"上线 / 更新" 发送 `register`（重复注册保留占用），"下线" 发送 `offline`（执行中任务立即改派） |
| 仿真时钟 | `+1 s / +5 s / +10 s` 推进时钟，"自动推进" 每秒推进 1 秒，"重置" 新建 `Switch` 并恢复示例节点 A/B/C/D |
| 策略 | 顶栏切换 static / random / round_robin / least_load / custom |
| 拓扑与动态路径 | SVG 拓扑：请求方 → Switch → 服务节点；活动任务连线以流动虚线高亮并标出任务编号；节点卡片显示技能、时延、费用、`busy/capacity` 负载条、离线状态 |
| 等待队列 / 活动会话 | 等待队列按入队顺序显示技能、截止时刻、是否就绪（前驱未完成会标黄）；活动会话显示执行节点、截止与剩余时间 |
| 运行统计 / 事件日志 | 请求数、派发次数、交付、过期、拒绝、取消、总费用、按时率、平均交付时延；日志逐条记录时间、事件与 `step()` 返回的动作 |

时钟机制与教师 `simulator.py` 一致：`request` 时按 deadline 预约 `tick`（优先级 -1），`start` 时按节点 delay 预约 `done`（优先级 0），其他输入优先级 1；推进时丢弃已结束任务的 tick 与不匹配当前执行节点的旧回执。

## 轨迹回放（第二个页签）

回放文件由教师 `simulator.py` 驱动同一个 `Switch` 录制，每条记录包含事件、`step()` 返回的动作、`snapshot()` 与节点负载：

```bash
python frontend/record_trace.py --all     # 生成三份默认轨迹到 frontend/traces/
python frontend/record_trace.py --group 7 --seed 42 --size 40 --mode custom
```

页签内选择轨迹后点"载入轨迹"，可单步 ◀ ▶、拖动进度条、按 0.5×–4× 播放；播放到末尾显示仿真指标（rate / latency / cost / fairness）。默认轨迹：

- `group1_seed42.json`：常规场景，10 节点 20 请求
- `group6_seed42.json`：随机离线与恢复，20 节点 30 请求
- `group7_seed42.json`：并行汇合，30 节点 40 请求

## 文件

| 文件 | 说明 |
|---|---|
| `server.py` | 后端：`Console` 维护 Switch、时钟、事件日志、统计；HTTP JSON API 与静态文件服务 |
| `index.html` / `style.css` / `app.js` | 前端页面（原生 JS，无构建步骤） |
| `record_trace.py` | 用 `simulator.simulate` 录制回放轨迹 |
| `traces/` | 预录制的回放数据 |

## 后端 API

| 方法与路径 | 说明 |
|---|---|
| `GET /api/state` | 当前时钟、模式、`snapshot()`、节点列表、等待/活动详情、预约事件、日志、统计 |
| `POST /api/request` | `{id?, skill, allowed?, deps?, target?}` |
| `POST /api/cancel` | `{id}` |
| `POST /api/discover` | `{skill, target?}` |
| `POST /api/node/online` | `{id, skills, capacity, delay, cost}` |
| `POST /api/node/offline` | `{id}` |
| `POST /api/advance` | `{dt}` 推进时钟并投递预约事件 |
| `POST /api/mode` / `POST /api/reset` | 切换策略 / 重置 |
| `GET /api/traces`、`GET /api/trace/<name>` | 回放列表与内容 |
