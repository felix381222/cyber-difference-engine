"""Assemble clean kernels from raw annotation output (main run + fix run).

Per grid: evaluate every attempt, keep the one with the most valid items, then cap at 24.
Flag grids that still fall short so they can be re-run instead of silently shrinking.
"""
import json, re
from collections import Counter
from pathlib import Path

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04")
GRIDS = DIR / "grids_full.jsonl"
RAW = DIR / "kernels_full.jsonl"
FIX = DIR / "kernels_fix.jsonl"
FIX2 = DIR / "kernels_fix2.jsonl"
FIX3 = DIR / "kernels_fix3.jsonl"
CLEAN = DIR / "kernels_clean.jsonl"
REPORT = DIR / "assembly_report.json"
SHOTS = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
MOODS = {"WARM", "COOL", "NEUTRAL"}
FORBIDDEN = "“”‘’（）()《》—-"
MIN_ITEMS = 22


def parse(content: str):
    content = (content or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
    if m:
        content = m.group(1).strip()
    try:
        obj = json.loads(content)
    except json.JSONDecodeError:
        s, e = content.find("{"), content.rfind("}")
        if s < 0 or e < 0:
            return []
        try:
            obj = json.loads(content[s:e + 1])
        except json.JSONDecodeError:
            return []
    if isinstance(obj, list):
        return obj
    return obj.get("items") or obj.get("data") or []


def clean_attempt(items, meta, dropped: Counter):
    blo, bhi = meta["band_range"]
    kept, seen = [], set()
    for it in items:
        try:
            tt, tp = float(it["tension"]), float(it["tempo"])
        except (KeyError, TypeError, ValueError):
            dropped["bad-number"] += 1
            continue
        text = str(it.get("text", "")).strip()
        if not (blo - 1e-9 <= tt <= bhi + 1e-9):
            dropped["out-of-band"] += 1
            continue
        if not (0.0 <= tp <= 1.0):
            dropped["tempo"] += 1
            continue
        if it.get("shot_scale") not in SHOTS or it.get("mood") not in MOODS:
            dropped["enum"] += 1
            continue
        if not (10 <= len(text) <= 36) or text[-1] not in "。！？":
            dropped["hygiene"] += 1
            continue
        if re.search(f"[{re.escape(FORBIDDEN)}]", text):
            dropped["chars"] += 1
            continue
        if text in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(text)
        kept.append({"module_id": meta["module_id"], "band": meta["band"],
                     "tension": tt, "tempo": tp, "shot_scale": it["shot_scale"],
                     "mood": it["mood"], "text": text})
    return kept


def main() -> None:
    grids = {}
    for line in GRIDS.read_text("utf-8").splitlines():
        if line.strip():
            t = json.loads(line)
            grids[t["id"]] = t["meta"]

    attempts: dict[str, list[list]] = {}
    for path in (RAW, FIX, FIX2, FIX3):
        if not path.exists():
            continue
        for line in path.read_text("utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if not r.get("ok"):
                continue
            attempts.setdefault(r["id"], []).append(parse(r.get("content")))

    clean, short, seen_texts = [], [], set()
    per_grid, stats = {}, Counter()
    for gid, meta in grids.items():
        dropped = Counter()
        best_kept: list = []
        for items in attempts.get(gid, []):
            kept = clean_attempt(items, meta, dropped)
            if len(kept) > len(best_kept):
                best_kept = kept
        # global duplicate guard (a sentence must not appear twice in the corpus)
        kept = [k for k in best_kept if k["text"] not in seen_texts]
        if len(kept) > 24:
            kept.sort(key=lambda k: k["tension"])
            step = len(kept) / 24
            kept = [kept[int(i * step)] for i in range(24)]
            stats["trimmed"] += 1
        seen_texts.update(k["text"] for k in kept)
        per_grid[gid] = {"kept": len(kept), "dropped": dict(dropped),
                         "attempts": len(attempts.get(gid, []))}
        if len(kept) < MIN_ITEMS:
            short.append(gid)
        clean.extend(kept)

    CLEAN.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in clean) + "\n", encoding="utf-8")
    REPORT.write_text(json.dumps({
        "grids": len(grids), "grids_with_attempts": len(attempts),
        "grids_accepted": len(grids) - len(short),
        "kernels": len(clean), "target": 24 * len(grids),
        "short_grids": short, "per_grid": per_grid,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"grids with attempts {len(attempts)}/{len(grids)}")
    print(f"kernels kept {len(clean)} (target {24*len(grids)})   trimmed {stats['trimmed']} grids")
    print(f"grids short (<{MIN_ITEMS}): {len(short)}")
    if short:
        print("  ", ", ".join(short))
    drops = Counter()
    for v in per_grid.values():
        drops.update(v["dropped"])
    print("dropped reasons:", dict(drops))
    per_band = Counter(k["band"] for k in clean)
    print("by band:", dict(per_band))
    print(f"-> {CLEAN}\n-> {REPORT}")


if __name__ == "__main__":
    main()


