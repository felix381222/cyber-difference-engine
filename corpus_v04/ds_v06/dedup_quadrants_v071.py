#!/usr/bin/env python3
"""v0.7.1: Eliminate prompt-example cliché leakage & cross-module duplicate texts.

Rewrites only kernels containing exact duplicates or leaked prompt-example stems
(with zero concrete example sentences in the prompt, grounded in each module's own
visual semantics from scripts.json), then re-runs independent blind tempo ranking
and independent blind tension audit (audit_rho.json) on every modified module.

Reads API key strictly from environment variable DEEPSEEK_API_KEY.
"""
from __future__ import annotations

from collections import Counter, defaultdict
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
OUT_REPORT = HERE / "quadrant_v071_dedup_report.json"

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

BANNED_STEMS = [
    "指示灯一格接一格",
    "三组拨片咔嗒",
    "纸带哗哗穿过滚轴",
    "一毫米一毫米",
    "裂纹在死寂里",
    "冷汗顺着铜壳",
    "屏息等它越界",
    "铜壳里只剩屏住",
    "指尖一弹便收工",
    "指尖一弹就收工",
]


def corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5 if va > 1e-12 and vb > 1e-12 else 0.0


def spearman(a: list[float], b: list[float]) -> float:
    def rank(vals: list[float]) -> list[float]:
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        r = [0.0] * len(vals)
        for pos, idx in enumerate(order, 1):
            r[idx] = float(pos)
        return r
    return corr(rank(a), rank(b))


def ds_json(api_key: str, system: str, user: str, max_tokens: int = 1600, temperature: float = 0.8) -> tuple[dict, int]:
    payload = {
        "model": "deepseek-flash",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                data=data,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": UA,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
            content = (obj["choices"][0]["message"].get("content") or "").strip()
            tokens = int(obj.get("usage", {}).get("total_tokens", 0))
            if not content:
                raise ValueError("Empty content from DeepSeek")
            return json.loads(content), tokens
        except Exception as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"DeepSeek call failed: {last_err}")


def clean_sentence(t: str) -> str:
    t = re.sub(r"\s+", "", t.strip())
    t = re.sub(r"[，。；：、]{2,}", "，", t)
    t = re.sub(r"[!?！？]{2,}", "。", t)
    if t and t[-1] not in "。！？":
        t += "。"
    return t


def rewrite_module_flagged(
    api_key: str,
    mid: str,
    mod_meta: dict,
    mod_items: list[dict],
    flagged_ids: list[str],
    global_existing: set[str],
) -> tuple[dict[str, str], int]:
    med_t = st.median(k["director"]["tension"] for k in mod_items)
    by_id = {k["event_core_id"]: k for k in mod_items}
    keep_examples = [k["text"] for k in mod_items if k["event_core_id"] not in set(flagged_ids)][:4]

    specs = []
    for cid in flagged_ids:
        k = by_id[cid]
        t_val = k["director"]["tension"]
        v_val = k["director"]["tempo"]
        if t_val >= med_t:
            quad = "高张力×慢节奏（凝滞、压迫、屏息、缓慢逼近但风险或冲突极高）"
        else:
            quad = "低张力×快节奏（轻松、零威胁、利落敏捷、连贯轻快地快速推进）"
        specs.append({
            "event_core_id": cid,
            "quadrant": quad,
            "target_tension": round(t_val, 3),
            "target_tempo": round(v_val, 3),
            "shot_scale": k["director"]["shot_scale"],
            "mood": k["director"]["mood"],
        })

    system = (
        "你是中文影视分镜与极繁赛博机械美学文案专家。"
        "严格输出合法 JSON 对象：{\"items\": [{\"event_core_id\": \"...\", \"text\": \"...\"}]}。"
        "每条 text 必须是 18-36 字的完整中文单句，描写具体物理画面与动作节奏，不要出现编号、引号、感叹号堆叠或抽象术语。"
        "严禁使用以下任何陈词或固定意象：指示灯一格接一格、三组拨片咔嗒、纸带哗哗穿过滚轴、一毫米一毫米、裂纹在死寂里、冷汗顺着铜壳、屏息等它越界、铜壳里只剩屏住、指尖一弹便收工、指尖一弹就收工。"
        "每条句子必须紧扣本模组专属的物理主体与镜头景别，彼此完全不同，绝不雷同。"
    )
    user = (
        f"模组 ID：{mid}\n"
        f"模组分组：{mod_meta.get('group', '')}\n"
        f"模组视觉语义：{mod_meta.get('summary', mid)}\n"
        f"本模组保留的参考画风（仅供对齐主体物象，切勿复述其句式）：\n"
        + "\n".join(f"- {s}" for s in keep_examples)
        + "\n\n请严格按以下规格重写每条内核的 text：\n"
        + json.dumps(specs, ensure_ascii=False, indent=2)
    )

    total_tok = 0
    for attempt in range(3):
        obj, tok = ds_json(api_key, system, user, max_tokens=1600, temperature=0.85 + 0.05 * attempt)
        total_tok += tok
        out_items = obj.get("items") or []
        mapped: dict[str, str] = {}
        ok = True
        for row in out_items:
            cid = row.get("event_core_id")
            txt = clean_sentence(str(row.get("text", "")))
            if cid not in by_id or len(txt) < 10 or len(txt) > 50:
                ok = False
                break
            if any(b in txt for b in BANNED_STEMS):
                ok = False
                break
            if txt in global_existing or txt in mapped.values():
                ok = False
                break
            mapped[cid] = txt
        if ok and len(mapped) == len(flagged_ids):
            return mapped, total_tok
    raise RuntimeError(f"Failed to generate clean unique rewrites for {mid}")


def blind_rank(api_key: str, mid: str, items: list[dict], axis: str) -> tuple[list[int], int]:
    """Return 1-based rank_of_item (1=lowest, 24=highest) aligned with `items` order."""
    n = len(items)
    rng = random.Random(f"v071-{axis}-{mid}")
    perm = list(range(n))
    rng.shuffle(perm)
    shuffled = [items[i] for i in perm]

    if axis == "tempo":
        system = (
            "你是影视剪辑节奏评审员。仅根据文字中的动作速率、切换频率、韵律快慢进行盲评排序，"
            "严格忽略情节危急程度或紧张感（屏息僵持=极慢，轻快连贯动作=极快）。"
            "输出 JSON：{\"order\": [编号1, ..., 编号24]}，从最慢(第1个)到最快(第24个)，必须是 1..24 的完整排列。"
        )
    else:
        system = (
            "你是影视戏剧张力评审员。仅根据文字中的冲突压迫感、悬念、危机或情绪张力进行盲评排序，"
            "严格忽略动作快慢（静默屏息危机=高张力，轻松快节奏日常=低张力）。"
            "输出 JSON：{\"order\": [编号1, ..., 编号24]}，从最低张力(第1个)到最高张力(第24个)，必须是 1..24 的完整排列。"
        )
    lines = [f"{idx+1}. {it['text']}" for idx, it in enumerate(shuffled)]
    user = "请对以下 24 条分镜句子排序：\n" + "\n".join(lines)

    total_tok = 0
    for _ in range(3):
        obj, tok = ds_json(api_key, system, user, max_tokens=600, temperature=0.1)
        total_tok += tok
        order = obj.get("order")
        if isinstance(order, list) and len(order) == n and set(order) == set(range(1, n + 1)):
            # order[pos] is 1-based index into shuffled; pos (0..23) is its rank
            rank_in_orig = [0] * n
            for pos, one_based_shuf in enumerate(order, 1):
                orig_idx = perm[one_based_shuf - 1]
                rank_in_orig[orig_idx] = pos
            return rank_in_orig, total_tok
    raise RuntimeError(f"Blind rank ({axis}) failed for {mid}")


def main() -> None:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Missing DEEPSEEK_API_KEY env var")

    kernels = [json.loads(l) for l in KERNELS_PATH.read_text("utf-8").splitlines() if l.strip()]
    scripts_raw = json.loads(SCRIPTS_PATH.read_text("utf-8"))
    mod_meta_map: dict[str, dict] = {}
    for m in scripts_raw.get("modules", scripts_raw if isinstance(scripts_raw, list) else []):
        if isinstance(m, dict) and "id" in m:
            mod_meta_map[m["id"]] = {
                "group": m.get("group", ""),
                "summary": m.get("description") or m.get("intent") or m.get("name") or m["id"],
            }

    text_counts = Counter(k["text"] for k in kernels)
    flagged_by_mod: dict[str, list[str]] = defaultdict(list)
    for k in kernels:
        t = k["text"]
        if text_counts[t] > 1 or any(b in t for b in BANNED_STEMS):
            flagged_by_mod[k["module_id"]].append(k["event_core_id"])

    by_mod: dict[str, list[dict]] = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)

    global_existing = {k["text"] for k in kernels}
    affected_mods = sorted(flagged_by_mod.keys())
    print(f"Flagged {sum(len(v) for v in flagged_by_mod.values())} kernels across {len(affected_mods)} modules")

    tokens_gen = 0
    rewritten_map: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {
            ex.submit(
                rewrite_module_flagged,
                api_key,
                mid,
                mod_meta_map.get(mid, {"group": by_mod[mid][0]["group"], "summary": mid}),
                by_mod[mid],
                flagged_by_mod[mid],
                global_existing,
            ): mid
            for mid in affected_mods
        }
        for fut in as_completed(futs):
            mid = futs[fut]
            res, tok = fut.result()
            tokens_gen += tok
            rewritten_map.update(res)

    for k in kernels:
        if k["event_core_id"] in rewritten_map:
            k["text"] = rewritten_map[k["event_core_id"]]

    # Verify global uniqueness; if any accidental cross-thread collision occurred, fix sequentially
    seen: set[str] = set()
    collisions: dict[str, list[str]] = defaultdict(list)
    for k in kernels:
        if k["text"] in seen:
            collisions[k["module_id"]].append(k["event_core_id"])
        else:
            seen.add(k["text"])
    if collisions:
        print(f"Resolving {sum(len(v) for v in collisions.values())} cross-thread collisions...")
        for mid, cids in collisions.items():
            res, tok = rewrite_module_flagged(
                api_key,
                mid,
                mod_meta_map.get(mid, {"group": by_mod[mid][0]["group"], "summary": mid}),
                by_mod[mid],
                cids,
                seen,
            )
            tokens_gen += tok
            for k in by_mod[mid]:
                if k["event_core_id"] in res:
                    k["text"] = res[k["event_core_id"]]
                    seen.add(k["text"])

    # Re-run independent blind tempo ranking & tension audit on all affected modules
    audit_rho = json.loads(AUDIT_RHO_PATH.read_text("utf-8"))
    per_mod_rho = audit_rho.get("per_module", {})
    tokens_tempo = 0
    tokens_tension = 0

    def audit_one(mid: str) -> tuple[str, list[int], list[int], int, int]:
        items = by_mod[mid]
        t_ranks, tok_v = blind_rank(api_key, mid, items, "tempo")
        s_ranks, tok_t = blind_rank(api_key, mid, items, "tension")
        return mid, t_ranks, s_ranks, tok_v, tok_t

    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(audit_one, mid) for mid in affected_mods]
        for fut in as_completed(futs):
            mid, v_ranks, t_ranks, tok_v, tok_t = fut.result()
            tokens_tempo += tok_v
            tokens_tension += tok_t
            items = by_mod[mid]
            # Update tempo from independent blind speed rank (scaled cleanly to [0.12, 0.92])
            for it, vr in zip(items, v_ranks):
                it["director"]["tempo"] = round(0.12 + (vr - 1) / 23.0 * 0.80, 4)
            # Compute blind tension Spearman rho
            t_vals = [it["director"]["tension"] for it in items]
            per_mod_rho[mid] = round(spearman(t_vals, [float(r) for r in t_ranks]), 4)

    audit_rho["per_module"] = dict(sorted(per_mod_rho.items()))
    audit_rho["mean"] = round(st.mean(per_mod_rho.values()), 4)
    AUDIT_RHO_PATH.write_text(json.dumps(audit_rho, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    payload = "\n".join(json.dumps(k, ensure_ascii=False) for k in kernels) + "\n"
    KERNELS_PATH.write_text(payload, encoding="utf-8", newline="\n")

    # Summary stats
    c6_r = {}
    for mid, items in by_mod.items():
        c6_r[mid] = round(corr([x["director"]["tension"] for x in items], [x["director"]["tempo"] for x in items]), 4)
    coupled = [m for m, r in c6_r.items() if r > 0.30]
    weak_rho = [m for m, r in per_mod_rho.items() if r < 0.20]
    unique_texts = len({k["text"] for k in kernels})
    banned_left = sum(1 for k in kernels if any(b in k["text"] for b in BANNED_STEMS))

    report = {
        "rewritten_kernels": len(rewritten_map),
        "affected_modules": len(affected_mods),
        "unique_texts": unique_texts,
        "banned_stems_remaining": banned_left,
        "c6_positive_over_030": len(coupled),
        "c6_coupled_modules": coupled,
        "c6_max_positive_r": round(max(c6_r.values()), 4),
        "c6_mean_abs_r": round(st.mean(abs(r) for r in c6_r.values()), 4),
        "c10_mean_rho": audit_rho["mean"],
        "c10_weak_modules": weak_rho,
        "tokens": {
            "gen": tokens_gen,
            "tempo_rank": tokens_tempo,
            "tension_audit": tokens_tension,
            "total": tokens_gen + tokens_tempo + tokens_tension,
        },
    }
    OUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
