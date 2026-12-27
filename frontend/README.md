# AgentSwitch 交互式可视化操作台（frontend）

本目录基于 Python 3.12 标准库 `http.server` 实现本地 Web 操作台，后端直接实例化并调用仓库根目录 `student.py` 中的真实 `Switch` 对象（无模拟假状态），通过 `Switch.step()` 与 `Switch.snapshot()` 实时驱动界面展示。

## 启动方法

在项目根目录（包含 `student.py`）执行：

```bash
python frontend/server.py --port 8765
```

启动后在浏览器访问：`http://127.0.0.1:8765`

## 核心交互功能

1. **实时拓扑与动态转发路径**：SVG 展示 `请求方/等待队列 → AgentSwitch 交换机核心 → 服务节点` 的实时拓扑，使用动画虚线标出当前活动转发链路、节点能力标签与并发占用条。
2. **动态发起请求与撤销任务**：支持在线指定能力（`skill`）、允许时长（自动换算绝对 `deadline`）、前驱依赖（`deps`）及指定节点（`target`），并可随时取消排队或执行中的任务。
3. **节点注册、在线扩容与故障上下线**：支持一键切换任意节点 `在线 / 离线`（触发真实 `offline` 故障改路与 `register` 恢复重调度），或点击 `容量 +1` 在线修改节点并发容量并观察路由变化。
4. **策略切换与预设演练**：支持实时切换 `custom (DUM-Sched)`、`least_load`、`round_robin`、`random`、`static` 五种路由策略，内置“异构选路”“故障改路”“并行汇合 DAG”三组一键演示场景。
5. **实时协议日志与性能看板**：同步展示 `Switch.snapshot()` 原文、每步 `step(event) -> actions` 日志以及按 `SCORING.md` 公式实时计算的 $R$、$L$、$C$、$J$、$P$ 指标。
