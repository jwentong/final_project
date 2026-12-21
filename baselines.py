import random


def choose(candidates, strategy, cursor, rng):
    """候选表必须先过滤离线、能力不匹配和满载的节点。"""
    if not candidates:
        return None
    pool = sorted(candidates, key=lambda a: a["id"])
    if strategy == "random":
        return rng.choice(pool)
    if strategy == "round_robin":
        return pool[cursor % len(pool)]
    if strategy == "least_load":
        return min(pool, key=lambda a: (a["busy"] / a["capacity"], a["id"]))
    return pool[0]
