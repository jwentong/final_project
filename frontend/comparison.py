"""按原始外部操作重放会话，各策略独立生成回执、到期事件和费用。"""
from frontend.console import Console, MODES


def compare(logs):
    events = [row["event"] for row in logs
              if row["event"]["type"] in {"request", "register", "offline", "cancel"}]
    requests = [e["task"] for e in events if e["type"] == "request"]
    if not requests:
        raise ValueError("请先提交任务或载入演示")
    last = max(t["deadline"] for t in requests)
    rows = []
    for mode in MODES:
        sim = Console()
        sim.set_mode(mode)
        for e in events:
            sim._advance_to(e["time"])
            kind = e["type"]
            if kind == "register":
                # 包括容量调整与离线后的完整恢复配置。重复注册保留占用。
                sim.register(e["agent"])
            elif kind == "offline":
                sim.offline(e["id"])
            elif kind == "request":
                t = e["task"]
                sim.request(t["skill"], t["deadline"] - e["time"], t["target"], t["deps"], t["id"])
            elif sim.tasks[e["id"]]["terminal"] is None:
                sim.cancel(e["id"])
        sim._advance_to(max(last, sim.now))
        success = [t for t in sim.tasks.values() if t["terminal"] == "success"]
        n = len(success)
        assert all(t["terminal"] for t in sim.tasks.values())
        rows.append(dict(mode=mode, success=n, completion_rate=n/len(requests),
                         mean_delay=sum(t["end"]-t["arrival"] for t in success)/n if n else None,
                         cost=sim.cost, cost_per_success=sim.cost/n if n else None))
    return dict(submitted=len(requests), rows=rows, log_count=len(logs))
