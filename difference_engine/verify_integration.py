"""Read-only QA: check that the delivered split files agree with the built pack."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import unicodedata
from zipfile import ZipFile


def check(pack: Path, data_dir: Path) -> dict:
    with ZipFile(pack) as archive:
        modules = {
            row["id"]: row["director_constraints"]
            for row in json.loads(archive.read("scripts.json"))["modules"]
        }
        if "embeddings.f16" in archive.namelist():
            raise ValueError("The rule-only pack unexpectedly contains embeddings")
    stats = {}
    seen_ids: set[str] = set()
    seen_texts: set[str] = set()
    split_groups: dict[str, dict[str, set[str]]] = {}
    coverage = Counter()
    all_tensions: list[float] = []
    all_tempos: list[float] = []
    expected = {"train": 8000, "validation": 1000, "test": 1000}
    for split, size in expected.items():
        style_count = Counter()
        module_count = Counter()
        provenance = {"scene_id": set(), "structure_id": set(), "frame_ids": set()}
        source_file = data_dir / (split + ".jsonl")
        with source_file.open(encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                row = json.loads(line)
                def must(ok: bool, message: str) -> None:
                    if not ok:
                        raise ValueError(f"{source_file.name}:{line_no}: {message}")

                row_id = row["id"]
                raw = row["text"]
                fingerprint = "".join(unicodedata.normalize("NFKC", raw).casefold().split())
                must(row["split"] == split, "wrong split column")
                must(row_id not in seen_ids, "duplicate ID")
                must(fingerprint not in seen_texts, "duplicate normalized text")
                seen_ids.add(row_id)
                seen_texts.add(fingerprint)
                p = row["provenance"]
                provenance["scene_id"].add(p["scene_id"])
                provenance["structure_id"].add(p["structure_id"])
                provenance["frame_ids"].update(p["frame_ids"])
                style_count[row["style"]] += 1
                offset = 0
                for beat in row["beats"]:
                    start, end = beat["start"], beat["end"]
                    must(offset <= start < end <= len(raw), "overlapping/invalid beat range")
                    must(not raw[offset:start].strip(), "unlabelled characters between beats")
                    offset = end
                    must(raw[start:end] == beat["text"], "beat text/offset mismatch")
                    must(beat["start_utf16"] == len(raw[:start].encode("utf-16-le")) // 2,
                         "incorrect UTF-16 start")
                    must(beat["end_utf16"] == len(raw[:end].encode("utf-16-le")) // 2,
                         "incorrect UTF-16 end")
                    must(2 <= beat["duration_s"] <= 6, "duration outside 2–6 seconds")
                    module_id = beat["recommended_module_id"]
                    must(module_id in modules, f"unknown module: {module_id}")
                    control = beat["director"]
                    lengths = modules[module_id]
                    for key in ("tension", "tempo"):
                        value = control[key]
                        lo, hi = lengths[key + "_range"]
                        must(type(value) in (int, float) and math.isfinite(value)
                             and lo - 1e-9 <= value <= hi + 1e-9,
                             f"{key} outside {module_id} range")
                    must(beat["director"]["shot_scale"] == lengths["shot_scale"],
                         "shot scale does not match recommended module")
                    all_tensions.append(control["tension"])
                    all_tempos.append(control["tempo"])
                    module_count[module_id] += 1
                must(offset > 0 and not raw[offset:].strip(), "missing tail or no beats")
        if sum(style_count.values()) != size or len(style_count) != 4:
            raise ValueError(f"{split} has unexpected document counts: {style_count}")
        stats[split] = {
            "documents": sum(style_count.values()),
            "beats": sum(module_count.values()),
            "styles": dict(sorted(style_count.items())),
            "modules_observed": len(module_count),
        }
        coverage.update(module_count)
        split_groups[split] = provenance
    for index, a in enumerate(expected):
        for b in list(expected)[index + 1:]:
            for key in split_groups[a]:
                overlap = split_groups[a][key] & split_groups[b][key]
                if overlap:
                    raise ValueError(f"{a}/{b} provenance overlap in {key}: {sorted(overlap)[:5]}")

    n = len(all_tensions)
    mt, mv = sum(all_tensions) / n, sum(all_tempos) / n
    cov = sum((t - mt) * (v - mv) for t, v in zip(all_tensions, all_tempos))
    corr = cov / math.sqrt(sum((t - mt) ** 2 for t in all_tensions) * sum((v - mv) ** 2 for v in all_tempos))
    quadrants = {
        "high_tension_low_tempo": sum(1 for t, v in zip(all_tensions, all_tempos) if t >= 0.65 and v <= 0.45),
        "low_tension_high_tempo": sum(1 for t, v in zip(all_tensions, all_tempos) if t <= 0.45 and v >= 0.65),
        "high_tension_high_tempo": sum(1 for t, v in zip(all_tensions, all_tempos) if t >= 0.65 and v >= 0.65),
        "low_tension_low_tempo": sum(1 for t, v in zip(all_tensions, all_tempos) if t <= 0.45 and v <= 0.45),
    }

    return {
        "splits": stats,
        "beat_count": sum(coverage.values()),
        "tension_tempo_pearson_r": round(corr, 4),
        "quadrant_beat_counts": quadrants,
        "modules_in_pack": len(modules),
        "modules_observed": len(coverage),
        "unobserved_module_ids": sorted(modules.keys() - coverage.keys()),
        "module_beat_counts": dict(sorted(coverage.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("data_dir", type=Path, nargs="?", default=Path("data"))
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.pack, args.data_dir), ensure_ascii=False, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"integration check: {exc}\n")


if __name__ == "__main__":
    main()
