"""用教师仿真器跑完 8 类场景。仿真器发现非法动作会抛出 ValueError。"""
import unittest

from student_tests.helpers import Switch
from simulator import scenario, simulate

SIZES = {1: 60, 2: 300, 3: 120, 4: 120, 5: 150, 6: 120, 7: 120, 8: 160}


def direct():
    """不经过子进程，直接把事件交给 Switch。"""
    box = {}

    def send(e):
        if e["type"] == "reset":
            box["switch"] = Switch()
            return []
        return box["switch"].step(e)
    return send


class Scenarios(unittest.TestCase):
    def test_every_group_is_legal_for_every_mode(self):
        for mode in ("static", "random", "round_robin", "least_load", "custom"):
            for group, size in SIZES.items():
                with self.subTest(mode=mode, group=group):
                    result = simulate(direct(), scenario(group, 7, size), mode)
                    self.assertGreater(result["rate"], 0)

    def test_same_input_gives_same_output(self):
        for mode in ("random", "custom"):
            first = simulate(direct(), scenario(8, 11, 160), mode)
            second = simulate(direct(), scenario(8, 11, 160), mode)
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
