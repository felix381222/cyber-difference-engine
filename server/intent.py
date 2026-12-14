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
PARALLEL = r"与此同时|同时|同步|并且|一边|并(?!未|不)|一起"
JOIN = re.compile(rf"[，,。！？!?；;\n|｜]|随后|接着|然后|(?<![不它他她其])再(?!次)|而后|之后|{PARALLEL}")
GATES = re.compile(r"固定机位|镜头固定|机位固定|固定镜头|静止镜头|锁定机位|锁定镜头")
FLASH = re.compile(r"闪光|闪烁|频闪|闪屏|闪白|闪动|爆闪|闪现|频繁闪|闪")
MOTION = re.compile(
    r"(?:[由从]?[左右上下](?:侧|方|边)?(?:向|到|至|→|->)[左右上下])|"
    r"(?:[朝向往][左右上下]|[左右上下]移|(?:从|由)?[左右上下](?:侧|方|边)?(?:滑入|移入|飞入|入场|出现|进入|进场|滑出|移出|飞出|退场))|"
    r"上升|升起|下降|降下|落下|下落|抬升|升高|坠落|向前|前进|后退|上浮|下沉"
)
SPECIAL = re.compile(
    r"奔跑|跑步|走路|行走|步态|跳舞|舞蹈|挥手|口型|骨骼|逐帧|翻跟头|眨眼|说话|张嘴|振翅|打招呼|转身|抬手|走动"
)
CAMERA = re.compile(
    r"推镜|拉镜|摇镜|运镜|推近|拉远|跟拍|镜头移动|镜头推进|慢推|镜头摇|变焦|平移镜头|摇移|推拉|镜头跟随|拉近|摇摄"
)
POLARITY = re.compile(r"不要|禁止|不许|禁用|勿|禁|别|不再")
BANS = {
    "flash": FLASH,
    "camera": CAMERA,
    "rotation": re.compile("旋转|转动|自转"),
    "scale": re.compile("放大|缩小|缩放"),
    "motion": re.compile("移动|平移|位移"),
    "opacity": re.compile("透明度|淡入淡出|渐变"),
    "return": re.compile("折返|返回"),
    "fade_in": re.compile("淡入|渐入"),
    "fade_out": re.compile("淡出|渐出"),
    "alarm": re.compile("警报|告警|警示灯"),
}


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


def duration(m, fps):
    if m is None:
        return None
    unit = m[2].lower()
    value = number(m[1]) / (1000 if unit in ("毫秒", "ms") else fps if unit == "帧" else 1)
    if not 0 < value <= 120:
        raise Issue("TIME_LIMIT", "单项时长须大于 0 且不超过 120 秒。")
    return value


@dataclass
class Clause:
    span: list
    source: str
    text: str
    labels: list
    concurrent: bool
    seconds: Fraction | None

    def actions(self):
        found = [(m.start(), reg.ALIASES[m.group()], m.group()) for m in reg.ACTION_RE.finditer(self.text)]
        found += [(m.start(), "motion.move", m.group()) for m in MOTION.finditer(self.text)]
        if any(a in ("data.chart", "data.flow") for _, a, _ in found):
            return [(a, w) for _, a, w in found if a in ("data.chart", "data.flow")][:1]
        actions = {}
        for _, a, w in sorted(found):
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
    # Numerical comma-separated chart values are data, not new actors.
    norm = re.sub(r"(?<=[0-9%])[，,](?=\s*\d+(?:\.\d+)?(?![0-9.])(?!(?:\s*)(?:秒|s|帧|毫秒|ms)))", "、", norm)
    # "镜头同时向右摇移" is a request to move the camera, not the current actor.
    for lens in re.finditer(
        r"(?<!固定)(?:摄影机|摄像机|机位|镜头)(?:同时|同步)?(?:向[上下左右])?(?:移动|推|摇|拉|转|平移|缩放)",
        norm,
    ):
        if not reg.NEGATION.search(norm[max(lens.start() - 3, 0) : lens.start()]):
            raise Issue("CAMERA_LOCK", "core2d/1 为固定机位，不能执行镜头运动。", span=list(lens.span()))
    result, start, parallel = [], 0, False
    for m in [*JOIN.finditer(norm), None]:
        end = m.start() if m else len(text)
        if start < end and text[start:end].strip():
            src = text[start:end]
            tokens = norm[start:end].strip()
            labels = [a.group()[1:-1] for a in reg.QUOTED.finditer(src)]
            if re.search(r"[-−]\s*\d+(?:\.\d+)?\s*(?:秒|ms|s|帧)|\d{9,}\s*(?:秒|ms|s|帧)", tokens):
                raise Issue("TIME_LIMIT", "请检查时间范围。", span=[start, end])
            if re.search(r"\d+\.\d{7,}\s*(秒|s|帧|毫秒|ms)", tokens):
                raise Issue("TIME_LIMIT", "时间精度最多 6 位小数。", span=[start, end])
            times = list(TIME.finditer(tokens))
            if len(times) > 1:
                need("MULTIPLE_TIMES", "同一子句给出多个时长，请用“再”或“同时”分开。", [start, end])
            sec = duration(times[0], fps) if times else None
            stripped = TIME.sub(" ", tokens).strip()
            if stripped in ("在", "用") and sec is not None:
                stripped = ""
            if (
                sec is not None
                and result
                and re.fullmatch(
                    r"(?:共|用时|持续|时长|共计|历时|总时长|用时为|时间为|耗时|为|在|用)?", stripped
                )
                and not parallel
            ):
                if result[-1].seconds is not None:
                    need("MULTIPLE_TIMES", "动作时长有冲突。", [start, end])
                result[-1].seconds = sec
                result[-1].span[1] = end
                result[-1].source = text[result[-1].span[0] : end]
            else:
                result.append(Clause([start, end], src, stripped, labels, parallel, sec))
            parallel = False
        if m:
            parallel |= bool(re.fullmatch(PARALLEL, m.group()))
            start = m.end()
        if len(result) > 128:
            raise Issue("CLAUSE_LIMIT", "最多 128 个子句。", span=[start, len(text)])
    return result
