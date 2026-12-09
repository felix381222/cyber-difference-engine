"""Judge the full v0.4 annotation run: parse grids, check ranges, variance, marker purity, coverage."""
import json, re, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04\kernels_full.jsonl")
GRIDS = Path(r"D:\Spectaculum\Baroque\corpus_v04\grids_full.jsonl")
REPORT = Path(r"D:\Spectaculum\Baroque\corpus_v04\validation_full.json")
SHOTS = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
MOODS = {"WARM", "COOL", "NEUTRAL"}
FORBIDDEN = "“”‘’（）()《》—-"
KEEP = "。！？"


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


def grams(t, n=6):
    t2 = "".join(c for c in t if c not in FORBIDDEN + KEEP + "，、；：")
    return {t2[i:i + n] for i in range(len(t2) - n + 1)}


def main() -> None:
    grids = {json.loads(l)["id"]: json.loads(l)["meta"] for l in GRIDS.read_text("utf-8").splitlines() if l.strip()}
    rows = [json.loads(l) for l in OUT.read_text("utf-8").splitlines() if l.strip()]
    done = {r["id"]: r for r in rows if r.get("ok")}
    failed = [r["id"] for r in rows if not r.get("ok")]
    print(f"grids={len(grids)}  rows={len(rows)}  ok={len(done)}  failed={len(failed)}")

    kernels = []
    per_grid = {}
    problems = defaultdict(list)
    for gid, meta in grids.items():
        r = done.get(gid)
        if not r:
            problems[gid].append("missing")
            continue
        items = parse(r.get("content"))
        blo, bhi = meta["band_range"]
        tlo, thi = meta["_tempo"] if "_tempo" in meta else (0.0, 1.0)
        if len(items) != 24:
            problems[gid].append(f"items={len(items)}")
        good = []
        for it in items:
            try:
                tt, tp = float(it["tension"]), float(it["tempo"])
            except (KeyError, TypeError, ValueError):
                problems[gid].append("bad-numbers")
                continue
            text = str(it.get("text", ""))
            if not (blo - 1e-9 <= tt <= bhi + 1e-9):
                problems[gid].append(f"tension-out {tt}")
            if not (0.0 <= tp <= 1.0):
                problems[gid].append(f"tempo-out {tp}")
            if it.get("shot_scale") not in SHOTS:
                problems[gid].append(f"shot {it.get('shot_scale')}")
            if it.get("mood") not in MOODS:
                problems[gid].append(f"mood {it.get('mood')}")
            if not (10 <= len(text) <= 36):
                problems[gid].append(f"len {len(text)}")
            if text and text[-1] not in KEEP:
                problems[gid].append("punct")
            if re.search(f"[{re.escape(FORBIDDEN)}]", text):
                problems[gid].append("forbidden-char")
            good.append((tt, tp, text, it.get("shot_scale"), it.get("mood")))
        per_grid[gid] = good
        for tt, tp, text, sc, md in good:
            kernels.append({"grid": gid, "module_id": meta["module_id"], "band": meta["band"],
                            "tension": tt, "tempo": tp, "text": text,
                            "shot_scale": sc, "mood": md})

    # per-module aggregates
    by_mod = defaultdict(lambda: {"n": 0, "t": [], "p": [], "shots": Counter()})
    for k in kernels:
        d = by_mod[k["module_id"]]
        d["n"] += 1; d["t"].append(k["tension"]); d["p"].append(k["tempo"]); d["shots"][k["shot_scale"]] += 1
    print(f"\nkernels={len(kernels)}  modules={len(by_mod)}")
    print(f"{'module':26s} {'n':>4s} {'Tmean':>6s} {'Tsd':>6s} {'Psd':>6s} {'shots':>4s}")
    for mid in sorted(by_mod):
        d = by_mod[mid]
        print(f"{mid:26s} {d['n']:4d} {st.mean(d['t']):6.2f} {st.pstdev(d['t']):6.3f} "
              f"{st.pstdev(d['p']):6.3f} {len(d['shots']):4d}")

    # marker purity across the whole run (C13 proxy): best 6-gram lift within a band
    worst = []
    for gid, good in per_grid.items():
        if len(good) < 6:
            continue
        cnt = Counter(g for _, _, tx, _, _ in good for g in grams(tx))
        if cnt:
            g, c = max(cnt.items(), key=lambda kv: kv[1])
            worst.append((c / len(good), gid, g, c, len(good)))
    worst.sort(reverse=True)
    print("\ntop single-6-gram dominance (C13 wants <=60%):")
    for share, gid, g, c, n in worst[:6]:
        print(f"  {share*100:5.1f}%  {gid:34s} '{g}' {c}/{n}")

    # duplicates across the whole run
    texts = [k["text"] for k in kernels]
    dup = [t for t, c in Counter(texts).items() if c > 1]
    print(f"\nunique kernels: {len(set(texts))}/{len(texts)}   duplicates: {len(dup)}")

    rate = len(kernels) / (24 * len(grids)) if grids else 0
    print(f"\ncompletion: {len(kernels)}/{24*len(grids)} kernels ({rate*100:.1f}%)")
    print(f"grids with problems: {len(problems)}/{len(grids)}")
    for gid in list(problems)[:8]:
        print(f"  {gid}: {Counter(problems[gid]).most_common(4)}")

    REPORT.write_text(json.dumps({
        "grids": len(grids), "ok": len(done), "failed": failed,
        "kernels": len(kernels), "unique": len(set(texts)),
        "problems": {k: dict(Counter(v)) for k, v in problems.items()},
        "per_module": {m: {"n": d["n"], "tension_mean": round(st.mean(d["t"]), 4),
                           "tension_sd": round(st.pstdev(d["t"]), 4),
                           "tempo_sd": round(st.pstdev(d["p"]), 4),
                           "shots": dict(d["shots"])} for m, d in by_mod.items()},
        "marker_top": [{"share": round(s, 4), "grid": g, "gram": gr, "count": c, "n": n}
                       for s, g, gr, c, n in worst[:20]],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nreport -> {REPORT}")


def enrich() -> None:
    """grids_full.jsonl meta lacks tempo range; skip tempo bounds (checked 0-1 only)."""
    return None


if __name__ == "__main__":
    main()
