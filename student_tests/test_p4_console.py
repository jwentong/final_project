"""P4 后端集成测试：证明操作台状态来自真实 Switch 和实际事件。"""
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from frontend.console import Console
from frontend.server import make_server


class ConsoleTest(unittest.TestCase):
    def test_failover_invalidates_old_callback_and_charges_both_dispatches(self):
        c = Console()
        tid = c.request("math", 24)
        first = c.switch.snapshot()["active"][tid]
        c.advance(1)
        c.offline(first)
        second = c.switch.snapshot()["active"][tid]
        self.assertNotEqual(first, second)
        self.assertNotIn(first, c.switch.snapshot()["online"])
        c.advance(15)
        s = c.state(full_log=True)
        task = s["tasks"][0]
        self.assertEqual(task["status"], "success")
        self.assertEqual([a["agent"] for a in task["attempts"]], [first, second])
        self.assertEqual([a["status"] for a in task["attempts"]], ["interrupted", "success"])
        self.assertEqual(s["metrics"]["cost"], sum(a["cost"] for a in task["attempts"]))
        self.assertEqual(s["metrics"]["success"], 1)
        self.assertEqual(s["snapshot"], c.switch.snapshot())
        self.assertTrue(any(log["event"]["type"] == "discarded_done" and
                            log["event"]["id"] == tid and log["source"] == "driver"
                            for log in s["logs"]))
        # 只有一次核心 result 动作。
        self.assertEqual(sum(action == ["result", tid] for log in s["logs"]
                             for action in log["actions"]), 1)
        c.recover(first)
        self.assertIn(first, c.switch.snapshot()["online"])

    def test_queue_capacity_cancel_and_release(self):
        c = Console()
        c.register({"id":"ONLY","skills":["isolated"],"capacity":1,"delay":3,"cost":2})
        a, b = c.request("isolated", 20), c.request("isolated", 20)
        self.assertEqual(c.switch.snapshot()["waiting"], [b])
        c.capacity("ONLY", 2)
        self.assertEqual(c.switch.snapshot()["active"], {a:"ONLY",b:"ONLY"})
        self.assertEqual(c.switch.nodes["ONLY"]["busy"], 2)
        c.cancel(a)
        self.assertEqual(c.switch.nodes["ONLY"]["busy"], 1)
        c.advance(4)
        self.assertEqual(c.switch.nodes["ONLY"]["busy"], 0)
        self.assertEqual([t["status"] for t in c.state()["tasks"]], ["cancelled","success"])
        self.assertEqual(c.state()["metrics"]["cost"], 4)

    def test_deadline_priority_with_fixed_baseline(self):
        c = Console()
        c.set_mode("static")
        c.register({"id":"EX","skills":["deadline"],"capacity":1,"delay":3,"cost":7})
        tid = c.request("deadline", 3)
        c.advance(3)
        s = c.state()
        self.assertEqual(s["tasks"][0]["status"], "expired")
        self.assertEqual(s["metrics"]["success"], 0)
        self.assertEqual(s["metrics"]["cost"], 7)
        self.assertFalse(any(a == ["result",tid] for log in s["logs"] for a in log["actions"]))

    def test_workflow_four_tasks_obey_dependencies(self):
        c = Console()
        c.workflow()
        self.assertEqual(c.state()["metrics"]["submitted"], 4)
        self.assertEqual(c.state()["metrics"]["waiting"], 3)
        c.advance(40)
        s = c.state()
        self.assertEqual(s["metrics"]["success"], 4)
        byid = {t["id"]:t for t in s["tasks"]}
        for task in s["tasks"]:
            for dep in task["deps"]:
                self.assertGreaterEqual(task["attempts"][0]["start"], byid[dep]["end"])
        self.assertEqual(s["metrics"]["cost"], sum(t["total_cost"] for t in s["tasks"]))
        self.assertEqual(s["snapshot"]["active"], {})
        self.assertEqual(s["snapshot"]["waiting"], [])

    def test_discover_includes_busy_and_validation_preserves_state(self):
        c = Console(demo=True)
        c.discover("math")
        self.assertEqual(c.state()["latest_discovery"]["nodes"], ["A01", "A02"])
        before = c.switch.snapshot()
        with self.assertRaises(ValueError):
            c.request("math", 0)
        with self.assertRaises(ValueError):
            c.register({"id":"bad id","skills":["math"],"capacity":1,"delay":3,"cost":2})
        self.assertEqual(c.switch.snapshot(), before)

    def test_http_actual_actions_and_export(self):
        server = make_server(0,demo=False)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        def req(path,payload=None):
            if payload is None:
                return urlopen(base+path,timeout=5)
            return urlopen(Request(base+path,data=json.dumps(payload).encode(),
                                   headers={"Content-Type":"application/json"}),timeout=5)
        try:
            with req("/") as response:
                self.assertIn("AgentSwitch", response.read().decode())
            with req("/api/action",{"action":"request","skill":"math","duration":24,"deps":[]}) as response:
                data=json.load(response)
            self.assertEqual(data["metrics"]["running"],1)
            with req("/api/action",{"action":"advance","seconds":20}) as response:
                data=json.load(response)
            self.assertEqual(data["metrics"]["success"],1)
            with req("/api/export") as response:
                export=json.load(response)
            self.assertEqual(export["snapshot"],server.console.switch.snapshot())
            self.assertEqual(export["log_count"],len(export["logs"]))
            with self.assertRaises(HTTPError) as error:
                req("/api/action",{"action":"advance","seconds":-1})
            self.assertEqual(error.exception.code,400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__=="__main__":
    unittest.main()
