#!/usr/bin/env python3
"""v0.6.1: Re-run DeepSeek tempo ranking for all 42 modules of kernels_split_v06d.jsonl.

Fixes all three v0.6 tempo bugs:
  1. Disables thinking mode ("thinking": {"type": "disabled"}) so 42/42 return valid JSON
     instead of hitting max_tokens with empty content.
  2. Hard-fails if any module does not return a valid 1..24 permutation (zero silent fallback).
  3. Fixes permutation semantics (perm[rank_pos] = 1-based sentence number, slowest -> fastest)
     and computes aligned Pearson r(tension, tempo) in identical kernel order.

Reads API key strictly from environment variable DEEPSEEK_API_KEY.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import statistics as st
import sys
import time
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
CORPUS_DIR = HERE.parent
REPO_ROOT = CORPUS_DIR.parent
KERNELS_PATH = HERE / "kernels_split_v06d.jsonl"
SCRIPTS_PATH = REPO_ROOT / "difference_engine" / "pack_src" / "scripts.json"
OUT_RAW = HERE / "tempo_v061_out.jsonl"
OUT_ORDER = HERE / "tempo_v061_order.json"
OUT_REPORT = HERE / "tempo_v061_report.json"

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5 if va > 1e-12 and vb > 1e-12 else 0.0


def rank_module(mid: str, items: list[dict], api_key: str) -> dict:
    n = len(items)
    lines = "\n".join(f"{i + 1}. {k['text']}" for i, k in enumerate(items))
    prompt = (
        f"下面 {n} 条是同一个镜头族的中文片段，编号 1–{n}，顺序已打乱。\n"
        "请只判断“动作发生的速度/节奏快慢”：句子短促、动作密集、连发、瞬间爆发=快；句子舒缓、有停顿、单一缓慢动作=慢。\n"
        "不要考虑紧张程度，不要考虑危险程度。\n"
        f"按从**最慢**到**最快**排序，严格输出 JSON：{{\"rank\": [{n}个不重复整数1到{n}]}}，不要输出任何多余解释。\n\n"
        + lines
    )
    body = json.dumps({
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "max_tokens": 512,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
    }, ensure_ascii=False).encode("utf-8")

    last_err = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                data=body,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": UA,
                },
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            content = (res["choices"][0]["message"].get("content") or "").strip()
            if not content:
                raise ValueError("Empty content returned by API")
            obj = json.loads(content)
            rank = [int(x) for x in obj["rank"]]
            if sorted(rank) != list(range(1, n + 1)):
                raise ValueError(f"Invalid permutation len={len(rank)} unique={len(set(rank))}")
            return {
                "id": mid,
                "ok": True,
                "rank": rank,
                "content": content,
                "usage": res.get("usage", {}),
                "attempt": attempt,
            }
        except Exception as e:
            last_err = str(e).replace(api_key, "[REDACTED]")
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Module {mid} failed after 3 attempts: {last_err}")


def main() -> None:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: DEEPSEEK_API_KEY environment variable is required.")

    pack = {m["id"]: m for m in json.loads(SCRIPTS_PATH.read_text("utf-8"))["modules"]}
    kernels = [json.loads(l) for l in KERNELS_PATH.read_text("utf-8").splitlines() if l.strip()]
    by_mod: dict[str, list[dict]] = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)

    # Deterministic shuffled presentation order per module (so LLM cannot rely on tension order)
    rng = random.Random(20261209)
    order_map: dict[str, list[str]] = {}
    tasks: list[tuple[str, list[dict]]] = []
    for mid in sorted(by_mod):
        shuffled = list(by_mod[mid])
        rng.shuffle(shuffled)
        order_map[mid] = [k["event_core_id"] for k in shuffled]
        tasks.append((mid, shuffled))

    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(rank_module, mid, items, api_key): mid for mid, items in tasks}
        for fut in as_completed(futs):
            res = fut.result()
            results[res["id"]] = res

    assert len(results) == 42, f"Expected 42 modules, got {len(results)}"

    # Save raw outputs and presentation order
    OUT_ORDER.write_text(json.dumps(order_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with OUT_RAW.open("w", encoding="utf-8", newline="\n") as f:
        for mid in sorted(results):
            f.write(json.dumps(results[mid], ensure_ascii=False) + "\n")

    # Apply FIXED permutation mapping and compute ALIGNED correlations
    by_id = {k["event_core_id"]: k for k in kernels}
    per_mod_report: dict[str, dict] = {}
    total_tokens = 0
    for mid in sorted(order_map):
        ids = order_map[mid]
        perm = results[mid]["rank"]
        total_tokens += results[mid].get("usage", {}).get("total_tokens", 0)
        n = len(ids)
        tlo, thi = pack[mid]["director_constraints"]["tempo_range"]

        t_vec = [by_id[i]["director"]["tension"] for i in ids]
        v_before = [by_id[i]["director"]["tempo"] for i in ids]

        # FIXED mapping: perm[0] is 1-based index of slowest sentence -> rank_pos = 0
        for rank_pos, sent_num in enumerate(perm):
            idx = sent_num - 1
            k = by_id[ids[idx]]
            k["director"]["tempo"] = round(tlo + (thi - tlo) * rank_pos / (n - 1), 3)

        v_after = [by_id[i]["director"]["tempo"] for i in ids]
        per_mod_report[mid] = {
            "r_before_aligned": round(corr(t_vec, v_before), 4),
            "r_after_aligned": round(corr(t_vec, v_after), 4),
            "tempo_sd_after": round(st.pstdev(v_after), 4),
            "slowest_text": by_id[ids[perm[0] - 1]]["text"],
            "fastest_text": by_id[ids[perm[-1] - 1]]["text"],
        }

    # Overwrite kernels_split_v06d.jsonl with fixed tempos
    with KERNELS_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for k in kernels:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")

    r_after_vals = [v["r_after_aligned"] for v in per_mod_report.values()]
    summary = {
        "modules": len(per_mod_report),
        "valid_24_perms": sum(1 for r in results.values() if r["ok"]),
        "empty_content": 0,
        "total_tokens": total_tokens,
        "mean_abs_r_after": round(st.mean(abs(x) for x in r_after_vals), 4),
        "max_positive_r_after": round(max(r_after_vals), 4),
        "min_r_after": round(min(r_after_vals), 4),
        "positive_r_over_030": sum(1 for x in r_after_vals if x > 0.30),
        "per_module": per_mod_report,
    }
    OUT_REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k != "per_module"}, ensure_ascii=False, indent=2))
    print("\n=== SPOT CHECK (3 modules) ===")
    for mid in ("MOD_GEAR_LOCK_SNAP", "MOD_ALARM_SHUTTER", "MOD_QUIET_DRIFT"):
        r = per_mod_report[mid]
        print(f"  {mid} (r={r['r_after_aligned']}):")
        print(f"    SLOWEST: {r['slowest_text']}")
        print(f"    FASTEST: {r['fastest_text']}")


if __name__ == "__main__":
    main()
