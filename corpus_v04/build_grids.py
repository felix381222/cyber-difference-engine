"""Build S0 calibration grids for v0.4 corpus annotation (one task = one module, 24 kernels)."""
import json
from pathlib import Path

PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04")
OUT.mkdir(parents=True, exist_ok=True)

# v0.4 provisional semantic windows (width 0.36), to be written into the pack after S0.
WINDOWS = {
    "MOD_GEAR_LOCK_SNAP": (0.62, 0.98),   # HIGH_IMPACT_STRIKE
    "MOD_QUIET_DRIFT": (0.06, 0.42),      # WIDE_BREATHER
}

SYSTEM = "你是中文微小说写手兼电影分镜标注员。只输出合法 JSON，不解释，不使用代码块，不用省略号代替条目。"

TEMPLATE = """模组语义：{anchor}
张力只允许在 [{lo:.2f}, {hi:.2f}] 内取值（0=完全松弛，1=濒临崩断）；任何一条超出这个范围，整批作废。
区间分段：下段 {l1:.2f}–{l2:.2f}，中段 {l2:.2f}–{l3:.2f}，上段 {l3:.2f}–{hi:.2f}。
速度只允许在 [{tlo:.2f}, {thi:.2f}] 内取值（0=几乎静止，1=极快）。
景别取值：EXTREME_CLOSE_UP | CLOSE_UP | MEDIUM | WIDE
色温取值：WARM | COOL | NEUTRAL

写 24 条互不重复的中文单句，每条 12–34 字、以。！？结尾，都是这个模组能拍的一个“节拍”。
数量必须**恰好 24 条**：不能省略、不能用“……”代替、不能重复同一条；下段 8 条、中段 8 条、上段 8 条。

写作要求：
1. 强弱只能靠“动作完成度 / 后果 / 可控性”体现；不要用固定的开头词、结尾词或口头禅标记强弱，不要在一条里堆副词。
2. 24 条至少 12 个不同物件（齿轮、指针、闸门、游标、缆线、穿孔带、膜片、铰链、棘爪、刻度盘……），每 4 条换一个。
3. 不写人名、地名、品牌、否定句、问句、引号、括号、破折号。
4. tempo 独立于张力：紧张也可以很慢（屏息），松弛也可以很快（轻快）；每条按动作密度与句子长短单独判断。

输出格式（只输出这一个 JSON，items 恰好 24 个元素）：
{{"items":[{{"text":"…","tension":0.00,"tempo":0.00,"shot_scale":"…","mood":"…","cue":"≤4字"}}]}}"""


def main() -> None:
    mods = {m["id"]: m for m in json.loads(PACK.read_text("utf-8"))["modules"]}
    rows = []
    for mid, (lo, hi) in WINDOWS.items():
        m = mods[mid]
        tlo, thi = m["director_constraints"]["tempo_range"]
        w = (hi - lo) / 3
        l1, l2, l3 = lo, lo + w, lo + 2 * w
        user = TEMPLATE.format(anchor=m["semantic_anchor"], lo=lo, hi=hi,
                               l1=l1, l2=l2, l3=l3, tlo=tlo, thi=thi)
        rows.append({"id": mid, "system": SYSTEM, "user": user})
    out = OUT / "grids_s0.jsonl"
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(rows), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
