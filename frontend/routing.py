"""操作台专用观察器。真实选路只调用一次，避免重复消耗随机数或轮询游标。"""
from student import Switch


class ObservedSwitch(Switch):
    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self.decisions = {}

    def _select(self, candidates, mode, task, now):
        chosen = super()._select(candidates, mode, task, now)
        if chosen is not None:
            self.decisions[task["id"]] = self.explain(task, mode, now, chosen["id"])
        return chosen

    def explain(self, task, mode, now, chosen=None):
        slack = task["deadline"] - now
        rows = []
        projected = {}
        for nid in sorted(self.catalog):
            n = self.nodes.get(nid)
            if n is None:
                rows.append(dict(id=nid, reason="离线"))
                continue
            reasons = []
            if task["skill"] not in n["skills"]:
                reasons.append("能力不匹配")
            if task["target"] not in (None, nid):
                reasons.append("非指定节点")
            if n["busy"] >= n["capacity"]:
                reasons.append("已满载")
            if mode == "custom" and n["delay"] >= slack:
                reasons.append("无法在截止前完成")
            rows.append(dict(id=nid, reason="、".join(reasons), busy=n["busy"],
                             capacity=n["capacity"], delay=n["delay"], cost=n["cost"]))
            if not reasons and mode == "custom":
                projected[nid] = (self.routed_work.get(nid, 0) + n["delay"]) / n["capacity"]
        if projected:
            scale = max(1.0, max(projected.values()))
            wd, wc, wl, wf = self.CUSTOM_WEIGHTS
            for row in rows:
                if row["id"] in projected:
                    parts = [wd * row["delay"] / slack, wc * row["cost"] / 4.0,
                             wl * row["busy"] / row["capacity"], wf * projected[row["id"]] / scale]
                    row.update(parts=parts, score=sum(parts))
        return dict(time=now, mode=mode, slack=slack, chosen=chosen, rows=rows,
                    cursor=self.cursor, weights=self.CUSTOM_WEIGHTS)
