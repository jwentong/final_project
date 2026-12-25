"""Console integration tests exercise the same Switch and actual timed receipts."""
import unittest
from frontend.server import Engine


class ConsoleTests(unittest.TestCase):
    def test_failure_demo_ignores_old_receipt_and_counts_both_dispatches(self):
        engine=Engine()
        state=engine.command(dict(action='demo',name='failover'))
        self.assertEqual(state['snapshot']['active'],{'故障任务':'B'})
        self.assertEqual(state['metrics']['cost'],8)
        engine.command(dict(action='advance',seconds=1))
        self.assertEqual(engine.state()['results'],[])
        state=engine.command(dict(action='advance',seconds=4))
        self.assertEqual(state['metrics']['successes'],1)
        self.assertEqual(state['snapshot']['active'],{})
        old=[row for row in engine.logs if row['event']['type']=='done' and row['event']['agent']=='A']
        self.assertEqual(old[0]['actions'],[])

    def test_diamond_demo_joins_only_after_both_branches(self):
        engine=Engine()
        engine.command(dict(action='demo',name='diamond'))
        engine.command(dict(action='advance',seconds=2))
        self.assertEqual(set(engine.state()['snapshot']['active']),{'分支一','分支二'})
        engine.command(dict(action='advance',seconds=2))
        self.assertNotIn('汇合',engine.state()['snapshot']['active'])
        engine.command(dict(action='advance',seconds=5))
        self.assertEqual(engine.state()['metrics']['successes'],4)

    def test_duplicate_submission_does_not_duplicate_tick_or_cost(self):
        engine=Engine()
        engine.command(dict(action='request',id='same'))
        count,cost=len(engine.pending),engine.cost
        engine.command(dict(action='request',id='same'))
        self.assertEqual(len(engine.pending),count)
        self.assertEqual(engine.cost,cost)

    def test_invalid_node_and_time_are_rejected(self):
        engine=Engine()
        with self.assertRaises(ValueError):
            engine.command(dict(action='register',id='C',capacity=0))
        with self.assertRaises(ValueError):
            engine.command(dict(action='advance',seconds=-1))


if __name__=='__main__':
    unittest.main()
