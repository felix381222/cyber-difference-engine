"""Build re-annotation tasks for grids that came up short, with the mood definition fixed.

The model kept writing emotional words into `mood` (混乱 / 断裂 / PUNCHY …) instead of the
required colour temperature. This prompt pins mood to WARM/COOL/NEUTRAL with examples.
"""
import json
from pathlib import Path

DIR = Path(r"D:\Spectaculum\Baroque\corpus_v04")
GRIDS = DIR / "grids_full.jsonl"
REPORT = DIR / "assembly_report.json"
OUT = DIR / "grids_fix.jsonl"

SYSTEM = "你是中文微小说写手兼电影分镜标注员。只输出合法 JSON，不解释，不使用代码块，不用省略号代替条目。"

TEMPLATE = """模组语义：{anchor}
本批张力只允许在 [{blo:.2f}, {bhi:.2f}] 内取值（0=完全松弛，1=濒临崩断）；任何一条越界，整批作废。
速度只允许在 [{tlo:.2f}, {thi:.2f}] 内取值（0=几乎静止，1=极快）。

景别只能取这四个值之一：EXTREME_CLOSE_UP / CLOSE_UP / MEDIUM / WIDE
色温（mood）只能取这三个值之一，它表示**光线颜色**，不是情绪：
  WARM = 暖光（黄铜、火光、夕照、红灯）
  COOL = 冷光（雨夜、青蓝、金属冷反光）
  NEUTRAL = 日光或没有明显色偏

写 24 条互不重复的中文单句，每条 14–30 字、以。！？结尾，都是这个模组能拍的一个“节拍”。
数量必须**恰好 24 条**：不能省略、不能用“……”代替、不能重复；条与条之间要靠动作、物件、后果拉开差别。

写作要求：
1. 本批 24 条处在同一强度带内，差别来自“动作在哪一步、后果落到什么物件、谁还在控制”；不要用固定开头词、结尾词或口头禅，不要在一条里堆副词。
2. 24 条至少 12 个不同物件（齿轮、指针、闸门、游标、缆线、穿孔带、膜片、铰链、棘爪、刻度盘……），每 4 条换一个。
3. 不写人名、地名、品牌、否定句、问句、引号、括号、破折号。
4. tempo 独立于张力：慢不等于弱，快不等于强；按动作密度与句子长短单独判断。

输出格式（只输出这一个 JSON，items 恰好 24 个元素）：
{{"items":[{{"text":"…","tension":0.00,"tempo":0.00,"shot_scale":"…","mood":"…","cue":"≤4字"}}]}}"""


def main() -> None:
    rep = json.loads(REPORT.read_text("utf-8"))
    short = set(rep.get("short_grids") or [])
    grids = {}
    for line in GRIDS.read_text("utf-8").splitlines():
        if line.strip():
            t = json.loads(line)
            grids[t["id"]] = t
    rows = []
    for gid in sorted(short):
        t = grids[gid]
        meta = t["meta"]
        blo, bhi = meta["band_range"]
        # tempo bounds are embedded in the original prompt text; re-extract them
        import re
        m = re.search(r"速度只允许在 \[([0-9.]+), ([0-9.]+)\]", t["user"])
        tlo, thi = (float(m.group(1)), float(m.group(2))) if m else (0.0, 1.0)
        user = TEMPLATE.format(anchor=_anchor(t["user"]), blo=blo, bhi=bhi, tlo=tlo, thi=thi)
        rows.append({"id": gid, "system": SYSTEM, "user": user, "meta": meta})
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(rows), "out": str(OUT)}, ensure_ascii=False))


def _anchor(user: str) -> str:
    for line in user.splitlines():
        if line.startswith("模组语义："):
            return line[len("模组语义："):].strip()
    return ""


if __name__ == "__main__":
    main()
