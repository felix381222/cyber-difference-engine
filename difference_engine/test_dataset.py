import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import dataset

ROOT = Path(__file__).resolve().parent


class DatasetTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "dataset.py"), *args],
                              capture_output=True, text=True, check=False)

    def test_checked_in_dataset_at_user_entry_point(self):
        ret = self.cli("check")
        self.assertEqual(ret.returncode, 0, ret.stderr)
        stats = json.loads(ret.stdout)
        self.assertEqual(sum(stats[s]["rows"] for s in dataset.COUNTS), 10000)
        self.assertEqual(stats["counterexamples"]["rows"], 20)
        self.assertGreater(sum(stats[s]["beats"] for s in dataset.COUNTS), 40000)

    def test_deterministic_regeneration_and_fail_on_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            ret = self.cli("generate", "--out", tmp)
            self.assertEqual(ret.returncode, 0, ret.stderr)
            self.assertEqual(
                {p.name: p.read_bytes() for p in Path(tmp).iterdir()},
                {p.name: p.read_bytes() for p in (ROOT / "data").iterdir() if p.suffix in (".jsonl", ".json")},
            )
            train = Path(tmp) / "train.jsonl"
            train.write_bytes(train.read_bytes() + b"\n")
            ret = self.cli("check", "--out", tmp)
            self.assertEqual(ret.returncode, 1)
            self.assertIn("invalid bytes/hash", ret.stderr)

    def test_padding_units_and_grouped_minimal_pairs(self):
        raw = (ROOT / "data" / "counterexamples.jsonl").read_text(encoding="utf-8")
        rows = [json.loads(line) for line in raw.splitlines()]
        nonbmp = next(item for item in rows if "🔹" in item["text"])
        b = nonbmp["beats"][1]
        self.assertEqual(b["start_utf16"], b["start"] + 1)
        self.assertEqual(nonbmp["text"][b["start"]:b["end"]], b["text"])
        pairs = {}
        for item in rows:
            pairs.setdefault(item["provenance"]["pair_id"], []).append(item)
        self.assertEqual(len(pairs), 10)
        for pair in pairs.values():
            self.assertEqual(pair[0]["beats"][0]["director"], pair[1]["beats"][0]["director"])
            self.assertEqual(pair[0]["beats"][2]["director"], pair[1]["beats"][2]["director"])

    def test_tension_tempo_decoupled_across_quadrants(self):
        all_t, all_v = [], []
        for split in ("train", "validation", "test"):
            for line in (ROOT / "data" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
                for b in json.loads(line)["beats"]:
                    all_t.append(b["director"]["tension"])
                    all_v.append(b["director"]["tempo"])
        n = len(all_t)
        mt, mv = sum(all_t) / n, sum(all_v) / n
        cov = sum((t - mt) * (v - mv) for t, v in zip(all_t, all_v))
        corr = cov / math.sqrt(sum((t - mt) ** 2 for t in all_t) * sum((v - mv) ** 2 for v in all_v))
        hi_t_lo_v = sum(1 for t, v in zip(all_t, all_v) if t >= 0.65 and v <= 0.45)
        lo_t_hi_v = sum(1 for t, v in zip(all_t, all_v) if t <= 0.45 and v >= 0.65)
        self.assertLess(abs(corr), 0.60, f"tension/tempo too collinear: r={corr:.3f}")
        self.assertGreaterEqual(hi_t_lo_v / n, 0.10, "insufficient high-tension/low-tempo suspense beats")
        self.assertGreaterEqual(lo_t_hi_v / n, 0.10, "insufficient low-tension/high-tempo lively beats")

    def test_schema_rejects_label_and_offset_mutations(self):
        catalog, _ = dataset.read_catalog(ROOT / "pack_src" / "scripts.json")
        rows = dataset.generate_rows(dataset.SEED, catalog)
        b = rows["train"][0]["beats"][0]
        b["director"]["tempo"] = 2
        with self.assertRaisesRegex(ValueError, "tempo outside"):
            dataset.validate(rows, catalog)
        b["director"]["tempo"] = catalog[b["recommended_module_id"]]["tempo_range"][0]
        b["start_utf16"] += 1
        with self.assertRaisesRegex(ValueError, "utf16 offsets"):
            dataset.validate(rows, catalog)


if __name__ == "__main__":
    unittest.main()
