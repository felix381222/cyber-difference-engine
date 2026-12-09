"""Replace DeepSeek's coupled tempo with a speed-rank → fixed-ladder assignment.

DeepSeek made tempo almost a linear function of tension (up to r=0.96). The speed ranking
is a separate judgement; mapping it onto an evenly spaced ladder inside the module's tempo
range keeps the ordering but forces the tempo distribution to be uniform, which decouples it
from tension by construction.
"""
import json, re, statistics as st
from collections import defaultdict
from pathlib import Path

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04\ds_v06")
KERNELS = DIR / "kernels_split_v06.jsonl"
ORDER = DIR / "tempo_order.json"
RUN = DIR / "tempo_out.jsonl"
OUT = DIR / "kernels_split_v06b.jsonl"
REPORT = DIR / "tempo_report.json"
PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")


def parse_rank(c):
    c = (c or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", c, re.S)
    if m:
        c = m.group(1).strip()
    try:
        o = json.loads(c)
        return [int(x) for x in (o.get("rank") or o.get("ranking") or o.get("order"))]
    except (json.JSONDecodeError, TypeError, ValueError):
        # fall back to the first run of integers in the payload
        nums = [int(x) for x in re.findall(r"\b(\d{1,2})\b", c)]
        return nums[:24] if nums else None


def corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5 if va and vb else 0.0


def main() -> None:
    pack = {m["id"]: m for m in json.loads(PACK.read_text("utf-8"))["modules"]}
    kernels = [json.loads(l) for l in KERNELS.read_text("utf-8").splitlines() if l.strip()]
    order = json.loads(ORDER.read_text("utf-8"))
    ranks = {}
    for line in RUN.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("ok"):
            ranks[r["id"]] = parse_rank(r["content"])

    by_id = {k["event_core_id"]: k for k in kernels}
    report = {}
    for mid, ids in order.items():
        perm = ranks.get(mid)
        n = len(ids)
        if not perm or sorted(perm) != list(range(1, n + 1)):
            seen = [x for x in (perm or []) if 1 <= x <= n]
            perm = seen + [x for x in range(1, n + 1) if x not in seen]
        # position in shuffled list -> rank (1 = slowest)
        ranked = sorted(range(n), key=lambda i: perm[i])
        tlo, thi = pack[mid]["director_constraints"]["tempo_range"]
        before = []
        for rank_pos, idx in enumerate(ranked):
            k = by_id[ids[idx]]
            before.append(k["director"]["tempo"])
            k["director"]["tempo"] = round(tlo + (thi - tlo) * rank_pos / (n - 1), 3)
        after = [by_id[ids[idx]]["director"]["tempo"] for idx in ranked]
        t = [k["director"]["tension"] for k in (by_id[i] for i in ids)]
        report[mid] = {
            "r_before": round(corr(t, before), 4),
            "r_after": round(corr(t, after), 4),
            "tempo_sd_after": round(st.pstdev(after), 4),
        }

    OUT.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in kernels) + "\n", encoding="utf-8")
    rs = [abs(v["r_after"]) for v in report.values()]
    rb = [abs(v["r_before"]) for v in report.values()]
    summary = {
        "modules": len(report),
        "mean_abs_r_before": round(st.mean(rb), 4),
        "mean_abs_r_after": round(st.mean(rs), 4),
        "max_abs_r_after": round(max(rs), 4),
        "modules_over_0.30_after": sum(1 for x in rs if x > 0.30),
        "per_module": report,
    }
    REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("modules", "mean_abs_r_before", "mean_abs_r_after",
                                              "max_abs_r_after", "modules_over_0.30_after")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
