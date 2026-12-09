#!/usr/bin/env python3
"""v0.6.1: Deterministic module-level balanced 12/6/6 split for kernels_split_v06d.jsonl.

Preserves all 1,008 kernel texts and labels untouched; optimizes only the 12/6/6
train/validation/test assignment within each of the 42 modules to minimize C15
by_module distribution drift (tension/tempo mean diff, variance ratio, shot_scale TV).
Updates ds_v06/kernels_split_v06d.jsonl and ds_v06/split_rule_v06.json.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
KERNELS_PATH = HERE / "kernels_split_v06d.jsonl"
RULE_PATH = HERE / "split_rule_v06.json"
SHOTS = ("EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE")


def pair_loss(a: list[dict], b: list[dict]) -> float:
    td = abs(st.mean(x["director"]["tension"] for x in a) - st.mean(x["director"]["tension"] for x in b))
    vd = abs(st.mean(x["director"]["tempo"] for x in a) - st.mean(x["director"]["tempo"] for x in b))
    tva = st.pvariance(x["director"]["tension"] for x in a)
    tvb = st.pvariance(x["director"]["tension"] for x in b)
    vva = st.pvariance(x["director"]["tempo"] for x in a)
    vvb = st.pvariance(x["director"]["tempo"] for x in b)
    tvr = max(tva, tvb) / max(1e-6, min(tva, tvb))
    vvr = max(vva, vvb) / max(1e-6, min(vva, vvb))
    pa = {s: sum(1 for x in a if x["director"]["shot_scale"] == s) / len(a) for s in SHOTS}
    pb = {s: sum(1 for x in b if x["director"]["shot_scale"] == s) / len(b) for s in SHOTS}
    stv = 0.5 * sum(abs(pa[s] - pb[s]) for s in SHOTS)

    pen = 0.0
    if td > 0.05:
        pen += 60.0 * (td - 0.05)
    if vd > 0.05:
        pen += 60.0 * (vd - 0.05)
    if tvr > 1.5:
        pen += 12.0 * (tvr - 1.5)
    if vvr > 1.5:
        pen += 12.0 * (vvr - 1.5)
    if stv > 0.15:
        pen += 60.0 * (stv - 0.15)
    # Also balance per-tier counts & tension/tempo means within the module
    tier_pen = 0.0
    for tier in ("weak", "mid", "strong"):
        ta = [x for x in a if x["tier"] == tier]
        tb = [x for x in b if x["tier"] == tier]
        pa_t = len(ta) / len(a)
        pb_t = len(tb) / len(b)
        tier_pen += 8.0 * abs(pa_t - pb_t)
        if ta and tb:
            ttd = abs(st.mean(x["director"]["tension"] for x in ta) - st.mean(x["director"]["tension"] for x in tb))
            tvd = abs(st.mean(x["director"]["tempo"] for x in ta) - st.mean(x["director"]["tempo"] for x in tb))
            tier_pen += 4.0 * (ttd + tvd)
    return pen + td * 5.0 + vd * 5.0 + max(0.0, tvr - 1.0) * 0.6 + max(0.0, vvr - 1.0) * 0.6 + stv * 5.0 + tier_pen


def split_module_12_6_6(items: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    ordered = sorted(
        items,
        key=lambda x: (x["director"]["shot_scale"], x["director"]["tension"], x["director"]["tempo"], x["event_core_id"]),
    )
    n = len(ordered)
    assert n == 24, f"Expected 24 kernels, got {n}"
    te_idx = {1, 5, 9, 13, 17, 21}
    va_idx = {3, 7, 11, 15, 19, 23}
    tr = [ordered[i] for i in range(n) if i not in te_idx and i not in va_idx]
    va = [ordered[i] for i in range(n) if i in va_idx]
    te = [ordered[i] for i in range(n) if i in te_idx]

    def total_loss() -> float:
        return 1.5 * pair_loss(tr, te) + 0.5 * pair_loss(tr, va)

    cur = total_loss()
    for _ in range(40):
        improved = False
        for i in range(len(tr)):
            for j in range(len(te)):
                tr[i], te[j] = te[j], tr[i]
                cand = total_loss()
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    tr[i], te[j] = te[j], tr[i]
        for i in range(len(tr)):
            for j in range(len(va)):
                tr[i], va[j] = va[j], tr[i]
                cand = total_loss()
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    tr[i], va[j] = va[j], tr[i]
        for i in range(len(va)):
            for j in range(len(te)):
                va[i], te[j] = te[j], va[i]
                cand = total_loss()
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    va[i], te[j] = te[j], va[i]
        if not improved:
            break
    return tr, va, te


def main() -> None:
    kernels = [json.loads(l) for l in KERNELS_PATH.read_text("utf-8").splitlines() if l.strip()]
    by_mod: dict[str, list[dict]] = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)

    updated: list[dict] = []
    modules_rule: dict[str, dict[str, list[str]]] = {}
    max_td = max_vd = max_stv = 0.0
    max_tvr = max_vvr = 1.0
    fail_mods = 0

    for mid in sorted(by_mod):
        tr, va, te = split_module_12_6_6(by_mod[mid])
        for sp, bucket in (("train", tr), ("validation", va), ("test", te)):
            for k in bucket:
                k["holdout"] = sp
                updated.append(k)
        modules_rule[mid] = {
            "train": sorted(k["event_core_id"] for k in tr),
            "validation": sorted(k["event_core_id"] for k in va),
            "test": sorted(k["event_core_id"] for k in te),
        }

        td = abs(st.mean(x["director"]["tension"] for x in tr) - st.mean(x["director"]["tension"] for x in te))
        vd = abs(st.mean(x["director"]["tempo"] for x in tr) - st.mean(x["director"]["tempo"] for x in te))
        tva, tvb = st.pvariance(x["director"]["tension"] for x in tr), st.pvariance(x["director"]["tension"] for x in te)
        vva, vvb = st.pvariance(x["director"]["tempo"] for x in tr), st.pvariance(x["director"]["tempo"] for x in te)
        tvr = max(tva, tvb) / max(1e-9, min(tva, tvb))
        vvr = max(vva, vvb) / max(1e-9, min(vva, vvb))
        pa = {s: sum(1 for x in tr if x["director"]["shot_scale"] == s) / len(tr) for s in SHOTS}
        pb = {s: sum(1 for x in te if x["director"]["shot_scale"] == s) / len(te) for s in SHOTS}
        stv = 0.5 * sum(abs(pa[s] - pb[s]) for s in SHOTS)
        max_td, max_vd, max_stv = max(max_td, td), max(max_vd, vd), max(max_stv, stv)
        max_tvr, max_vvr = max(max_tvr, tvr), max(max_vvr, vvr)
        if td > 0.05 or vd > 0.05 or tvr > 1.5 or vvr > 1.5 or stv > 0.15:
            fail_mods += 1

    payload = "\n".join(json.dumps(k, ensure_ascii=False) for k in updated) + "\n"
    KERNELS_PATH.write_text(payload, encoding="utf-8", newline="\n")

    rule = {
        "schema_version": "diffengine.split_rule.v6.1",
        "source_file": "corpus_v04/ds_v06/kernels_split_v06d.jsonl",
        "source_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
        "split_strategy": "deterministic_balanced_12_6_6_per_module",
        "total_kernels": len(updated),
        "counts": dict(sorted(Counter(k["holdout"] for k in updated).items())),
        "modules": modules_rule,
    }
    RULE_PATH.write_text(json.dumps(rule, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "total_kernels": len(updated),
        "counts": rule["counts"],
        "by_module_c15_fail_count": fail_mods,
        "max_t_diff": round(max_td, 4),
        "max_v_diff": round(max_vd, 4),
        "max_t_vr": round(max_tvr, 3),
        "max_v_vr": round(max_vvr, 3),
        "max_shot_tv": round(max_stv, 4),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
