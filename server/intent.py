"""Small deterministic Chinese animation grammar. Offsets are Unicode code points."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

if __package__:
    from . import control_registry as reg
else:
    import control_registry as reg


class Issue(ValueError):
    def __init__(self, code, message, status="blocked", span=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.span = span


def need(code, message, span=None):
    raise Issue(code, message, "needs_input", span)


NUMBER = r"(?:\d{1,8}(?:\.\d{1,6})?|[零一二两三四五六七八九十百半]{1,5})"
TIME = re.compile(rf"({NUMBER})\s*(毫秒|ms|秒钟|秒|s|帧)(?![a-zA-Z_])", re.I)
SCALE_TARGET = re.compile(r"\s*(?:原来的?|原尺寸的?)?\s*\d+(?:\.\d+)?\s*(?:倍|%|x)", re.I)
ANGLE = re.compile(rf"([+\-−负])?\s*({NUMBER})\s*(度|°|圈)")
PARALLEL = r"与此同时|同时|同步|并且|一边|并(?!未|不)|一起"
# A clause-local "后" only when it follows an explicit duration. It is an
# action boundary, not part of the duration itself.
AFTER_DURATION = r"(?:(?<=秒)|(?<=秒钟)|(?<=帧)|(?<=[sS]))\s*后"
TIME_END = re.compile(TIME.pattern + r"\s*$", TIME.flags)
# Also allow a leading duration, as in “用半秒淡入后停留一秒”.
HOLD = reg.words(reg.ACTIONS["time.hold"][0].split())
BEFORE_HOLD = rf"(?<!最)后(?=\s*(?:{HOLD.pattern})\s*(?i:{TIME.pattern}))"
CHART = reg.words(reg.ACTIONS["data.chart"][0].split())
FLOW = reg.words(reg.ACTIONS["data.flow"][0].split())
CHART_WHEN = r"(?:(?<=升起)|(?<=升起来))时(?!长)"
# "同一时间" is a parallel connector only when it starts a clause (after
# punctuation). Inside "并且在同一时间..." it must remain ordinary text.
SAME_TIME = r"(?<=[，,；;。！？!?\n])\s*同一时间"
JOIN = re.compile(
    rf"[，,。！？!?；;\n|｜]|随后|紧?接着|然后|(?<![不它他她其])再(?!次)|而后|之后|"
    rf"{PARALLEL}|{AFTER_DURATION}|{BEFORE_HOLD}|{CHART_WHEN}|{SAME_TIME}|"
    r"(?<=一起升起)(?=不闪烁)"
)
# After an explicit duration, these act as carriers for that duration, not as
# a new clause or action. This is a closed vocabulary; no surface text is
# replaced, so the clause span still points at the original characters.
TIME_CARRIER = re.compile(
    r"(?:一共|总共|共|合计|总计|累计|加起来|合起来|前后|这个|这一|这|那个|整个|整整|整段|全|全程|过程|"
    r"持续|了|的|时长|时间|用时|为|是|在|用|去|掉|花|花费|花了|费|费时|耗费|耗|长达|足足|历时|耗时|共计|总)+"
)


def timing_tail(tail):
    """After TIME removal, accept only an empty suffix or a duration carrier."""
    carrier = re.sub(r"\s+", "", tail).lstrip("、")
    return not carrier or (len(carrier) <= 20 and bool(TIME_CARRIER.fullmatch(carrier)))


SEQUENTIAL = re.compile(r"依次|依序|逐个|逐一|按(?:此|时间)?顺序")
# Only commas within a typed list can escape the ordinary clause splitter.
# The view has one 「 per quoted label and a nonnumeric marker for durations.
QUANTITY = r"[+-]?\d+(?:\.\d+)?\s*(?:%|万元|亿元|千米|公里|公斤|元|人|件|次|个|米|吨|辆|台|度|万|亿)?"
CHART_LIST = re.compile(
    rf"(?:{CHART.pattern})(?:中|的)?\s*[:，,]?\s*{QUANTITY}"
    rf"(?:\s*[、，,]\s*{QUANTITY})*"
    rf"(?:\s*[，,]\s*(?:(?:{SEQUENTIAL.pattern})\s*)+(?:升起|上升))?"
)
FLOW_LIST = re.compile(
    rf"(?:{FLOW.pattern})\s*[:按]?\s*「(?:\s*(?:[、，,]|→|->)\s*「)+"
    rf"(?:\s*[，,]\s*(?:{SEQUENTIAL.pattern})\s*(?:出现|显示|淡入))?"
)
ORDERED_FLOW = re.compile(
    rf"(?:{FLOW.pattern})\s*(?:{SEQUENTIAL.pattern})\s*(?:出现|显示|淡入)"
    r"\s*[，,]\s*先是\s*「(?:\s*[，,]\s*再是\s*「)*\s*[，,]\s*最后是\s*「"
)


def protect_lists(text, norm):
    """Mark internal separators only. Retain offsets into the untouched source."""
    if not (CHART.search(norm) or FLOW.search(norm)):
        return norm
    view = list(norm)
    for quote in reg.QUOTED.finditer(text):
        view[quote.start()] = "「"
    for time in TIME.finditer(norm):
        view[time.start():time.end()] = "#" * len(time.group())
    view = "".join(view)
    chars = list(norm)
    for pattern in (CHART_LIST, FLOW_LIST, ORDERED_FLOW):
        for match in pattern.finditer(view):
            for i in range(*match.span()):
                if chars[i] in "，,":
                    chars[i] = "、"
            if pattern is ORDERED_FLOW:
                for ordinal in re.finditer("先是|再是|最后是", match.group()):
                    chars[match.start() + ordinal.start():match.start() + ordinal.end()] = " " * len(ordinal.group())
    return "".join(chars)
GATES = re.compile(r"固定机位|镜头固定|机位固定|固定镜头|静止镜头|锁定机位|锁定镜头")
FLASH = re.compile(r"闪光|闪烁|频闪|闪屏|闪白|闪动|爆闪|闪现|频繁闪|闪")
MOTION = re.compile(
    r"(?:[由从自]?[左右上下](?:侧|方|边|边缘)?(?:向|到|至|→|->)[左右上下])|"
    r"(?:[朝向往][左右上下]|[左右上下]移|"
    r"(?:从|由|自)?[左右上下](?:侧|方|边|边缘)?"
    r"(?:(?:滑|移|飞)(?:入|进(?:来|去)?|出(?:来|去)?)|入场|出现|进入|进场|退场))|"
    r"上升|升起|下降|降下|落下|下落|抬升|升高|坠落|向前|前进|后退|上浮|下沉"
)
SPECIAL = re.compile(
    r"奔跑|跑步|走路|行走|步态|跳舞|舞蹈|挥手|口型|骨骼|逐帧|翻跟头|眨眼|说话|张嘴|振翅|打招呼|转身|抬手|走动"
)
CAMERA = re.compile(
    r"推镜|拉镜|摇镜|运镜|推近|拉远|跟拍|镜头移动|镜头推进|慢推|镜头摇|变焦|平移镜头|摇移|推拉|镜头跟随|拉近|摇摄"
)
POLARITY = re.compile(r"不要|禁止|不许|禁用|不得|不可|不能|不用|无需|切勿|勿|禁|别(?!名)|不再")
BANS = {
    "flash": FLASH,
    "camera": CAMERA,
    "rotation": re.compile("旋转|转动|自转"),
    "scale": re.compile("缩放"),
    "motion": re.compile("移动|平移|位移|滑入|飞入|移入|滑出|移出|飞出|滑进|飞进|移进|入场|退场"),
    "opacity": re.compile("透明度|淡入淡出|渐变"),
    "return": re.compile("折返|返回|原路回|回到原位|回到起点|回原位|回到原点"),
    "fade_in": re.compile("淡入|渐入|渐显|渐现|浮现|显现|出现|显示|亮起"),
    "fade_out": re.compile("淡出|渐出|隐去|消失|隐藏|熄灭|渐隐"),
    "alarm": re.compile("警报|告警|警示灯"),
    "count": re.compile("计数|数值变化|递增|增长到|增至|数到|跳到|计数到"),
}
ACTION_TO_BAN = {
    "motion.move": ("motion", "motion.move"),
    "motion.return": ("return", "motion.return"),
    "appearance.in": ("fade_in", "appearance.in"),
    "appearance.out": ("fade_out", "appearance.out"),
    "motion.rotate": ("rotation", "motion.rotate"),
    "motion.grow": ("motion.grow",),
    "motion.shrink": ("motion.shrink",),
    "data.count": ("count", "value", "data.count"),
    "time.hold": ("time.hold",),
    "data.chart": ("data.chart",),
    "data.flow": ("data.flow",),
}


def counter_range(text):
    return (any(reg.OBJECT_WORDS[m.group()] == "counter" for m in reg.OBJECT_RE.finditer(text))
            and bool(re.search("到|至|→", text)))


def ban_keys(clause):
    """Extract all ban targets from a clause using unified BANS + action aliases."""
    negative = reg.NEGATION.search(clause.text)
    if negative:
        before = clause.text[:negative.start()]
        if reg.ACTION_RE.search(before) or MOTION.search(before):
            need("POLARITY_SCOPE", "肯定动作与禁令请分句说明。", clause.span)
    keys = {k for k, pat in BANS.items() if pat.search(clause.text)}
    for action, _ in clause.actions():
        # Keep bare "缩放" as a bidirectional scale ban without adding motion.shrink alone.
        if action == "motion.shrink" and "scale" in keys and not re.search("缩小|变小", clause.text):
            continue
        keys.update(ACTION_TO_BAN.get(action, (action,)))
    if counter_range(clause.text):
        keys.add("count")
    if "count" in keys:
        keys.update(("value", "data.count"))
    return keys


def number(raw):
    if raw == "半":
        return Fraction(1, 2)
    if raw[0].isdigit():
        return Fraction(raw)
    if len(raw) == 1 and raw in "零一二三四五六七八九两":
        return Fraction(2 if raw == "两" else "零一二三四五六七八九".index(raw))
    for char, multiple in (("百", 100), ("十", 10)):
        if char in raw:
            a, b = raw.split(char, 1)
            return (number(a) if a else 1) * multiple + (number(b.lstrip("零")) if b.lstrip("零") else 0)
    need("NUMBER", f"请用阿拉伯数字指定数值：{raw}")


def time_value(m, fps):
    unit = m[2].lower()
    raw = Fraction(number(m[1]))
    if unit == "帧" and raw.denominator != 1:
        raise Issue("FRAME_NUMBER", "按帧计时只能使用整数帧。", span=list(m.span()))
    return raw / (1000 if unit in ("毫秒", "ms") else fps if unit == "帧" else 1)


def duration(m, fps):
    if m is None:
        return None
    value = time_value(m, fps)
    if not 0 < value <= 120:
        raise Issue("TIME_LIMIT", "单项时长须大于 0 且不超过 120 秒。")
    return value


@dataclass(frozen=True)
class Anchor:
    """An absolute clock value, never an action duration. Offsets point to the original text."""

    at: Fraction
    start: int
    end: int


# Tokenize an absolute start before ordinary duration parsing. The time token
# itself is shared; only its immediate grammatical context chooses the role.
START_PREFIX = re.compile(r"(?:开始于|起始于|起点为|起点是|从|自|在)?\s*第?\s*$")
START_SUFFIX = re.compile(r"\s*(?:起算|开始|起(?!点)|时刻|时(?!长|间)|处)")
DURATION_TAIL = re.compile(r"\s*(?:以?内|之内|里|之中|中|期间|间|后)")
INVALID_TIME = re.compile(
    r"(?:[-−负]\s*(?:第\s*)?|(?<!\d)\.)(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十百半]+)\s*(?:秒|毫秒|ms|s|帧)"
    r"|\d{9,}(?:\.\d+)?\s*(?:秒|毫秒|ms|s|帧)|\d+\.\d{7,}\s*(?:秒|毫秒|ms|s|帧)",
    re.I,
)


def split_anchor(norm, fps):
    """Remove at most one anchor from the masked token view, without shifting offsets."""
    rate = re.search(r"\d+\s*(?:帧\s*[/／]\s*秒|fps)", norm, re.I)
    if rate:
        need("FPS_OPTION", "请用请求参数 fps 指定帧率，正文只写动作、起点和时长。", list(rate.span()))
    malformed = INVALID_TIME.search(norm)
    if malformed:
        raise Issue("TIME_LIMIT", "时间不能为负，整数最多 8 位，小数最多 6 位。", span=list(malformed.span()))
    anchor = None
    for m in TIME.finditer(norm):
        # Slice to a bounded window: the prefix is short even in a long script.
        left = norm[max(0, m.start() - 32):m.start()]
        prefix = START_PREFIX.search(left)
        start = m.start() - len(prefix[0].lstrip())
        tag = prefix[0].strip()
        after = norm[m.end():]
        suffix = START_SUFFIX.match(after)
        if DURATION_TAIL.match(after) and tag in ("", "在"):
            # "在…秒内" is a duration. "…秒后停留" is the existing boundary grammar.
            continue
        if not tag and not suffix:
            continue
        if not tag and re.search(r"(?:用时|历时|持续|时长|花费|耗时|用|花)\s*$", left):
            need("AMBIGUOUS_START", "时间同时带有时长和起点标记，请分开说明。", list(m.span()))
        end = m.end() + (suffix.end() if suffix else 0)
        span = [start, end]
        if anchor is not None:
            need("MULTIPLE_STARTS", "一个动作只能指定一个绝对起点。", span)
        if (DURATION_TAIL.match(after) or re.match(r"\s*(?:到|至|[-~～]|之前|以前|左右)", norm[end:])
                or re.search(r"(?:大约|约|大概|早于|晚于|最早|最迟|不早于|不晚于)\s*$", norm[:start])):
            need("AMBIGUOUS_START", "请给明确起点和持续时间，不使用时间范围或近似起点。", span)
        value = time_value(m, fps)
        if not 0 <= value < 120:
            raise Issue("START_LIMIT", "起点须在 0 秒至 120 秒之间，不含 120 秒。", span=span)
        anchor = Anchor(value, start, end)
    if anchor:
        norm = norm[:anchor.start] + " " * (anchor.end - anchor.start) + norm[anchor.end:]
    # Missing, vague or unsupported units must not silently become default durations.
    unresolved = re.search(r"第\s*(?:[几某NnXx\d零一二两三四五六七八九十百半.]+\s*(?:秒|毫秒|帧|分钟|分|时|[sm]|\s*起))"
                           r"|(?:从|自|在)\s*(?:几|某|[NnXx])\s*(?:秒|毫秒|帧)"
                           r"|(?:从|自|在)\s*\d+(?:\.\d+)?\s*(?:分钟|分|小时|点钟|:)", norm)
    if unresolved:
        need("AMBIGUOUS_START", "起点不明确，请用秒、毫秒或整数帧指定。", list(unresolved.span()))
    return norm, anchor


@dataclass
class Clause:
    span: list
    source: str
    text: str
    labels: list
    concurrent: bool
    seconds: Fraction | None
    anchor: Anchor | None = None
    duration_span: list[int] | None = None

    @property
    def sequential(self):
        return bool(SEQUENTIAL.search(self.text))

    def actions(self):
        found = []
        for m in reg.ACTION_RE.finditer(self.text):
            word = m.group()
            # Apply the same slot checks to actions and bans. Never infer a
            # default enlargement from placement (“放到左边”) or a spin from 转场.
            if word in ("缩到", "缩为", "缩至", "放到"):
                target = SCALE_TARGET.match(self.text, m.end())
                placement = word == "放到" and self.text[:m.start()].rstrip().endswith(
                    ("播", "回", "摆", "存", "投", "置", "快", "慢", "倒", "重", "连")
                )
                if placement or not target or not timing_tail(self.text[target.end():]):
                    need("SCALE_AMBIGUOUS", f"请在“{word}”后给出明确的目标倍数或百分比。", self.span)
            elif word == "歇" and not timing_tail(self.text[m.end():]):
                need("UNSUPPORTED", "请单独说明停顿时长。", self.span)
            elif word.startswith(("顺时针转", "逆时针转")):
                tail = self.text[m.end():].lstrip()
                if word.endswith("转") and tail.startswith(("动", "半圈", "一圈")):
                    # Keep pre-existing longer predicates and their diagnostics.
                    word = "转动" if tail.startswith("动") else "转" + tail[:2]
                elif not ANGLE.match(tail) and (tail or not reg.NEGATION.search(self.text)):
                    need("ANGLE_REQUIRED", "请在顺时针转或逆时针转后明确角度或圈数。", self.span)
            found.append((m.start(), reg.ALIASES[word], word))
        found += [(m.start(), "motion.move", m.group()) for m in MOTION.finditer(self.text)]
        aggregates = [(a, w) for _, a, w in found if a in ("data.chart", "data.flow")]
        if aggregates:
            allowed = ("升起", "上升") if aggregates[0][0] == "data.chart" else ("出现", "显示", "淡入")
            if (len(aggregates) != 1 or len(found) > 2
                    or any(w not in allowed and (a, w) not in aggregates for _, a, w in found)):
                need("DATA_SCOPE", "图表或流程不能与其他动作共用一个子句。", self.span)
            return aggregates
        actions = {}
        for _, a, w in sorted(found):
            if a == "motion.rotate" and a in actions and not reg.NEGATION.search(self.text):
                need("ANGLE_CONFLICT", "同一子句包含多次旋转，请用“再”分开。", self.span)
            if a == "motion.move" and MOTION.fullmatch(w):
                if a in actions and MOTION.fullmatch(actions[a]):
                    raise Issue("MOTION_CONFLICT", "同一子句包含多段方向，请用“再”或“同时”分开。")
                actions[a] = w
            else:
                actions.setdefault(a, w)
        return list(actions.items())


def parse(text, fps):
    """Mask all quoted material *before* detecting operators or new clauses."""
    masked = reg.mask_quotes(text)
    if re.search('[「」『』“”"‘’《》]', masked):
        need("QUOTE", "标题或字幕的引号没有配对。")
    # Full-width ASCII maps one-to-one so original character offsets remain valid.
    norm = "".join(chr(ord(c) - 0xFEE0) if "！" <= c <= "～" and c not in "！？，；｜" else c for c in masked)
    norm, anchor = split_anchor(norm, fps)
    norm = protect_lists(text, norm)
    # "镜头同时向右摇移" is a request to move the camera, not the current actor.
    for lens in re.finditer(
        r"(?<!固定)(?:摄影机|摄像机|机位|镜头)(?:同时|同步)?(?:向[上下左右])?"
        r"(?:移动|推|摇|拉|转|平移|缩放|[顺逆]时针转|放到|缩[到为至])",
        norm,
    ):
        if not reg.NEGATION.search(norm[max(lens.start() - 3, 0) : lens.start()]):
            raise Issue("CAMERA_LOCK", "core2d/1 为固定机位，不能执行镜头运动。", span=list(lens.span()))
    result, start, parallel = [], 0, False
    second_side = None
    boundaries = [*JOIN.finditer(norm), None]
    for index, m in enumerate(boundaries):
        end = m.start() if m else len(text)
        if m:
            # The first 一边 belongs to the current subject. Only its paired
            # connector can join the second action to this cue.
            if m.group() == "一边" and index != second_side:
                mate = index + 1
                if boundaries[mate] and boundaries[mate].group() in ("，", ","):
                    mate += 1
                if (not boundaries[mate] or boundaries[mate].group() != "一边"
                        or not norm[m.end():boundaries[index + 1].start()].strip()):
                    need("PARALLEL_SCOPE", "请用“一边…一边…”明确两项并行动作。", list(m.span()))
                right_boundary = boundaries[mate + 1]
                left = norm[m.end():boundaries[index + 1].start()]
                right = norm[boundaries[mate].end():right_boundary.start() if right_boundary else len(norm)]
                if not all(reg.ACTION_RE.search(side) or MOTION.search(side) for side in (left, right)):
                    need("PARALLEL_SCOPE", "一边…一边…的两侧都需要动作。", list(m.span()))
                second_side = mate
                continue
            # “一起升起” describes the bars of one chart. A following “时”
            # can then introduce a distinct actor in the same parallel group.
            if m.group() == "一起" and CHART.search(norm, start, end):
                following = boundaries[index + 1]
                tail = norm[m.end():following.start() if following else len(norm)]
                # Keep a trailing restriction separate so it cannot negate the chart.
                if tail.lstrip().startswith("升起") and not reg.NEGATION.search(tail):
                    continue
            if m.group() == "时" and not CHART.search(norm, start, end):
                continue
            if m.group().strip() == "后":
                if HOLD.match(norm[m.end():].lstrip()):
                    if reg.NEGATION.search(norm, start, end):
                        continue
                elif not TIME_END.search(norm, start, end):
                    continue
        src = text[start:end]
        tokens = norm[start:end].strip()
        labels = [a.group()[1:-1] for a in reg.QUOTED.finditer(src)]
        if tokens or labels:
            times = list(TIME.finditer(tokens))
            if len(times) > 1:
                need("MULTIPLE_TIMES", "同一子句给出多个时长，请用“再”或“同时”分开。", [start, end])
            sec = duration_span = None
            if times:
                offset = start + len(norm[start:end]) - len(norm[start:end].lstrip())
                duration_span = [offset + times[0].start(), offset + times[0].end()]
                try:
                    sec = duration(times[0], fps)
                except Issue as error:
                    error.span = duration_span
                    raise
            stripped = TIME.sub(" ", tokens).strip()
            if stripped in ("在", "用") and sec is not None:
                stripped = ""
            carrier = re.sub(r"\s+", "", stripped)
            same_duration = (
                carrier == "也是" and len(result) >= 2 and result[-1].concurrent
                and result[-2].seconds == sec and text[result[-1].span[1]:start].strip() in ("，", ",")
            )
            if (
                anchor is None
                and sec is not None
                and result
                and not labels
                and (not carrier or same_duration or (len(carrier) <= 20 and TIME_CARRIER.fullmatch(carrier)))
                and not parallel
            ):
                if result[-1].seconds is not None:
                    need("MULTIPLE_TIMES", "动作时长有冲突。", [start, end])
                result[-1].seconds = sec
                result[-1].duration_span = duration_span
                result[-1].span[1] = end
                result[-1].source = text[result[-1].span[0] : end]
            else:
                result.append(Clause([start, end], src, stripped, labels, parallel, sec,
                                     duration_span=duration_span))
            parallel = False
        if m:
            mark = m.group().strip()
            parallel |= bool(re.fullmatch(PARALLEL, mark)) or mark in ("同一时间", "时")
            start = m.end()
        if len(result) > 128:
            raise Issue("CLAUSE_LIMIT", "最多 128 个子句。", span=[start, len(text)])
    if anchor:
        return bind_anchor(result, anchor)
    # A comma can separate the timed subject from its only predicate even
    # without an absolute start. Never cross a sequential/parallel connector.
    if len(result) == 2:
        subject, action = result
        if (subject.seconds is not None and not subject.actions() and not action.concurrent
                and action.seconds is None and len(action.actions()) == 1
                and text[subject.span[1]:action.span[0]].strip() in ("，", ",")
                and not reg.NEGATION.search(subject.text + action.text)
                and not reg.OBJECT_RE.search(action.text) and not action.labels
                and TIMED_SUBJECT.search(subject.text)):
            subject.text = TIMED_SUBJECT.sub("", subject.text).strip()
            action.seconds, subject.seconds = subject.seconds, None
            action.duration_span = subject.duration_span
            if not subject.text and not subject.labels:
                result = [action]
    return result


TIMED_SUBJECT = re.compile(r"(?:用时|持续|历时|花费|用|花|耗时|时长为|在\s*(?:以内|内|里|之内|中|之中)?)\s*$")


def bind_anchor(clauses, anchor):
    """Bind detached timing to a single action, never merge opaque prose into that action."""
    target = timed = None
    kept = []
    for c in clauses:
        negative = reg.NEGATION.search(c.text)
        if negative or GATES.fullmatch(c.text):
            if negative and not ban_keys(c):
                need("UNSUPPORTED", "不能确定否定的是哪个动作，请明确对象和动作。", c.span)
            if c.seconds is not None or c.span[0] <= anchor.start < c.span[1]:
                need("AMBIGUOUS_START", "时间与禁令或机位声明混在一起，请单独说明动作。", c.span)
            kept.append(c)
            continue
        if c.seconds is not None:
            if timed is not None:
                need("MULTIPLE_TIMES", "单个动作不能有多个持续时长。", c.span)
            timed = c
        actions = c.actions()
        if not actions and counter_range(c.text):
            actions = [("data.count", "数值")]
        # Clause.actions normally merges aliases. Do not merge a repeated
        # predicate or an extra actor into an anchored cue.
        verbs = list(reg.ACTION_RE.finditer(c.text))
        actors = {reg.OBJECT_WORDS[m.group()] for m in reg.OBJECT_RE.finditer(c.text)}
        if (c.concurrent or len(actions) > 1 or len(verbs) > 1 or len(actors) > 1
                or (actions and target is not None)):
            need("ANCHOR_SCOPE", "绝对起点暂只支持一个对象的单个动作，不能并行或串联。", c.span)
        if actions:
            if actions[0][0] in ("data.chart", "data.flow"):
                need("ANCHOR_SCOPE", "图表或流程包含多个子对象，暂不支持绝对起点。", c.span)
            target = c
        elif c.seconds is not None:
            # Keep any subject as its own declaration. It still goes through
            # Compiler.process, which checks for an unknown predicate.
            carrier = re.sub(r"\s+", "", c.text)
            if not c.labels and (not carrier or (len(carrier) <= 20 and TIME_CARRIER.fullmatch(carrier))):
                continue
            c.text = TIMED_SUBJECT.sub("", c.text).strip()
            if not c.text and not c.labels:
                continue
        kept.append(c)
    if target is None:
        need("ANCHOR_ACTION", "绝对起点需要一个明确的可执行动作。", [anchor.start, anchor.end])
    if timed and timed is not target:
        target.seconds, timed.seconds = timed.seconds, None
        target.duration_span = timed.duration_span
    target.anchor = anchor
    return kept
