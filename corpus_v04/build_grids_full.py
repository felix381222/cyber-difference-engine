"""Build the full v0.4 annotation grids: 42 modules x 3 window-bands x 24 kernels = 126 tasks."""
import json
from pathlib import Path

PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04")
OUT.mkdir(parents=True, exist_ok=True)

# v0.4 semantic windows by group (width 0.36). v0.3's universal [0.15,1.00] is what made
# "applicability domain" meaningless; these restore a real operating point per shot family.
GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98),
    "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76),
    "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58),
    "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}
BANDS = (("low", 1 / 3), ("mid", 2 / 3), ("high", 1.0))

SYSTEM = "你是中文微小说写手兼电影分镜标注员。只输出合法 JSON，不解释，不使用代码块，不用省略号代替条目。"

TEMPLATE = """模组语义：{anchor}
本批张力只允许在 [{blo:.2f}, {bhi:.2f}] 内取值（0=完全松弛，1=濒临崩断）；任何一条越界，整批作废。
速度只允许在 [{tlo:.2f}, {thi:.2f}] 内取值（0=几乎静止，1=极快）。
景别取值：EXTREME_CLOSE_UP | CLOSE_UP | MEDIUM | WIDE
色温取值：WARM | COOL | NEUTRAL

写 24 条互不重复的中文单句，每条 14–30 字、以。！？结尾，都是这个模组能拍的一个“节拍”。
数量必须**恰好 24 条**：不能省略、不能用“……”代替、不能重复；条与条之间要靠动作、物件、后果拉开差别。

写作要求：
1. 本批 24 条处在同一强度带内，差别只能来自“动作在哪一步、后果落到什么物件、谁还在控制”；
   不要用固定的开头词、结尾词或口头禅，不要在一条里堆副词。
2. 24 条至少 12 个不同物件（齿轮、指针、闸门、游标、缆线、穿孔带、膜片、铰链、棘爪、刻度盘……），每 4 条换一个。
3. 不写人名、地名、品牌、否定句、问句、引号、括号、破折号。
4. tempo 独立于张力：慢不等于弱，快不等于强；每条按动作密度与句子长短单独判断。

输出格式（只输出这一个 JSON，items 恰好 24 个元素）：
{{"items":[{{"text":"…","tension":0.00,"tempo":0.00,"shot_scale":"…","mood":"…","cue":"≤4字"}}]}}"""


def main() -> None:
    mods = json.loads(PACK.read_text("utf-8"))["modules"]
    rows = []
    for m in mods:
        group = m["group"]
        lo, hi = GROUP_WINDOWS[group]
        tlo, thi = m["director_constraints"]["tempo_range"]
        for band, frac_hi in BANDS:
            prev = {1 / 3: 0.0, 2 / 3: 1 / 3, 1.0: 2 / 3}[frac_hi]
            blo = lo + (hi - lo) * prev
            bhi = lo + (hi - lo) * frac_hi
            user = TEMPLATE.format(anchor=m["semantic_anchor"], blo=blo, bhi=bhi,
                                   tlo=tlo, thi=thi)
            rows.append({"id": f"{m['id']}#{band}", "system": SYSTEM, "user": user,
                         "meta": {"module_id": m["id"], "group": group, "band": band,
                                  "window": [lo, hi], "band_range": [round(blo, 4), round(bhi, 4)]}})
    out = OUT / "grids_full.jsonl"
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(rows), "modules": len(mods), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
