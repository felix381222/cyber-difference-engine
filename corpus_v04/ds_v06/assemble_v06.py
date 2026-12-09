"""Assemble v0.6 kernels from the DeepSeek run: validate, derive tiers, split 12/6/6."""
import json, random, re, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent
RUN = DIR / "ds_v06/out.jsonl"
OUT = DIR / "ds_v06/kernels_split_v06.jsonl"
REPORT = DIR / "ds_v06/assemble_report.json"
SEED = 20261210

GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}
SHOTS = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
MOODS = {"WARM", "COOL", "NEUTRAL"}
FORBIDDEN = "“”‘’（）()《》—-"


def parse(c):
    c = (c or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", c, re.S)
    if m:
        c = m.group(1).strip()
    try:
        o = json.loads(c)
    except json.JSONDecodeError:
        s, e = c.find("{"), c.rfind("}")
        if s < 0:
            return []
        try:
            o = json.loads(c[s:e + 1])
        except json.JSONDecodeError:
            return []
    return o.get("items") or []


def tier_of(t, group):
    lo, hi = GROUP_WINDOWS[group]
    w = (hi - lo) / 3
    return "weak" if t < lo + w else ("mid" if t < lo + 2 * w else "strong")


def main() -> None:
    pack = {m["id"]: m for m in json.loads(
        Path(__file__).resolve().parents[2] / "difference_engine" / "pack_src" / "scripts.json".read_text("utf-8"))["modules"]}
    rows = [json.loads(l) for l in RUN.read_text("utf-8").splitlines() if l.strip()]
    print(f"tasks done: {len(rows)}")

    kernels, dropped = [], Counter()
    per_mod = {}
    seen = set()
    for r in rows:
        mid = r["id"]
        if mid not in pack:
            continue
        m = pack[mid]
        group = m["group"]
        lo, hi = GROUP_WINDOWS[group]
        tlo, thi = m["director_constraints"]["tempo_range"]
        items = parse(r.get("content"))
        per_mod[mid] = len(items)
        for i, it in enumerate(items):
            try:
                t, v = float(it["tension"]), float(it["tempo"])
            except (KeyError, TypeError, ValueError):
                dropped["bad-number"] += 1
                continue
            text = str(it.get("text", "")).strip()
            if not (lo - 1e-9 <= t <= hi + 1e-9):
                dropped["out-of-window"] += 1
                continue
            if not (tlo - 1e-9 <= v <= thi + 1e-9):
                dropped["tempo-out"] += 1
                continue
            if it.get("shot_scale") not in SHOTS or it.get("mood") not in MOODS:
                dropped["enum"] += 1
                continue
            if not (10 <= len(text) <= 40) or text[-1] not in "。！？":
                dropped["hygiene"] += 1
                continue
            if re.search(f"[{re.escape(FORBIDDEN)}]", text):
                dropped["chars"] += 1
                continue
            if text in seen:
                dropped["duplicate"] += 1
                continue
            seen.add(text)
            kernels.append({
                "module_id": mid, "group": group, "band": tier_of(t, group),
                "tier": tier_of(t, group),
                "director": {"tension": round(t, 3), "tempo": round(v, 3),
                             "shot_scale": it["shot_scale"], "mood": it["mood"]},
                "acceptable_module_ids": [mid],
                "annotation": {"source": "deepseek-flash_teacher_v06", "annotators": 1,
                               "agreement_mae": None},
                "event_core_id": f"EV_{mid}_{i:02d}",
                "holdout": None,
                "text": text,
            })

    # deterministic 12/6/6 split per module
    rng = random.Random(SEED)
    by_mod = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)
    counts = Counter()
    for mid, ks in sorted(by_mod.items()):
        ks.sort(key=lambda k: k["event_core_id"])
        rng.shuffle(ks)
        for i, k in enumerate(ks):
            split = "train" if i < 12 else ("validation" if i < 18 else "test")
            k["holdout"] = split
            counts[(mid, split)] += 1
    split_tot = Counter(k["holdout"] for k in kernels)
    print("splits:", dict(split_tot))

    OUT.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in kernels) + "\n", encoding="utf-8")

    sds = {m: st.pstdev([k["director"]["tension"] for k in ks if k["holdout"] == "train"])
           for m, ks in by_mod.items() if len([k for k in ks if k["holdout"] == "train"]) > 2}
    report = {
        "modules": len(by_mod), "kernels": len(kernels), "dropped": dict(dropped),
        "items_per_module": per_mod,
        "modules_with_24": sum(1 for v in per_mod.values() if v == 24),
        "tier_counts": dict(Counter(k["tier"] for k in kernels)),
        "tier_by_split": {s: dict(Counter(k["tier"] for k in kernels if k["holdout"] == s))
                          for s in ("train", "validation", "test")},
        "train_module_tension_sd": {m: round(v, 4) for m, v in sds.items()},
        "sd_min": round(min(sds.values()), 4) if sds else None,
        "sd_max": round(max(sds.values()), 4) if sds else None,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("modules", "kernels", "dropped", "modules_with_24",
                                             "tier_counts", "sd_min", "sd_max")}, ensure_ascii=False))
    print("tier by split:", json.dumps(report["tier_by_split"], ensure_ascii=False))


if __name__ == "__main__":
    main()
