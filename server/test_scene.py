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
from server.intent import Issue, parse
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

    @staticmethod
    def without_shot_hints(scene):
        """Shot hints are suggestions; temporal surface forms must not change them."""
        scene = copy.deepcopy(scene)
        for cue in scene.get("cues", []):
            cue.pop("module_hint", None)
        return scene

    def test_temporal_surface_forms(self):
        for variant, canonical in (
            ("标题「开场」淡入，花1.2秒。", "标题「开场」淡入1.2秒。"),
            ("标题「开场」淡入，一共2秒。", "标题「开场」淡入2秒。"),
            ("标题「开场」淡入，总共持续3秒。", "标题「开场」淡入3秒。"),
            ("数字从5增长到65%，这个过程持续1.5秒。", "数字从5增长到65%，持续1.5秒。"),
            ("流程「排版」→「审核」依次出现，共持续3秒。", "流程「排版」→「审核」依次出现共3秒。"),
            (
                "标题「开场」淡入0.6秒后停留1秒，再淡出0.4秒。",
                "标题「开场」淡入0.6秒，停留1秒，再淡出0.4秒。",
            ),
        ):
            with self.subTest(text=variant):
                self.assertEqual(
                    self.without_shot_hints(self.make(variant)),
                    self.without_shot_hints(self.make(canonical)),
                )

    def test_temporal_offsets_and_boundaries(self):
        attached = "标题「晨光」淡入，花1秒。"
        clauses = parse(attached, 30)
        self.assertEqual(len(clauses), 1)
        self.assertEqual(attached[slice(*clauses[0].span)], "标题「晨光」淡入，花1秒")
        self.assertEqual(clauses[0].seconds, 1)
        split = "标题「晨光」淡入0.8秒后停留1秒。"
        self.assertEqual(
            [c.source for c in parse(split, 30)], ["标题「晨光」淡入0.8秒", "停留1秒"]
        )

    def test_entry_direction_and_same_time_clause(self):
        canonical = self.make("卡片从右侧滑入1秒，同时字幕「已归档」淡入0.5秒。")
        variant = self.make("卡片从右边滑进来，花1秒；同一时间，字幕「已归档」淡入，花0.5秒。")
        self.assertEqual(self.without_shot_hints(variant), self.without_shot_hints(canonical))
        card = next(n for n in variant["nodes"] if n["type"] == "rect")
        clip = next(c for c in variant["clips"] if c["node"] == card["id"] and c["property"] == "x")
        self.assertEqual((clip["from"], clip["to"]), (1520, 640))
        left = self.make("卡片从左边滑进来，花1秒。")
        left_clip = next(c for c in left["clips"] if c["property"] == "x")
        self.assertEqual((left_clip["from"], left_clip["to"]), (-240, 640))
        # Lateral motion has a different start point from entry from that side.
        lateral = self.make("卡片向右移动，花1秒。")
        lateral_clip = next(c for c in lateral["clips"] if c["property"] == "x")
        self.assertEqual((lateral_clip["from"], lateral_clip["to"]), (160, 1120))

    def test_chart_sequence_flag(self):
        scene = self.make("柱状图 12、24、36 按顺序升起，总共3秒。")
        canonical = self.make("柱状图 12、24、36 依次升起，共3秒。")
        self.assertEqual(self.without_shot_hints(scene), self.without_shot_hints(canonical))
        heights = [c for c in scene["clips"] if c["property"] == "height"]
        self.assertEqual([(c["start"], c["end"]) for c in heights], [(0, 30), (30, 60), (60, 90)])

    def test_same_time_inside_phrase_is_not_a_separator(self):
        result = self.service.compose("圆点向右移动1秒，并且在同一时间向左移动1秒。")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("TRACK_CONFLICT", {d["code"] for d in result["diagnostics"]})

    def test_temporal_words_inside_quotes_stay_literal(self):
        scene = self.make("标题「按顺序1秒后停留，总共3秒」淡入1.5秒。")
        self.assertEqual([n["text"] for n in scene["nodes"] if n["type"] == "text"], ["按顺序1秒后停留，总共3秒"])
        self.assertEqual(scene["canvas"]["frames"], 45)
        self.assertEqual(len(scene["cues"]), 1)

    def test_negation_scope_is_not_widened(self):
        # "不" remains local and ambiguous; only the explicit global ban locks rotation.
        local = self.service.compose("红色圆点向右移动1秒，不旋转。再旋转90度1秒。")
        banned = self.service.compose("红色圆点向右移动1秒，不要旋转。再旋转90度1秒。")
        self.assertEqual(local["status"], "ok")
        self.assertEqual(banned["status"], "blocked")
        self.assertIn("LOCK_CONFLICT", {d["code"] for d in banned["diagnostics"]})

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

    def test_absolute_units_and_detached_phrasing(self):
        for text in (
            "自第1.25秒起，粉色方块向右移动0.75秒。",
            "粉色方块从1250毫秒起算向右移动，持续750毫秒。",
            "粉色方块向右移动18帧，开始于第30帧。",
            "粉色方块用0.75秒，在第30帧开始，向右移动。",
            "粉色方块在1.25秒时，用18帧向右移动。",
            "粉色方块，向右移动，花750ms，从1.25s开始。",
            "粉色方块自第３０帧开始，持续０.７５秒，向右移动。",
        ):
            with self.subTest(text=text):
                scene = self.make(text, fps=24)
                self.assertEqual(scene["canvas"]["frames"], 48)
                self.assertEqual([q["range"] for q in scene["cues"]], [[0, 30], [30, 48]])
                self.assertEqual(scene["cues"][0]["clip_ids"], [])
                self.assertIsNone(scene["cues"][0]["module_hint"])
                self.assertEqual(scene["nodes"][0]["opacity"], 1)
                clip, = scene["clips"]
                self.assertEqual((clip["property"], clip["start"], clip["end"]), ("x", 30, 48))
                self.assertEqual(scene["nodes"][0]["x"], clip["from"])
                self.assertGreater(clip["to"], clip["from"])

    def test_anchor_is_not_a_duration(self):
        for start in ("自0秒起", "第0帧开始", "从零毫秒起算"):
            actual = self.make("紫色方块" + start + "逆时针旋转45度，用时0.5秒。")
            self.assertEqual(actual, self.make("紫色方块逆时针旋转45度，用时0.5秒。"))
        # No duration in this command; defaults still belong to the control.
        scene = self.make("黄色方块从第二秒开始向左移动。")
        self.assertEqual(scene["canvas"]["frames"], 90)
        self.assertEqual(scene["clips"][0]["start"], 60)

    def test_anchor_keeps_initial_opacity(self):
        for verb, expected in (("淡入", 0), ("淡出", 1)):
            scene = self.make(f"字幕「雾」从第12帧开始{verb}，用时6帧。")
            clip, = scene["clips"]
            self.assertEqual(clip["property"], "opacity")
            self.assertEqual(clip["start"], 12)
            self.assertEqual(clip["from"], expected)
            self.assertEqual(clip["to"], 1-expected)
            self.assertEqual(scene["nodes"][0]["opacity"], expected)

    def test_anchor_original_offsets(self):
        text = "从第７帧起，标题「🌒第0秒起，不要淡入」淡入，花11帧。"
        action, = parse(text, 30)
        self.assertEqual(text[slice(*action.span)], action.source)
        self.assertEqual(text[action.anchor.start:action.anchor.end], "从第７帧起")
        self.assertEqual(text[slice(*action.duration_span)], "11帧")
        scene = self.make(text)
        self.assertEqual(scene["nodes"][0]["text"], "🌒第0秒起，不要淡入")
        self.assertEqual(scene["canvas"]["frames"], 18)

    def test_atomic_timing_failure(self):
        cases = [
            ("球从第3秒开始向右移动0秒。", "TIME_LIMIT"),
            ("球从第0秒起向右移动0帧。", "TIME_LIMIT"),
            ("球从第-2秒开始向右移动1秒。", "TIME_LIMIT"),
            ("球自负一秒起向右移动。", "TIME_LIMIT"),
            ("球从第1.2帧起向右移动1秒。", "FRAME_NUMBER"),
            ("球从第119秒起向右移动2秒。", "TIME_LIMIT"),
            ("球从第120秒起向右移动。", "START_LIMIT"),
            ("球从第2秒起向右移动，第2秒开始。", "MULTIPLE_STARTS"),
            ("球在第2秒起移动1秒，持续3秒。", "MULTIPLE_TIMES"),
            ("球从第几秒起向右移动1秒。", "AMBIGUOUS_START"),
            ("球从2秒到4秒向右移动。", "AMBIGUOUS_START"),
            ("球自3秒开始向右移动，同时放大。", "ANCHOR_SCOPE"),
            ("球从3秒起旋转并淡入。", "ANCHOR_SCOPE"),
            ("球自3秒开始，先淡出再淡入。", "ANCHOR_SCOPE"),
            ("球自3秒起，做一项未定义表演，然后向右移动。", "UNSUPPORTED"),
            ("禁止旋转。方块从1秒起旋转45度。", "LOCK_CONFLICT"),
            ("标题「潮」在第1秒起淡入1秒，24帧/秒。", "FPS_OPTION"),
        ]
        for text, reason in cases:
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertIsNone(result["scene"])
                self.assertEqual(result["diagnostics"][-1]["code"], reason)

    def test_anchor_clock_rounds_absolute_end(self):
        scene = self.make("白色卡片自150毫秒起从左侧滑入，持续150毫秒。", fps=10)
        self.assertEqual([q["range"] for q in scene["cues"]], [[0, 2], [2, 3]])
        self.assertLess(scene["nodes"][0]["x"], 0)
        self.assertEqual(len(scene["clips"]), 1)
        result = self.service.compose("白色卡片自1秒起向左移动，持续1毫秒。")
        self.assertEqual(result["diagnostics"][-1]["code"], "SHORT_CLIP")

    def test_single_timed_subject(self):
        for text, start in (
            ("紫色方块用1.3秒，向右移动。", 0),
            ("紫色方块在1.3秒内，向右移动。", 0),
            ("从第12帧起，紫色方块在1.3秒内，向右移动。", 12),
            ("紫色方块在第12帧开始，在1.3秒内，向右移动。", 12),
        ):
            clip, = self.make(text)["clips"]
            self.assertEqual((clip["start"], clip["end"]), (start, start+39))
        self.assertIsNone(self.service.compose("紫色方块随意翻滚用1秒，向右移动。")["scene"])

    def test_duration_tails_are_not_anchors(self):
        for suffix in ("内", "里", "中", "之中", "之内"):
            scene = self.make(f"方块在3秒{suffix}向上移动。")
            self.assertEqual(scene["canvas"]["frames"], 90)
            self.assertEqual(scene["clips"][0]["start"], 0)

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
        anchored = req("compose", {"text":"从第3秒起，方块向上移动1秒。", "fps":24})
        self.assertEqual(anchored["scene"]["clips"][0]["start"], 72)
        self.assertEqual(req("validate", {"scene": anchored["scene"]})["status"], "ok")
        scene = req("compose", {"text": EXAMPLE})["scene"]
        self.assertEqual(scene, self.make())
        self.assertEqual(req("validate", {"scene": scene})["status"], "ok")
        self.assertEqual(
            req("validate", {"scene": scene, "locks": {"forbid": ["motion.move"]}})["status"], "blocked"
        )
        self.assertEqual(req("compose", {"text": "圆点", "fps": False})["status"], "blocked")
