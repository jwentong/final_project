"""AgentSwitch 交换核心。只依赖 Python 3.12 标准库和教师提供的 baselines.py。"""
import random

from baselines import choose


class Node:
    """注册表中的一个服务节点。"""

    def __init__(self, info):
        self.id = info["id"]
        self.busy = 0
        self.update(info)

    def update(self, info):
        """重复注册只更新能力、容量、时延和费用，占用数不变。"""
        self.skills = set(info["skills"])
        self.capacity = info["capacity"]
        self.delay = info["delay"]
        self.cost = info["cost"]


class Task:
    """一个尚未结束的任务。node 为 None 表示在等待队列中。"""

    def __init__(self, info):
        self.id = info["id"]
        self.skill = info["skill"]
        self.deadline = info["deadline"]
        self.deps = list(info["deps"])
        self.target = info["target"]
        self.node = None
        self.finish = None      # 本次派发的预计完成时刻，用来识别旧回执


class Switch:
    def __init__(self):
        self.nodes = {}            # 在线节点：编号 -> Node
        self.waiting = {}          # 等待队列：编号 -> Task，字典保持入队顺序
        self.active = {}           # 活动会话：编号 -> Task
        self.outcome = {}          # 见过的任务：编号 -> None（未结束）或终态名称
        self.children = {}         # 依赖索引：前驱编号 -> 等它的任务编号
        self.cursor = 0            # 轮询游标
        self.rng = random.Random(42)

    def step(self, event):
        """处理一个事件，返回动作列表：先终态动作，后派发动作。"""
        now, kind = event["time"], event["type"]
        if kind == "discover":
            return [["found", self._match(event["skill"], event["target"])]]
        actions = self._expire(now)
        getattr(self, "_on_" + kind)(event, now, actions)
        self._dispatch(event.get("mode", "custom"), now, actions)
        return actions

    def snapshot(self):
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": {key: task.node for key, task in self.active.items()},
        }

    # ---- 事件处理 ----

    def _on_tick(self, event, now, actions):
        """到期任务已在 step 开头清理。"""

    def _on_register(self, event, now, actions):
        info = event["agent"]
        if info["id"] in self.nodes:
            self.nodes[info["id"]].update(info)
        else:
            self.nodes[info["id"]] = Node(info)

    def _on_offline(self, event, now, actions):
        if self.nodes.pop(event["id"], None) is None:
            return
        for task in [t for t in self.active.values() if t.node == event["id"]]:
            del self.active[task.id]
            task.node = None
            self.waiting[task.id] = task

    def _on_request(self, event, now, actions):
        task = Task(event["task"])
        if task.id in self.outcome:
            return
        self.outcome[task.id] = None
        self.waiting[task.id] = task
        if task.deadline <= now:
            self._finish(task.id, "expire", actions)
        elif not self._match(task.skill, task.target) or any(
                self.outcome.get(d) not in (None, "result") for d in task.deps):
            self._finish(task.id, "reject", actions)
        else:
            for d in task.deps:
                self.children.setdefault(d, []).append(task.id)

    def _on_done(self, event, now, actions):
        """节点编号对不上，或早于本次派发的预计完成时刻，都是以前某次执行的旧回执。"""
        task = self.active.get(event["id"])
        if task and task.node == event["agent"] and now >= task.finish:
            self._finish(task.id, "result", actions)

    def _on_cancel(self, event, now, actions):
        if event["id"] in self.waiting or event["id"] in self.active:
            self._finish(event["id"], "cancelled", actions)

    # ---- 状态维护 ----

    def _match(self, skill, target):
        return sorted(n.id for n in self.nodes.values()
                      if skill in n.skills and target in (None, n.id))

    def _expire(self, now):
        actions = []
        for table in (self.active, self.waiting):
            for key in [k for k, t in table.items() if t.deadline <= now]:
                if key in table:            # 可能刚随到期的前驱一起被拒绝
                    self._finish(key, "expire", actions)
        return actions

    def _finish(self, key, name, actions):
        """任务进入终态，归还并发位。没有成功的任务，后继逐级拒绝。"""
        task = self.active.pop(key, None) or self.waiting.pop(key)
        if task.node is not None:
            self.nodes[task.node].busy -= 1
            task.node = None
        self.outcome[key] = name
        actions.append([name, key])
        blocked = [] if name == "result" else [key]
        for failed in blocked:              # 边遍历边追加，相当于广度优先
            for child in self.children.pop(failed, []):
                if child in self.waiting:
                    del self.waiting[child]
                    self.outcome[child] = "reject"
                    actions.append(["reject", child])
                    blocked.append(child)

    # ---- 调度 ----

    def _ready(self, task):
        return all(self.outcome.get(d) == "result" for d in task.deps)

    def _free_nodes(self, task):
        return [n for n in self.nodes.values()
                if task.skill in n.skills and n.busy < n.capacity
                and task.target in (None, n.id)]

    def _dispatch(self, mode, now, actions):
        """按入队顺序逐个尝试，跳过前驱未完成或暂时没有空位的任务。"""
        for task in list(self.waiting.values()):
            if not self._ready(task):
                continue
            free = [dict(id=n.id, busy=n.busy, capacity=n.capacity)
                    for n in self._free_nodes(task)]
            picked = choose(free, mode, self.cursor, self.rng)
            if picked:
                self._start(task, self.nodes[picked["id"]], now, actions)

    def _start(self, task, node, now, actions):
        del self.waiting[task.id]
        self.active[task.id] = task
        task.node = node.id
        task.finish = now + node.delay
        node.busy += 1
        self.cursor += 1
        actions.append(["start", task.id, node.id])
