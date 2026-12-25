"""在项目根目录运行 py -3.12 -m frontend.check_console。仅用标准库。"""

import json
import threading
import unittest
from http.client import HTTPConnection

from .app import Console, Handler, HTTPServer, MODES


class ConsoleTest(unittest.TestCase):
    def test_initial(self):
        lab = Console()
        snap = lab.switch.snapshot()
        self.assertEqual(snap["active"], {"T2":"B", "T3":"A", "T5":"D"})
        self.assertEqual(snap["waiting"], ["T4"])
        self.assertEqual(lab.total_cost, 15)

    def test_fault(self):
        lab = Console("fault", "static")
        lab.advance(2)
        lab.control(dict(op="offline", id="A"))
        self.assertEqual(lab.history[-1]["actions"], [["start", "T1", "B"]])
        lab.advance(2)
        self.assertEqual(lab.history[-1]["event"]["agent"], "A")
        self.assertEqual(lab.history[-1]["actions"], [])
        self.assertEqual(lab.switch.snapshot()["active"], {"T1":"B"})
        lab.advance(2)
        self.assertEqual(lab.history[-1]["actions"], [["result", "T1"]])
        self.assertEqual(lab.switch.snapshot()["active"], {})
        self.assertEqual(lab.total_cost, 8)

    def test_capacity(self):
        lab = Console("queue", "static")
        self.assertEqual(lab.switch.snapshot()["waiting"], ["T3", "T4"])
        lab.control(dict(op="capacity", id="A", capacity=2))
        self.assertEqual(lab.history[-1]["actions"], [["start", "T3", "A"]])
        self.assertEqual(lab.history[0]["event"]["agent"]["capacity"], 1)
        with self.assertRaises(ValueError):
            lab.control(dict(op="capacity", id="A", capacity=1))

    def test_cancel(self):
        lab = Console("queue", "static")
        lab.control(dict(op="cancel", id="T4"))
        lab.control(dict(op="cancel", id="T1"))
        self.assertEqual(lab.history[-1]["actions"], [["cancelled","T1"],["start","T3","A"]])
        lab.advance(4)
        self.assertEqual(lab.jobs["T1"]["result"], "cancelled")
        self.assertEqual(lab.jobs["T3"]["result"], "result")

    def test_deadline(self):
        lab = Console("timeout", "static")
        lab.advance(4)
        self.assertEqual(lab.history[-2]["actions"], [["expire","T1"],["start","T2","A"]])
        self.assertEqual(lab.history[-1]["actions"], [])
        lab.advance(4)
        self.assertEqual(lab.jobs["T2"]["result"], "result")

    def test_join(self):
        lab = Console("join","static")
        lab.advance(4)
        self.assertEqual(lab.switch.snapshot()["active"], {"T2":"C","T3":"D"})
        lab.advance(3)
        self.assertEqual(lab.switch.snapshot()["waiting"], ["T4"])
        lab.advance(2)
        self.assertEqual(lab.switch.snapshot()["active"], {"T4":"A"})
        lab.advance(4)
        self.assertTrue(all(j["result"] == "result" for j in lab.jobs.values()))

    def test_modes(self):
        for mode in MODES:
            lab = Console("empty",mode)
            lab.control(dict(op="submit",skill="math",count=3,ttl=20))
            self.assertEqual(lab.switch.snapshot()["waiting"], ["T3"])
            lab.advance(8)
            self.assertEqual(sum(j["result"]=="result" for j in lab.jobs.values()),3)
            self.assertEqual(lab.total_cost,sum(j["cost"] for j in lab.jobs.values()))

    def test_reject_restore(self):
        lab = Console("empty")
        lab.control(dict(op="offline",id="D"))
        lab.request("image",12)
        self.assertEqual(lab.jobs["T1"]["result"], "reject")
        lab.control(dict(op="online",id="D"))
        lab.request("image",12)
        self.assertEqual(lab.switch.snapshot()["active"], {"T2":"D"})

    def test_same_node_timer(self):
        lab = Console("empty")
        lab.request("math",20,"A")
        lab.advance(1)
        lab.control(dict(op="offline",id="A"))
        lab.advance(1)
        lab.control(dict(op="online",id="A"))
        lab.advance(2)
        self.assertIsNone(lab.jobs["T1"]["end"])
        lab.advance(2)
        self.assertEqual(lab.jobs["T1"]["end"], 6)

    def test_local_api(self):
        # 使用临时端口验证静态资源、状态查询、控制与日志导出，不影响操作台。
        with HTTPServer(("127.0.0.1",0),Handler) as server:
            server.lab = Console()
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            def request(path,payload=None):
                client=HTTPConnection(*server.server_address,timeout=3)
                try:
                    if payload is None:
                        client.request("GET",path)
                    else:
                        client.request("POST",path,json.dumps(payload),
                                       {"Origin":f"http://127.0.0.1:{server.server_port}",
                                        "Content-Type":"application/json"})
                    r=client.getresponse()
                    self.assertEqual(r.status,200)
                    return r.read()
                finally:
                    client.close()
            try:
                for path in ["/","/style.css","/app.js"]:
                    self.assertTrue(request(path))
                self.assertEqual(json.loads(request("/state"))["time"],4)
                request("/control",dict(op="reset",scene="fault",mode="static"))
                request("/control",dict(op="advance",seconds=2))
                request("/control",dict(op="offline",id="A"))
                request("/control",dict(op="advance",seconds=4))
                data=json.loads(request("/export"))
                self.assertEqual(data["state"]["cost"],8)
                self.assertEqual(data["history"][-1]["actions"],[["result","T1"]])
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main(verbosity=2)
