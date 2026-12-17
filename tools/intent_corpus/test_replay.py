import unittest
from tools.intent_corpus import replay


class DiagnosticsTests(unittest.TestCase):
    def test_fold_specific_dictionary(self):
        folds = [dict(ids=["a"], alias={"x": "move"}), dict(ids=["b"], alias={})]
        self.assertEqual(replay.exact_predictions(folds, [dict(id=i, phrase="x") for i in "ab"]),
                         ["move", None])

    def test_one_character_abstains_and_actions_are_deduplicated(self):
        refs = [("旋转", "rotate"), ("旋转一下", "rotate"), ("停顿", "hold")]
        scores = list(replay.character_scores(refs, ["停", "旋转"]))
        self.assertEqual(replay.rank(refs, scores[0], positive=True), [])
        self.assertEqual(replay.rank(refs, scores[1], positive=True), ["rotate"])

    def test_frozen_character_and_exact_counts(self):
        rows = replay.records("action_probe.jsonl")
        refs = replay.records("reference_phrases.jsonl")
        exact = replay.exact_predictions(replay.records("folds.jsonl"), rows)
        self.assertEqual((len(rows), len(refs)), (612, 519))
        self.assertEqual(exact, [r["R1"] for r in rows])
        self.assertEqual(sum(x == r["gold"] for x,r in zip(exact,rows)), 605)
        scores = replay.character_scores(refs, [r["phrase"] for r in rows])
        self.assertEqual(replay.retrieval_metrics(refs, rows, scores, positive=True), {"top1":535,"top3":535})
