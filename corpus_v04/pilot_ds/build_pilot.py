"""Pilot: DeepSeek writes 24 sentences per module with its own tension/tempo labels.

Deliberately does NOT tell the model which tension band to stay in — that was the v0.4 flaw
(the band became a prior, not a judgment). The model must span the range itself.
"""
import json
from pathlib import Path

PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
OUT = Path(r"D:\Spectaculum\Baroque\corpus_v04\pilot_ds")
OUT.mkdir(parents=True, exist_ok=True)

MODULES = {"MOD_GEAR_LOCK_SNAP": "机械突然咬合锁死；近景强调棘爪",
           "MOD_QUIET_DRIFT": "轻微漂移，给一句沉默或余音留空间"}

SYSTEM = "你是中文微小说写手兼电影分镜标注员。只输出合法 JSON，不解释，不使用代码块。"

PROMPT = """模组语义：{anchor}

请写 24 条互不重复的中文单句（14–30 字，以。！？结尾），每条都是这个模组能拍的一个“节拍”。

要求：
1. 24 条必须覆盖从“几乎松弛”到“濒临崩断”的**整个强度范围**，不要只写一个档次，也不要按句子顺序递增或递减。
2. 每条给出 tension（0=完全松弛，1=濒临崩断）与 tempo（0=几乎静止，1=极快），保留两位小数。
3. tension 只能由该句自身的“动作完成度 / 后果 / 可控性”决定；不要用固定短语或程度副词标记强弱。
4. tempo 独立于 tension：紧张也可以很慢，松弛也可以很快。
5. 24 条至少 12 个不同物件（齿轮、指针、闸门、游标、缆线、穿孔带、膜片、铰链……），每 4 条换一个。
6. 不写人名、地名、品牌、否定句、问句、引号、括号、破折号。

输出 JSON：{{"items":[{{"text":"…","tension":0.00,"tempo":0.00}}]}}，items 恰好 24 个。"""


def main() -> None:
    rows = []
    for mid, anchor in MODULES.items():
        rows.append({"id": mid, "system": SYSTEM, "user": PROMPT.format(anchor=anchor)})
    path = OUT / "tasks.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(rows), "out": str(path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
