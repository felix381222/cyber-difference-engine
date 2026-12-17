import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib import request

import deepseek_corpus as c

HERE = Path(__file__).resolve().parent


def response(content, *, finish="stop", usage=None):
    return c.to_json({
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "model": c.MODEL, "usage": usage,
    }).encode("utf-8")


def call(*args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return c.main(list(args), **kwargs)


def load(path):
    return json.loads(path.read_text("utf-8"))


class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = Path(self.tmp.name) / "output"
        self.spec, self.digest, self.seeds = c.read_spec(HERE / "training_corpus_spec.json")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(HERE / "deepseek_corpus.py"), *args],
            env={"PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", timeout=10,
        )

    def live(self, *flags):
        return ("live", "--out", str(self.output), "--family", "quote",
                "--max-requests", "2", "--max-output-tokens", "384", *flags)

    def test_payload_contains_only_synthetic_id_text(self):
        payload, digest = c.build_payload(self.spec, list(self.seeds.values())[:5], 768, retry=False)
        self.assertEqual(payload["model"], c.MODEL)
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["max_tokens"], 768)
        self.assertNotIn("tools", payload)
        self.assertEqual(len(digest), 64)
        for row in json.loads(payload["messages"][1]["content"])["seeds"]:
            self.assertEqual(set(row), {"seed_id", "canonical_text"})

    def test_families_complete_and_co_located(self):
        batches = c.choose_batches(self.seeds, None)
        self.assertEqual(list(map(len, batches)), [5, 5, 5, 5])
        family_batch = {}
        for i, batch in enumerate(batches):
            for seed in batch:
                self.assertEqual(family_batch.setdefault(seed["family_id"], i), i)

    def test_http_target_pinned_redirects_refused(self):
        self.assertEqual(c.ENDPOINT, "https://api.deepseek.com/chat/completions")
        h = c.NoRedirect()
        redirect = h.redirect_request(request.Request(c.ENDPOINT), None, 302, "", {},
                                      "https://other.invalid/path")
        self.assertIsNone(redirect)

    def test_invalid_provider_replies(self):
        batch = [self.seeds["quote_0"]]
        for raw in ["", "  ", "{}", '{"items":[]}', '[]', '{"items":[{}]}',
                    '{"items":[],"items":[]}', '{"items":NaN}',
                    '{"items":[{"seed_id":"quote_1","style":"plain","text":"输出"}]}',
                    '{"items":[{"seed_id":"quote_0","style":"plain","text":"输出","target":{}}]}',
                    '{"items":[{"seed_id":"quote_0","style":"plain","text":"输出"},{"seed_id":"quote_0","style":"plain","text":"另一句"}]}']:
            with self.subTest(raw=raw), self.assertRaises(c.Rejected):
                c.reply_items(raw, batch)

    def test_text_bounds(self):
        for text in ["abc", "中" * 161, "  ", "可疑 https://example.invalid", "换\n行", "\u202e乱序"]:
            with self.subTest(text=text), self.assertRaises(c.Rejected):
                c.clean_text(text)

    def test_dedup_preserves_numeric_negation_and_family(self):
        seen = c.Dedup()
        first = "让蓝绿色方块沿水平中心线向左移动持续１２.５秒并且禁止旋转之后再淡入画面底端居中的中文字幕，最后保持画面的全部内容原样"
        seen.register(first, "a")
        with self.assertRaisesRegex(c.Rejected, "duplicate_exact"):
            seen.register(first + "！", "b")
        self.assertNotEqual(c.normalized(first.replace("禁止", "")), c.normalized(first))
        self.assertNotEqual(c.normalized("恢复12.5%"), c.normalized("恢复125%"))
        self.assertNotEqual(c.normalized("恢复12.5%"), c.normalized("恢复12.5"))
        similar = first.replace("１２.５", "12.6")
        with self.assertRaisesRegex(c.Rejected, "near_duplicate_cross_family"):
            seen.register(similar, "b")
        self.assertEqual(seen.register(similar, "a"), ["near_duplicate_same_family"])

    def test_lexical_contrast_not_silently_relabelled(self):
        self.assertIn("quoted_text_mismatch", c.lexical_review("标题「旋转」用1秒淡入。", self.seeds["quote_1"]))
        issues = c.lexical_review("绿色方块向右移动1.5秒，停0.5秒，再原路返回2秒。", self.seeds["path_0"])
        self.assertIn("direction_or_order_mismatch", issues)
        self.assertIn("number_unit_or_order_mismatch", issues)
        self.assertIn("parallel_marker_mismatch", c.lexical_review(
            "圆点向右移动1秒，再向左移动1秒。", self.seeds["conflict_1"]))

    def test_cli_mock_validation_and_tamper_rejection(self):
        mock = self.cli("mock", "--out", str(self.output))
        self.assertEqual(mock.returncode, 0, mock.stderr)
        summary = load(self.output / "summary.json")
        self.assertEqual(summary["accepted_rows"], 20)
        self.assertEqual(summary["requests_started"], 0)
        base = self.cli("validate", "--out", str(self.output))
        self.assertEqual(base.returncode, 0, base.stderr)
        only_live = self.cli("validate", "--require-live", "--out", str(self.output))
        self.assertEqual(only_live.returncode, 2)
        path = self.output / "ok.jsonl"
        rows = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
        rows[0]["target"]["quoted"] = ["被篡改"]
        path.write_text("".join(c.to_json(row) + "\n" for row in rows), encoding="utf-8")
        changed = self.cli("validate", "--out", str(self.output))
        self.assertEqual(changed.returncode, 2)
        self.assertIn("row_target_or_split_mutated", changed.stderr)

    def test_cli_network_preflight_no_key_no_tty_or_oversize(self):
        absent = self.cli(*self.live())
        self.assertEqual(absent.returncode, 2)
        self.assertIn("missing_or_invalid_key_format", absent.stderr)
        tty = self.cli(*self.live("--prompt-key"))
        self.assertEqual(tty.returncode, 2)
        self.assertIn("requires_a_local_tty", tty.stderr)
        too_large = self.cli(*self.live("--max-requests", "9", "--max-output-tokens", "769"))
        self.assertEqual(too_large.returncode, 2)
        self.assertFalse(self.output.exists())

    def test_unreviewed_manifest_does_not_make_transport(self):
        manifest = self.output.with_suffix(".json")
        manifest.write_text('{"schema": "different"}', encoding="utf-8")
        with patch.object(c, "DeepSeek") as transport:
            self.assertEqual(call(*self.live("--spec", str(manifest))), 2)
            transport.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_budget_insufficient_does_not_make_transport(self):
        with patch.object(c, "DeepSeek") as transport:
            self.assertEqual(call("live", "--out", str(self.output), "--max-requests", "1",
                                  "--max-output-tokens", "384"), 2)
            transport.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_partial_empty_json_retries_with_usage(self):
        batch = [self.seeds["quote_0"], self.seeds["quote_1"]]
        completion = c.mock_content(batch)
        with patch.object(c, "DeepSeek") as cls, patch.object(c, "data_secret", return_value="test-only"), patch.object(c.time, "sleep"):
            mocked = cls.return_value
            mocked.side_effect = [
                response("   ", usage={"prompt_tokens": 80, "completion_tokens": 30, "total_tokens": 110}),
                response(completion, usage={"prompt_tokens": 100, "completion_tokens": 60, "total_tokens": 160}),
            ]
            self.assertEqual(call(*self.live("--retry-once")), 0)
            self.assertEqual(mocked.call_count, 2)
        state = load(self.output / "summary.json")
        self.assertEqual(state["known_token_totals"]["total_tokens"], 270)
        self.assertEqual(state["rejections"]["empty_json_content"], 1)
        self.assertEqual(state["requests_unknown_usage"], 0)
        self.assertEqual(call("validate", "--out", str(self.output), "--require-live"), 0)

    def test_partial_good_rows_are_flushed_and_auth_fails_closed(self):
        mixed = c.to_json({"items": [
            {"seed_id": "quote_0", "style": "plain", "text": c.MOCK_VARIANTS["quote_0"][0]},
            {"seed_id": "quote_0", "style": "colloquial", "text": "长" * 161},
        ]})
        with patch.object(c, "DeepSeek") as cls, patch.object(c, "data_secret", return_value="test-only"), patch.object(c.time, "sleep"):
            mocked = cls.return_value
            mocked.side_effect = [
                response(mixed),
                c.TransportError("http_401"),
            ]
            self.assertEqual(call(*self.live("--retry-once")), 2)
            self.assertEqual(mocked.call_count, 2)
        state = load(self.output / "summary.json")
        self.assertEqual(state["accepted_rows"], 1)
        self.assertEqual(len(state["missing"]), 3)
        self.assertEqual(state["requests_unknown_usage"], 2)
        self.assertEqual(state["outcome"], "partial")
        self.assertEqual(call("validate", "--out", str(self.output)), 2)
        self.assertNotIn("test-only", (self.output / "usage.jsonl").read_text("utf-8"))

    def test_no_implicit_retry_or_truncated_content_publish(self):
        with patch.object(c, "DeepSeek") as cls, patch.object(c, "data_secret", return_value="test-only"):
            mocked = cls.return_value
            mocked.return_value = response('{"items":[', finish="length")
            self.assertEqual(call(*self.live()), 2)
            self.assertEqual(mocked.call_count, 1)
        state = load(self.output / "summary.json")
        self.assertEqual(state["accepted_rows"], 0)
        self.assertNotEqual(state["known_token_totals"].get("total_tokens"), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
