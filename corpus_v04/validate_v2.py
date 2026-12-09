"""Validate S0 annotation output: coverage, within-cell variance, marker-phrase purity, hygiene."""
import json, math, re, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04\kernels_s0_v2.jsonl")
PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
WINDOWS = {"MOD_GEAR_LOCK_SNAP": (0.62, 0.98), "MOD_QUIET_DRIFT": (0.06, 0.42)}
SHOTS = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
MOODS = {"WARM", "COOL", "NEUTRAL"}
FORBIDDEN = "“”‘’（）()《》—-，,"


def parse(content: str):
    content = content.strip()
    # tolerate a fenced block if the model added one
    m = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
    if m:
        content = m.group(1).strip()
    try:
        obj = json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find("{"), content.rfind("}")
        obj = json.loads(content[start:end + 1]) if start >= 0 else {}
    if isinstance(obj, list):
        return obj
    return obj.get("items") or obj.get("data") or []


def grams(t, n=6):
    t2 = "".join(c for c in t if c not in FORBIDDEN + "。！？")
    return {t2[i:i + n] for i in range(len(t2) - n + 1)}


pack = {m["id"]: m["director_constraints"] for m in json.loads(PACK.read_text("utf-8"))["modules"]}
rows = [json.loads(l) for l in OUT.read_text("utf-8").splitlines() if l.strip()]
print(f"tasks: {len(rows)}  ok={sum(1 for r in rows if r['ok'])}")
grand = 0
for r in rows:
    mid = r["id"]
    lo, hi = WINDOWS.get(mid, pack[mid]["tension_range"])
    items = parse(r.get("content") or "")
    n = len(items)
    print(f"\n=== {mid} ===  items={n}  (need 24)  model={r.get('model')}  tok={r.get('usage')}")
    if not n:
        print("  EMPTY / unparsable:", (r.get("content") or "")[:200])
        continue
    grand += n
    bad = []
    t = []; p = []; shots = Counter(); moods = Counter(); texts = []
    for i, it in enumerate(items):
        try:
            tt, tp = float(it["tension"]), float(it["tempo"])
        except (KeyError, TypeError, ValueError):
            bad.append((i, "bad numbers", it)); continue
        sc, md, tx = it.get("shot_scale"), it.get("mood"), str(it.get("text", ""))
        texts.append(tx); t.append(tt); p.append(tp); shots[sc] += 1; moods[md] += 1
        if not (lo <= tt <= hi): bad.append((i, f"tension {tt} outside [{lo},{hi}]", tx))
        if not (pack[mid]["tempo_range"][0] <= tp <= pack[mid]["tempo_range"][1]):
            bad.append((i, f"tempo {tp} outside range", tx))
        if sc not in SHOTS: bad.append((i, f"bad shot {sc}", tx))
        if not (12 <= len(tx) <= 34): bad.append((i, f"len {len(tx)}", tx))
        if tx and tx[-1] not in "。！？": bad.append((i, "no terminal punctuation", tx))
        if re.search(f"[{re.escape(FORBIDDEN)}]", tx): bad.append((i, "forbidden char", tx))
    # thirds coverage
    w = (hi - lo) / 3
    thirds = Counter("low" if x < lo + w else ("mid" if x < lo + 2 * w else "high") for x in t)
    print(f"  tension: {min(t):.2f}–{max(t):.2f}  sd={st.pstdev(t):.4f}   thirds={dict(thirds)}")
    print(f"  tempo:   {min(p):.2f}–{max(p):.2f}  sd={st.pstdev(p):.4f}")
    print(f"  shots:   {dict(shots)}")
    print(f"  moods:   {dict(moods)}")
    print(f"  unique texts: {len(set(texts))}/{len(texts)}")
    # C13 marker purity: best 6-gram inside one third
    for band in ("low", "mid", "high"):
        idx = [i for i, x in enumerate(t) if ("low" if x < lo + w else ("mid" if x < lo + 2 * w else "high")) == band]
        if len(idx) < 3:
            continue
        cnt = Counter(g for i in idx for g in grams(texts[i]))
        others = Counter(g for i, x in enumerate(t) if i not in idx for g in grams(texts[i]))
        if cnt:
            g, c = max(cnt.items(), key=lambda kv: kv[1] / (1 + others.get(kv[0], 0)))
            print(f"  [{band}] n={len(idx)} top 6-gram '{g}' in {c}/{len(idx)} = {c/len(idx)*100:.0f}%")
    print(f"  violations: {len(bad)}")
    for b in bad[:6]: print("    ", b)
print(f"\ntotal items: {grand}")

