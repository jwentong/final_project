"""操作台的状态必须来自同一个 Switch 的快照和事件日志。"""
import json
import threading
import unittest
import urllib.error
import urllib.request

from student_tests.helpers import Switch
from frontend.console import Session, make_server, preset


class ConsoleTest(unittest.TestCase):
    def test_failover_preset_follows_the_brief(self):
        """任务书图 2 的故障路径：第 5 秒旧回执无动作，第 7 秒由 B 交付。"""
        events, mode = preset("failover")
        session = Session(mode)
        session.play(events)
        session.advance(10)
        steps = [(r["time"], r["event"]["type"], r["actions"]) for r in session.log[2:]]
        self.assertEqual(steps, [
            (1, "request", [["start", "T1", "A"]]),
            (3, "offline", [["start", "T1", "B"]]),
            (5, "done", []),
            (7, "done", [["result", "T1"]]),
        ])
        state = session.state()
        self.assertEqual([hop["node"] for hop in state["results"][0]["route"]], ["A", "B"])
        self.assertEqual(state["bill"], 5, "两次派发都要计费")

    def test_log_can_be_replayed_on_a_fresh_switch(self):
        """把日志里的事件重放给新的 Switch，动作和快照应逐条相同。"""
        events, mode = preset("group8")
        session = Session(mode)
        session.play(events)
        session.advance(200)
        self.assertEqual(session.state()["snapshot"], session.switch.snapshot())
        again = Switch()
        for row in session.log:
            self.assertEqual(again.step(dict(row["event"], mode=mode)), row["actions"])
            self.assertEqual(again.snapshot(), row["snapshot"])

    def test_http_round_trip(self):
        server = make_server(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def post(op, **data):
            req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}/{op}",
                                         json.dumps(data).encode(), {"Content-Type": "application/json"})
            with opener.open(req) as answer:
                return json.load(answer)
        try:
            self.assertEqual(post("state")["snapshot"]["online"], ["A", "B", "C"])
            self.assertEqual(post("request", id="T1", skill="math", target="A")["snapshot"]["active"], {"T1": "A"})
            self.assertEqual(post("offline", id="A")["snapshot"]["waiting"], ["T1"])
            self.assertEqual(post("cancel", id="T1")["results"][0]["outcome"], "cancelled")
            with self.assertRaises(urllib.error.HTTPError) as bad:
                post("request", skill="")
            self.assertEqual(bad.exception.code, 400)
            bad.exception.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
