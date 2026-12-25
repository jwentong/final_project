"""P5 统计口径及控制变量测试，不更改教师测试。"""
import io
import unittest
from public_cases import agent,event,register,request,task
from results.p5_experiments import make_events,task_signature,trace_run,validate_design

class ExperimentTest(unittest.TestCase):
    def test_control_variables(self):
        validate_design()
        slow=make_events(811,18,16,0)
        fast=make_events(811,18,1,0)
        self.assertEqual(task_signature(slow),task_signature(fast))
        self.assertEqual(slow[-1]["time"]-1,16*(fast[-1]["time"]-1))

    def test_delay_includes_queue(self):
        events=[register(agent("A",delay=3,cost=2)),request(task("a")),request(task("b"))]
        m,rows=trace_run(events,"custom","test",io.StringIO())
        self.assertEqual([x["actual_latency_s"] for x in rows],[3,6])
        self.assertEqual(m["mean_success_latency_s"],4.5)
        self.assertEqual(m["cost"],2)

    def test_cost_includes_interrupted_start(self):
        events=[register(agent("A",delay=3,cost=5)),register(agent("B",delay=4,cost=2)),
                request(task("a")),event("offline",1,id="A")]
        m,rows=trace_run(events,"least_load","test",io.StringIO())
        self.assertEqual(m["success"],1)
        self.assertEqual(rows[0]["attempts"],2)
        self.assertEqual(rows[0]["actual_latency_s"],5)
        self.assertEqual(m["cost"],7)

    def test_no_success_is_missing_not_zero(self):
        events=[register(agent("A",delay=5)),request(task("a",deadline=1))]
        m,rows=trace_run(events,"custom","test",io.StringIO())
        self.assertEqual(m["success"],0)
        self.assertIsNone(m["mean_success_latency_s"])
        self.assertIsNone(m["cost"])
        self.assertEqual(rows[0]["status"],"expire")

if __name__=="__main__":
    unittest.main()
