"""AgentSwitch 核心：事件驱动的能力路由与任务交换。只依赖 Python 3.12 标准库和教师 baselines.py。"""
import random

from baselines import choose


class Switch:
    """一台应用层交换机：维护节点注册表、等待队列、活动任务与四种标准策略及 custom。"""

    def __init__(self):
        self.nodes = {}          # id -> {'id','skills','capacity','delay','cost','busy'}
        self.tasks = {}          # id -> task record
        self.waiting = []        # waiting task ids in arrival order
        self.active = {}         # task id -> node id
        self.completed = set()   # successfully delivered task ids
        self.cursor = 0          # round_robin cursor
        self.rng = random.Random(42)
        self.mode = 'static'
        self.now = 0
        self.seq = 0

    # ---------- 公共接口 ----------
    def step(self, event):
        """处理一个事件，返回动作列表；无动作返回 []。"""
        self.now = event.get('time', self.now)
        mode = event.get('mode')
        if mode:
            self.mode = mode
        kind = event.get('type')
        if kind == 'register':
            return self._register(event)
        if kind == 'offline':
            return self._offline(event)
        if kind == 'discover':
            return self._discover(event)
        if kind == 'request':
            return self._request(event)
        if kind == 'done':
            return self._done(event)
        if kind == 'cancel':
            return self._cancel(event)
        if kind == 'tick':
            return self._tick(event)
        return []

    def snapshot(self):
        """返回在线节点、等待队列与活动任务映射。"""
        return {'online': sorted(self.nodes), 'waiting': list(self.waiting),
                'active': dict(self.active)}

    # ---------- 资源与队列辅助 ----------
    def _release(self, tid):
        rec = self.tasks[tid]
        if rec['state'] == 'active':
            nid = self.active.pop(tid, None)
            node = self.nodes.get(nid)
            if node is not None and node['busy'] > 0:
                node['busy'] -= 1
        elif rec['state'] == 'waiting':
            if tid in self.waiting:
                self.waiting.remove(tid)

    def _deps_done(self, rec):
        return all(d in self.completed for d in rec['deps'])

    def _candidates(self, rec):
        skill = rec['skill']
        target = rec['target']
        return [n for n in self.nodes.values()
                if skill in n['skills'] and (target is None or n['id'] == target)
                and n['busy'] < n['capacity']]

    def _order_waiting(self):
        if self.mode == 'custom':
            return sorted(self.waiting, key=lambda i: (self.tasks[i]['deadline'], self.tasks[i]['seq']))
        return list(self.waiting)

    # ---------- 事件处理 ----------
    def _register(self, event):
        a = event['agent']
        nid = a['id']
        old = self.nodes.get(nid)
        self.nodes[nid] = {'id': nid, 'skills': set(a.get('skills') or []),
                           'capacity': a.get('capacity', 1), 'delay': a.get('delay', 0),
                           'cost': a.get('cost', 0), 'busy': old['busy'] if old else 0}
        return self._dispatch([])

    def _offline(self, event):
        nid = event.get('id')
        if nid not in self.nodes:
            return []
        del self.nodes[nid]
        requeued = []
        for tid, agent in list(self.active.items()):
            if agent == nid:
                del self.active[tid]
                rec = self.tasks[tid]
                rec['state'] = 'waiting'
                requeued.append(tid)
        if requeued:
            self.waiting.extend(requeued)
            self.waiting.sort(key=lambda i: self.tasks[i]['seq'])
        return self._dispatch([])

    def _discover(self, event):
        skill = event.get('skill')
        target = event.get('target')
        ids = sorted(nid for nid, node in self.nodes.items()
                     if skill in node['skills'] and (target is None or nid == target))
        return [['found', ids]]

    def _request(self, event):
        t = event['task']
        tid = t['id']
        if tid in self.tasks:
            return []
        rec = {'id': tid, 'skill': t.get('skill'), 'deadline': t.get('deadline'),
               'deps': list(t.get('deps') or []), 'target': t.get('target'),
               'submitted': self.now, 'seq': self.seq, 'state': 'new'}
        self.seq += 1
        self.tasks[tid] = rec
        matched = [n for n in self.nodes.values()
                   if rec['skill'] in n['skills'] and (rec['target'] is None or n['id'] == rec['target'])]
        if not matched:
            rec['state'] = 'ended'
            return [['reject', tid]]
        rec['state'] = 'waiting'
        self.waiting.append(tid)
        if not self._deps_done(rec):
            return []
        return self._dispatch([])

    def _done(self, event):
        tid = event.get('id')
        agent = event.get('agent')
        rec = self.tasks.get(tid)
        if rec is None or rec['state'] != 'active' or self.active.get(tid) != agent:
            return []
        if self.now >= rec['deadline']:
            actions = [['expire', tid]]
            self._release(tid)
            rec['state'] = 'ended'
            return self._dispatch(actions)
        actions = [['result', tid]]
        self._release(tid)
        rec['state'] = 'ended'
        self.completed.add(tid)
        return self._dispatch(actions)

    def _cancel(self, event):
        tid = event.get('id')
        rec = self.tasks.get(tid)
        if rec is None or rec['state'] == 'ended':
            return []
        actions = [['cancelled', tid]]
        self._release(tid)
        rec['state'] = 'ended'
        return self._dispatch(actions)

    def _tick(self, event):
        due = [rec for rec in self.tasks.values()
               if rec['state'] != 'ended' and rec['deadline'] <= self.now]
        due.sort(key=lambda r: (r['deadline'], r['seq']))
        actions = []
        for rec in due:
            if rec['state'] == 'ended':
                continue
            actions.append(['expire', rec['id']])
            self._release(rec['id'])
            rec['state'] = 'ended'
        return self._dispatch(actions)

    # ---------- 调度 ----------
    def _select(self, rec, candidates):
        if self.mode == 'custom':
            return self._select_custom(rec, candidates)
        return choose(candidates, self.mode, self.cursor, self.rng)

    # custom 参数（在本地仿真中按 SCORING.md 的 P 指标调优得到）
    CUSTOM_COST = 0.05    # 费用权重
    CUSTOM_LOAD = 2.0     # 负载均衡权重

    def _select_custom(self, rec, candidates):
        """custom：只选能在截止前完成的节点，按 时延/剩余时限 + 2*负载比 + 0.05*费用 取最小。"""
        feasible = [n for n in candidates if self.now + n['delay'] < rec['deadline']]
        if not feasible:
            return None
        slack = max(1e-9, rec['deadline'] - self.now)
        best = None
        best_key = None
        for n in feasible:
            load = n['busy'] / max(1, n['capacity'])
            key = (n['delay'] / slack + self.CUSTOM_LOAD * load
                   + self.CUSTOM_COST * n['cost'], n['id'])
            if best_key is None or key < best_key:
                best_key = key
                best = n
        return best

    def _dispatch(self, actions):
        changed = True
        while changed:
            changed = False
            for tid in self._order_waiting():
                rec = self.tasks[tid]
                if rec['state'] != 'waiting':
                    continue
                if not self._deps_done(rec):
                    continue
                if self.now >= rec['deadline']:
                    continue
                candidates = self._candidates(rec)
                if not candidates:
                    continue
                node = self._select(rec, candidates)
                if node is None:
                    continue
                node['busy'] += 1
                self.active[tid] = node['id']
                rec['state'] = 'active'
                self.waiting.remove(tid)
                actions.append(['start', tid, node['id']])
                if self.mode == 'round_robin':
                    self.cursor += 1
                changed = True
        return actions
