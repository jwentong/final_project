"""Reproducible local experiments using the UNMODIFIED teacher simulator."""
from pathlib import Path
import collections
import hashlib
import json
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from student import Switch
from simulator import simulate


def performance(m):
    if not m['rate'] or m['cost'] is None:
        return 0.0
    return (.40*m['rate'] + .25*(1-m['latency']) + m['rate']*(
        .20*min(1,4/m['cost']) + .15*m['fairness']))


class Runner:
    def __init__(self, overrides=None, trace=False):
        self.overrides = overrides or {}
        self.keep_trace = trace
        self.switch = None

    def __call__(self, e):
        if e['type'] == 'reset':
            self.switch = Switch()
            for key, value in self.overrides.items():
                setattr(self.switch, key, value)
            self.arrivals, self.delays, self.trace = {}, [], []
            self.dispatch_cost = self.dispatch_count = self.max_response = 0
            self.max_step_seconds = 0
            return []
        start = time.perf_counter()
        actions = self.switch.step(e)
        self.max_step_seconds = max(self.max_step_seconds, time.perf_counter()-start)
        self.max_response = max(self.max_response,len(json.dumps(actions).encode()))
        if e['type'] == 'request':
            self.arrivals.setdefault(e['task']['id'],e['time'])
        for action in actions:
            if action[0] == 'start':
                self.dispatch_count += 1
                self.dispatch_cost += self.switch.nodes[action[2]]['cost']
            elif action[0] == 'result':
                self.delays.append(e['time']-self.arrivals[action[1]])
        if self.keep_trace:
            self.trace.append(dict(event=e,actions=actions,snapshot=self.switch.snapshot()))
        return actions


def run(events, mode, overrides=None, trace=False):
    runner = Runner(overrides, trace)
    start = time.perf_counter()
    m = simulate(runner, events, mode)
    m.update(P=performance(m),local_group_score=1.5+2.25*performance(m) if m['rate'] else 0,
             requests=len(runner.arrivals), successes=len(runner.delays),
             mean_success_latency=sum(runner.delays)/len(runner.delays) if runner.delays else None,
             dispatch_cost=runner.dispatch_cost,dispatch_count=runner.dispatch_count,
             max_step_seconds=runner.max_step_seconds,max_response_bytes=runner.max_response,
             wall_seconds=time.perf_counter()-start)
    return m, runner


def write_json(path, data):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def fingerprint(events):
    return hashlib.sha256(json.dumps(events,sort_keys=True,separators=(',',':')).encode()).hexdigest()
