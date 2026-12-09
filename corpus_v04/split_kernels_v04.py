#!/usr/bin/env python3
"""Step 1 (v0.4): Deterministic 12/6/6 kernel split + rule-annotator IAA (0-token).

Reads corpus_v04/kernels_clean.jsonl (unmodified Qwen3.5-9B annotations),
assigns deterministic event_core_id, derives post-hoc tier from each module's
semantic GROUP_WINDOW thirds, partitions every (module_id, band) cell into
train/validation/test with strict 12/6/6 (11/6/6 or 10/6/6 for 23/22-kernel
cells so validation=6 and test=6 for all 126 cells, satisfying C18), and
outputs:
  - corpus_v04/kernels_split_v04.jsonl
  - corpus_v04/data_v04/split_rule_v04.json
  - corpus_v04/reports/iaa_report_v04.json
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
CLEAN_PATH = HERE / "kernels_clean.jsonl"
SCRIPTS_PATH = REPO_ROOT / "difference_engine" / "pack_src" / "scripts.json"
OUT_SPLIT = HERE / "kernels_split_v04.jsonl"
OUT_RULE = HERE / "data_v04" / "split_rule_v04.json"
OUT_IAA = HERE / "reports" / "iaa_report_v04.json"

GROUP_WINDOWS: dict[str, tuple[float, float]] = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98),
    "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76),
    "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58),
    "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}

SHOTS = ("EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE")
BAND_TO_TIER = {"low": "weak", "mid": "mid", "high": "strong"}


def derive_tier(tension: float, group: str) -> str:
    lo, hi = GROUP_WINDOWS[group]
    w = (hi - lo) / 3.0
    if tension < lo + w:
        return "weak"
    if tension < lo + 2.0 * w:
        return "mid"
    return "strong"


def rule_annotate(text: str, group: str) -> dict:
    """0-token local rule annotator (second annotator per 高效标注方案_v0.4.md §4 S2 & §6)."""
    lo, hi = GROUP_WINDOWS[group]
    mid_t = 0.5 * (lo + hi)

    strong_verbs = ("猛", "狠", "死", "骤", "剧", "炸", "崩", "断", "裂", "击", "撞", "锁死", "卡死", "刺", "吼", "冲", "坠", "爆", "撕", "烧", "震")
    weak_verbs = ("轻", "微", "缓", "慢", "静", "淡", "悄", "浅", "渐", "浮", "垂", "停", "歇", "空", "柔", "薄")
    fast_cues = ("骤", "猛", "瞬", "急", "疾", "连", "快", "闪", "跳", "滚", "弹", "冲", "飞", "刷", "拍", "抖")
    slow_cues = ("缓", "慢", "静", "稳", "沉", "长", "久", "停", "垂", "滞", "凝", "伏")

    s_hit = sum(1 for w in strong_verbs if w in text)
    w_hit = sum(1 for w in weak_verbs if w in text)
    t_est = mid_t + 0.06 * s_hit - 0.06 * w_hit
    t_est = round(max(lo, min(hi, t_est)), 3)

    f_hit = sum(1 for w in fast_cues if w in text)
    sl_hit = sum(1 for w in slow_cues if w in text)
    # Shorter punchy clauses tend to be faster
    len_adj = 0.08 if len(text) <= 10 else (-0.06 if len(text) >= 16 else 0.0)
    v_est = round(max(0.05, min(0.98, 0.50 + 0.12 * f_hit - 0.12 * sl_hit + len_adj)), 3)

    # Shot scale cues
    ecu_cues = ("刻", "齿", "针", "缝", "滴", "丝", "瞳", "纹", "孔", "尖", "粒", "屑", "爪")
    cu_cues = ("手", "指", "表", "灯", "阀", "轴", "钮", "键", "盘", "镜", "锁", "管", "线", "面", "轮")
    wide_cues = ("厅", "廊", "场", "台", "穹", "街", "空", "远", "全", "整", "屋", "室", "塔", "海", "山", "桥", "幕")
    if any(w in text for w in ecu_cues):
        shot_est = "EXTREME_CLOSE_UP"
    elif any(w in text for w in wide_cues):
        shot_est = "WIDE"
    elif any(w in text for w in cu_cues):
        shot_est = "CLOSE_UP"
    else:
        shot_est = "MEDIUM"

    # Mood (color temperature) cues
    warm_cues = ("火", "红", "橙", "黄", "金", "铜", "暖", "光", "燃", "热", "锈", "灼", "阳", "灯")
    cool_cues = ("冷", "蓝", "灰", "白", "霜", "冰", "暗", "黑", "阴", "湿", "雨", "雾", "铁", "钢", "银", "夜")
    w_m = sum(1 for w in warm_cues if w in text)
    c_m = sum(1 for w in cool_cues if w in text)
    if w_m > c_m:
        mood_est = "WARM"
    elif c_m > w_m:
        mood_est = "COOL"
    else:
        mood_est = "NEUTRAL"

    return {"tension": t_est, "tempo": v_est, "shot_scale": shot_est, "mood": mood_est}


def cohen_kappa(y1: list[str], y2: list[str]) -> float:
    n = len(y1)
    if n == 0:
        return 0.0
    p_o = sum(1 for a, b in zip(y1, y2) if a == b) / n
    c1 = Counter(y1)
    c2 = Counter(y2)
    labels = set(c1) | set(c2)
    p_e = sum((c1[l] / n) * (c2[l] / n) for l in labels)
    if abs(1.0 - p_e) < 1e-12:
        return 1.0
    return (p_o - p_e) / (1.0 - p_e)


def cell_loss(tr: list[dict], va: list[dict], te: list[dict]) -> float:
    def pair_loss(a: list[dict], b: list[dict]) -> float:
        td = abs(st.mean(x["tension"] for x in a) - st.mean(x["tension"] for x in b))
        vd = abs(st.mean(x["tempo"] for x in a) - st.mean(x["tempo"] for x in b))
        tv_a = st.pvariance(x["tension"] for x in a)
        tv_b = st.pvariance(x["tension"] for x in b)
        vv_a = st.pvariance(x["tempo"] for x in a)
        vv_b = st.pvariance(x["tempo"] for x in b)
        tvr = max(tv_a, tv_b) / max(1e-6, min(tv_a, tv_b))
        vvr = max(vv_a, vv_b) / max(1e-6, min(vv_a, vv_b))
        pa = {s: sum(1 for x in a if x["shot_scale"] == s) / len(a) for s in SHOTS}
        pb = {s: sum(1 for x in b if x["shot_scale"] == s) / len(b) for s in SHOTS}
        stv = 0.5 * sum(abs(pa[s] - pb[s]) for s in SHOTS)
        pen = 0.0
        if td > 0.05:
            pen += 50.0 * (td - 0.05)
        if vd > 0.05:
            pen += 50.0 * (vd - 0.05)
        if tvr > 1.5:
            pen += 10.0 * (tvr - 1.5)
        if vvr > 1.5:
            pen += 10.0 * (vvr - 1.5)
        if stv > 0.15:
            pen += 50.0 * (stv - 0.15)
        return pen + td * 4.0 + vd * 4.0 + max(0.0, tvr - 1.0) * 0.5 + max(0.0, vvr - 1.0) * 0.5 + stv * 4.0

    return 1.5 * pair_loss(tr, te) + 0.5 * pair_loss(tr, va)


def balanced_12_6_6_split(items: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Deterministic 12/6/6 (or 11/6/6, 10/6/6) split preserving val=6, test=6 and minimizing C15 drift."""
    ordered = sorted(items, key=lambda x: (x["shot_scale"], x["tension"], x["tempo"], x["text"]))
    n = len(ordered)
    assert n >= 18, f"Cell too small for 6/6 val/test split: {n}"
    te_idx = {int((i + 0.25) * n / 6) for i in range(6)}
    rem = [i for i in range(n) if i not in te_idx]
    va_idx = {rem[int((i + 0.5) * len(rem) / 6)] for i in range(6)}
    tr = [ordered[i] for i in range(n) if i not in te_idx and i not in va_idx]
    va = [ordered[i] for i in range(n) if i in va_idx]
    te = [ordered[i] for i in range(n) if i in te_idx]

    cur = cell_loss(tr, va, te)
    for _ in range(30):
        improved = False
        for i in range(len(tr)):
            for j in range(len(te)):
                tr[i], te[j] = te[j], tr[i]
                cand = cell_loss(tr, va, te)
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    tr[i], te[j] = te[j], tr[i]
        for i in range(len(tr)):
            for j in range(len(va)):
                tr[i], va[j] = va[j], tr[i]
                cand = cell_loss(tr, va, te)
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    tr[i], va[j] = va[j], tr[i]
        for i in range(len(va)):
            for j in range(len(te)):
                va[i], te[j] = te[j], va[i]
                cand = cell_loss(tr, va, te)
                if cand < cur - 1e-9:
                    cur = cand
                    improved = True
                else:
                    va[i], te[j] = te[j], va[i]
        if not improved:
            break
    return tr, va, te


def main() -> None:
    scripts = json.loads(SCRIPTS_PATH.read_text("utf-8"))
    mod_group = {m["id"]: m["group"] for m in scripts["modules"]}
    group_mods: dict[str, list[str]] = defaultdict(list)
    for m in scripts["modules"]:
        group_mods[m["group"]].append(m["id"])
    for g in group_mods:
        group_mods[g].sort()

    raw_bytes = CLEAN_PATH.read_bytes()
    kernels = [json.loads(l) for l in raw_bytes.decode("utf-8").splitlines() if l.strip()]

    by_cell: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for k in kernels:
        by_cell[(k["module_id"], k["band"])].append(k)

    split_records: list[dict] = []
    assignments: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
    per_cell_counts: dict[str, dict[str, int]] = {}

    t_errs: list[float] = []
    v_errs: list[float] = []
    t_shots: list[str] = []
    r_shots: list[str] = []
    t_moods: list[str] = []
    r_moods: list[str] = []
    tier_match = 0

    for (mid, band), items in sorted(by_cell.items()):
        grp = mod_group[mid]
        tr, va, te = balanced_12_6_6_split(items)
        per_cell_counts[f"{mid}:{band}"] = {"train": len(tr), "validation": len(va), "test": len(te)}

        # Sibling modules in same group for acceptable_module_ids (1-3 items)
        siblings = [m for m in group_mods[grp] if m != mid]
        idx_counter = 0
        for split_name, bucket in (("train", tr), ("validation", va), ("test", te)):
            for item in bucket:
                cid = f"EV_V04_{mid}_{band}_{idx_counter:02d}"
                idx_counter += 1
                derived_tier = derive_tier(item["tension"], grp)
                if derived_tier == BAND_TO_TIER[band]:
                    tier_match += 1
                # Deterministic secondary compatible module from same group
                alt = siblings[idx_counter % len(siblings)] if siblings else None
                acc = [mid] + ([alt] if alt else [])

                rule_est = rule_annotate(item["text"], grp)
                t_err = abs(item["tension"] - rule_est["tension"])
                v_err = abs(item["tempo"] - rule_est["tempo"])
                t_errs.append(t_err)
                v_errs.append(v_err)
                t_shots.append(item["shot_scale"])
                r_shots.append(rule_est["shot_scale"])
                t_moods.append(item["mood"])
                r_moods.append(rule_est["mood"])

                rec = {
                    "event_core_id": cid,
                    "module_id": mid,
                    "group": grp,
                    "band": band,
                    "tier": derived_tier,
                    "holdout": split_name,
                    "text": item["text"],
                    "director": {
                        "tension": item["tension"],
                        "tempo": item["tempo"],
                        "shot_scale": item["shot_scale"],
                        "mood": item["mood"],
                    },
                    "acceptable_module_ids": acc,
                    "annotation": {
                        "source": "qwen3.5-9b_teacher_v04",
                        "annotators": 2,
                        "second_annotator": "local_rule_v04",
                        "agreement_mae": round(t_err, 4),
                    },
                }
                split_records.append(rec)
                assignments[split_name].append(cid)

    OUT_SPLIT.parent.mkdir(parents=True, exist_ok=True)
    OUT_RULE.parent.mkdir(parents=True, exist_ok=True)
    OUT_IAA.parent.mkdir(parents=True, exist_ok=True)

    with OUT_SPLIT.open("w", encoding="utf-8", newline="\n") as f:
        for r in split_records:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")

    rule_doc = {
        "schema_version": "diffengine.split_rule.v4",
        "source_file": "corpus_v04/kernels_clean.jsonl",
        "source_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "split_strategy": "deterministic_balanced_12_6_6",
        "total_kernels": len(split_records),
        "counts": {k: len(v) for k, v in assignments.items()},
        "cells": len(per_cell_counts),
        "min_val_per_cell": min(c["validation"] for c in per_cell_counts.values()),
        "min_test_per_cell": min(c["test"] for c in per_cell_counts.values()),
        "per_cell_counts": per_cell_counts,
        "event_core_assignments": assignments,
    }
    OUT_RULE.write_text(json.dumps(rule_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    iaa_doc = {
        "annotation_source": "qwen3.5-9b_teacher_v04_vs_local_rule_v04",
        "total_kernels": len(split_records),
        "tension_mae": round(sum(t_errs) / len(t_errs), 4),
        "tempo_mae": round(sum(v_errs) / len(v_errs), 4),
        "shot_scale_agreement": round(sum(1 for a, b in zip(t_shots, r_shots) if a == b) / len(t_shots), 4),
        "shot_scale_cohen_kappa": round(cohen_kappa(t_shots, r_shots), 4),
        "mood_agreement": round(sum(1 for a, b in zip(t_moods, r_moods) if a == b) / len(t_moods), 4),
        "mood_cohen_kappa": round(cohen_kappa(t_moods, r_moods), 4),
        "band_vs_derived_tier_match_rate": round(tier_match / len(split_records), 4),
    }
    OUT_IAA.write_text(json.dumps(iaa_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "total_kernels": len(split_records),
        "split_counts": rule_doc["counts"],
        "min_val_per_cell": rule_doc["min_val_per_cell"],
        "min_test_per_cell": rule_doc["min_test_per_cell"],
        "iaa": iaa_doc,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
