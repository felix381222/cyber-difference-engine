"""Offline regression report. Run python -B -S -m tools.intent_corpus.replay_rules."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

# The comparison driver runs this script with -I -S in a fresh interpreter
# for each checkout. Always use this tree's fixtures, projection and cases.
ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
from tests.accept_compose import run as run_fixed
from tools.intent_corpus.deepseek_corpus import scene_projection


REPORT = ROOT / "artifacts" / "cde-p2-20261217-2008"
GROUP_SIZES = {"oof": 176, "validation_seed": 45, "validation_rewrite": 45,
               "pilot": 39, "safety": 22, "polarity": 12}
# These cases still count as misses. A new miss must fail even if another
# case improves. Pilot IDs repeat, so include the source line for that group.
KNOWN_MISSES = {
    "oof": set("C287 C228 C219 C238 C279 C246 C235 C243 C234 C295 C211".split()),
    "validation_rewrite": set("C053 C064 C101 C175 C177 C188 C201 C253 C265 C286".split()),
    "pilot": {"10:sync_0", "14:orphan_0", "35:flow_0", "37:chart_0"},
}


def track_digest(scene):
    if scene is None:
        return None
    data = json.dumps(scene_projection(scene), sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def assess(case, expected, result):
    actual = result["status"]
    scene = result.get("scene")
    codes = {d["code"] for d in result["diagnostics"]}
    correct = actual == expected
    if case.get("reason"):
        correct &= case["reason"] in codes
    if case.get("forbid"):
        correct &= "NEGATED" in codes
    if "expected_track" in case:
        correct &= track_digest(scene) == case["expected_track"]
    executable = actual in ("ok", "preview_only")
    correct &= executable == (scene is not None)
    return correct, not correct and (executable or scene is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Report only, using this local checkout's server")
    baseline = parser.parse_args().baseline
    root = baseline.resolve() if baseline else ROOT
    if baseline:
        # server is a namespace package. Do not fill missing baseline modules
        # from the current implementation.
        sys.path[:] = [str(root)] + [p for p in sys.path if Path(p).resolve() != ROOT]
    from server import director_engine
    if Path(director_engine.__file__).resolve() != root / "server" / "director_engine.py":
        raise SystemExit(f"Could not load server from {root}")
    print("baseline (report only)" if baseline else "current (strict)", root)
    service = director_engine.CyberDirectorService(offline=True)

    class OfflineAPI:
        def request(self, path, body):
            if path != "compose":
                raise ValueError(path)
            return service.compose(**body)

    fixed = run_fixed(OfflineAPI())
    if len(fixed) != 35:
        raise SystemExit(f"Expected 35 fixed cases, got {len(fixed)}")
    failed = [row["id"] for row in fixed if not row["pass"]]
    print("fixed", f"{len(fixed) - len(failed)}/{len(fixed)}")
    counts = defaultdict(Counter)
    misses = defaultdict(list)
    unsafe = []
    # Explicit allowlist. These are historical examples, not a new blind evaluation.
    for name in ("oof", "validation", "pilot", "safety", "polarity"):
        with (REPORT / (name + ".jsonl")).open(encoding="utf-8-sig") as rows:
            for number, line in enumerate(rows, 1):
                case = json.loads(line)
                group = case.get("group", name)
                expected = case[{"safety": "target", "polarity": "expected"}.get(name, "status")]
                result = service.compose(case["text"], seed=17, fps=30)
                actual = result["status"]
                if name not in ("safety", "polarity") and "expected_track" not in case:
                    raise ValueError(f"{name}:{number} missing expected_track")
                correct, dangerous = assess(case, expected, result)
                counts[group][actual] += 1
                if not correct:
                    key = f"{number}:{case['id']}" if group == "pilot" else case["id"]
                    misses[group].append(key)
                    if dangerous:
                        unsafe.append(f"{name}:{number} {case['id']}")
    sizes = {group: sum(statuses.values()) for group, statuses in counts.items()}
    if sizes != GROUP_SIZES:
        raise SystemExit(f"Unexpected replay group sizes: {sizes}")
    for group, statuses in counts.items():
        total = sum(statuses.values())
        print(group, f"{total - len(misses[group])}/{total}", dict(statuses), "misses", *misses[group])
    if baseline:
        print("Failed fixed cases:", failed)
        print("Unexpected execution or preview:", unsafe)
        return
    if unsafe:
        raise SystemExit("Unexpected execution or preview: " + ", ".join(unsafe))
    if failed:
        raise SystemExit("Failed fixed cases: " + ", ".join(failed))
    regressions = [f"{group}:{key}" for group, keys in misses.items()
                   for key in keys if key not in KNOWN_MISSES.get(group, ())]
    if regressions:
        raise SystemExit("New replay misses: " + ", ".join(regressions))


if __name__ == "__main__":
    main()
