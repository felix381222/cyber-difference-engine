"""Regression checks for P1 review findings and grammar carry-over."""
import unittest

from server.director_engine import CyberDirectorService


class P1HandoffEdges(unittest.TestCase):
    def setUp(self):
        self.service = CyberDirectorService(offline=True)

    def test_dangling_parallels_do_not_execute_or_carry(self):
        for text in (
            "一边红色方块淡入2秒，一边。",
            "一边红色方块淡入2秒，一边。蓝色圆点向右移动2秒。",
            "接着一边红色方块淡入2秒，",
        ):
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertEqual(result["status"], "needs_input")
                self.assertIsNone(result.get("scene"))
                self.assertIn("PARALLEL_SCOPE", [x["code"] for x in result["diagnostics"]])

    def test_counter_alias_keeps_both_tracks(self):
        for name in ("读数", "数字"):
            with self.subTest(name=name):
                result = self.service.compose(f"{name}从0到80淡入1秒。")
                self.assertEqual(result["status"], "ok")
                tracks = {x["property"]: x for x in result["scene"]["clips"]}
                self.assertEqual(set(tracks), {"value", "opacity"})
                self.assertEqual((tracks["value"]["from"], tracks["value"]["to"]), (0, 80))
                self.assertTrue(all((x["start"], x["end"]) == (0, 30) for x in tracks.values()))

    def test_chart_synonym_uses_same_closed_list_grammar(self):
        result = self.service.compose("柱状图20，60，90，依序上升3秒。")
        self.assertEqual(result["status"], "ok")
        heights = [(x["start"], x["end"]) for x in result["scene"]["clips"] if x["property"] == "height"]
        self.assertEqual(heights, [(0, 30), (30, 60), (60, 90)])

    def test_flow_ban_partial_overlap_asks_to_disambiguate(self):
        result = self.service.compose("不要流程「甲」「乙」依次出现。流程「甲」，「乙」，「丙」依次出现3秒。")
        self.assertEqual(result["status"], "needs_input")
        self.assertIsNone(result.get("scene"))

    def test_unknown_tails_are_not_consumed_as_data_or_timing(self):
        for text in ("读数从0到80做未知操作2秒。", "红球顺时针转过60度乱动1秒。",
                     "红球淡入，歇一下做未知操作。", "做未知操作柱状图20、40依次升起。"):
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertEqual(result["status"], "needs_input")
                self.assertIsNone(result["scene"])


if __name__ == "__main__":
    unittest.main()
