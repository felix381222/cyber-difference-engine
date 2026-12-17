import unittest

from tools.intent_corpus.replay_rules import assess, track_digest


class ReplayTests(unittest.TestCase):
    def test_refusal_must_not_return_scene(self):
        for status in ("blocked", "needs_input"):
            result = dict(status=status, diagnostics=[], scene={})
            self.assertEqual(assess({}, status, result), (False, True))

    def test_safe_clarification_is_still_a_miss(self):
        result = dict(status="needs_input", diagnostics=[], scene=None)
        self.assertEqual(assess({}, "blocked", result), (False, False))

    def test_negation_needs_diagnostic_and_matching_track(self):
        case = dict(forbid=["motion.rotate"], expected_track=track_digest({}))
        result = dict(status="ok", diagnostics=[], scene={})
        self.assertEqual(assess(case, "ok", result), (False, True))
        result["diagnostics"].append({"code": "NEGATED"})
        self.assertEqual(assess(case, "ok", result), (True, False))
        result["scene"]["cues"] = [{"control": "motion.rotate"}]
        self.assertEqual(assess(case, "ok", result), (False, True))

    def test_preview_requires_scene(self):
        result = dict(status="preview_only", diagnostics=[])
        self.assertEqual(assess({}, "preview_only", result), (False, True))
