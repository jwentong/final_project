"""Independent protocol examples; run: python -m unittest discover -s student_tests -v."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch


def node(name='A', skills=None, capacity=1, delay=2, cost=2):
    return dict(id=name, skills=skills or ['math'], capacity=capacity, delay=delay, cost=cost)


def job(name, deadline=20, deps=None, target=None, skill='math'):
    return dict(id=name, skill=skill, deadline=deadline, deps=deps or [], target=target)


class SwitchTests(unittest.TestCase):
    def setUp(self):
        self.s = Switch()

    def send(self, kind, time=0, mode='static', **data):
        return self.s.step(dict(type=kind, time=time, mode=mode, **data))

    def test_deadline_tie_and_release(self):
        self.send('register', agent=node())
        self.send('request', task=job('due', deadline=2))
        self.send('request', task=job('next'))
        self.assertEqual(self.send('done', 2, id='due', agent='A'),
                         [['expire', 'due'], ['start', 'next', 'A']])
        self.assertEqual(self.s.snapshot()['active'], {'next': 'A'})
        self.assertEqual(self.send('done', 4, id='next', agent='A'), [['result', 'next']])

    def test_reregister_preserves_occupancy(self):
        self.send('register', agent=node(capacity=2))
        self.send('request', task=job('one'))
        self.send('request', task=job('two'))
        self.assertEqual(self.send('register', 1, agent=node(capacity=1)), [])
        self.assertEqual(self.send('request', 1, task=job('three')), [])
        self.assertEqual(self.send('done', 2, id='one', agent='A'), [['result', 'one']])
        self.assertEqual(self.send('done', 2, id='two', agent='A'),
                         [['result', 'two'], ['start', 'three', 'A']])

    def test_cancel_frees_slot_and_terminal_is_idempotent(self):
        self.send('register', agent=node())
        self.send('request', task=job('one'))
        self.send('request', task=job('two'))
        self.assertEqual(self.send('cancel', 1, id='one'),
                         [['cancelled', 'one'], ['start', 'two', 'A']])
        self.assertEqual(self.send('cancel', 1, id='one'), [])
        self.assertEqual(self.send('request', 1, task=job('one')), [])
        self.assertEqual(self.send('done', 2, id='one', agent='A'), [])

    def test_offline_waits_for_recovery(self):
        self.send('register', agent=node())
        self.send('request', task=job('one'))
        self.assertEqual(self.send('offline', 1, id='A'), [])
        self.assertEqual(self.s.snapshot(), dict(online=[], waiting=['one'], active={}))
        self.assertEqual(self.send('register', 3, agent=node('B')), [['start', 'one', 'B']])
        self.assertEqual(self.send('done', 4, id='one', agent='A'), [])
        self.assertEqual(self.send('done', 5, id='one', agent='B'), [['result', 'one']])

    def test_same_node_recovery_rejects_premature_old_receipt(self):
        self.send('register', agent=node(delay=4))
        self.send('request', task=job('one'))
        self.send('offline', 1, id='A')
        self.assertEqual(self.send('register', 2, agent=node(delay=4)), [['start', 'one', 'A']])
        self.assertEqual(self.send('done', 4, id='one', agent='A'), [])
        self.assertEqual(self.send('done', 6, id='one', agent='A'), [['result', 'one']])
        self.assertEqual(self.send('done', 6, id='one', agent='A'), [])

    def test_dependency_diamond(self):
        self.send('register', agent=node(capacity=2))
        self.send('request', task=job('root'))
        self.send('request', task=job('left', deps=['root']))
        self.send('request', task=job('right', deps=['root']))
        self.send('request', task=job('join', deps=['left', 'right']))
        self.assertEqual(self.send('done', 2, id='root', agent='A'),
                         [['result', 'root'], ['start', 'left', 'A'], ['start', 'right', 'A']])
        self.assertEqual(self.send('done', 4, id='right', agent='A'), [['result', 'right']])
        self.assertEqual(self.send('done', 4, id='left', agent='A'),
                         [['result', 'left'], ['start', 'join', 'A']])

    def test_snapshot_is_independent_and_busy_nodes_are_discoverable(self):
        self.send('register', agent=node())
        self.send('request', task=job('one'))
        self.assertEqual(self.send('discover', skill='math', target=None), [['found', ['A']]])
        snap = self.s.snapshot()
        snap['online'].clear()
        snap['active'].clear()
        self.assertEqual(self.s.snapshot()['active'], {'one': 'A'})

    def test_missing_target_rejected_even_with_matching_other_node(self):
        self.send('register', agent=node())
        self.assertEqual(self.send('request', task=job('one', target='B')), [['reject', 'one']])
        self.assertEqual(self.send('request', task=job('one')), [])

    def test_custom_waits_for_feasible_fast_slot(self):
        self.send('register', agent=node('fast', delay=2, cost=8))
        self.send('register', agent=node('slow', delay=10, cost=1))
        self.send('request', mode='custom', task=job('first', target='fast'))
        self.assertEqual(self.send('request', mode='custom', task=job('urgent', deadline=6)), [])
        self.assertEqual(self.send('done', 2, mode='custom', id='first', agent='fast'),
                         [['result', 'first'], ['start', 'urgent', 'fast']])

    def test_random_seed_is_per_switch_and_repeatable(self):
        def trace():
            self.s = Switch()
            for name in ['A', 'B', 'C']:
                self.send('register', agent=node(name, capacity=20))
            return [self.send('request', mode='random', task=job(str(i))) for i in range(12)]
        first, second = trace(), trace()
        self.assertEqual(first, second)
        self.assertTrue(all(isinstance(actions, list) and len(actions) == 1 for actions in first))


if __name__ == '__main__':
    unittest.main()
