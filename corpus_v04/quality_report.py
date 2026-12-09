"""Quality report on the cleaned kernels: window coverage, band balance, marker purity, tier derivation."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import statistics as st

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04")
CLEAN = DIR / "kernels_clean.jsonl"
GRIDS = DIR / "grids_full.jsonl"
OUT = DIR / "quality_report.json"

# same group windows used by build_grids_full.py
GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}


def grams(t, n=6):
    t2 = "".join(c for c in t if c not in "“”‘’（）()《》—-。！？，、；：")
    return {t2[i:i + n] for i in range(len(t2) - n + 1)}


def main() -> None:
    meta = {}
    for line in GRIDS.read_text("utf-8").splitlines():
        if line.strip():
            t = json.loads(line)
            meta[t["id"]] = t["meta"]

    ks = [json.loads(l) for l in CLEAN.read_text("utf-8").splitlines() if l.strip()]
    mods = {m["module_id"]: m["group"] for m in meta.values()}
    by = defaultdict(list)
    for k in ks:
        by[k["module_id"]].append(k)

    print(f"kernels={len(ks)}  modules={len(by)}")
    print(f"{'module':26s} {'group':20s} {'n':>3s} {'span':>13s} {'bands':>14s} {'Tmean':>6s} {'Tsd':>5s} {'marker':>6s}")
    rows = {}
    for mid in sorted(by):
        v = by[mid]
        lo, hi = GROUP_WINDOWS[mods[mid]]
        t = [k["tension"] for k in v]
        bands = Counter(k["band"] for k in v)
        # marker purity: dominant 6-gram share
        cnt = Counter(g for k in v for g in grams(k["text"]))
        marker = max(cnt.values()) / len(v) if cnt else 0
        print(f"{mid:26s} {mods[mid]:20s} {len(v):3d} {min(t):.2f}-{max(t):.2f}    "
              f"{bands['low']:2d}/{bands['mid']:2d}/{bands['high']:2d}   {st.mean(t):.2f} {st.pstdev(t):5.3f} {marker*100:5.1f}%")
        rows[mid] = {"group": mods[mid], "n": len(v), "tension_min": round(min(t), 3),
                     "tension_max": round(max(t), 3), "bands": dict(bands),
                     "tension_mean": round(st.mean(t), 4), "tension_sd": round(st.pstdev(t), 4),
                     "tempo_sd": round(st.pstdev([k["tempo"] for k in v]), 4),
                     "marker_share": round(marker, 4),
                     "shots": dict(Counter(k["shot_scale"] for k in v)),
                     "moods": dict(Counter(k["mood"] for k in v))}

    # tier derivation (thirds of each module's own window) and split feasibility
    print("\n== tier derivation preview (per module own window thirds) ==")
    bad = []
    for mid, r in rows.items():
        lo, hi = GROUP_WINDOWS[r["group"]]
        w = (hi - lo) / 3
        tiers = Counter("low" if k["tension"] < lo + w else ("mid" if k["tension"] < lo + 2 * w else "high")
                        for k in by[mid])
        if min(tiers.values()) < 8:
            bad.append((mid, dict(tiers)))
    print(f"modules whose smallest derived tier < 8 kernels: {len(bad)}")
    for mid, t in bad[:8]:
        print("  ", mid, t)

    # global marker purity and duplicates
    allc = Counter(g for k in ks for g in grams(k["text"]))
    print(f"\nglobal dominant 6-gram: {allc.most_common(3)}")
    texts = [k["text"] for k in ks]
    print(f"unique texts {len(set(texts))}/{len(texts)}  dup {len(texts)-len(set(texts))}")

    OUT.write_text(json.dumps({"kernels": len(ks), "modules": len(by),
                               "per_module": rows,
                               "weak_tier_modules": [m for m, _ in bad]},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
