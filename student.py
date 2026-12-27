"""AgentSwitch 交换机核心实现。

只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch 实例。

设计要点（对应 SPEC.md）：
- 注册表 nodes：节点 id -> {id, skills, capacity, delay, cost, busy}
- 等待队列 waiting：按入队顺序存放尚未派发、且前驱已满足的任务
- 活动会话 active：task_id -> 执行节点 id
- 已完成集合 completed：用于前驱约束判断
- 已提交集合 submitted：用于重复请求去重

事件处理约定（见 PROTOCOL.md）：
- 先返回终态动作（result/expire/reject/cancelled），再调度已就绪的等待任务（start）。
- 节点下线时，把其上的活动任务退回等待队列并立即改路。
- 同刻先超时、再完成，由仿真器的事件优先级保证，本实现按事件顺序处理。
"""
import random


class Switch:
    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.waiting = []
        self.active = {}
        self.completed = set()
        self.submitted = set()
        self.cursor = 0
        self.rng = random.Random(42)
        self.mode = 'static'
        self.now = 0

    def _skill_nodes(self, task):
        """能力匹配且符合 target 的在线节点（含忙节点）。"""
        out = []
        for n in self.nodes.values():
            if task['skill'] not in n['skills']:
                continue
            if task['target'] is not None and task['target'] != n['id']:
                continue
            out.append(n)
        return out

    def _free_nodes(self, task):
        return [n for n in self._skill_nodes(task) if n['busy'] < n['capacity']]

    def _pick(self, task, free):
        """按当前 mode 从空闲候选节点中选择一个。"""
        if not free:
            return None
        pool = sorted(free, key=lambda a: a['id'])
        if self.mode == 'random':
            return self.rng.choice(pool)
        if self.mode == 'round_robin':
            return pool[self.cursor % len(pool)]
        if self.mode == 'least_load':
            return min(pool, key=lambda a: (a['busy'] / a['capacity'], a['id']))
        if self.mode == 'custom':
            return self._custom_pick(task, pool)
        return pool[0]

    def _custom_pick(self, task, pool):
        """自定义策略：优先能按时完成的最便宜节点，否则取最快节点。

        依据评分公式 P = 0.40R + 0.25(1-L) + R[0.20min(1,4/C) + 0.15J]：
        - 完成率 R 权重最高，故先保证截止时间可行；
        - 可行节点中选成本最低（降低 C），负载比作为公平性（J）平局判据；
        - 均不可行时选耗时最短（降低 L），其次成本、负载。
        """
        now = self.now
        feas = [n for n in pool if now + n['delay'] < task['deadline']]
        if feas:
            return min(feas, key=lambda n: (n['cost'], n['busy'] / n['capacity'], n['id']))
        return min(pool, key=lambda n: (n['delay'], n['cost'], n['busy'] / n['capacity'], n['id']))

    def _do_dispatch(self, task, node):
        """占用节点并发位并返回 start 动作，成功派发后轮询游标递增。"""
        tid = task['id']
        nid = node['id']
        self.active[tid] = nid
        node['busy'] += 1
        if self.mode == 'round_robin':
            self.cursor += 1
        return ['start', tid, nid]

    def _reschedule(self):
        """把已就绪的等待任务派发到空闲节点。custom 按最早截止时间优先，其余先到先服务。"""
        actions = []
        n = len(self.waiting)
        if self.mode == 'custom':
            order = sorted(range(n), key=lambda i: self.waiting[i]['deadline'])
        else:
            order = list(range(n))
        dispatched = set()
        for i in order:
            t = self.waiting[i]
            if not self.completed.issuperset(t['deps']):
                continue
            free = self._free_nodes(t)
            if not free:
                continue
            node = self._pick(t, free)
            if node is None:
                continue
            actions.append(self._do_dispatch(t, node))
            dispatched.add(i)
        self.waiting = [t for i, t in enumerate(self.waiting) if i not in dispatched]
        return actions

    def step(self, event):
        kind = event['type']
        self.mode = event.get('mode', self.mode)
        self.now = event.get('time', self.now)

        if kind == 'register':
            a = event['agent']
            if a['id'] in self.nodes:
                n = self.nodes[a['id']]
                n.update(skills=a['skills'], capacity=a['capacity'],
                         delay=a['delay'], cost=a['cost'])
            else:
                self.nodes[a['id']] = dict(a, busy=0)
            return self._reschedule()

        if kind == 'offline':
            nid = event['id']
            if nid in self.nodes:
                del self.nodes[nid]
                for tid in [t for t, node in self.active.items() if node == nid]:
                    del self.active[tid]
                    self.waiting.append(self.tasks[tid])
            return self._reschedule()

        if kind == 'discover':
            skill = event['skill']
            target = event.get('target')
            found = [n['id'] for n in sorted(self.nodes.values(), key=lambda a: a['id'])
                     if skill in n['skills'] and (target is None or target == n['id'])]
            return [['found', found]]

        if kind == 'request':
            t = event['task']
            tid = t['id']
            if tid in self.submitted:
                return []
            self.submitted.add(tid)
            self.tasks[tid] = t
            if not self._skill_nodes(t):
                return [['reject', tid]]
            if self.completed.issuperset(t['deps']):
                free = self._free_nodes(t)
                node = self._pick(t, free) if free else None
                if node is not None:
                    return [self._do_dispatch(t, node)]
            self.waiting.append(t)
            return []

        if kind == 'done':
            tid = event['id']
            agent = event['agent']
            if self.active.get(tid) == agent:
                del self.active[tid]
                self.nodes[agent]['busy'] -= 1
                self.completed.add(tid)
                return [['result', tid]] + self._reschedule()
            return []

        if kind == 'cancel':
            tid = event['id']
            if tid in self.active:
                node = self.active.pop(tid)
                self.nodes[node]['busy'] -= 1
                return [['cancelled', tid]] + self._reschedule()
            for i, t in enumerate(self.waiting):
                if t['id'] == tid:
                    self.waiting.pop(i)
                    return [['cancelled', tid]] + self._reschedule()
            return []

        if kind == 'tick':
            now = event['time']
            actions = []
            for tid in [t for t in self.active if self.tasks[t]['deadline'] <= now]:
                node = self.active.pop(tid)
                self.nodes[node]['busy'] -= 1
                actions.append(['expire', tid])
            keep = []
            for t in self.waiting:
                if t['deadline'] <= now:
                    actions.append(['expire', t['id']])
                else:
                    keep.append(t)
            self.waiting = keep
            return actions + self._reschedule()

        return []

    def snapshot(self):
        return {
            'online': sorted(self.nodes),
            'waiting': [t['id'] for t in self.waiting],
            'active': dict(self.active),
        }
