"""Blind ranking test: is the within-band tension ordering reproducible from text alone?

For a sample of (module, band) cells, show the 24 kernel texts in shuffled order and ask a
second annotator to rank them by tension. Then compare that ranking with the original
tension values via Spearman rho.

rho near 0  -> within-band tension values are noise (the annotator was following the band prior)
rho > 0.5   -> the values carry real per-sentence signal
"""
import json, random, sys
from collections import Counter
from pathlib import Path

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04")
KERNELS = DIR / "kernels_split_v04.jsonl"
TASKS = DIR / "noise_rank_tasks.jsonl"
TRUTH = DIR / "noise_rank_truth.json"
SEED = 20261209

SYSTEM = "你是电影分镜标注员。只输出合法 JSON，不解释，不排序说明，不使用代码块。"

PROMPT = """下面是同一镜头族、同一强度带内的 {n} 条中文片段，编号 1–{n}，顺序已被打乱。

请只根据文字本身判断每一条的“张力”（0=完全松弛，1=濒临崩断），并把它们按张力**从低到高**排序。
不要参考句子长短、不要受编号影响；只判断“这一刻有多紧张”。

只输出 JSON：{{"rank":[{first} 到 {last} 的一个排列，共 {n} 个数]}}
rank[i] 表示排在第 i 位（从最松弛开始）的句子编号。"""


def main() -> None:
    rows = [json.loads(l) for l in KERNELS.read_text("utf-8").splitlines() if l.strip()]
    cells: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        cells.setdefault((r["module_id"], r.get("band") or r.get("tier")), []).append(r)
    cells = {k: v for k, v in cells.items() if len(v) == 24}
    # one cell per module group, deterministic pick
    by_group: dict[str, list[tuple[str, str]]] = {}
    for (mid, band) in cells:
        g = next(r["group"] for r in cells[(mid, band)])
        by_group.setdefault(g, []).append((mid, band))
    rng = random.Random(SEED)
    picked = []
    for g in sorted(by_group):
        opts = sorted(by_group[g])
        picked.append(opts[rng.randrange(len(opts))])

    tasks, truth = [], {}
    for mid, band in picked:
        items = list(cells[(mid, band)])
        rng.shuffle(items)
        numbered = "\n".join(f"{i+1}. {it['text']}" for i, it in enumerate(items))
        user = PROMPT.format(n=len(items), first=1, last=len(items)) + "\n\n" + numbered
        gid = f"{mid}#{band}"
        tasks.append({"id": gid, "system": SYSTEM, "user": user})
        truth[gid] = [{  # position -> original tension
            "text": it["text"], "tension": it["director"]["tension"], "tempo": it["director"]["tempo"],
        } for it in items]

    TASKS.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8")
    TRUTH.write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"cells": len(tasks), "kernels": sum(len(v) for v in truth.values()),
                      "tasks": str(TASKS), "truth": str(TRUTH),
                      "picked": [f"{m}#{b}" for m, b in picked]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
