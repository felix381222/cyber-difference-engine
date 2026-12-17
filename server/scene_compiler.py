"""Input -> persistent identities -> parallel cue groups -> validated render script."""

from __future__ import annotations

import re
from collections import Counter
from fractions import Fraction

if __package__:
    from . import control_registry as reg
    from . import intent
    from .intent import Issue, need
    from .scene_validate import options, validate
else:
    import control_registry as reg
    import intent
    from intent import Issue, need
    from scene_validate import options, validate


def aggregate_prefix(c, word):
    """Only consume an introducer, timing carrier or a flow presentation cue."""
    prefix = re.sub(r"\s+", "", c.text.partition(word)[0])
    if c.seconds is not None:
        prefix = re.sub(r"^(?:用时|用|花费?|耗时|历时|持续)", "", prefix)
    if intent.FLOW.fullmatch(word):
        prefix = re.sub(r"^(?:走完|(?:依次|依序|逐一)(?:显示|展示|出现))", "", prefix)
    return prefix in ("", "让", "请", "请让")


def fail(error, diagnostics=(), span=None):
    return dict(
        status=error.status,
        scene=None,
        storyboard="未执行：" + str(error),
        diagnostics=[
            *diagnostics,
            dict(code=error.code, level="error", message=str(error), span=error.span or span or [0, 0]),
        ],
    )


def compose(service, body):
    compiler = None
    try:
        config = options(service, body)
        compiler = Compiler(service, **config)
        return compiler.build(body["text"])
    except Issue as exc:
        return fail(exc, compiler.notes if compiler else [], compiler.span if compiler else None)


def px_color(text):
    raw = re.search(r"#[a-fA-F0-9]{6}(?![a-fA-F0-9])", text)
    if raw:
        return raw.group().upper()
    m = re.search("[" + "".join(reg.COLORS) + "](?=色|圆|小|球|点|卡片|方|矩|字|标题|图|条|柱)", text)
    return reg.COLORS[m.group()] if m else None


class Compiler:
    def __init__(self, service, theme, fps, seed, asset_ids, bans):
        self.service, self.theme, self.fps, self.allowed, self.bans = service, theme, fps, asset_ids, bans
        self.palette = theme["palette"]
        self.scene = dict(
            schema="cde.scene/1",
            profile="core2d/1",
            seed=seed,
            camera={"mode": "fixed"},
            canvas=dict(
                width=1280, height=720, fps=fps, frames=0, background=self.palette["background"].upper()
            ),
            assets=[],
            nodes=[],
            clips=[],
            cues=[],
        )
        self.notes, self.span, self.history = [], None, []
        self.nodes, self.state, self.roles, self.paths = {}, {}, {}, {}
        self.actors, self.sprite_hints = [], {}
        self.subject_bans, self.pending_subject = [], None
        self.aggregate_bans = set()
        self.counts, self.end_by_track = Counter(), {}
        self.focus, self.clock, self.group_start = None, Fraction(0), Fraction(0)
        self.current = None
        self.groups = []
        self.seen = set()

    def note(self, code, message, level="info", **kwargs):
        self.notes.append(dict(code=code, level=level, message=message, span=self.span, **kwargs))

    def frame(self, time):
        return int(time * self.fps + Fraction(1, 2))

    def uid(self, stem, always=False):
        self.counts[stem] += 1
        return stem + (str(self.counts[stem]) if always or self.counts[stem] > 1 else "")

    def add(self, role, typ, x, y, fill, **props):
        if len(self.nodes) >= 64:
            raise Issue("NODE_LIMIT", "一个场景最多 64 个对象。")
        node_id = self.uid(role, True)
        node = dict(id=node_id, type=typ, x=x, y=y, z=len(self.nodes) + 1, fill=fill, opacity=1, **props)
        self.nodes[node_id], self.roles[node_id] = node, role
        if role in reg.ENTITIES:
            self.actors.append(node_id)
        self.state[node_id] = dict(scale=1, rotation=0, **node)
        self.scene["nodes"].append(node)
        return node_id

    def label(self, role, label, x=640, y=180, fill=None, size=64):
        if not label or len(label) > 128:
            need("TEXT", "请提供 1 到 128 字的标题或字幕。")
        return self.add(
            role,
            "text",
            x,
            y,
            fill or self.palette["text"].upper(),
            font="sans-serif",
            size=min(size, max(8, 1120 // len(label))),
            text=label,
        )

    def begin(self, c):
        if c.anchor is not None:
            # Delay the track, not the lifetime of its node. The blank cue
            # preserves scene/1's contiguous ranges and never fires a shot.
            anchor = c.anchor
            frame = self.frame(anchor.at)
            anchor_span = [anchor.start, anchor.end]
            self.clock = anchor.at
            if frame:
                gap = dict(id="b1", range=[0, frame], clip_ids=[], module_hint=None)
                self.groups.append(dict(cue=gap, actions=[f"保持初态 [0,{frame})"],
                                        sources=[], spans=[anchor_span], hints=[]))
                self.scene["cues"].append(gap)
            self.note("TIME_ANCHOR", f"绝对起点为第 {frame} 帧（从 0 计）。",
                      anchor_span=anchor_span, duration_span=c.duration_span, start_frame=frame)
        if not c.concurrent or not self.groups:
            self.group_start = self.clock
            self.current = dict(
                id=f"b{len(self.groups) + 1}",
                range=[self.frame(self.clock)] * 2,
                clip_ids=[],
                module_hint=None,
            )
            self.groups.append(dict(cue=self.current, actions=[], sources=[], spans=[], hints=[]))
            self.scene["cues"].append(self.current)
        self.groups[-1]["sources"].append(c.text)
        spans = self.groups[-1]["spans"]
        spans.append(c.span)
        if c.anchor is not None:
            for span in ([c.anchor.start, c.anchor.end], c.duration_span):
                if span and not (c.span[0] <= span[0] and span[1] <= c.span[1]):
                    spans.append(span)
            spans.sort()

    def interval(self, seconds):
        end = self.group_start + seconds
        if end > 120:
            raise Issue("TIME_LIMIT", "场景总时长不能超过 120 秒。")
        a, b = self.frame(self.group_start), self.frame(end)
        if b <= a:
            raise Issue("SHORT_CLIP", "该时间在当前帧率下不足一帧，请增加时长或帧率。")
        self.clock = max(self.clock, end)
        self.current["range"][1] = self.frame(self.clock)
        return a, b

    def initial(self, node, prop, value):
        self.nodes[node][prop] = self.state[node][prop] = value

    def clip(self, stem, node, prop, a, b, to, ease="linear"):
        key = (node, prop)
        if key in self.end_by_track and a < self.end_by_track[key][0]:
            prev = self.end_by_track[key][1]
            raise Issue("TRACK_CONFLICT", f"{node}.{prop} 第 {a} 帧有两项同时写入，前一指令位置 {prev}。")
        if not a < b:
            raise Issue("SHORT_CLIP", "动作时间不足一帧。")
        if len(self.scene["clips"]) >= 512:
            raise Issue("CLIP_LIMIT", "片段数超出 512。")
        clip = dict(id=self.uid(stem), node=node, property=prop, start=a, end=b, to=to, ease=ease)
        clip["from"] = self.state[node][prop]
        self.state[node][prop] = to
        self.end_by_track[key] = (b, self.span)
        self.scene["clips"].append(clip)
        self.current["clip_ids"].append(clip["id"])

    def _subject_spec(self, c):
        text = c.text
        obj = list(reg.OBJECT_RE.finditer(text))
        role = reg.OBJECT_WORDS[obj[0].group()] if obj else None
        ids = [r["id"] for r in reg.manifest() if r["id"] in text or r["name"] in text]
        raw_ids = re.findall(r"prefab_[a-zA-Z0-9_-]+", text)
        by_name = [
            key for key, words in reg.ASSET_WORDS.items() if any(word in text for word in words.split())
        ]
        asset_ids = tuple(dict.fromkeys(ids or raw_ids or by_name))
        if asset_ids or reg.ASSET_RE.search(text):
            role = "sprite"
        if role is None and c.labels:
            role = "title"
        if role not in ("dot", "box", "card", "title", "caption", "sprite"):
            return None
        return dict(
            role=role,
            color=px_color(text),
            label=c.labels[0] if c.labels else None,
            asset_ids=asset_ids,
        )

    def _subject_matches(self, spec, node_id):
        node = self.nodes[node_id]
        if self.roles[node_id] != spec["role"]:
            return False
        if spec["color"] and node.get("fill") != spec["color"]:
            return False
        if spec["label"] and node.get("text") != spec["label"]:
            return False
        if spec["asset_ids"] and (node.get("asset_id") or self.sprite_hints.get(node_id)) not in spec["asset_ids"]:
            return False
        return True

    def approve(self, action, alias, node=None):
        active_bans = set(self.bans)
        if node is not None:
            for spec, keys in self.subject_bans:
                if self._subject_matches(spec, node):
                    active_bans.update(keys)
        elif action == "time.hold":
            # An unqualified pause holds all actors already on stage.
            for spec, keys in self.subject_bans:
                if action in keys and any(self._subject_matches(spec, n) for n in self.actors):
                    active_bans.add(action)
        forbid = {
            "motion.move": "motion",
            "motion.return": "return",
            "appearance.in": "fade_in",
            "appearance.out": "fade_out",
            "motion.rotate": "rotation",
            "motion.grow": "scale",
            "motion.shrink": "scale",
            "data.count": "count",
        }.get(action)
        if (
            forbid in active_bans
            or action in active_bans
            or (forbid == "return" and "motion" in active_bans)
            or (forbid == "count" and "value" in active_bans)
            or (forbid in ("fade_in", "fade_out") and "opacity" in active_bans)
        ):
            raise Issue("LOCK_CONFLICT", f"动作「{alias}」与已锁定的限制冲突。")

    def resolve(self, c, actions):
        text = c.text
        color = px_color(text)
        obj = list(reg.OBJECT_RE.finditer(text))
        role = reg.OBJECT_WORDS[obj[0].group()] if obj else None
        if len(obj) > 1 and (
            re.search("和|与|及|、|相遇|两个|两只", text)
            or len({reg.OBJECT_WORDS[m.group()] for m in obj}) > 1
            or reg.ACTION_RE.search(text, obj[0].end(), obj[-1].start())
            or intent.MOTION.search(text, obj[0].end(), obj[-1].start())
        ):
            need("AMBIGUOUS", "检测到多个主体，请分别说明各自的动作。")
        ids = [r["id"] for r in reg.manifest() if r["id"] in text or r["name"] in text]
        if ids or reg.ASSET_RE.search(text) or re.search(r"prefab_[a-zA-Z0-9_-]+", text):
            role = "sprite"
        if role is None and c.labels:
            role = "title"
        if not role:
            if not self.actors and self.pending_subject is not None:
                pending, self.pending_subject = self.pending_subject, None
                self.focus = self.resolve(pending, [])
            if re.search("它|他|她|其", text) and len(self.actors) != 1:
                need("AMBIGUOUS", "“它”可能指多个对象，请补充对象名或颜色。")
            if any(a == "motion.return" for a, _ in actions):
                path_actors = [n for n in self.actors if n in self.paths]
                if len(path_actors) == 1:
                    return path_actors[0]
                if len(path_actors) > 1:
                    need("AMBIGUOUS", "多个对象都有先前路径，请指明要折返的对象。")
                need("PATH_REQUIRED", "折返需要唯一的先前路径，请指定对象和去程。")
            required_props = {p for a, _ in actions for p in reg.ACTIONS[a][1].split()}
            eligible = [n for n in self.actors if required_props <= reg.WRITABLE[self.nodes[n]["type"]]]
            if len(eligible) == 1:
                return eligible[0]
            if len(eligible) > 1:
                need("AMBIGUOUS", "场景中存在多个可用主体，请指明该动作的对象。")
            need("SUBJECT_REQUIRED", "请指定主体，例如“蓝色圆点向右移动 2 秒”。")
        self.pending_subject = None
        if len(c.labels) > 1:
            need("AMBIGUOUS", "请将多个标题或字幕分开描述。")
        label = c.labels[0] if c.labels else None
        matches = [
            n
            for n, node in self.nodes.items()
            if self.roles[n] == role
            and (not color or node["fill"] == color)
            and (not label or node.get("text") == label)
            and (not ids or node.get("asset_id") in ids)
        ]
        if len(matches) > 1:
            need("AMBIGUOUS", "多个同类对象，请用不同颜色或标题指明主体。")
        if matches and not re.search("另一个|第二个", text):
            return matches[0]
        fill = color or self.palette["primary"].upper()
        if role == "dot":
            return self.add(role, "circle", 640, 390, fill, r=36)
        if role in ("box", "card"):
            w, h = (
                (400, 200)
                if role == "card"
                else ((220, 120) if "矩形" in text or "长方形" in text else (116, 116))
            )
            return self.add(role, "rect", 640, 390, fill, width=w, height=h)
        if role == "alarm":
            if "alarm" in self.bans:
                raise Issue("LOCK_CONFLICT", "已禁用警报。")
            self.note("VISUAL_ONLY", "只显示警报提示，不合成声音。", "warning")
            return self.label(role, "警报", 640, 350, color or "#FF554C")
        if role in ("title", "caption"):
            if not label:
                need("TITLE_REQUIRED", "请把文字内容放在引号内，例如 标题「到站」。")
            return self.label(
                role, label, 640, 180 if role == "title" else 600, color, 64 if role == "title" else 40
            )
        if role == "sprite":
            return self.sprite(c, ids, fill)
        if role == "counter":
            return self.counter(c, color)
        need("SUBJECT_REQUIRED", "请指定可绘制的对象。")

    def move(self, node, c, word, a, b, action):
        if action == "motion.return":
            if node not in self.paths:
                need("PATH_REQUIRED", "该对象没有可回放的去程。")
            prop, to, prev = self.paths[node]
            self.clip("back", node, prop, a, b, to)
            self.paths[node] = (prop, prev, to)
            return
        direction = intent.MOTION.search(c.text)
        if not direction:
            need("DIRECTION", "请给出明确方向，例如“向右”或“从下方滑入”。")
        word = direction.group()
        vertical = bool(re.search("[上下升降落浮沉抬]", word))
        prop = "y" if vertical else "x"
        edges = (130, 590) if vertical else (160, 1120)
        entry = bool(re.search(r"入|进场|出现|(?:滑|移|飞)进", word))
        exit_ = bool(re.search("出|退场", word)) and not entry
        dirs = re.findall("[左右上下]", word)
        positive = dirs[-1] in "右下" if dirs else bool(re.search("降|落|沉|前进", word))
        start, end = edges if positive else edges[::-1]
        if entry or exit_:
            center = 390 if vertical else 640
            outside = (960 if vertical else 1520) if positive else -240
            start, end = (outside, center) if entry else (center, outside)
        distance = re.search(r"(\d+(?:\.\d+)?)\s*(?:px|像素)", c.text, re.I)
        if distance:
            start = self.state[node][prop]
            end = start + (1 if positive else -1) * float(distance[1])
        elif (node, prop) in self.end_by_track or (node in self.seen and not entry):
            start = self.state[node][prop]
        else:
            self.initial(node, prop, start)
        if start == end and self.end_by_track.get((node, prop), (0, None))[0] <= a:
            need("NO_DISTANCE", "对象已在目标位置，请指定移动距离。")
        self.clip("go", node, prop, a, b, end, "outQuad" if entry else "linear")
        self.paths[node] = (prop, start, end)

    def fade(self, node, c, word, a, b, action):
        if action == "appearance.in" and (node, "opacity") not in self.end_by_track:
            self.initial(node, "opacity", 0)
        self.clip("fade", node, "opacity", a, b, 1 if action == "appearance.in" else 0, "outQuad")

    def reverse(self, *args):
        self.move(*args)

    def resize(self, node, c, word, a, b, action):
        if re.search(r"(?:减少|降低|增加|提高)\s*\d+(?:\.\d+)?\s*(?:倍|%|x)", c.text, re.I):
            need("SCALE_AMBIGUOUS", "请用“放大到/缩小到 N 倍”或“放大到/缩小到 N%”明确目标比例，不要使用相对增减。")
        factors = list(re.finditer(r"(\d+(?:\.\d+)?)\s*(倍|%|x)", c.text, re.I))
        if len(factors) > 2:
            need("SCALE_AMBIGUOUS", "同一缩放动作包含多个比例，请只给出明确的目标比例。")
        cur = self.state[node]["scale"]
        if len(factors) == 2:
            m0, m1 = factors
            has_from = bool(re.search(r"(?:从|由|自)\s*$", c.text[: m0.start()]))
            has_to = bool(re.search(r"(?:到|至|为|成|→|->)", c.text[m0.end() : m1.start()]))
            if not (has_from and has_to):
                need("SCALE_AMBIGUOUS", "同一缩放动作包含多个比例，请明确起止或目标比例。")
            start_val = float(m0[1]) / (100 if m0[2] == "%" else 1)
            value = float(m1[1]) / (100 if m1[2] == "%" else 1)
            if start_val <= 0:
                raise Issue("VALUE_LIMIT", "缩放比例必须大于 0。")
            if (node, "scale") not in self.end_by_track and node not in self.seen:
                self.initial(node, "scale", start_val)
                cur = start_val
            elif abs(cur - start_val) > 1e-6:
                need("SCALE_DISCONTINUOUS", "缩放起始比例与对象当前比例不一致。")
        elif len(factors) == 1:
            m = factors[0]
            if m[2] == "%" and not re.search(r"(?:到|至|为|成)\s*(?:原来的?|原尺寸的?)?\s*$", c.text[: m.start()]):
                need("SCALE_AMBIGUOUS", "百分数缩放请明确写“放大到/缩小到 N%”，避免相对增减歧义。")
            value = float(m[1]) / (100 if m[2] == "%" else 1)
        else:
            value = 1.5 if action == "motion.grow" else 0.65
        if value <= 0:
            raise Issue("VALUE_LIMIT", "缩放比例必须大于 0。")
        if action == "motion.grow" and value <= cur:
            need("SCALE_DIRECTION", f"放大目标比例（{value:g}）须大于当前比例（{cur:g}）。")
        if action == "motion.shrink" and word != "缩放" and value >= cur:
            need("SCALE_DIRECTION", f"缩小目标比例（{value:g}）须小于当前比例（{cur:g}）。")
        if word == "缩放":
            # The registry groups neutral scaling under shrink. A scoped lock
            # must follow the actual direction, including a supplied start.
            self.approve("motion.grow" if value > cur else "motion.shrink", word, node)
        self.clip("scale", node, "scale", a, b, value, "outQuad")

    def rotate(self, node, c, word, a, b, action):
        # TIME has already removed intervals such as “2秒” from c.text.
        if re.search(r"每\s*(?:隔\s*)?(?:[0-9０-９.．零一二两三四五六七八九十百半]+\s*)?(?:毫秒|秒|分|小时|帧|ms|s)",
                     reg.mask_quotes(c.source), re.I):
            need("ANGLE_CONFLICT", "请给出总旋转角度和时长，暂不支持按转速旋转。")
        angle = intent.ANGLE.search(c.text)
        if "顺时针" in c.text and "逆时针" in c.text:
            need("ANGLE_CONFLICT", "同一旋转动作不能同时指定顺时针和逆时针。")
        if angle:
            tail = c.text[angle.end():]
            if (word.startswith(("顺时针转", "逆时针转")) and not intent.timing_tail(tail)):
                need("ANGLE_CONFLICT", "角度后有未解析的操作，请另写一个子句。")
            if (intent.ANGLE.search(tail) or re.match(rf"\s*(?:又|加|多|和|及)?\s*{intent.NUMBER}", tail)
                    or re.match(r"\s*(?:/|每)", tail)):
                need("ANGLE_CONFLICT", "一次旋转只支持一个角度或圈数，请将复合角度换算后输入。")
            sign_char, raw_num, unit = angle[1], angle[2], angle[3]
            degrees = float(intent.number(raw_num)) * (360 if unit == "圈" else 1)
            neg_num = sign_char in ("-", "−", "负")
            ccw = "逆" in c.text
            cw = "顺" in c.text
            if neg_num and (ccw or cw):
                need("ANGLE_CONFLICT", "请不要同时使用顺/逆时针和负角度，避免方向歧义。")
            signed = -degrees if (neg_num or ccw) else degrees
        else:
            signed = -360 if "逆" in c.text else 360
        self.clip(
            "spin",
            node,
            "rotation",
            a,
            b,
            self.state[node]["rotation"] + signed,
        )

    def process(self, c):
        self.span = c.span
        if intent.GATES.fullmatch(c.text):
            self.note("FIXED", "固定机位，不附加镜头运动。")
            return
        negative = reg.NEGATION.search(c.text)
        if negative:
            if not intent.ban_keys(c):
                need("UNSUPPORTED", "不能确定否定的是哪个动作，请明确对象和动作。", c.span)
            # Defer subject introduction so a subject-scoped prohibition does not
            # spawn an unrequested static node when another subject acts next.
            subject = reg.OBJECT_RE.search(c.text[: negative.start()])
            if subject and reg.OBJECT_WORDS[subject.group()] in ("dot", "box", "card"):
                self.pending_subject = c
            self.note("NEGATED", "该子句是否定或限制，不触发动作。")
            return
        if re.search(r"(?:循环|重复|往返|来回|反复|[2-9二两三四五六七八九十]+(?:次|遍|趟|圈次))", c.text):
            need("REPETITION", "请把重复动作分成明确的去程、停顿、返程，当前不自动推断循环。")
        if re.search(
            r"(?:[2-9二两三四五六七八九十]+)(?:个|只|张|颗|辆|块)(?:[蓝红黄绿紫白黑色]*)(?:球|小球|圆|卡|贴图|图片|方|矩|精灵|列车)",
            c.text,
        ):
            need("MULTIPLE_OBJECTS", "请分别指明各个对象（可使用不同颜色）及动作。")
        if intent.SPECIAL.search(c.text):
            need("POSE_REQUIRED", "静态贴图不能执行角色表演。请提供对应动作帧或改用整体位移。")
        if re.search(r"(?:摄影机|摄像机|机位|镜头).*(?:[顺逆]时针转|放到|缩[到为至])", intent.GATES.sub("", c.text)):
            raise Issue("CAMERA_LOCK", "core2d/1 为固定机位，不能执行镜头运动。")
        if intent.FLASH.search(c.text) or intent.CAMERA.search(c.text):
            raise Issue("UNSUPPORTED_EFFECT", "本配置只支持固定机位，不支持闪烁或摄影机运动。")
        if re.search(
            "跟随|追随|对齐|绕行|跳跃|弹跳|变形|碰撞|破碎|炸开|爆炸|渐变到|变色|变成|变为.*色|曲线|弧线|沿路径|相遇|绕圈|转场|遮罩|瞬移|漂移|摇晃|抖动|弹入|弹出|缩放到原",
            c.text,
        ):
            need("UNSUPPORTED", "未支持该动作，请改用直线平移、等比缩放、旋转或渐变。")
        if re.search("滑入|飞入|移入|进入|滑出|移出|飞出|滑进|飞进|移进", c.text) and not intent.MOTION.search(c.text):
            need("DIRECTION", "请指明从哪一侧进出，例如“从左侧滑入”。")
        actions = c.actions()
        if (
            intent.counter_range(c.text)
            and not any(a == "data.count" for a, _ in actions)
        ):
            actions.append(("data.count", "数值"))
        if not actions:
            # A declaration must consist exclusively of known entity descriptors.
            # Otherwise an unparsed predicate could get silently dropped after an
            # already successful cue ("…然后做<未知动作>").
            residue = reg.OBJECT_RE.sub("", intent.GATES.sub("", c.text))
            residue = reg.ASSET_RE.sub("", residue)
            residue = re.sub(
                r"prefab_[A-Za-z0-9_-]+|#[a-fA-F0-9]{6}|[蓝红绿黄白黑紫橙青粉灰金]色?|"
                r"写着|写|内容为|内容是|名为|文字为|是|为|(?:一个|一只|一张|一颗)|的|小|大|"
                r"静态|放置|放一个|展示|画出|画面中|画|有|[:：\s@()（）=]",
                "",
                residue,
            )
            alarm = re.search(r"警报|告警|警示灯", c.text) and re.fullmatch(
                "响了?|响起了?|真的响了?|触发了?|亮了?|响起|鸣响|鸣响了?", residue
            )
            if (residue and not alarm) or (
                not c.labels
                and not reg.OBJECT_RE.search(c.text)
                and not reg.ASSET_RE.search(c.text)
                and not re.search(r"prefab_[A-Za-z0-9_-]+", c.text)
            ):
                need(
                    "UNSUPPORTED", "未识别此子句的动作或对象。请明确写出平移、淡入、停留、折返、缩放或旋转。"
                )
        aggregate = actions and actions[0][0] in ("data.chart", "data.flow")
        only_hold = actions and all(a == "time.hold" for a, _ in actions)
        if not aggregate and (not only_hold or c.anchor is not None or self._subject_spec(c) is not None):
            node = self.resolve(c, actions)
            if not c.concurrent or self.focus is None:
                self.focus = node
        else:
            node = None
        if not actions:
            if c.seconds is None and node is not None and self.roles[node] != "alarm":
                self.note("DECLARED", "已建立主体，等待动作。", node=node)
                return
            actions = [("time.hold", "显示")]
        self.begin(c)
        if (
            node
            and node not in self.seen
            and self.group_start
            and c.anchor is None
            and not any(a == "appearance.in" for a, _ in actions)
        ):
            self.initial(node, "opacity", 0)
            self.clip(
                "show", node, "opacity", self.frame(self.group_start), self.frame(self.group_start) + 1, 1
            )
        for action, word in actions:
            if (action, tuple(c.labels)) in self.aggregate_bans:
                raise Issue("LOCK_CONFLICT", "该图表或流程已被禁止。")
            if action in ("data.flow", "data.chart") and any(
                kind == action and (not c.labels or set(banned).intersection(c.labels))
                for kind, banned in self.aggregate_bans
            ):
                need("AMBIGUOUS", "图表标签与禁令部分重合，请明确范围。")
            if word != "缩放":
                self.approve(action, word, node)
            _, _, duration, hints, expand = reg.ACTIONS[action]
            seconds = c.seconds or Fraction(str(duration))
            if c.seconds is None:
                if re.search("慢慢|缓缓|缓慢", c.text):
                    seconds *= 2
                elif re.search("快速|突然|迅速", c.text):
                    seconds /= 2
            a, b = self.interval(seconds)
            if expand != "hold":
                getattr(self, expand)(node, c, word, a, b, action)
            g = self.groups[-1]
            g["actions"].append(f"{node or '画面'} {word} [{a},{b})")
            g["hints"].extend(hints.split())
            self.note(
                "CONTROL",
                f"「{word}」→ {action}；{a}–{b - 1} 帧。",
                cue_id=self.current["id"],
                node=node,
                control=action,
                keyword=word,
                frames=[a, b],
                timing="explicit" if c.seconds else "inferred",
            )
        if node:
            self.seen.add(node)

    def plan(self):
        for group in self.groups:
            cue = group["cue"]
            self.span = group["spans"][0]
            _, boosts, denied = self.service.shot_lexicon.match("，".join(group["sources"]))
            candidates = list(dict.fromkeys(group["hints"] + list(boosts)))
            choices, rejects = [], {}
            for i, mid in enumerate(candidates):
                m = self.service.modules_by_id.get(mid)
                if not m:
                    continue
                reasons = reg.blocked_reasons(
                    m, self.history, self.service.transition, self.theme["max_pair_complexity"]
                )
                if mid in denied or mid in self.bans:
                    reasons.append("forbidden")
                if reasons:
                    rejects[mid] = reasons
                else:
                    prior = self.history[-1]["group"] if self.history else ""
                    transition = self.service.transition["probabilities"].get(prior, {}).get(m["group"], 0)
                    choices.append(
                        (-(boosts.get(mid, 0) + transition * 0.2 + 1 / (i + 1)), m["complexity_cost"], mid)
                    )
            if choices:
                cue["module_hint"] = min(choices)[-1]
                self.history.append(self.service.modules_by_id[cue["module_hint"]])
            self.note(
                "CUE",
                "仅提示，不驱动额外图层：" + (cue["module_hint"] or "纯内容"),
                cue_id=cue["id"],
                source_spans=group["spans"],
                candidates=candidates,
                rejected=rejects,
            )

    def collect_ban(self, c):
        negative = reg.NEGATION.search(c.text)
        if not negative:
            return
        if not intent.POLARITY.search(c.text):
            # Keep local “不旋转” and directional corrections (“不向左移动，
            # 改为向右移动”). Other actor-specific 不 statements need scope.
            if (negative.group() == "不" and reg.OBJECT_RE.search(c.text)
                    and not intent.MOTION.search(c.text)):
                need("AMBIGUOUS", "请明确主体的禁令范围，或分开描述两个动作。", c.span)
            return
        keys = intent.ban_keys(c)
        if not keys:
            return  # process() diagnoses an unknown negative predicate.
        aggregates = keys & {"data.chart", "data.flow"}
        if aggregates:
            # Aggregates have no actor node. Their quoted steps/values
            # are not title identities and 出现 must not ban unrelated fades.
            if c.labels:
                self.aggregate_bans.update((action, tuple(c.labels)) for action in aggregates)
            else:
                self.bans.update(aggregates)
            return
        roles = [reg.OBJECT_WORDS[m.group()] for m in reg.OBJECT_RE.finditer(c.text)]
        spec = self._subject_spec(c)
        if (len(roles) > 1 or len(c.labels) > 1
                or len(re.findall(r"#[a-fA-F0-9]{6}|[" + "".join(reg.COLORS) + r"]色", c.text)) > 1
                or (spec and spec["label"] and spec["role"] not in ("title", "caption"))):
            need("AMBIGUOUS", "请分别指明每条禁令的对象和动作。", c.span)
        if spec is None:
            self.bans.update(keys)
        else:
            self.subject_bans.append((spec, keys))

    def build(self, text):
        clauses = intent.parse(text, self.fps)
        for c in clauses:
            self.collect_ban(c)
        for c in clauses:
            self.process(c)
        if any(c.anchor is not None for c in clauses) and len(self.nodes) != 1:
            need("ANCHOR_SCOPE", "绝对起点只支持一个主体，请去掉额外声明。")
        if not self.nodes:
            need("EMPTY", "没有可绘制的主体。请给出圆点、标题、图表、卡片或贴图。")
        if not self.groups:
            self.begin(clauses[0])
            self.interval(Fraction(1))
            self.groups[-1]["actions"].append("静止展示 1 秒")
        self.scene["canvas"]["frames"] = self.frame(self.clock)
        self.plan()
        self.note("DEFAULTS", "未明确指定的颜色取自主题；位置、字号、镜头和动作缺省时长由控件配置给出。")
        validate(self.service, self.scene, self.theme, self.bans)
        board = [
            "# 导演剧本",
            "",
            f"固定机位 · {self.fps} fps · {self.frame(self.clock)} 帧 · {self.frame(self.clock) / self.fps:g} 秒",
            "",
        ]
        if self.scene.get("preview_only"):
            board.append("**仅预览：缺少贴图，以色块占位。**")
        per_id = {clip["id"]: clip for clip in self.scene["clips"]}
        for n in self.nodes.values():
            label = n.get("text", n.get("asset_id", n["type"]))
            label = re.sub(r"([\\`*_<>\[\](){!|#}])", r"\\\1", label.replace("\n", " "))
            board.append(f"- {n['id']}：{label} · {n['fill']} · ({n['x']:.2f}, {n['y']:.2f})")
        for group in self.groups:
            cue = group["cue"]
            a, b = cue["range"]
            board.extend(
                [
                    "",
                    f"## {cue['id']} · {a / self.fps:.3f}–{b / self.fps:.3f} 秒 · {a}–{b - 1} 帧",
                    "；".join(group["actions"]) + "。",
                    "镜头提示：" + (cue["module_hint"] or "延续画面"),
                ]
            )
            for ident in cue["clip_ids"]:
                clip = per_id[ident]
                board.append(
                    f"- {clip['node']}.{clip['property']}：{clip['from']:.6g} → {clip['to']:.6g}，{clip['start']}–{clip['end'] - 1} 帧。"
                )
        return dict(
            status="preview_only" if self.scene.get("preview_only") else "ok",
            scene=self.scene,
            storyboard="\n".join(board),
            diagnostics=self.notes,
        )

    def sprite(self, c, ids, fill):
        text = c.text
        raw_ids = re.findall(r"prefab_[a-zA-Z0-9_-]+", text)
        by_name = [
            key for key, words in reg.ASSET_WORDS.items() if any(word in text for word in words.split())
        ]
        candidates = list(dict.fromkeys(ids or raw_ids or by_name))
        subject = next((w for w in reg.ENTITIES["sprite"][1].split()[7:] if w in text), None)
        if not candidates and not subject and len(self.allowed) == 1:
            candidates = list(self.allowed)
        if len(candidates) > 1:
            need("AMBIGUOUS_ASSET", "有多个可能的贴图，请指定一个本地素材 ID。")
        asset_id = candidates[0] if candidates else None
        asset = reg.digest_asset(asset_id) if asset_id in self.allowed else None
        if not asset:
            self.scene["preview_only"] = True
            missing = asset_id or subject or "未指定的本地素材"
            self.note(
                "MISSING_ASSET",
                "缺少贴图：" + missing + "；使用色块占位，仅可预览。",
                "warning",
                missing_asset=missing,
                fallback="rect",
            )
            node_id = self.add("sprite", "rect", 640, 390, fill, width=160, height=120)
            if asset_id:
                self.sprite_hints[node_id] = asset_id
            return node_id
        if asset not in self.scene["assets"]:
            self.scene["assets"].append(asset)
        factor = 220 / max(asset["width"], asset["height"])
        return self.add(
            "sprite",
            "sprite",
            640,
            390,
            fill,
            asset_id=asset_id,
            width=round(asset["width"] * factor, 2),
            height=round(asset["height"] * factor, 2),
        )

    @staticmethod
    def quantities(text):
        pairs = re.findall(
            r"([+-]?\d+(?:\.\d+)?)\s*(%|万元|亿元|千米|公里|公斤|元|人|件|次|个|米|吨|辆|台|度|万|亿)?", text
        )
        if len({u for _, u in pairs if u}) > 1:
            need("UNIT", "请使用同一单位。")
        suffix = next((u for _, u in pairs if u), "")
        if any(len(n) > 18 or len(n.partition(".")[2]) > 6 or abs(float(n)) > 1e12 for n, u in pairs):
            raise Issue("VALUE_LIMIT", "数字须在 ±10¹² 内、最多 6 位小数。")
        return pairs, suffix

    def counter(self, c, color):
        pairs, suffix = self.quantities(c.text)
        if len(pairs) != 2:
            need("NUMBERS", "请明确给出起止数值，例如“数字从0增长到80%”。")
        decimals = max(len(s.partition(".")[2]) for s, _ in pairs)
        return self.add(
            "counter",
            "counter",
            640,
            390,
            color or self.palette["text"].upper(),
            font="sans-serif",
            size=88,
            value=float(pairs[0][0]),
            suffix=suffix,
            decimals=decimals,
        )

    def count(self, node, c, word, a, b, action):
        pairs, suffix = self.quantities(c.text)
        quantities = list(re.finditer(intent.QUANTITY, c.text))
        if len(quantities) == 2:
            # Known accompanying predicates still run through their own handlers.
            tail = reg.ACTION_RE.sub("", c.text[quantities[-1].end():])
            if not intent.timing_tail(tail):
                need("NUMBERS", "读数终点后含有未解析的操作，请分句说明。")
        if self.nodes[node]["type"] != "counter" or len(pairs) != 2:
            need("NUMBERS", "请给出计数器和明确的起止数值。")
        if float(pairs[0][0]) != self.state[node]["value"] or suffix and suffix != self.nodes[node]["suffix"]:
            need("NUMBERS", "数字变化不连续或单位不同。")
        self.clip("count", node, "value", a, b, float(pairs[1][0]))

    def reveal(self, node, a, b):
        self.initial(node, "opacity", 0)
        self.clip("reveal", node, "opacity", a, b, 1, "outQuad")
        self.seen.add(node)

    def chart(self, node, c, word, a, b, action):
        # Quantities must belong to the data list. Reject unrelated numeric
        # arguments (angles, distances, etc.) before generating any bars.
        body = c.text.partition(word)[2].strip(" 中的:、")
        values = re.match(rf"{intent.QUANTITY}(?:(?:\s*、\s*|\s+){intent.QUANTITY})*", body)
        tail = body[values.end():].strip(" 、") if values else body
        if c.seconds is not None:
            tail = re.sub(r"^(?:用时|用|花费?|耗时|历时|持续)\s+", "", tail)
        tail = intent.SEQUENTIAL.sub("", tail).strip()
        tail = re.sub(r"^(?:一起|一齐)?\s*(?:升起(?:来)?|上升)", "", tail)
        if (not intent.timing_tail(tail) or not aggregate_prefix(c, word)
                or reg.OBJECT_RE.search(c.text) or reg.ASSET_RE.search(c.text)):
            need("CHART_SCOPE", "请将柱状图的数值、升起方式与其他动作分开说明。")
        rise = re.search(r"一起\s*升起(?:来)?", c.text)
        if rise and (c.sequential or not intent.timing_tail(c.text[rise.end():])):
            need("CHART_SCOPE", "请单独指定柱状图一起或依次升起及其时长，其他动作另写。")
        pairs, suffix = self.quantities(c.text)
        if not 1 <= len(pairs) <= 12 or any(float(s) < 0 for s, _ in pairs):
            need("CHART_VALUES", "请提供 1 到 12 个非负数值，例如“柱状图 20、60、90”。")
        n = len(pairs)
        maximum = max(float(s) for s, _ in pairs)
        if suffix == "%" and maximum <= 100:
            maximum = 100
        if maximum == 0:
            maximum = 1
        if c.labels and len(c.labels) != n:
            need("CHART_LABELS", "标签和数值的数量需要一致。")
        for i, (s, _) in enumerate(pairs):
            x = 640 + (i - (n - 1) / 2) * (980 / n)
            h = round(360 * float(s) / maximum, 4)
            start, end = (
                (a + (b - a) * i // n, a + (b - a) * (i + 1) // n)
                if c.sequential
                else (a, b)
            )
            bar = self.add(
                "bar",
                "rect",
                x,
                575,
                px_color(c.text) or self.palette["primary"].upper(),
                width=min(140, 560 / n),
                height=0,
            )
            self.clip("height", bar, "height", start, end, h, "outQuad")
            self.clip("rise", bar, "y", start, end, 575 - h / 2, "outQuad")
            self.seen.add(bar)
            label = (c.labels[i] + " " if c.labels else "") + s + suffix
            name = self.label("value", label, x, 615, size=min(36, max(8, int(910 / n / len(label)))))
            self.reveal(name, start, end)
        self.focus = None

    def flow(self, node, c, word, a, b, action):
        labels = c.labels
        if labels:
            tail = c.text.partition(word)[2]
            tail = re.sub(r"^\s*展示", "", tail)
            tail = intent.SEQUENTIAL.sub("", tail)
            tail = re.sub(r"的顺序|按|出现|显示|淡入|连接|→|->|[:、\s]", "", tail)
            if (not aggregate_prefix(c, word) or not intent.timing_tail(tail) or reg.OBJECT_RE.search(c.text)
                    or reg.ASSET_RE.search(c.text)):
                need("FLOW_SCOPE", "流程标签和其他动作请分开说明。")
        if not labels:
            clean = re.sub(
                "流程图|流程|步骤|依次|出现|显示|淡入|连接|依序|依次|顺序|共|持续|：|:", "", c.text
            )
            labels = [s.strip() for s in re.split("→|->|、|至", clean) if s.strip()]
        if not 2 <= len(labels) <= 7 or any(not s or len(s) > 24 for s in labels):
            need("FLOW_STEPS", "请提供 2 到 7 个流程步骤，例如“流程「输入」→「输出」”。")
        n = len(labels)
        for i, label in enumerate(labels):
            x = 640 + (i - (n - 1) / 2) * (1080 / n)
            start, end = a + (b - a) * i // n, a + (b - a) * (i + 1) // n
            size = min(48, max(8, int(700 / n / len(label))))
            name = self.label("step", label, x, 380, size=size)
            self.reveal(name, start, end)
            if i:
                arrow = self.label(
                    "arrow", "→", x - 540 / n, 380, fill=self.palette["primary"].upper(), size=42
                )
                self.reveal(arrow, start, end)
        self.focus = None
