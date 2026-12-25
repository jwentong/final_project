import unittest
from student import Switch
from public_cases import agent, register, request, task, event


class Edge(unittest.TestCase):
    def setUp(self):
        self.s = Switch()
        self.send = lambda e: self.s.step(dict(e, mode='static'))
        for name in 'AB':
            self.send(register(agent(name)))

    def test_stale_then_cancel(self):
        self.send(request(task('x')))
        self.send(event('offline', 1, id='A'))
        self.send(request(task('y'), 1))
        self.send(event('done', 2, id='x', agent='A'))
        self.assertEqual(self.send(event('cancel', 2, id='x')),
                         [['cancelled','x'],['start','y','B']])

    def test_two_expire_before_done(self):
        for name in 'xy':
            self.send(request(task(name, deadline=2)))
        self.send(request(task('z')))
        self.assertEqual(self.send(event('done', 2, id='x', agent='A')),
                         [['expire','x'],['expire','y'],['start','z','A']])

    def test_join_skips_blocked_head(self):
        self.send(request(task('join', deps=['p','q'])))
        for name in 'pq':
            self.send(request(task(name)))
        self.send(event('done', 2, id='q', agent='B'))
        self.assertEqual(self.send(event('done', 2, id='p', agent='A')),
                         [['result','p'],['start','join','A']])

    def test_snapshot_isolation(self):
        self.send(request(task('x',target='B')))
        self.s.snapshot()['active'].clear()
        self.assertEqual(self.s.snapshot()['active'], {'x':'B'})

    def test_busy_discovery_on_update(self):
        self.send(request(task('x')))
        self.send(register(agent('A',['audio']),1))
        self.assertEqual(self.send(event('discover',1,skill='audio',target=None)),[['found',['A']]])
        self.assertEqual(self.send(request(task('y','audio'),1)),[])
        self.assertEqual(self.s.snapshot()['waiting'],['y'])
