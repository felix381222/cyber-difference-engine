"""Strict scene/1 contract shared by compilation and HTTP import validation."""

from __future__ import annotations

import re

if __package__:
    from . import control_registry as reg
    from .intent import BANS, Issue
else:
    import control_registry as reg
    from intent import BANS, Issue


def check(condition, message, code="INVALID_SCENE"):
    if not condition:
        raise Issue(code, message)


def keys(obj, required, optional=""):
    check(
        isinstance(obj, dict)
        and set(required.split()) <= obj.keys() <= set((required + " " + optional).split()),
        "字段缺失或含未知字段；必需：" + required,
    )


def valid_id(key):
    return isinstance(key, str) and bool(reg.ID.fullmatch(key))


def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def num(x, lo, hi):
    return type(x) in (int, float) and lo <= x <= hi


def color(c):
    return isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)


def options(service, body, validating=False):
    keys(
        body,
        "scene" if validating else "text",
        "theme_id locks" if validating else "theme_id fps seed asset_ids locks",
    )
    theme_id = body.get("theme_id", "THEME_BRASS_ARCHIVE")
    check(valid_id(theme_id) and theme_id in service.themes, "未知主题。", "THEME")
    locks = body.get("locks", {})
    keys(locks, "", "fixed_camera no_flash forbid")
    check(
        type(locks.get("fixed_camera", True)) is bool and type(locks.get("no_flash", False)) is bool,
        "locks 值须为布尔型。",
    )
    forbidden = locks.get("forbid", [])
    check(
        isinstance(forbidden, list)
        and len(forbidden) <= 128
        and all(
            isinstance(k, str)
            and (
                k in BANS
                or k in reg.ACTIONS
                or k in service.modules_by_id
                or k in {"x", "y", "value", "width", "height"}
            )
            for k in forbidden
        ),
        "未知的禁用动作或镜头。",
        "LOCK",
    )
    bans = set(forbidden)
    # A compiled script has properties rather than action names. Enforce both.
    for action, ban in {
        "motion.move": "motion",
        "motion.return": "return",
        "motion.rotate": "rotation",
        "appearance.in": "fade_in",
        "appearance.out": "fade_out",
        "data.count": "value",
        "count": "value",
    }.items():
        if action in bans:
            bans.add(ban)
    if locks.get("no_flash"):
        bans.add("flash")
    theme = service.themes[theme_id]
    if validating:
        return dict(theme=theme, bans=bans)
    check(isinstance(body["text"], str) and bool(body["text"].strip()), "请提供非空文本。", "EMPTY")
    if len(body["text"]) > 4096:
        raise Issue("TEXT_LIMIT", "文本上限 4096 字，请拆分为多场。", span=[4096, len(body["text"])])
    fps, seed = body.get("fps", 30), body.get("seed", 17)
    check(
        integer(fps, 1, 60) and integer(seed, 0, 2147483647),
        "帧率为 1–60，种子为 0–2147483647 的整数。",
        "RANGE",
    )
    ids = body.get("asset_ids", [row["id"] for row in reg.manifest()])
    check(
        isinstance(ids, list)
        and len(ids) <= 32
        and all(valid_id(i) for i in ids)
        and len(set(ids)) == len(ids),
        "请仅提供不重复的本地贴图 ID。",
        "ASSET_ID",
    )
    return dict(theme=theme, bans=bans, asset_ids=ids, fps=fps, seed=seed)


RANGES = dict(
    x=(-10000, 10000),
    y=(-10000, 10000),
    rotation=(-3600, 3600),
    scale=(0, 10),
    opacity=(0, 1),
    width=(0, 4096),
    height=(0, 4096),
    value=(-1e12, 1e12),
)
EXTRA = {
    "circle": "r",
    "rect": "width height",
    "text": "text size",
    "counter": "value size",
    "sprite": "width height asset_id",
}


def validate(service, scene, theme, bans):
    keys(scene, "schema profile canvas camera seed assets nodes clips cues", "preview_only")
    check(
        scene["schema"] == "cde.scene/1"
        and scene["profile"] == "core2d/1"
        and scene["camera"] == {"mode": "fixed"},
        "镜头或脚本版本不支持。",
    )
    check(
        integer(scene["seed"], 0, 2147483647) and type(scene.get("preview_only", False)) is bool,
        "种子或预览标记错误。",
    )
    canvas = scene["canvas"]
    keys(canvas, "width height fps frames background")
    frames, fps = canvas["frames"], canvas["fps"]
    check(
        canvas["width"] == 1280
        and canvas["height"] == 720
        and integer(fps, 1, 60)
        and integer(frames, 1, 120 * fps)
        and color(canvas["background"]),
        "画布、帧数或背景错误。",
    )
    grouped = {}
    for key, lo, hi in (("assets", 0, 32), ("nodes", 1, 64), ("clips", 0, 512), ("cues", 1, 128)):
        items = scene[key]
        check(
            isinstance(items, list)
            and lo <= len(items) <= hi
            and all(isinstance(i, dict) and valid_id(i.get("id")) for i in items),
            key + " 数量或 ID 错误。",
        )
        grouped[key] = {i["id"]: i for i in items}
        check(len(grouped[key]) == len(items), key + " ID 重复。")
    pixels = 0
    for asset in scene["assets"]:
        check(
            asset == reg.digest_asset(asset["id"]), "素材清单、本地文件或内容摘要不匹配。", "ASSET_MISMATCH"
        )
        pixels += asset["width"] * asset["height"]
    check(pixels <= 64 * 1024 * 1024, "贴图总面积超限。")
    for node in scene["nodes"]:
        typ = node.get("type")
        check(isinstance(typ, str) and typ in EXTRA, "未知对象类型。")
        opt = {"text": "font", "counter": "font suffix decimals"}.get(typ, "")
        keys(node, "id type x y z opacity " + EXTRA[typ], "fill rotation scale " + opt)
        check(
            integer(node["z"], -10000, 10000)
            and (typ == "sprite" and "fill" not in node or color(node.get("fill"))),
            "层次或颜色错误。",
        )
        for p in node.keys() & RANGES.keys():
            check(num(node[p], *RANGES[p]), f"{node['id']}.{p} 超限。")
        if typ == "sprite":
            check(valid_id(node["asset_id"]) and node["asset_id"] in grouped["assets"], "缺少精灵图资源。")
        if typ == "circle":
            check(num(node["r"], 0.01, 4096), "半径错误。")
        if typ in ("text", "counter"):
            check(
                num(node["size"], 1, 300) and node.get("font", "sans-serif") == "sans-serif", "文字设置错误。"
            )
            if typ == "text":
                check(isinstance(node["text"], str) and len(node["text"]) <= 128, "文字过长。")
            else:
                check(
                    integer(node.get("decimals", 0), 0, 6)
                    and isinstance(node.get("suffix", ""), str)
                    and len(node.get("suffix", "")) <= 32,
                    "数值显示设置错误。",
                )
    tracks = {}
    for c in scene["clips"]:
        keys(c, "id node property start end from to ease")
        check(valid_id(c["node"]) and c["node"] in grouped["nodes"], "动作指向未知对象。")
        n, prop = grouped["nodes"][c["node"]], c["property"]
        check(isinstance(prop, str) and prop in reg.WRITABLE[n["type"]], "不可写的属性。")
        check(
            prop not in bans and not (prop in ("x", "y") and "motion" in bans),
            "动作违反锁定。",
            "LOCK_CONFLICT",
        )
        check(
            integer(c["start"], 0, frames - 1)
            and integer(c["end"], c["start"] + 1, frames)
            and c["ease"] in ("linear", "outQuad"),
            "动作时间或缓动错误。",
        )
        check(all(num(c[k], *RANGES[prop]) for k in ("from", "to")), "动作数值超限。")
        tracks.setdefault((c["node"], prop), []).append(c)
    for (node, p), clips in tracks.items():
        t, value = 0, grouped["nodes"][node].get(p, 1 if p == "scale" else 0)
        before, prev_start = None, None
        for c in sorted(clips, key=lambda c: c["start"]):
            check(c["start"] >= t and abs(c["from"] - value) < 1e-6, "属性重叠或不连续。", "TRACK_CONFLICT")
            if p in ("x", "y") and "return" in bans and before is not None and c["to"] == before:
                raise Issue("LOCK_CONFLICT", "禁止折返。")
            if p == "opacity":
                check(
                    not (c["to"] > value and "fade_in" in bans or c["to"] < value and "fade_out" in bans),
                    "透明度方向违反锁定。",
                    "LOCK_CONFLICT",
                )
                if (
                    "flash" in bans
                    and before is not None
                    and c["end"] - prev_start < fps / 5
                    and c["to"] == before
                ):
                    raise Issue("LOCK_CONFLICT", "禁闪时不能快速反转透明度。")
            if p == "scale":
                check(
                    not (
                        c["to"] > value
                        and "motion.grow" in bans
                        or c["to"] < value
                        and "motion.shrink" in bans
                    ),
                    "缩放方向违反锁定。",
                    "LOCK_CONFLICT",
                )
            before, prev_start = value, c["start"]
            t, value = c["end"], c["to"]
    history, boundary, remaining = [], 0, grouped["clips"].copy()
    for cue in scene["cues"]:
        keys(cue, "id range clip_ids module_hint")
        rng = cue["range"]
        check(
            isinstance(rng, list)
            and len(rng) == 2
            and integer(rng[0], boundary, boundary)
            and integer(rng[1], boundary + 1, frames),
            "分镜区间必须连续。",
        )
        boundary = rng[1]
        check(isinstance(cue["clip_ids"], list) and len(cue["clip_ids"]) <= 512, "分镜引用错误。")
        for ref in cue["clip_ids"]:
            check(
                valid_id(ref)
                and ref in remaining
                and rng[0] <= remaining[ref]["start"]
                and remaining[ref]["end"] <= boundary,
                "片段重复引用、缺失或跨分镜。",
            )
            remaining.pop(ref)
        mid = cue["module_hint"]
        if mid is not None:
            check(valid_id(mid) and mid in service.modules_by_id and mid not in bans, "未知或禁用的镜头。")
            module = service.modules_by_id[mid]
            reasons = reg.blocked_reasons(module, history, service.transition, theme["max_pair_complexity"])
            check(not reasons, "不合法的镜头转移：" + ", ".join(reasons), "SHOT_CONFLICT")
            history.append(module)
    check(not remaining and boundary == frames, "分镜未完整覆盖时间线。")
