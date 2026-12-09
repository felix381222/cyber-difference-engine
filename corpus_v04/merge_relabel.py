"""Merge DeepSeek tension relabels into the kernel set.

Only `director.tension` is replaced; tempo / shot_scale / mood keep their Qwen values
(tempo was independently verified as text-grounded, rho ~ 0.51).

`tier` is re-derived from the NEW tension using each group's semantic window thirds,
so the band instruction no longer decides anything.

Split assignment (train/val/test) is untouched, so kernel-level isolation (C1/C2) holds.
"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04")
SPLIT = DIR / "kernels_split_v04.jsonl"
CLEAN = DIR / "kernels_clean.jsonl"
RAW = DIR / "pilot_ds/relabel_all_out.jsonl"
OUT_SPLIT = DIR / "kernels_split_v05.jsonl"
REPORT = DIR / "reports/relabel_merge_report.json"

GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}


def scores(content: str, n: int):
    content = (content or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
    if m:
        content = m.group(1).strip()
    vals = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", content.split("scores")[-1])]
    vals = [v for v in vals if 0.0 <= v <= 1.0]
    return vals if len(vals) >= n else None


def derive_tier(tension: float, group: str) -> str:
    lo, hi = GROUP_WINDOWS[group]
    w = (hi - lo) / 3
    if tension < lo + w:
        return "weak"
    if tension < lo + 2 * w:
        return "mid"
    return "strong"


def main() -> None:
    kernels = [json.loads(l) for l in SPLIT.read_text("utf-8").splitlines() if l.strip()]
    cells: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, k in enumerate(kernels):
        cells[(k["module_id"], k["tier"])].append(i)

    got = {}
    for line in RAW.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("ok"):
            got[r["id"]] = r["content"]

    updated = failed = 0
    changes = []
    for (mid, tier), idxs in cells.items():
        key = f"{mid}@{tier}"
        vals = scores(got.get(key, ""), len(idxs))
        if vals is None:
            failed += len(idxs)
            continue
        vals = vals[: len(idxs)]
        for i, v in zip(idxs, vals):
            changes.append(kernels[i]["director"]["tension"] - v)
            kernels[i]["director"]["tension"] = round(v, 3)
            updated += 1

    for k in kernels:
        k["tier"] = derive_tier(k["director"]["tension"], k["group"])

    OUT_SPLIT.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in kernels) + "\n", encoding="utf-8")

    # mirror into kernels_clean (same rows, different ordering label)
    clean = [json.loads(l) for l in CLEAN.read_text("utf-8").splitlines() if l.strip()]
    by_text = {k["text"]: k for k in kernels}
    for c in clean:
        k = by_text.get(c["text"])
        if not k:
            continue
        if "director" in c:
            c["director"]["tension"] = k["director"]["tension"]
        else:
            c["tension"] = k["director"]["tension"]
        c["tier"] = k["tier"]
    CLEAN.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in clean) + "\n", encoding="utf-8")

    per_mod = defaultdict(list)
    for k in kernels:
        per_mod[k["module_id"]].append(k["director"]["tension"])
    import statistics as st
    sds = {m: st.pstdev(v) for m, v in per_mod.items()}
    tiers = Counter(k["tier"] for k in kernels)
    spread = {s: Counter(k["tier"] for k in kernels if k["holdout"] == s) for s in ("train", "validation", "test")}

    report = {
        "kernels": len(kernels), "updated": updated, "failed": failed,
        "mean_abs_change": round(sum(abs(c) for c in changes) / len(changes), 4) if changes else None,
        "tier_counts": dict(tiers),
        "tier_by_split": {s: dict(v) for s, v in spread.items()},
        "module_tension_sd": {m: round(v, 4) for m, v in sds.items()},
        "sd_min": round(min(sds.values()), 4), "sd_max": round(max(sds.values()), 4),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("kernels", "updated", "failed", "mean_abs_change",
                                             "tier_counts", "sd_min", "sd_max")}, ensure_ascii=False))
    print("tier by split:", json.dumps(report["tier_by_split"], ensure_ascii=False))


if __name__ == "__main__":
    main()
