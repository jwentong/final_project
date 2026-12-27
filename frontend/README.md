# 操作台

本地网页操作台，标准库实现，无需安装任何前端依赖。界面状态全部来自**同一个 `Switch` 实例**的 `snapshot()` 与真实事件流，不另写调度逻辑。

## 启动

在项目根目录执行：

    .\.venv\Scripts\python.exe frontend\server.py --port 8765

浏览器打开 http://127.0.0.1:8765/ 。Ctrl+C 结束。端口被占用时换一个 `--port`。

## 功能

| 区域 | 作用 |
|---|---|
| 发起请求 | 填能力、允许时长、可选指定节点、可选前驱编号，生成任务并立即进入交换流程 |
| 节点管理 | 注册节点（ID、能力、容量、耗时、费用），一键上线/下线，实时显示占用 |
| 时钟控制 | 下一事件（单步推进到下一个仿真事件）、快进 5 秒、自动运行、重置 |
| 拓扑与动态路径 | SVG 绘制请求方 → Switch → 各节点；流动虚线表示正在执行的任务，节点框内为占用/容量与 d耗时 c费用 |
| 活动会话 / 等待队列 | 正在执行的任务及其节点与截止时间；排队任务按入队顺序编号 |
| 事件与动作日志 | 每个事件触发的交换动作，终态动作（result/expire/reject/cancelled）用不同底色标出 |

## 架构

    frontend/
      server.py        标准库 HTTP 服务 + Console 调度壳
      static/
        index.html     页面结构
        style.css      深色面板样式与链路流动动画
        app.js         SVG 拓扑绘制、列表与日志渲染、接口调用

三层各管一件事：

1. **Console（server.py）**：维护虚拟时钟与事件堆。把用户操作变成事件（register/request/offline/cancel），交给 `Switch.step()`；把返回的 `start` 动作换算成未来的 `done` 事件压入堆。与教师仿真器同构，但只用于演示，不参与评分。
2. **HTTP 层**：`GET /api/state` 返回快照 + 日志 + 统计；`POST /api/action` 接收 `reset/register/offline/request/cancel/next/advance`，返回最新状态。
3. **页面层**：每 1.5 秒轮询一次 `/api/state`（自动运行时由事件推进驱动刷新），用 `snapshot()` 的 online/waiting/active 重绘拓扑与列表，不做任何本地状态推算。

## 接口

| 方法 | 路径 | 参数 |
|---|---|---|
| GET | /api/state | 无 |
| POST | /api/action | `{"op":"request","skill":"math","duration":20,"target":"","deps":""}` |
| | | `{"op":"register","id":"A","skills":"math,code","capacity":2,"delay":3,"cost":2}` |
| | | `{"op":"offline","id":"A"}`、`{"op":"cancel","id":"T3"}` |
| | | `{"op":"next"}`、`{"op":"advance","seconds":5}`、`{"op":"reset"}` |

## 演示脚本（约 2 分钟）

1. 注册 A（math，容量 1，耗时 3，费用 6）与 B（math/code，容量 2，耗时 2，费用 3）。
2. 连发三条 math 请求：第三条进入等待队列，展示「满载排队」。
3. 点「自动运行」：任务逐个完成，第三条第 1 个补位，统计卡片的按时率与单位成功成本同步变化。
4. 点 A 的「下线」：A 上正在执行的任务立刻改派到 B，日志出现第二次 `start`，成本随之增加。
5. 选一个节点做「指定节点」请求，再让它下线，展示无匹配时的 `reject`。