"""v0.6 annotation grid: one task per module, DeepSeek writes 24 kernels with all four labels.

Design vs v0.4:
  - no 0.12-wide band prior; the model gets the module's 0.36-wide semantic window and must
    spread across it (band is derived afterwards, so it can no longer act as a shortcut).
  - the same model writes the sentence and judges its labels (v0.4 split them, which is why
    relabelling Qwen text produced ungrounded numbers).
  - mood is pinned to colour temperature with examples (Qwen kept writing emotions there).
"""
import json
from pathlib import Path

PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04\ds_v06")
OUT.mkdir(parents=True, exist_ok=True)

GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}

SYSTEM = "你是中文微小说写手兼电影分镜标注员。只输出合法 JSON，不解释，不使用代码块。"

PROMPT = """模组语义：{anchor}
该模组的张力窗口：[{lo:.2f}, {hi:.2f}]（0=完全松弛，1=濒临崩断）。本批 24 条的 tension 必须落在窗口内，并铺满整个窗口，不要挤在中间。
速度区间：[{tlo:.2f}, {thi:.2f}]（0=几乎静止，1=极快）。

写 24 条互不重复的中文单句（14–30 字，以。！？结尾），每条都是这个模组能拍的一个“节拍”。

硬性要求：
1. tension 只能由该句自身的“动作完成度 / 后果 / 可控性”决定；不要用固定短语、开头词或程度副词标记强弱。
2. 24 条的 tension 要拉开差距：至少有 6 条贴近下沿、6 条贴近上沿，其余分布在中段。
3. tempo 独立于 tension：紧张也可以很慢（屏息），松弛也可以很快（轻快），按动作密度与句子长短判断。
4. shot_scale 只能取：EXTREME_CLOSE_UP / CLOSE_UP / MEDIUM / WIDE；按“看到多大范围”判断，不要和 tension 绑定。
5. mood 表示**光线颜色**，不是情绪：WARM=暖光（黄铜/火光/夕照/红灯）、COOL=冷光（雨夜/青蓝/金属冷反光）、NEUTRAL=日光或无色偏。
6. 24 条至少 12 个不同物件（齿轮、指针、闸门、游标、缆线、穿孔带、膜片、铰链……），每 4 条换一个。
7. 不写人名、地名、品牌、否定句、问句、引号、括号、破折号。

输出 JSON：{{"items":[{{"text":"…","tension":0.00,"tempo":0.00,"shot_scale":"…","mood":"…"}}]}}，items 恰好 24 个。"""


def main() -> None:
    mods = json.loads(PACK.read_text("utf-8"))["modules"]
    tasks = []
    for m in mods:
        lo, hi = GROUP_WINDOWS[m["group"]]
        tlo, thi = m["director_constraints"]["tempo_range"]
        tasks.append({
            "id": m["id"],
            "system": SYSTEM,
            "user": PROMPT.format(anchor=m["semantic_anchor"], lo=lo, hi=hi, tlo=tlo, thi=thi),
        })
    path = OUT / "tasks.jsonl"
    path.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(tasks), "out": str(path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
