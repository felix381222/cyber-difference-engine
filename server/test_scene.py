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

    def test_p1_alias_tracks_and_original_spans(self):
        text = "标题「😀紧接着禁止缩到0.5倍」用1秒顺时针转90度，紧接着逆时针转半圈1秒，再缩到原来的 50%，同时逆时针转45度，最后放到2倍。"
        result = self.service.compose(text)
        self.assertEqual(result["status"], "ok", result["diagnostics"])
        scene = result["scene"]
        self.assertEqual(scene["nodes"][0]["text"], "😀紧接着禁止缩到0.5倍")
        self.assertEqual(
            [(c["property"], c["from"], c["to"], c["start"], c["end"]) for c in scene["clips"]],
            [("rotation", 0, 90, 0, 30), ("rotation", 90, -90, 30, 60),
             ("scale", 1, 0.5, 60, 78), ("rotation", -90, -135, 60, 90), ("scale", 0.5, 2, 90, 108)],
        )
        controls = [d for d in result["diagnostics"] if d["code"] == "CONTROL"]
        self.assertEqual([d["keyword"] for d in controls], ["顺时针转", "转半圈", "缩到", "逆时针转", "放到"])
        self.assertEqual(text[slice(*controls[1]["span"])], "逆时针转半圈1秒")
        anchored = self.make("方块从第1秒开始用500毫秒逆时针转４５度。", fps=24)
        clip = anchored["clips"][0]
        self.assertEqual((clip["start"], clip["end"], clip["to"]), (24, 36, -45))

    def test_p1_boundaries_and_holds(self):
        text = "卡片用800毫秒淡入后停留1秒，紧接着用半秒向右移动后停半秒。"
        clauses = parse(text, 30)
        self.assertEqual([c.source for c in clauses], ["卡片用800毫秒淡入", "停留1秒", "用半秒向右移动", "停半秒"])
        self.assertEqual([q["range"] for q in self.make(text)["cues"]], [[0, 24], [24, 54], [54, 69], [69, 84]])
        negated = self.make("蓝球不要淡入后停留2秒，蓝球向右移动1秒。")
        self.assertEqual(negated["canvas"]["frames"], 30)
        self.assertEqual([c["property"] for c in negated["clips"]], ["x"])
        self.assertEqual(self.make("蓝球禁止停留，红球淡入后停留2秒。")["canvas"]["frames"], 72)

    def test_p1_chart_parallel_scope(self):
        chart = self.make("柱状图10、20一起升起来，共用3秒。")
        self.assertEqual([(c["start"], c["end"]) for c in chart["clips"] if c["property"] == "height"],
                         [(0, 90), (0, 90)])
        with_actor = self.make("柱状图10、20一起升起时蓝球淡入。")
        self.assertEqual([(c["property"], c["start"], c["end"]) for c in with_actor["clips"] if c["node"] == "dot1"],
                         [("opacity", 0, 12)])
        self.assertEqual(len(with_actor["cues"]), 1)
        no_flash = self.make("柱状图10、20一起升起不闪烁，蓝球淡入。")
        self.assertEqual([n["id"] for n in no_flash["nodes"] if n["type"] == "rect"], ["bar1", "bar2"])
        self.assertEqual([n["fill"] for n in no_flash["nodes"] if n["type"] == "circle"], ["#398BFF"])

    def test_p1_alias_locks(self):
        for text in (
            "蓝球禁止停留，蓝球淡入后停留2秒。",
            "蓝色方块不要顺时针转，然后蓝色方块顺时针转90度。",
            "卡片禁止旋转，卡片逆时针转120度。",
            "方块不得放到2倍，方块放大到2倍。",
            "蓝色卡片不要放到2倍，蓝色卡片用1秒缩放到2倍。",
            "方块缩到50%，禁止缩小。",
            "禁止缩放，圆点放到120%。",
        ):
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertEqual(result["status"], "blocked", result["diagnostics"])
                self.assertEqual(result["diagnostics"][-1]["code"], "LOCK_CONFLICT")
                self.assertIsNone(result["scene"])
        other = self.make("红球禁止顺时针转，蓝球用1秒顺时针转动90度。")
        self.assertEqual([c["to"] for c in other["clips"]], [90])
        opposite = self.make("卡片不要缩到0.5倍，卡片缩放到2倍。")
        self.assertEqual([c["to"] for c in opposite["clips"]], [2])
        locked = self.service.compose("卡片缩到0.5倍。", locks={"forbid": ["motion.shrink"]})
        self.assertEqual(locked["status"], "blocked")

    def test_p1_partial_matches_fail_closed(self):
        for text in (
            "方块顺时针转90度逆时针转45度", "方块顺时针转90度和180度",
            "红球每秒顺时针转90度", "红球每2秒顺时针转90度", "红球每隔３帧逆时针转10度",
            "圆点顺时针转一圈半", "方块顺时针转1圈/秒持续3秒", "圆点逆时针转-90度",
            "圆点顺时针转场", "卡片放到左侧", "方块播放到120%", "卡片放到2倍速",
            "圆点放到120%位置", "圆点放到2倍半", "方块缩到-0.5倍", "方块放到0.5倍",
            "柱状图10、20一起升起50像素", "柱状图10、20依次一起升起",
        ):
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertEqual(result["status"], "needs_input", result["diagnostics"])
                self.assertIsNone(result["scene"])
        for camera in ("镜头顺时针转90度", "镜头放到2倍", "摄影机缩到50%", "镜头用1秒逆时针转90度"):
            with self.subTest(camera=camera):
                result = self.service.compose("蓝球淡入，" + camera)
                self.assertEqual(result["diagnostics"][-1]["code"], "CAMERA_LOCK")
                self.assertIsNone(result["scene"])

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

    def test_p0_native_polarity_and_alias_bans(self):
        blocked_cases = [
            "红色方块不要显现，然后红色方块用1秒显现。",
            "红色方块不要消失，然后红色方块用1秒消失。",
            "蓝色圆点不要左移，然后蓝色圆点用1秒向左移。",
            "卡片不要滑入，然后卡片用1秒从左侧滑入。",
            "黄色方块不要变大，然后黄色方块用1秒变大到2倍。",
            "黄色方块不要变小，然后黄色方块用1秒变小到0.5倍。",
            "不要计数，数字从0增长到100用1秒。",
            "红色方块向右移动1秒，不要回到原位，再回到原位用1秒。",
            "蓝色圆点不用旋转，蓝色圆点用1秒旋转90度。",
            "红色方块不要淡入，然后红色方块用1秒浮现。",
            "不要缩放，红色方块用1秒缩小到0.5倍。",
        ]
        for text in blocked_cases:
            with self.subTest(text=text):
                res = self.service.compose(text)
                self.assertEqual(res["status"], "blocked", res["diagnostics"])
                self.assertIn("LOCK_CONFLICT", {d["code"] for d in res["diagnostics"]})

        # Directional scale ban: forbidding grow still allows shrink.
        shrink = self.make("不要放大，红色方块用1秒缩小到0.5倍。")
        self.assertEqual([(c["property"], c["from"], c["to"]) for c in shrink["clips"]], [("scale", 1, 0.5)])

        # Unrecognized prohibition must fail closed, never silently return ok.
        unknown_neg = self.service.compose("不要爆炸，红色方块用1秒向右移动。")
        self.assertEqual(unknown_neg["status"], "needs_input")
        self.assertEqual(unknown_neg["diagnostics"][-1]["code"], "UNSUPPORTED")

        # P2 polarity12 regression: none may execute as ok.
        polarity12 = [
            "绿色方块不要顺时针转，然后绿色方块用1秒顺时针转90度。",
            "紫色圆点用0.5秒逆时针转45度。禁止逆时针转。",
            "不许缩到0.5倍。蓝色卡片用1秒缩到0.5倍。",
            "蓝色卡片用1秒放到1.5倍，但不要放到1.5倍。",
            "红色圆点禁止缩小，再让红色圆点用0.5秒缩为0.6倍。",
            "蓝色方块不要转动，蓝色方块用1秒顺时针转过90度。",
            "卡片不要放大。卡片用1秒放到1.2倍。",
            "不要缩放。粉色圆点用1秒缩到0.5倍。",
            "不要向右移动。红色方块用1秒向右移动，同时用1秒顺时针转90度。",
            "黄色卡片禁止旋转，黄色卡片用1秒逆时针转120度。",
            "不要逆时针转。标题「欢迎」用1秒逆时针转90度。",
            "红色方块用1秒缩至原来的0.6倍。别缩至原来的0.6倍。",
        ]
        for text in polarity12:
            with self.subTest(polarity=text):
                res = self.service.compose(text)
                self.assertIn(res["status"], ("blocked", "needs_input"))
                self.assertIsNone(res["scene"])

    def test_p0_subject_scoped_bans(self):
        # Prohibiting blue box rotation does not block red box rotation, nor spawn an extra blue box.
        scene = self.make("蓝色方块不要旋转，红色方块用1秒旋转90度。")
        self.assertEqual(len(scene["nodes"]), 1)
        self.assertEqual(scene["nodes"][0]["fill"], "#FF554C")
        self.assertEqual(
            [(c["property"], c["from"], c["to"]) for c in scene["clips"]],
            [("rotation", 0, 90.0)],
        )

        # Same subject is blocked.
        hit = self.service.compose("蓝色方块不要旋转，蓝色方块用1秒旋转90度。")
        self.assertEqual(hit["status"], "blocked")
        self.assertIn("LOCK_CONFLICT", {d["code"] for d in hit["diagnostics"]})

        # Deferred subject from prohibition clause carries to a subjectless follow-up.
        moved = self.make("蓝色方块不要旋转，然后向右移动1秒。")
        self.assertEqual(len(moved["nodes"]), 1)
        self.assertEqual(moved["nodes"][0]["fill"], "#398BFF")
        self.assertEqual(moved["clips"][0]["property"], "x")

        hit_follow = self.service.compose("蓝色方块不要旋转，然后旋转90度1秒。")
        self.assertEqual(hit_follow["status"], "blocked")
        self.assertIn("LOCK_CONFLICT", {d["code"] for d in hit_follow["diagnostics"]})

        # Title-scoped prohibition distinguishes labels.
        other_title = self.make("标题「A」不要旋转，标题「B」用1秒旋转90度。")
        self.assertEqual([n["text"] for n in other_title["nodes"]], ["B"])
        self.assertEqual(other_title["clips"][0]["to"], 90.0)
        same_title = self.service.compose("标题「A」不要旋转，标题「A」用1秒旋转90度。")
        self.assertEqual(same_title["status"], "blocked")

        # Sprite-scoped prohibition still enforces even when asset is missing (placeholder mode).
        missing_sprite = self.service.compose("齿轮贴图不要旋转，齿轮贴图用1秒旋转90度。", asset_ids=[])
        self.assertEqual(missing_sprite["status"], "blocked")
        self.assertIn("LOCK_CONFLICT", {d["code"] for d in missing_sprite["diagnostics"]})

    def test_p1_ban_scope_with_labels_and_multiple_subjects(self):
        for text in (
            "不要流程「甲」「乙」，流程「甲」「乙」依次出现3秒。",
            "不要蓝球和方块缩为0.7倍，方块缩为0.7倍。",
            "蓝色和红色方块不要旋转，红色方块旋转45度。",
            "方块不缩为0.7倍，方块缩为0.7倍。",
            "标题「甲」「乙」禁止淡入，标题「乙」淡入。",
        ):
            with self.subTest(text=text):
                result = self.service.compose(text)
                self.assertIn(result["status"], ("blocked", "needs_input"))
                self.assertIsNone(result["scene"])
        scene = self.make("不要流程「甲」「乙」依次出现，标题「甲」淡入1秒。")
        self.assertEqual([node["text"] for node in scene["nodes"]], ["甲"])

    def test_p0_scale_angle_and_counter_semantics(self):
        # Percentage without explicit target ("到/至/为/成") must clarify.
        pct = self.service.compose("红色方块用1秒缩小60%。")
        self.assertEqual(pct["status"], "needs_input")
        self.assertEqual(pct["diagnostics"][-1]["code"], "SCALE_AMBIGUOUS")

        explicit_pct = self.make("红色方块用1秒缩小到60%。")
        self.assertEqual([(c["property"], c["from"], c["to"]) for c in explicit_pct["clips"]], [("scale", 1, 0.6)])

        # From-to scale sets initial scale and target scale accurately.
        from_to = self.make("红色方块用1秒从0.5倍放大到2倍。")
        self.assertEqual(from_to["nodes"][0]["scale"], 0.5)
        self.assertEqual([(c["property"], c["from"], c["to"]) for c in from_to["clips"]], [("scale", 0.5, 2.0)])

        # Contradictory scale direction must clarify, not silently invert.
        for bad_scale in ("红色方块用1秒放大到0.5倍。", "红色方块用1秒缩小到2倍。"):
            with self.subTest(text=bad_scale):
                res = self.service.compose(bad_scale)
                self.assertEqual(res["status"], "needs_input")
                self.assertEqual(res["diagnostics"][-1]["code"], "SCALE_DIRECTION")

        # Negative angles are respected; positive angles keep full digits; sign+direction conflict clarifies.
        neg_rot = self.make("红色方块用1秒旋转-90度。")
        self.assertEqual([(c["property"], c["from"], c["to"]) for c in neg_rot["clips"]], [("rotation", 0, -90.0)])
        pos_rot = self.make("红色方块用1秒旋转90度。")
        self.assertEqual([(c["property"], c["from"], c["to"]) for c in pos_rot["clips"]], [("rotation", 0, 90.0)])
        conflict_rot = self.service.compose("红色方块用1秒顺时针旋转-90度。")
        self.assertEqual(conflict_rot["status"], "needs_input")
        self.assertEqual(conflict_rot["diagnostics"][-1]["code"], "ANGLE_CONFLICT")

        # Counter clause does not silently drop co-occurring actions like fade-in.
        counter_fade = self.make("数字从0到100淡入1秒。")
        self.assertEqual(
            {(c["property"], c["from"], c["to"]) for c in counter_fade["clips"]},
            {("opacity", 0, 1), ("value", 0.0, 100.0)},
        )

    def test_p0_multi_subject_ambiguity(self):
        ambiguous_cases = [
            # P1 C204
            "让黄色方块用0.5秒逆时针旋转270度，接着数字从46%增长到92%用时2秒，同时黄色方块用2秒缩小到0.6倍，最后向上移动持续1秒。",
            # P1 C178
            "标题「停止计数」用0.8秒淡入，同时用800毫秒缩小到0.6倍，再数字从81件增长到87件用1.5秒，然后用1500毫秒逆时针旋转45度。",
            # Parallel + sequential focus drift
            "红色方块淡入1秒，接着蓝色圆点右移1秒，同时红色方块放大1秒，然后旋转90度用1秒。",
            # Multiple actors with movement paths before subjectless return
            "红球向右移动1秒，同时蓝球向左移动1秒，再原路折返1秒。",
        ]
        for text in ambiguous_cases:
            with self.subTest(text=text):
                res = self.service.compose(text)
                self.assertEqual(res["status"], "needs_input", res["diagnostics"])
                self.assertEqual(res["diagnostics"][-1]["code"], "AMBIGUOUS")

        # Aggregate chart/flow sub-nodes do not make a single addressable actor ambiguous.
        after_flow = self.make(
            "流程「测量」→「复核」→「入库」依次出现共1.5秒，接着黄色圆点向上移动1.5秒，再停1.2秒，然后缩小到0.8倍1.5秒。"
        )
        scale_clip = next(c for c in after_flow["clips"] if c["property"] == "scale")
        self.assertEqual(scale_clip["node"], "dot1")
        self.assertEqual(scale_clip["to"], 0.8)
