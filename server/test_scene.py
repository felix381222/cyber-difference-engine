"""Run with: python -S -m unittest server.test_scene (no site packages)."""

from __future__ import annotations

import copy
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from server.api import make_handler
from server.control_registry import digest_asset, manifest
from server.director_engine import CyberDirectorService
from server.intent import Issue
from server.scene_validate import validate

EXAMPLE = (
    "固定机位。蓝色圆点在 2 秒内由左向右移动，同时标题「到站」淡入。停 1 秒，再原路折返 1 秒。不要闪烁。"
)
SHORTCUT = "蓝圆点｜左→右 2s｜同时 标题「到站」淡入｜停 1s｜折返 1s｜固定镜头｜禁闪"


class SceneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = CyberDirectorService(offline=True)
        cls.theme = cls.service.themes["THEME_BRASS_ARCHIVE"]

    def make(self, text=EXAMPLE, **kwargs):
        r = self.service.compose(text, **kwargs)
        self.assertEqual(r["status"], "ok", r["diagnostics"][-1])
        return r["scene"]

    def test_arrival_and_shorthand(self):
        scene = self.make()
        self.assertEqual(self.make(SHORTCUT), scene)
        self.assertEqual(scene["canvas"]["frames"], 120)
        self.assertEqual(
            [(c["start"], c["end"], c["from"], c["to"]) for c in scene["clips"]],
            [(0, 60, 160, 1120), (0, 12, 0, 1), (90, 120, 1120, 160)],
        )
        self.assertEqual(
            [q["module_hint"] for q in scene["cues"]], ["MOD_TRANSIT_TRACK", None, "MOD_TURN_REVERSE"]
        )
        self.assertEqual(self.make(EXAMPLE.replace("左向右", "右向左"))["clips"][0]["from"], 1120)
        self.assertEqual(self.make(EXAMPLE.replace("停 1", "停 2"))["canvas"]["frames"], 150)
        self.assertEqual(self.make(EXAMPLE.replace("，再原路折返 1 秒", ""))["canvas"]["frames"], 90)

    def test_theme_and_fps(self):
        for theme in self.service.themes:
            r = self.make(theme_id=theme, fps=24)
            self.assertEqual(r["nodes"][0]["fill"], "#398BFF")
            self.assertEqual(r["canvas"]["frames"], 96)
            self.assertEqual(r["clips"][1]["end"], 10)
        # Round absolute boundaries, not independently rounded segment lengths.
        r = self.make("方块右移0.15秒，停0.15秒，再折返0.15秒。", fps=10)
        self.assertEqual([q["range"] for q in r["cues"]], [[0, 2], [2, 3], [3, 5]])

    def test_independent_tracks(self):
        r = self.make("绿色方块向右移动1秒，同时放大到2倍0.5秒，同时旋转90度2秒，再返回1秒。")
        self.assertEqual(len(r["nodes"]), 1)
        self.assertEqual(r["canvas"]["frames"], 90)
        self.assertEqual([c["property"] for c in r["clips"]], ["x", "scale", "rotation", "x"])

    def test_pronoun(self):
        a = self.make("蓝球向右移动1秒。它再原路折返1秒。")
        self.assertEqual(a["clips"][-1]["node"], a["clips"][0]["node"])
        result = self.service.compose("红球向右移动1秒，同时蓝球向左移动1秒。它再折返1秒。")
        self.assertEqual(result["diagnostics"][-1]["code"], "AMBIGUOUS")

    def test_source_offsets(self):
        text = "标题「😀，向左、警报」淡入。停半秒。"
        result = self.service.compose(text)
        span = next(x["span"] for x in result["diagnostics"] if x["code"] == "CONTROL")
        self.assertEqual(text[slice(*span)], "标题「😀，向左、警报」淡入")
        self.assertEqual(len(result["scene"]["clips"]), 1)
        self.assertEqual(result["scene"]["nodes"][0]["text"], "😀，向左、警报")

    def test_lexicon(self):
        self.assertEqual(len(self.service.lexicon_entries), 129)
        hits, boosts = self.service.match_lexicon("雨滴！警报未响，字幕「警报」。")
        self.assertEqual([h["term"] for h in hits], ["雨滴", "！"])
        self.assertEqual(boosts, {"MOD_RAIN_SLOW_PUSH": 0.74})
        self.assertEqual(
            self.service.match_lexicon("警报未响，随后警报响了。")[1], {"MOD_ALARM_SHUTTER": 0.92}
        )

    def test_binding_grammar(self):
        for module in self.service.modules:
            resolved = self.service._eval_param_bindings(module, 0.9, 0.25, 0, "测试")
            self.assertEqual(set(resolved), set(module["param_bindings"]))
            if module["id"] == "MOD_TURN_REVERSE":
                self.assertEqual(resolved["mechanism_hud.gear_rpm"], 16)

    def test_data_and_captions(self):
        scene = self.make("流程「排版」→「审核」→「发布」依次出现，停1秒。")
        self.assertEqual([n["text"] for n in scene["nodes"] if n["text"] != "→"], ["排版", "审核", "发布"])
        chart = self.make("柱状图 20，60，90 依次升起共3秒。")
        self.assertEqual([c["start"] for c in chart["clips"] if c["property"] == "height"], [0, 30, 60])
        self.assertEqual([n["text"] for n in chart["nodes"] if n["type"] == "text"], ["20", "60", "90"])
        counter = self.make("数字从0增长到80.5%，持续2秒。")
        self.assertEqual(counter["nodes"][0]["suffix"], "%")
        self.assertEqual(counter["nodes"][0]["decimals"], 1)
        self.assertEqual(counter["clips"][0]["to"], 80.5)

    def test_assets_and_missing_approval(self):
        for row in manifest():
            self.assertTrue(digest_asset(row["id"]))
        text = "齿轮贴图向右移动2秒，同时旋转360度2秒。"
        scene = self.make(text)
        self.assertEqual(scene["nodes"][0]["type"], "sprite")
        scene["assets"][0]["sha256"] = "f" * 64
        with self.assertRaises(Issue):
            validate(self.service, scene, self.theme, set())
        r = self.service.compose(text, asset_ids=[])
        self.assertEqual(r["status"], "preview_only")
        self.assertTrue(r["scene"]["preview_only"])
        self.assertEqual(r["scene"]["assets"], [])

    def test_unhandled_is_not_success(self):
        for t in (
            "卡片滑入。",
            "红色方块折返。",
            "圆点右移1秒，接着做一连串未知表演。",
            "人物挥手。",
            "数字增长到12。",
            "柱状图，依次上升。",
            "蓝球向左1秒，同时向右1秒。",
            "禁止旋转。方块旋转一圈。",
            "卡片移入，频闪。",
            "镜头同时向右摇移。",
        ):
            with self.subTest(text=t):
                result = self.service.compose(t)
                self.assertIsNone(result["scene"])
                self.assertIn(result["status"], ("needs_input", "blocked"))
                self.assertEqual(result["diagnostics"][-1]["level"], "error")

    def test_strict_scene_contract(self):
        scene = self.make()
        for change in (
            lambda s: s["canvas"].update(frames=121),
            lambda s: s["nodes"][0].update(script="unknown"),
            lambda s: s["clips"][0].update(property="width"),
            lambda s: s["clips"][1].update(to=float("nan")),
            lambda s: s["clips"][2].update(start=10),
            lambda s: s["clips"][2].update({"from": 1119}),
            lambda s: s["cues"][2].update(module_hint="MOD_UNKNOWN"),
            lambda s: s["cues"][0].update(clip_ids=[]),
        ):
            bad = copy.deepcopy(scene)
            change(bad)
            with self.assertRaises(Issue):
                validate(self.service, bad, self.theme, set())

    def test_http_offline(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.service))
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)

        def req(url, body=None):
            encoded = json.dumps(body).encode() if body is not None else None
            request = Request(f"http://127.0.0.1:{http.server_port}/api/{url}", data=encoded)
            with urlopen(request, timeout=3) as r:
                return json.load(r)

        self.assertEqual(req("controls")["profile"], "core2d/1")
        scene = req("compose", {"text": EXAMPLE})["scene"]
        self.assertEqual(scene, self.make())
        self.assertEqual(req("validate", {"scene": scene})["status"], "ok")
        self.assertEqual(
            req("validate", {"scene": scene, "locks": {"forbid": ["motion.move"]}})["status"], "blocked"
        )
        self.assertEqual(req("compose", {"text": "圆点", "fps": False})["status"], "blocked")
