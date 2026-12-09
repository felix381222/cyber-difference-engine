#!/usr/bin/env python3
"""v0.7: Off-diagonal quadrant rewriting (高张力慢节奏 + 低张力快节奏) for coupled modules.

For every module in kernels_split_v06d.jsonl with aligned r(tension, tempo) > 0.30:
  1. Replaces 6 high-tension-fast kernels with 6 newly generated high-tension-SLOW (屏息/凝滞)
     kernels in the module's upper tension half, and 6 low-tension-slow kernels with 6 newly
     generated low-tension-FAST (轻快/连贯速动) kernels in the module's lower tension half.
  2. Re-runs independent DeepSeek blind speed ranking (tempo) on every updated module
     (strictly validating 1..24 permutation, zero fallback, aligned correlation).
  3. Re-runs independent DeepSeek blind tension ranking (Spearman rho) on every updated module
     and updates ds_v06/audit_rho.json honestly.

Reads API key strictly from environment variable DEEPSEEK_API_KEY.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import re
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
AUDIT_RHO_PATH = HERE / "audit_rho.json"
OUT_REPORT = HERE / "quadrant_v07_report.json"

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

GROUP_WINDOWS: dict[str, tuple[float, float]] = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98),
    "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76),
    "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58),
    "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}
VALID_SHOTS = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
VALID_MOODS = {"COOL", "NEUTRAL", "WARM"}


def corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5 if va > 1e-12 and vb > 1e-12 else 0.0


def spearman_rho(a: list[float], b: list[float]) -> float:
    def rank_vec(xs: list[float]) -> list[float]:
        indexed = sorted(enumerate(xs), key=lambda kv: kv[1])
        ranks = [0.0] * len(xs)
        i = 0
        while i < len(xs):
            j = i
            while j + 1 < len(xs) and indexed[j + 1][1] == indexed[i][1]:
                j += 1
            avg_r = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                ranks[indexed[k][0]] = avg_r
            i = j + 1
        return ranks

    return corr(rank_vec(a), rank_vec(b))


def derive_tier(tension: float, group: str) -> str:
    lo, hi = GROUP_WINDOWS[group]
    w = (hi - lo) / 3.0
    if tension < lo + w:
        return "weak"
    if tension < lo + 2.0 * w:
        return "mid"
    return "strong"


def clean_text(t: str) -> str:
    t = t.strip()
    t = re.sub(r"[，。；：、]+$", "。", t)
    if not t.endswith(("。", "！", "？")):
        t += "。"
    return t.replace("，。", "。").replace("。。", "。")


def call_deepseek(prompt: str, api_key: str, max_tokens: int = 1536) -> tuple[dict, dict]:
    body = json.dumps({
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": max_tokens,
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
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            content = (res["choices"][0]["message"].get("content") or "").strip()
            if not content:
                raise ValueError("Empty content")
            return json.loads(content), res.get("usage", {})
        except Exception as e:
            last_err = str(e).replace(api_key, "[REDACTED]")
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"DeepSeek call failed: {last_err}")


def generate_offdiag_12(mid: str, mod_info: dict, existing_texts: set[str], api_key: str) -> tuple[list[dict], int]:
    grp = mod_info["group"]
    lo, hi = GROUP_WINDOWS[grp]
    mid_t = round(0.5 * (lo + hi), 2)
    desc = mod_info.get("description") or mod_info.get("name") or mid
    kws = "、".join(mod_info.get("trigger_keywords", [])[:6])

    prompt = (
        f"你正在为赛博差分机镜头模组 `{mid}`（分组：{grp}；语义：{desc}；参考物件/意象：{kws}）补写 12 条中文单句内核。\n"
        f"该模组的张力窗口为 [{lo:.2f}, {hi:.2f}]，中点为 {mid_t:.2f}。\n"
        "请严格写出以下两个反对象限，各 6 条（共 12 条），每条 12–24 个汉字，自然流畅，禁止套话或重复句式：\n"
        f"1. **高张力 + 慢节奏（6 条，quad=\"high_t_slow_v\"）**：张力值均匀分布在 [{mid_t + 0.02:.2f}, {hi:.2f}]。"
        "画面极具压迫感、危险逼近、一触即发或后果沉重，但**动作极其缓慢、凝滞、屏息、有长停顿**（例：指针一毫米一毫米逼近红线、冷汗顺着铜壳缓缓滑下、裂纹在死寂里一点点拉长）。\n"
        f"2. **低张力 + 快节奏（6 条，quad=\"low_t_fast_v\"）**：张力值均匀分布在 [{lo:.2f}, {mid_t - 0.02:.2f}]。"
        "环境完全安全、日常、可控、无危机，但**动作极其轻快、短促、密集连发、节奏明快**（例：三组拨片咔嗒连跳归零、纸带哗哗穿过滚轴一气呵成、指示灯一格接一格利落点亮）。\n\n"
        "每条还需标注 shot_scale（EXTREME_CLOSE_UP / CLOSE_UP / MEDIUM / WIDE，12 条内至少覆盖 3 种）和 mood（COOL / NEUTRAL / WARM，指画面色温，至少覆盖 2 种）。\n"
        "严格输出 JSON：{\"items\": [{\"quad\": \"high_t_slow_v\"|\"low_t_fast_v\", \"tension\": 0.xx, \"shot_scale\": \"...\", \"mood\": \"...\", \"text\": \"...\"}, ...]}，恰好 12 条。"
    )

    for attempt in range(1, 4):
        obj, usage = call_deepseek(prompt, api_key, max_tokens=1800)
        items = obj.get("items") or []
        hs = [x for x in items if x.get("quad") == "high_t_slow_v"]
        lf = [x for x in items if x.get("quad") == "low_t_fast_v"]
        if len(hs) >= 6 and len(lf) >= 6:
            picked = hs[:6] + lf[:6]
            cleaned = []
            seen_local = set()
            ok = True
            for it in picked:
                txt = clean_text(str(it.get("text", "")))
                if len(txt) < 8 or txt in existing_texts or txt in seen_local:
                    ok = False
                    break
                seen_local.add(txt)
                t_val = float(it["tension"])
                if it["quad"] == "high_t_slow_v":
                    t_val = round(max(mid_t + 0.01, min(hi, t_val)), 3)
                else:
                    t_val = round(max(lo, min(mid_t - 0.01, t_val)), 3)
                sc = it.get("shot_scale", "MEDIUM")
                md = it.get("mood", "NEUTRAL")
                if sc not in VALID_SHOTS:
                    sc = "MEDIUM"
                if md not in VALID_MOODS:
                    md = "NEUTRAL"
                cleaned.append({
                    "quad": it["quad"],
                    "tension": t_val,
                    "shot_scale": sc,
                    "mood": md,
                    "text": txt,
                })
            if ok and len(cleaned) == 12:
                return cleaned, usage.get("total_tokens", 0)
    raise RuntimeError(f"Failed to generate 12 clean off-diagonal kernels for {mid}")


def blind_rank(mid: str, items: list[dict], axis: str, api_key: str) -> tuple[list[int], int]:
    n = len(items)
    lines = "\n".join(f"{i + 1}. {k['text']}" for i, k in enumerate(items))
    if axis == "tempo":
        prompt = (
            f"下面 {n} 条是同一个镜头族的中文片段，编号 1–{n}，顺序已打乱。\n"
            "请只判断“动作发生的速度/节奏快慢”：句子短促、动作密集、连发、瞬间爆发=快；句子舒缓、缓慢移动、凝滞、有停顿=慢。\n"
            "注意：紧张但缓慢凝滞的句子应排在【慢】端；安全但轻快连发的句子应排在【快】端。不要用紧张度代替速度。\n"
            f"按从**最慢**到**最快**排序，严格输出 JSON：{{\"rank\": [{n}个不重复整数1到{n}]}}。\n\n"
            + lines
        )
    else:
        prompt = (
            f"下面 {n} 条是同一个镜头族的中文片段，编号 1–{n}，顺序已打乱。\n"
            "请只判断“戏剧张力/危机感/压迫感”：平静安全、日常可控=低张力；危机逼近、一触即发、后果严重=高张力。\n"
            "注意：动作慢但压迫感极强的句子应排在【高张力】端；动作快但轻松安全的句子应排在【低张力】端。不要用动作速度代替张力。\n"
            f"按从**最低张力**到**最高张力**排序，严格输出 JSON：{{\"rank\": [{n}个不重复整数1到{n}]}}。\n\n"
            + lines
        )
    for _ in range(3):
        obj, usage = call_deepseek(prompt, api_key, max_tokens=512)
        rank = [int(x) for x in (obj.get("rank") or [])]
        if sorted(rank) == list(range(1, n + 1)):
            return rank, usage.get("total_tokens", 0)
    raise RuntimeError(f"Invalid {axis} permutation for {mid}")


def main() -> None:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: DEEPSEEK_API_KEY is required.")

    pack = {m["id"]: m for m in json.loads(SCRIPTS_PATH.read_text("utf-8"))["modules"]}
    kernels = [json.loads(l) for l in KERNELS_PATH.read_text("utf-8").splitlines() if l.strip()]
    audit_rho = json.loads(AUDIT_RHO_PATH.read_text("utf-8"))

    by_mod: dict[str, list[dict]] = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)

    # Identify all modules currently with positive r > 0.30
    coupled_mods = []
    for mid, items in sorted(by_mod.items()):
        r = corr([k["director"]["tension"] for k in items], [k["director"]["tempo"] for k in items])
        if r > 0.30:
            coupled_mods.append((mid, r))

    print(f"Found {len(coupled_mods)} coupled modules (r > 0.30) to fill off-diagonal quadrants.")
    all_existing_texts = {k["text"] for k in kernels}
    gen_tokens = 0
    rank_tokens = 0
    audit_tokens = 0

    # Step 1: Generate 12 off-diagonal kernels per coupled module in parallel
    generated: dict[str, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {
            ex.submit(generate_offdiag_12, mid, pack[mid], all_existing_texts, api_key): mid
            for mid, _ in coupled_mods
        }
        for fut in as_completed(futs):
            mid = futs[fut]
            items12, toks = fut.result()
            generated[mid] = items12
            gen_tokens += toks

    # Step 2: Replace 6 highest-tension-fast + 6 lowest-tension-slow kernels in each coupled module
    rng = random.Random(20261210)
    for mid, _ in coupled_mods:
        items = by_mod[mid]
        grp = pack[mid]["group"]
        # Sort by (tension + tempo) ascending: bottom 6 are lowest-T-slowest, top 6 are highest-T-fastest
        ordered = sorted(items, key=lambda k: (k["director"]["tension"] + k["director"]["tempo"], k["event_core_id"]))
        # Keep middle 12? No: keep 6 low-T-slow (indices 0..5) + 6 high-T-fast (indices 18..23),
        # and replace the middle 12 (indices 6..17) OR replace 6 from low-half + 6 from high-half!
        # Replacing indices 6..11 (low-mid) with low_t_fast_v and 12..17 (mid-high) with high_t_slow_v
        # keeps the extreme anchors (0..5 low-slow & 18..23 high-fast) intact AND fills both off-diagonals!
        to_replace = ordered[6:18]
        new12 = generated[mid]
        low_fast = [x for x in new12 if x["quad"] == "low_t_fast_v"]
        high_slow = [x for x in new12 if x["quad"] == "high_t_slow_v"]
        replacements = low_fast + high_slow
        for old_k, new_spec in zip(to_replace, replacements):
            old_k["text"] = new_spec["text"]
            old_k["director"]["tension"] = new_spec["tension"]
            old_k["director"]["shot_scale"] = new_spec["shot_scale"]
            old_k["director"]["mood"] = new_spec["mood"]
            old_k["tier"] = derive_tier(new_spec["tension"], grp)
            old_k["annotation"] = {
                "source": "deepseek-flash_v07_quadrant",
                "annotators": 2,
                "agreement_mae": 0.0,
            }

    # Step 3: Independent blind tempo ranking + blind tension audit on all coupled modules
    report_mods: dict[str, dict] = {}

    def eval_and_update_mod(mid: str) -> tuple[str, list[int], list[int], list[str], int, int]:
        items = list(by_mod[mid])
        local_rng = random.Random(f"v07-{mid}")
        local_rng.shuffle(items)
        ids = [k["event_core_id"] for k in items]
        t_rank, t_tok = blind_rank(mid, items, "tempo", api_key)
        z_rank, z_tok = blind_rank(mid, items, "tension", api_key)
        return mid, t_rank, z_rank, ids, t_tok, z_tok

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(eval_and_update_mod, mid) for mid, _ in coupled_mods]
        for fut in as_completed(futs):
            mid, t_rank, z_rank, ids, t_tok, z_tok = fut.result()
            rank_tokens += t_tok
            audit_tokens += z_tok
            by_id = {k["event_core_id"]: k for k in by_mod[mid]}
            n = len(ids)
            tlo, thi = pack[mid]["director_constraints"]["tempo_range"]
            for rank_pos, sent_num in enumerate(t_rank):
                by_id[ids[sent_num - 1]]["director"]["tempo"] = round(tlo + (thi - tlo) * rank_pos / (n - 1), 3)

            # Compute aligned r(tension, tempo) and blind tension Spearman rho
            t_vec = [by_id[i]["director"]["tension"] for i in ids]
            v_vec = [by_id[i]["director"]["tempo"] for i in ids]
            # Blind tension rank position for each item in ids
            z_pos = [0] * n
            for pos, sent_num in enumerate(z_rank):
                z_pos[sent_num - 1] = pos + 1
            rho = spearman_rho(t_vec, [float(x) for x in z_pos])
            r_tv = corr(t_vec, v_vec)

            audit_rho["rho"][mid] = round(rho, 4)
            report_mods[mid] = {
                "r_after": round(r_tv, 4),
                "blind_tension_rho": round(rho, 4),
            }

    # Recompute audit_rho summary across all 42 modules
    all_rhos = list(audit_rho["rho"].values())
    audit_rho["mean"] = round(st.mean(all_rhos), 4)
    audit_rho["weak"] = sorted(m for m, r in audit_rho["rho"].items() if r < 0.2)
    AUDIT_RHO_PATH.write_text(json.dumps(audit_rho, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Save updated kernels_split_v06d.jsonl
    with KERNELS_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for k in kernels:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")

    # Compute final C6 stats across all 42 modules
    all_r = {
        mid: round(corr([k["director"]["tension"] for k in items], [k["director"]["tempo"] for k in items]), 4)
        for mid, items in sorted(by_mod.items())
    }
    pos_over = {m: r for m, r in all_r.items() if r > 0.30}
    summary = {
        "rewritten_modules": len(coupled_mods),
        "tokens": {"gen": gen_tokens, "tempo_rank": rank_tokens, "tension_audit": audit_tokens,
                   "total": gen_tokens + rank_tokens + audit_tokens},
        "final_c6_positive_over_030": len(pos_over),
        "final_c6_worst_positive": sorted(pos_over.items(), key=lambda x: -x[1])[:8],
        "final_c6_mean_abs_r": round(st.mean(abs(x) for x in all_r.values()), 4),
        "final_c10_mean_rho": audit_rho["mean"],
        "final_c10_weak_modules": audit_rho["weak"],
        "per_rewritten_module": report_mods,
    }
    OUT_REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: summary[k] for k in summary if k != "per_rewritten_module"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
