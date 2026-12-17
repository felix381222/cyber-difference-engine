import unittest

from server.director_engine import CyberDirectorService
from server.intent import parse


class LexicalRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = CyberDirectorService(offline=True)

    def test_target_and_angle_locks(self):
        for command in (
            "圆点禁止缩小，再让圆点用0.5秒缩为0.6倍。",
            "方块不要转动，方块用1秒顺时针转过90度。",
            "方块缩至原来的60%。别缩至原来的60%。",
        ):
            with self.subTest(command=command):
                result = self.service.compose(command)
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["diagnostics"][-1]["code"], "LOCK_CONFLICT")
                self.assertIsNone(result["scene"])

    def test_playback_is_not_scale(self):
        for prefix in "播回快慢倒重连":
            with self.subTest(prefix=prefix):
                result = self.service.compose(f"方块{prefix}放到120%")
                self.assertEqual(result["status"], "needs_input")
                self.assertIsNone(result["scene"])

    def test_duration_boundaries(self):
        for unit in ("500ms", "500MS", "0.5s", "半秒", "15帧"):
            with self.subTest(unit=unit):
                clauses = parse(f"方块淡入{unit}后淡出1s", 30)
                self.assertEqual([c.seconds for c in clauses], [0.5, 1])
        for hold in ("等待", "停顿", "暂停", "静止"):
            with self.subTest(hold=hold):
                clauses = parse(f"方块用半秒淡入后{hold}1秒", 30)
                self.assertEqual([c.seconds for c in clauses], [0.5, 1])
                self.assertEqual(len(parse(f"禁止方块淡入后{hold}1秒", 30)), 1)

    def test_sequential_targets(self):
        result = self.service.compose("方块用500ms逆时针转过90度后停顿1s再缩为50%")
        self.assertEqual(result["status"], "ok")
        clips = result["scene"]["clips"]
        self.assertEqual([(c["start"], c["to"]) for c in clips], [(0, -90), (45, 0.5)])
