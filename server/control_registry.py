"""Reviewed, local-only control catalogue and shot lexicon (no execution strings)."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFABS = ROOT / "web/public/prefabs"
ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,63}")
QUOTED = re.compile(r'「([^」]*)」|『([^』]*)』|“([^”]*)”|"([^"]*)"|‘([^’]*)’|《([^》]*)》')
NEGATION = re.compile(
    r"禁止|禁用|禁|不要|不许|不得|不可|不能|不用|无需|切勿|勿|并未|并不|不再|不曾|未曾|没有|没|未(?!知|来)|别(?!名)|不(?!断|停|仅|但)"
)
SEPARATORS = re.compile(r"[，。！？!?；;,\n|｜]|随后|然后|接着|但|而是|却|再(?!(?:次))")


def mask_quotes(text):
    return QUOTED.sub(lambda m: " " * len(m.group()), text)


class ShotLexicon:
    """Longest non-overlapping term per span, weighted once per target."""

    def __init__(self, lexicon, modules):
        self.index = {}
        for group, kind in (("keywords", "keyword"), ("punctuation", "punctuation")):
            for term, rows in lexicon.get(group, {}).items():
                self.index[term] = (kind, {r["module_id"]: float(r["weight"]) for r in rows})
        for module in modules:
            for term in module.get("trigger_keywords", []):
                if term not in lexicon.get("keywords", {}):
                    self.index.setdefault(term, ("module_trigger", {}))[1][module["id"]] = 0.12
        self.pattern = re.compile("|".join(map(re.escape, sorted(self.index, key=lambda s: (-len(s), s)))))

    def match(self, text):
        masked = mask_quotes(text)
        hits, boosts, denied = [], {}, set()
        # Negation before an event or immediately after a noun ("警报未响").
        start = 0
        for boundary in [*SEPARATORS.finditer(masked), None]:
            end = boundary.start() if boundary else len(masked)
            clause = masked[start:end]
            for match in self.pattern.finditer(masked, start, end):
                term = match.group()
                kind, targets = self.index[term]
                before, after = clause[: match.start() - start], clause[match.end() - start :]
                if kind != "punctuation" and (NEGATION.search(before) or NEGATION.match(after.lstrip())):
                    denied.update(targets)
                    continue
                hits.append(
                    dict(
                        term=term,
                        kind=kind,
                        weight=max(targets.values()),
                        modules=list(targets),
                        span=[match.start(), match.end()],
                    )
                )
                if kind != "punctuation":
                    for key, weight in targets.items():
                        boosts[key] = boosts.get(key, 0.0) + weight
            if boundary:
                term = boundary.group()
                if term in self.index and self.index[term][0] == "punctuation":
                    targets = self.index[term][1]
                    hits.append(
                        dict(
                            term=term,
                            kind="punctuation",
                            weight=max(targets.values()),
                            modules=list(targets),
                            span=list(boundary.span()),
                        )
                    )
                start = boundary.end()
        return sorted(hits, key=lambda h: -h["weight"]), boosts, denied.difference(boosts)


COLORS = dict(
    蓝="#398BFF",
    红="#FF554C",
    绿="#39C889",
    黄="#FFD54A",
    白="#FFFFFF",
    黑="#000000",
    紫="#AD83FF",
    橙="#FF923F",
    青="#45D8D6",
    粉="#FF8FB8",
    灰="#87919F",
    金="#EFC363",
)
ENTITIES = {
    "dot": ("circle", "小圆点 圆点 圆球 小球 圆形 球体 小圆 圆圈 圆盘 球 圆 点"),
    "box": ("rect", "正方形 方形 方块 矩形 长方形 色块 方框 方片 方砖"),
    "card": ("rect", "卡片 卡牌 面板 按钮 消息框 对话框 窗口 卡片框"),
    "title": ("text", "主标题 标题 文字 文本 字样 文案 大字"),
    "caption": ("text", "副标题 字幕 说明文字 注释 标签"),
    "sprite": (
        "sprite",
        "精灵图 精灵 贴图 图片 图标 素材 角色 列车 火车 飞船 纸船 小猫 小车 机器人 飞机 汽车",
    ),
    "counter": ("counter", "数字 计数器 数值 计数 百分比 读数"),
    "alarm": ("text", "警报 警示灯 告警"),
}
ACTIONS = {
    # id: alias, writes, duration seconds, shot suggestions, expansion method
    "motion.move": ("移动 平移 滑动 运动 行驶 飞行", "x y", 1, "MOD_TRANSIT_TRACK MOD_LIGHT_SHUTTLE", "move"),
    "motion.return": (
        "原路折返 折返 原路返回 沿原路回去 回到原位 回到起点 返回起点 退回原位 沿原路返回 返回 回到原点 回原位",
        "x y",
        1,
        "MOD_TURN_REVERSE",
        "reverse",
    ),
    "appearance.in": (
        "淡入 渐入 渐显 渐现 浮现 显现 出现 显示 亮起 由透明变为不透明",
        "opacity",
        0.4,
        "MOD_DISCOVERY_IRIS",
        "fade",
    ),
    "appearance.out": ("淡出 渐出 隐去 消失 隐藏 熄灭 渐隐", "opacity", 0.4, "MOD_MEMORY_DISSOLVE", "fade"),
    "motion.grow": ("放大 扩大 变大 放到", "scale", 0.6, "MOD_REVEAL_SCALE", "resize"),
    "motion.shrink": ("缩小 变小 缩放 缩到 缩为 缩至", "scale", 0.6, "MOD_REVEAL_SCALE", "resize"),
    "motion.rotate": (
        "旋转 自转 转动 转一圈 转半圈 顺时针转 逆时针转 顺时针转过 逆时针转过",
        "rotation", 1, "MOD_GEAR_DEMONSTRATION", "rotate",
    ),
    "time.hold": ("停留 停顿 停下 等待 静止 暂停 保持 定格 停 等 歇", "", 1, "", "hold"),
    "data.chart": ("柱状图 条形图 柱形图 柱图 柱子", "height y opacity", 2, "MOD_DATA_UNFOLD", "chart"),
    "data.flow": ("流程图 流程 步骤", "opacity", 2, "MOD_PROCESS_STEP", "flow"),
    "data.count": ("增长到 增至 递增到 数到 跳到 计数到", "value", 1, "MOD_CALIBRATION_SCAN", "count"),
}
ASSET_WORDS = {
    "prefab_brass_gear_cluster": "黄铜齿轮组 黄铜齿轮 齿轮组 齿轮",
    "prefab_pressure_gauge_dial": "压力表盘 表盘 压力表 仪表盘",
    "prefab_punch_card_tape": "纸带 穿孔带",
    "prefab_oscilloscope_crt_plate": "示波器 示波器面板",
    "prefab_overload_shutter_plate": "快门叶片 快门",
    "prefab_brass_archive_backdrop": "档案室底板 档案室",
}
ALIASES = {word: key for key, row in ACTIONS.items() for word in row[0].split()}
OBJECT_WORDS = {word: key for key, row in ENTITIES.items() for word in row[1].split()}


def words(index):
    return re.compile("|".join(map(re.escape, sorted(index, key=lambda w: (-len(w), w)))))


ACTION_RE = words(ALIASES)
OBJECT_RE = words(OBJECT_WORDS)
ASSET_RE = words({word for aliases in ASSET_WORDS.values() for word in aliases.split()})
COMMON = {"x", "y", "opacity", "scale", "rotation"}
WRITABLE = {
    "circle": COMMON,
    "rect": COMMON | {"height", "width"},
    "text": COMMON,
    "sprite": COMMON,
    "counter": COMMON | {"value"},
}


def catalogue():
    return {
        "schema": "cde.controls/1",
        "profile": "core2d/1",
        "entities": [
            dict(id=k, type=t, aliases=a.split(), writes=sorted(WRITABLE[t]))
            for k, (t, a) in ENTITIES.items()
        ],
        "actions": [
            dict(
                id=k,
                aliases=a.split(),
                writes=w.split(),
                seconds=s,
                hints=h.split(),
                expand=e,
                requires=["history.path"] if k == "motion.return" else [],
            )
            for k, (a, w, s, h, e) in ACTIONS.items()
        ],
        "colors": COLORS,
        "directions": [
            "向左",
            "向右",
            "向上",
            "向下",
            "从左侧滑入",
            "从右侧滑入",
            "从上方滑入",
            "从下方滑入",
        ],
        "camera": ["fixed"],
        "limits": dict(nodes=64, clips=512, cues=128, assets=32, seconds=120, chars=4096),
    }


def manifest():
    return json.loads((PREFABS / "manifest.json").read_text("utf-8"))["assets"]


def digest_asset(asset_id):
    """Only approved manifest IDs; never open a user-supplied URL/path."""
    if not ID.fullmatch(asset_id) or not any(row["id"] == asset_id for row in manifest()):
        return None
    p = PREFABS / (asset_id + ".png")
    if not p.is_file() or p.is_symlink() or p.stat().st_size > 16 * 1024 * 1024:
        return None
    data = p.read_bytes()
    # The v0.8 files have a .png suffix but the checked-in bytes are JPEG.
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
    elif data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 9 <= len(data) and data[pos] == 255:
            marker = data[pos + 1]
            length = int.from_bytes(data[pos + 2 : pos + 4], "big")
            if length < 2 or pos + 2 + length > len(data) or marker in (0xDA, 0xD9):
                return None
            if marker in (0xC0, 0xC1, 0xC2) and length >= 7:
                h, w = struct.unpack(">HH", data[pos + 5 : pos + 9])
                break
            pos += 2 + length
        else:
            return None
    else:
        return None
    if not (0 < w <= 8192 and 0 < h <= 8192):
        return None
    return dict(
        id=asset_id,
        url=f"/prefabs/{asset_id}.png",
        width=w,
        height=h,
        sha256=hashlib.sha256(data).hexdigest(),
    )


def blocked_reasons(module, history, transition, budget):
    """History includes only committed shots. A content-only hold does not reset cooldown."""
    reasons = []
    if history:
        prev, group = history[-1], module["group"]
        pair = [prev["group"], group]
        if (
            pair in transition["forbidden"]
            or pair[0] in module["director_constraints"]["forbidden_prev_groups"]
        ):
            reasons.append("forbidden_prev_group")
        if prev["complexity_cost"] + module["complexity_cost"] > budget:
            reasons.append("complexity_budget")
    cooldown = module["director_constraints"].get("cooldown_beats", 0)
    if cooldown and any(p["id"] == module["id"] for p in history[-cooldown:]):
        reasons.append("cooldown")
    return reasons
