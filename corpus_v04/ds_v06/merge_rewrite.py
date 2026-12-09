"""Merge the rewritten kernels for the 8 weak modules into the v0.6 kernel set."""
import json, random, re, statistics as st
from collections import Counter
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent
SRC = DIR / "ds_v06/kernels_split_v06b.jsonl"
RUN = DIR / "ds_v06/rewrite_out.jsonl"
OUT = DIR / "ds_v06/kernels_split_v06c.jsonl"
REPORT = DIR / "ds_v06/rewrite_report.json"
PACK = Path(__file__).resolve().parents[2] / "difference_engine" / "pack_src" / "scripts.json"
SEED = 20261211

GW = {"HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
      "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
      "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
      "WIDE_BREATHER": (0.06, 0.42)}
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
    lo, hi = GW[group]
    w = (hi - lo) / 3
    return "weak" if t < lo + w else ("mid" if t < lo + 2 * w else "strong")


def main() -> None:
    pack = {m["id"]: m for m in json.loads(PACK.read_text("utf-8"))["modules"]}
    old = [json.loads(l) for l in SRC.read_text("utf-8").splitlines() if l.strip()]
    runs = {json.loads(l)["id"]: json.loads(l) for l in RUN.read_text("utf-8").splitlines() if l.strip()}
    replaced = set(runs)

    fresh, per_mod = [], {}
    rng = random.Random(SEED)
    for mid, r in runs.items():
        m = pack[mid]
        lo, hi = GW[m["group"]]
        tlo, thi = m["director_constraints"]["tempo_range"]
        items = parse(r.get("content"))
        kept, drops = [], Counter()
        for it in items:
            try:
                t, v = float(it["tension"]), float(it["tempo"])
            except (KeyError, TypeError, ValueError):
                drops["bad-number"] += 1
                continue
            text = str(it.get("text", "")).strip()
            if not (lo <= t <= hi):
                drops["out-of-window"] += 1
                continue
            if not (tlo <= v <= thi):
                # tempo is a rendering parameter with a declared range: clamp instead of dropping
                v = min(thi, max(tlo, v))
                drops["tempo-clamped"] += 1
            if it.get("shot_scale") not in SHOTS or it.get("mood") not in MOODS:
                drops["enum"] += 1
                continue
            if not (10 <= len(text) <= 40) or text[-1] not in "。！？":
                drops["hygiene"] += 1
                continue
            if re.search(f"[{re.escape(FORBIDDEN)}]", text):
                drops["chars"] += 1
                continue
            kept.append({"module_id": mid, "group": m["group"], "band": tier_of(t, m["group"]),
                         "tier": tier_of(t, m["group"]),
                         "director": {"tension": round(t, 3), "tempo": round(v, 3),
                                      "shot_scale": it["shot_scale"], "mood": it["mood"]},
                         "acceptable_module_ids": [mid],
                         "annotation": {"source": "deepseek-flash_teacher_v06_rewrite", "annotators": 1,
                                        "agreement_mae": None},
                         "event_core_id": f"EV_{mid}_RTMP", "holdout": None, "text": text})
        # dedupe + trim/pad to 24
        uniq, seen = [], set()
        for k in kept:
            if k["text"] not in seen:
                seen.add(k["text"])
                uniq.append(k)
        uniq.sort(key=lambda k: k["director"]["tension"])
        if len(uniq) > 24:
            step = len(uniq) / 24
            uniq = [uniq[int(i * step)] for i in range(24)]
        rng.shuffle(uniq)
        for i, k in enumerate(uniq):
            k["holdout"] = "train" if i < 12 else ("validation" if i < 18 else "test")
            k["event_core_id"] = f"EV_{mid}_R{i:02d}"
        per_mod[mid] = {"n": len(uniq), "drops": dict(drops),
                        "tension_sd": round(st.pstdev([k["director"]["tension"] for k in uniq]), 4) if uniq else 0}
        fresh.extend(uniq)

    merged = [k for k in old if k["module_id"] not in replaced] + fresh
    OUT.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in merged) + "\n", encoding="utf-8")
    counts = Counter(k["holdout"] for k in merged)
    report = {"replaced_modules": sorted(replaced), "kernels": len(merged), "splits": dict(counts),
              "per_module": per_mod}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"kernels": len(merged), "splits": dict(counts)}, ensure_ascii=False))
    for m, v in per_mod.items():
        print(f"  {m:26s} n={v['n']:2d} sd={v['tension_sd']:.3f} drops={v['drops']}")


if __name__ == "__main__":
    main()

