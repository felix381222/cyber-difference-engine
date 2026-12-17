"""Run with python3 -m unittest -v test_diffpack."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

import diffpack

HERE = Path(__file__).resolve().parent


class PackTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.src = self.root / "src"
        shutil.copytree(HERE / "pack_src", self.src)

    def cli(self, *args, ok=True):
        run = subprocess.run([sys.executable, str(HERE / "diffpack.py"), *map(str, args)],
                             cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0 if ok else 1, run.stderr)
        return json.loads(run.stdout) if ok else run.stderr

    def change(self, fn, name="scripts.json"):
        file = self.src / name
        obj = json.loads(file.read_text("utf-8"))
        fn(obj)
        file.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def sample_pack(self, name="test.diffpack"):
        out = self.root / name
        report = self.cli("build", self.src, out)
        return out, report

    def rewrite_pack(self, out, transform):
        with zipfile.ZipFile(out) as zf:
            members = [(i.filename, zf.read(i)) for i in zf.infolist()]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(out, "w") as zf:
                for name, data in transform(members):
                    zf.writestr(name, data)

    def test_deterministic_binary_and_verify(self):
        info = self.cli("lint", self.src)
        self.assertEqual(info["modules"], 42)
        self.assertEqual(info["groups"], 7)
        self.assertGreaterEqual(info["min_safe_successors"], 4)
        first, a = self.sample_pack("a.diffpack")
        second, b = self.sample_pack("b.diffpack")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(self.cli("verify", first)["sha256"], a["sha256"])
        self.assertEqual(a["sha256"], b["sha256"])
        with zipfile.ZipFile(first) as zf:
            names = zf.namelist()
            self.assertEqual(sorted(names), names)
            self.assertNotIn("embeddings.f16", names)
            self.assertIsNone(json.loads(zf.read("manifest.json"))["embeddings"])

    def test_quiet_breather_modules_stay_low_tension(self):
        scripts = json.loads((self.src / "scripts.json").read_text("utf-8"))
        for m in scripts["modules"]:
            if m["group"] == "WIDE_BREATHER":
                self.assertLessEqual(m["director_constraints"]["tension_range"][1], 0.60, m["id"])

    def test_grain_shader_requires_utime(self):
        frag = self.src / "shaders" / "post_effect.frag"
        self.assertIn("uniform float uTime;", frag.read_text("utf-8"))
        frag.write_text(
            frag.read_text("utf-8").replace("uniform float uTime;\n", ""),
            encoding="utf-8",
            newline="\n",
        )
        self.assertIn("uniform float uTime", self.cli("lint", self.src, ok=False))

    def test_tiny_continuous_hole_is_detected(self):
        def mutate(d):
            for m in d["modules"]:
                m["director_constraints"]["tension_range"] = [0, .50001] if m["id"].endswith(("WIDE", "HOLD")) else [.50002, 1]
                m["director_constraints"]["tempo_range"] = [0, 1]
        self.change(mutate)
        self.assertIn("coverage: uncovered", self.cli("lint", self.src, ok=False))

    def test_legal_static_edge_not_enough_under_cooldowns(self):
        def mutate(d):
            for m in d["modules"]:
                m["director_constraints"]["cooldown_beats"] = 1
        self.change(mutate)
        self.assertIn("safe successors", self.cli("lint", self.src, ok=False))

    def test_density_budget_is_hard(self):
        self.change(lambda d: d["themes"][0].update(max_pair_complexity=2))
        self.assertIn("safe successors", self.cli("lint", self.src, ok=False))

    def test_binding_disallows_calls_and_unknown_vars(self):
        key = "camera.shake_amp"
        for value in ("__import__('os')", "beat.unknown", "(1).__class__", "1 / 0", "2 * beat.tension"):
            with self.subTest(value=value):
                self.change(lambda d: d["modules"][0]["param_bindings"].update({key: value}))
                self.assertIn(key, self.cli("lint", self.src, ok=False))

    def test_cross_track_lookup_rejected(self):
        self.change(lambda d: d["modules"][0]["tracks"]["camera"].update(primitive="TRANS_HARD_CUT"))
        self.assertIn("invalid primitive reference", self.cli("lint", self.src, ok=False))

    def test_bad_lexicon_reference_rejected(self):
        self.change(lambda d: d["keywords"]["锁死"][0].update(module_id="MOD_NONEXISTENT"), "trigger_lexicon.json")
        self.assertIn("unknown or repeated target", self.cli("lint", self.src, ok=False))

    def test_closing_nonzero_transition_requires_matrix_change(self):
        self.change(lambda d: d["forbidden"].append([d["groups"][0], d["groups"][1]]), "transition_matrix.json")
        self.assertIn("must have probability zero", self.cli("lint", self.src, ok=False))

    def test_archive_tamper_and_duplicate_rejected(self):
        out, _ = self.sample_pack()
        self.rewrite_pack(out, lambda rows: [(k, v + b" " if k == "scripts.json" else v) for k, v in rows])
        self.assertIn("SHA-256/size", self.cli("verify", out, ok=False))
        out, _ = self.sample_pack()
        self.rewrite_pack(out, lambda rows: rows + [rows[0]])
        self.assertIn("duplicate ZIP entry", self.cli("verify", out, ok=False))

    def test_model_payload_and_escape_path_rejected(self):
        for name in ("embeddings.f16", "../outside.svg", "assets/../../outside.svg"):
            with self.subTest(name=name):
                out, _ = self.sample_pack()
                self.rewrite_pack(out, lambda rows: rows + [(name, b"test")])
                self.assertIn("unexpected ZIP entry", self.cli("verify", out, ok=False))

    def test_source_assets_have_no_external_links(self):
        (self.src / "assets/punch-card.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><rect x="1" href="https://example.test"/></svg>', "utf-8")
        self.assertIn("SVG external/active", self.cli("lint", self.src, ok=False))

    def test_binding_allowed_string_and_numeric(self):
        d = diffpack.binding_domain("'REG_' + beat.index_hex + token.top_verb", "test")
        self.assertEqual((d.kind, d.length), ("string", 44))
        d = diffpack.binding_domain("0.01 + 0.03 * beat.tension - 0.01 * audio.rms_peak", "test")
        self.assertEqual((float(d.low), float(d.high)), (0.0, 0.04))


if __name__ == "__main__":
    unittest.main()
