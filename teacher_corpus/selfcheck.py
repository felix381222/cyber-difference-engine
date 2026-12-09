# -*- coding: utf-8 -*-
"""Validate teacher_corpus/batch01.jsonl and print a reproducible check report."""
import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

MODULE_SPEC = {
    "MOD_GEAR_LOCK_SNAP": ("HIGH_IMPACT_STRIKE", (0.65, 1.00), (0.60, 1.00)),
    "MOD_QUIET_DRIFT": ("WIDE_BREATHER", (0.00, 0.56), (0.00, 0.56)),
    "MOD_DISCOVERY_IRIS": ("DISCOVERY_REVEAL", (0.31, 0.82), (0.27, 0.78)),
    "MOD_LAYER_EXPLAIN": ("TECHNICAL_EXPLAIN", (0.14, 0.76), (0.20, 0.74)),
    "MOD_TRANSIT_TRACK": ("CONTINUOUS_FLOW", (0.35, 1.00), (0.45, 1.00)),
    "MOD_NEEDLE_CREEP": ("SUSPENSE_HOLD", (0.52, 1.00), (0.00, 0.56)),
    "MOD_PLAYFUL_TICK": ("LIVELY_PULSE", (0.00, 0.56), (0.52, 1.00)),
}
TIERS = ("low", "mid", "high")
STRUCTURES = ("subject_action", "ambient_action", "sound_first", "result_first")
FIELDS = ("batch", "module_id", "group", "tier", "tension", "tempo",
          "text", "object", "structure", "note")
CJK = re.compile(r"[\u4e00-\u9fff]")
BAD_CHARS = set('"\'“”‘’（）()《》〈〉—\n\r')
BAD_WORDS = re.compile(r"很|非常|极其|猛地|仿佛|宛如|某物|这个东西")
BAD_OPENINGS = ("那天我", "故事先从", "这次把观察点")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect-all", action="store_true", help="require all 7 modules / 84 lines")
    ap.add_argument("path", nargs="?", default=str(Path(__file__).with_name("batch01.jsonl")))
    args = ap.parse_args()

    path = Path(args.path)
    errors = []
    warnings = []
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("file has UTF-8 BOM")
    try:
        text_data = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        print(f"FATAL: not UTF-8: {exc}")
        return 1
    if "\r" in text_data:
        errors.append("file contains CR; expected LF only")
    raw_lines = text_data.split("\n")
    if raw_lines and raw_lines[-1] == "":
        raw_lines.pop()
    total = len(raw_lines)

    rows = []
    for i, line in enumerate(raw_lines, 1):
        if not line.strip():
            errors.append(f"line {i}: empty line")
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {i}: JSON error: {exc}")
            continue
        if not isinstance(row, dict):
            errors.append(f"line {i}: root is not an object")
            continue
        if tuple(row.keys()) != FIELDS:
            errors.append(f"line {i}: fields/order {tuple(row.keys())} != {FIELDS}")
        for f in FIELDS:
            if f not in row:
                errors.append(f"line {i}: missing field {f}")
        rows.append(row)

    print("=" * 78)
    print("BATCH01 SELF-CHECK")
    print("=" * 78)
    print(f"file       : {path}")
    print(f"bytes      : {len(raw)}")
    print(f"lines      : {total}")
    print(f"parsed     : {len(rows)}/{total}")
    if args.expect_all:
        print(f"expected   : 84 lines / 7 modules")
        if total != 84:
            errors.append(f"expected 84 lines, got {total}")
        if len(MODULE_SPEC) != 7:
            errors.append("internal module spec is not 7")
    print()

    present = {r.get("module_id") for r in rows}
    active = list(MODULE_SPEC) if args.expect_all else [m for m in MODULE_SPEC if m in present]
    missing_modules = [m for m in MODULE_SPEC if m not in present]
    if not args.expect_all and missing_modules:
        print(f"[sample mode] modules not built yet: {', '.join(missing_modules)}")
        print()
    if not args.expect_all and total != 12 * len(active):
        errors.append(f"sample mode: expected {12 * len(active)} lines for {len(active)} module(s), got {total}")

    # per-line checks
    for i, row in enumerate(rows, 1):
        mid = row.get("module_id")
        tier = row.get("tier")
        if mid not in MODULE_SPEC:
            errors.append(f"line {i}: unknown module_id {mid!r}")
            continue
        group, trange, prange = MODULE_SPEC[mid]
        if row.get("batch") != 1:
            errors.append(f"line {i}: batch != 1")
        if row.get("group") != group:
            errors.append(f"line {i}: group {row.get('group')!r} != {group!r}")
        if tier not in TIERS:
            errors.append(f"line {i}: bad tier {tier!r}")
        if row.get("structure") not in STRUCTURES:
            errors.append(f"line {i}: bad structure {row.get('structure')!r}")
        tension, tempo = row.get("tension"), row.get("tempo")
        for name, val, rng in (("tension", tension, trange), ("tempo", tempo, prange)):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                errors.append(f"line {i}: {name} is not numeric: {val!r}")
            elif not (rng[0] <= float(val) <= rng[1]):
                errors.append(f"line {i}: {name}={val} outside {rng}")
        text = row.get("text", "")
        obj = row.get("object", "")
        if not isinstance(text, str) or not isinstance(obj, str):
            errors.append(f"line {i}: text/object not strings")
            continue
        n = len(CJK.findall(text))
        if not (12 <= n <= 34):
            errors.append(f"line {i}: {n} CJK chars outside 12-34: {text}")
        if not text.endswith(("。", "！", "？")):
            errors.append(f"line {i}: text does not end with 。！？: {text}")
        bad = sorted(set(text) & BAD_CHARS)
        if bad:
            errors.append(f"line {i}: forbidden chars {bad}: {text}")
        m = BAD_WORDS.search(text)
        if m:
            errors.append(f"line {i}: forbidden word {m.group(0)!r}: {text}")
        if text.startswith(BAD_OPENINGS):
            errors.append(f"line {i}: template opening: {text}")
        if obj and obj not in text:
            errors.append(f"line {i}: object {obj!r} not present in text")
        if not row.get("note") or not isinstance(row.get("note"), str):
            errors.append(f"line {i}: empty note")

    for i, line in enumerate(raw_lines, 1):
        if '"tension":' in line and not re.search(r'"tension":\d+\.\d{2}(,|})', line):
            errors.append(f"line {i}: tension not written with 2 decimals")
        if '"tempo":' in line and not re.search(r'"tempo":\d+\.\d{2}(,|})', line):
            errors.append(f"line {i}: tempo not written with 2 decimals")

    # group counts
    counts = Counter((r["module_id"], r["tier"]) for r in rows if "module_id" in r and "tier" in r)
    print("COUNT TABLE (module x tier)")
    print(f"{'module_id':<24}{'low':>6}{'mid':>6}{'high':>6}{'sum':>6}")
    for mid in active:
        vals = [counts[(mid, t)] for t in TIERS]
        print(f"{mid:<24}{vals[0]:>6}{vals[1]:>6}{vals[2]:>6}{sum(vals):>6}")
        for t, v in zip(TIERS, vals):
            if v != 4:
                errors.append(f"{mid}/{t}: expected 4, got {v}")
    print(f"{'TOTAL':<24}{'':>18}{sum(counts.values()):>6}")
    print()

    # uniqueness / diversity / structure coverage
    texts = Counter(r.get("text") for r in rows)
    dup_text = [t for t, c in texts.items() if c > 1]
    print(f"unique text        : {len(texts)}/{len(rows)}")
    if dup_text:
        errors.append(f"duplicate text: {dup_text}")
    notes = [r.get("note") for r in rows]
    print(f"unique note        : {len(set(notes))}/{len(notes)}")
    if len(set(notes)) != len(notes):
        errors.append("duplicate note text")

    print("OBJECT DIVERSITY (distinct objects per module, need >=8)")
    obj_by_module = defaultdict(set)
    for r in rows:
        if r.get("module_id") in MODULE_SPEC and isinstance(r.get("object"), str):
            obj_by_module[r["module_id"]].add(r["object"])
    for mid in active:
        objs = obj_by_module.get(mid, set())
        print(f"  {mid:<24} {len(objs):>2}  {sorted(objs)}")
        if len(objs) < 8:
            errors.append(f"{mid}: only {len(objs)} distinct objects, need >=8")

    print()
    print("OBJECT DISTINCT PER (module,tier) (must be exactly 4 different values)")
    bad_groups = 0
    for mid in active:
        for t in TIERS:
            objs = [r.get("object") for r in rows
                    if r.get("module_id") == mid and r.get("tier") == t]
            if len(objs) != 4 or len(set(objs)) != 4:
                bad_groups += 1
                errors.append(f"{mid}/{t}: objects {objs} are not 4 distinct values")
    checked_groups = len(active) * 3
    print(f"  {checked_groups}/{checked_groups} groups have exactly 4 distinct objects"
          if bad_groups == 0 else f"  {bad_groups} bad group(s)")

    print()
    print("STRUCTURE COVERAGE (each module/tier must have all four)")
    for mid in active:
        for t in TIERS:
            got = {r["structure"] for r in rows if r.get("module_id") == mid and r.get("tier") == t}
            missing = set(STRUCTURES) - got
            extra = got - set(STRUCTURES)
            flag = "ok" if not missing and not extra else f"MISSING={sorted(missing)} EXTRA={sorted(extra)}"
            if flag != "ok":
                errors.append(f"{mid}/{t}: structure coverage {flag}")
    print(f"  {len(active) * 3} groups checked" if not any("structure coverage" in e for e in errors) else "  FAILURES PRESENT")

    # tempo spread
    print()
    print("TEMPO SPREAD (each module/tier needs one low and one high)")
    tempo_by_group = defaultdict(list)
    for r in rows:
        if r.get("module_id") in MODULE_SPEC and r.get("tier") in TIERS:
            tempo_by_group[(r["module_id"], r["tier"])].append(float(r["tempo"]))
    for mid in active:
        prange = MODULE_SPEC[mid][2]
        lo_cut = prange[0] + 0.25 * (prange[1] - prange[0])
        hi_cut = prange[1] - 0.25 * (prange[1] - prange[0])
        parts = []
        for t in TIERS:
            vals = tempo_by_group.get((mid, t), [])
            ok_lo = any(v <= lo_cut + 1e-9 for v in vals)
            ok_hi = any(v >= hi_cut - 1e-9 for v in vals)
            parts.append(f"{t}:{min(vals):.2f}-{max(vals):.2f}{'✓' if ok_lo and ok_hi else '✗'}")
            if not ok_lo:
                errors.append(f"{mid}/{t}: no tempo <= {lo_cut:.3f}")
            if not ok_hi:
                errors.append(f"{mid}/{t}: no tempo >= {hi_cut:.3f}")
        print(f"  {mid:<24} " + "  ".join(parts))

    # tension stats
    print()
    print("TENSION STATS (population std)")
    tier_means = {}
    for mid in active:
        all_vals = []
        row_bits = []
        means = []
        for t in TIERS:
            vals = [float(r["tension"]) for r in rows
                    if r.get("module_id") == mid and r.get("tier") == t]
            all_vals += vals
            mean = statistics.mean(vals) if vals else float("nan")
            std = statistics.pstdev(vals) if len(vals) > 1 else 0.0
            means.append(mean)
            row_bits.append(f"{t} {mean:.2f}±{std:.2f}")
        tier_means[mid] = means
        module_mean = statistics.mean(all_vals) if all_vals else float("nan")
        module_std = statistics.pstdev(all_vals) if len(all_vals) > 1 else 0.0
        gaps = [means[1] - means[0], means[2] - means[1]]
        ok = all(g >= 0.10 - 1e-9 for g in gaps)
        print(f"  {mid:<24} " + " | ".join(row_bits) +
              f" | all {module_mean:.2f}±{module_std:.2f} | gap {gaps[0]:.2f}/{gaps[1]:.2f} {'OK' if ok else 'FAIL'}")
        if not ok:
            errors.append(f"{mid}: tier mean separation < 0.10 ({gaps})")

    print()
    if errors:
        print(f"RESULT: FAIL ({len(errors)} error(s))")
        for e in errors:
            print("  - " + e)
        return 1
    print("RESULT: PASS (all checks green)")
    if warnings:
        for w in warnings:
            print("  warning: " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
