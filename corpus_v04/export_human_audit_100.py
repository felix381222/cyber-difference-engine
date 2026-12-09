#!/usr/bin/env python3
"""Step 3c (v0.4): Export a deterministic, stratified 100-sample human inspection batch.

Stratified across all 7 module groups, 3 tiers (weak/mid/strong), 4 styles, and 3 splits
(train/validation/test) with zero duplicate event_core_id. Leaves all human verdict columns
blank for genuine human review.

Outputs:
  - corpus_v04/reports/human_audit_100.jsonl
  - corpus_v04/reports/human_audit_100.csv
  - corpus_v04/reports/human_audit_100.md
"""
from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import random
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data_v04"
SPLIT_KERNELS = HERE / ("ds_v06/kernels_split_v06d.jsonl" if (HERE / "ds_v06/kernels_split_v06d.jsonl").exists() else "kernels_split_v04.jsonl")
OUT_JSONL = HERE / "reports" / "human_audit_100.jsonl"
OUT_CSV = HERE / "reports" / "human_audit_100.csv"
OUT_MD = HERE / "reports" / "human_audit_100.md"

SEED = 20261209
GROUPS = (
    "HIGH_IMPACT_STRIKE",
    "SUSPENSE_HOLD",
    "DISCOVERY_REVEAL",
    "CONTINUOUS_FLOW",
    "TECHNICAL_EXPLAIN",
    "LIVELY_PULSE",
    "WIDE_BREATHER",
)
STYLES = ("narrative", "poetry", "popular_science", "cyber_monologue")
TIERS = ("weak", "mid", "strong")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def main() -> None:
    kernels = {k["event_core_id"]: k for k in load_jsonl(SPLIT_KERNELS)}

    # Collect candidate beats with doc metadata
    pool = []
    for split in ("train", "validation", "test"):
        for doc in load_jsonl(DATA_DIR / f"{split}.jsonl"):
            for b in doc["beats"]:
                cid = b["provenance"]["event_core_id"]
                k = kernels[cid]
                pool.append({
                    "split": split,
                    "style": doc["style"],
                    "doc_id": doc["id"],
                    "beat_index": b["index"],
                    "event_core_id": cid,
                    "group": k["group"],
                    "module_id": k["module_id"],
                    "tier": b["tier"],
                    "tension": b["director"]["tension"],
                    "tempo": b["director"]["tempo"],
                    "shot_scale": b["director"]["shot_scale"],
                    "mood": b["director"]["mood"],
                    "kernel_text": k["text"],
                    "beat_text": b["text"],
                })

    rng = random.Random(SEED)
    rng.shuffle(pool)

    # Target quotas: 100 total
    # splits: train 40, validation 30, test 30
    # styles: 25 each
    # tiers: weak 33, mid 34, strong 33
    # groups: 14*5 + 15*2 = 100
    target_split = {"train": 40, "validation": 30, "test": 30}
    target_style = {s: 25 for s in STYLES}
    target_tier = {"weak": 33, "mid": 34, "strong": 33}
    target_group = {g: (15 if i < 2 else 14) for i, g in enumerate(GROUPS)}

    rem_split = dict(target_split)
    rem_style = dict(target_style)
    rem_tier = dict(target_tier)
    rem_group = dict(target_group)

    selected: list[dict] = []
    used_cores: set[str] = set()

    # Pass 1: strict simultaneous quota match
    for item in pool:
        if len(selected) == 100:
            break
        if item["event_core_id"] in used_cores:
            continue
        if (
            rem_split[item["split"]] > 0
            and rem_style[item["style"]] > 0
            and rem_tier[item["tier"]] > 0
            and rem_group[item["group"]] > 0
        ):
            selected.append(item)
            used_cores.add(item["event_core_id"])
            rem_split[item["split"]] -= 1
            rem_style[item["style"]] -= 1
            rem_tier[item["tier"]] -= 1
            rem_group[item["group"]] -= 1

    # Pass 2 (fallback if any residual < 100)
    if len(selected) < 100:
        for item in pool:
            if len(selected) == 100:
                break
            if item["event_core_id"] in used_cores:
                continue
            if rem_group[item["group"]] > 0 or sum(rem_group.values()) == 0:
                selected.append(item)
                used_cores.add(item["event_core_id"])
                rem_group[item["group"]] = max(0, rem_group[item["group"]] - 1)

    assert len(selected) == 100, f"Expected 100 samples, got {len(selected)}"

    # Sort neatly by group, tier, tension for easy human comparative tension-order audit
    tier_ord = {"weak": 0, "mid": 1, "strong": 2}
    selected.sort(key=lambda x: (GROUPS.index(x["group"]), tier_ord[x["tier"]], x["tension"], x["event_core_id"]))

    rows = []
    for idx, item in enumerate(selected, 1):
        row = {
            "audit_id": f"AUD_{idx:03d}",
            **item,
            "human_tension_ok": "",
            "human_tempo_ok": "",
            "human_shot_ok": "",
            "human_mood_ok": "",
            "human_fluency_ok": "",
            "human_pass": "",
            "human_notes": "",
        }
        rows.append(row)

    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    fieldnames = list(rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # Markdown review sheet
    lines = [
        "# v0.4 人工抽检表（100 条分层样本）",
        "",
        "> 抽样口径：按 7 模组分组 × 3 档位（weak/mid/strong）× 4 文风 × 3 切分集（train/validation/test）分层抽样，100 条内核零重复。按「分组 → 档位 → 张力升序」排列，便于直接核对同组内张力排序是否合理。",
        "> 验收标准（`高效标注方案_v0.4.md` §9 里程碑 D）：人工抽检合格率 ≥ 90%。",
        "",
        "## 分布统计",
        "",
        f"- 切分集：{dict(sorted(Counter(r['split'] for r in rows).items()))}",
        f"- 文风：{dict(sorted(Counter(r['style'] for r in rows).items()))}",
        f"- 档位：{dict(sorted(Counter(r['tier'] for r in rows).items()))}",
        f"- 分组：{dict(sorted(Counter(r['group'] for r in rows).items()))}",
        "",
        "## 抽检明细（请在 `human_audit_100.csv` 中填写人工结论列）",
        "",
        "| 编号 | 集 | 文风 | 分组 / 模组 | 档 | T | V | 景别 | 色温 | 重组后节拍文本 | 人工判定 |",
        "| --- | --- | --- | --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    for r in rows:
        txt = r["beat_text"].replace("|", "\\|")
        lines.append(
            f"| {r['audit_id']} | {r['split'][:3]} | {r['style'][:4]} | `{r['module_id']}` | {r['tier']} | "
            f"{r['tension']:.2f} | {r['tempo']:.2f} | {r['shot_scale']} | {r['mood']} | {txt} | [ ] |"
        )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "total_samples": len(rows),
        "unique_cores": len({r["event_core_id"] for r in rows}),
        "by_split": dict(sorted(Counter(r["split"] for r in rows).items())),
        "by_style": dict(sorted(Counter(r["style"] for r in rows).items())),
        "by_tier": dict(sorted(Counter(r["tier"] for r in rows).items())),
        "by_group": dict(sorted(Counter(r["group"] for r in rows).items())),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
