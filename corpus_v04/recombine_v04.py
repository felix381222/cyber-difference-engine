#!/usr/bin/env python3
"""Step 2 (v0.4): Neutral scene (60/15/15) & outer-frame (>=8/slot) recombination.

Produces 10,000 documents (~42,000 beats) in diffengine.beats.v2 schema:
  - corpus_v04/data_v04/train.jsonl       (8,000 docs)
  - corpus_v04/data_v04/validation.jsonl  (1,000 docs)
  - corpus_v04/data_v04/test.jsonl        (1,000 docs)
  - corpus_v04/data_v04/manifest.json     (SHA-256, counts, neutrality check)

Strictly preserves every kernel's labels verbatim from kernels_split_v04.jsonl.
Zero tension/tempo cue words in scenes or outer frames.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
SPLIT_KERNELS = HERE / ("ds_v06/kernels_split_v06d.jsonl" if (HERE / "ds_v06/kernels_split_v06d.jsonl").exists() else "ds_v06/kernels_split_v06b.jsonl")
OUT_DIR = HERE / "data_v04"
RULE_PATH = OUT_DIR / "split_rule_v04.json"

SCHEMA = "diffengine.beats.v2"
RECIPE = "v04-neutral-recombination-12-6-6"
DEFAULT_SEED = 20261209
COUNTS = {"train": 8000, "validation": 1000, "test": 1000}
STYLES = ("narrative", "poetry", "popular_science", "cyber_monologue")
TIERS = ("weak", "mid", "strong")

# 60 train / 15 validation / 15 test completely disjoint, neutral physical scenes
SCENES: dict[str, tuple[str, ...]] = {
    "train": (
        "换乘厅", "雨棚下", "钟楼机房", "废弃影院", "夜班车间", "玻璃诊室",
        "海边仓库", "地下档案馆", "测绘间", "小剧场后台", "水处理实验台", "楼顶温室",
        "纸样室", "轨道边检站", "电台值班室", "天气站", "老码头控制室", "邮检室",
        "矿井模型室", "暗房", "零件库房", "电梯测试井", "船坞值守台", "光学演示台",
        "蒸汽泵房", "老式排版间", "配电中枢", "铁路信号楼", "钟表修理铺", "冷链调度室",
        "港口灯塔室", "声学消音室", "纺织打样间", "水文观测井", "胶片洗印廊", "地铁检修坑",
        "气象气球棚", "图书修补室", "精密天平间", "旧式电话局", "机车整备所", "锅炉仪表间",
        "标本制作台", "货场磅房", "防波堤观测棚", "印刷装订间", "电缆竖井口", "盐田值班亭",
        "塔吊中转平台", "地下配水廊", "航空仪表间", "木模存放库", "玻璃吹制坊", "滤光片储藏柜",
        "风力塔基室", "农机修理间", "船舶轮机廊", "矿灯充电室", "信号中继站", "制冰车间",
    ),
    "validation": (
        "高架养护亭", "轮船厨房", "皮影工作室", "岩洞监测口", "河堤试验船",
        "室外光伏棚", "风洞控制廊", "制图晒蓝室", "索道上站房", "古籍微缩室",
        "渡轮候船廊", "气象雷达室", "铁道道口房", "水库溢洪廊", "陶瓷烧成间",
    ),
    "test": (
        "纸桥展馆", "邮轮顶层", "天文站副楼", "渡口造浪池", "舞台绳架旁",
        "旧日集市", "水闸启闭室", "标本陈列库", "雷达校准台", "老厂播音室",
        "轮渡驾驶台", "矿区调度廊", "植物蜡叶室", "船闸值班房", "石拱桥引道",
    ),
}

# 8 neutral frames per (split, style, slot), strictly disjoint across splits.
# Zero intensity/speed cue words.
FRAMES: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]]] = {
    "train": {
        "narrative": (
            (
                "那天我到{p}时，{event}。", "故事先从{p}说起：{event}。", "我刚到{p}就看见，{event}。",
                "推开{p}的门那会儿，{event}。", "沿着走廊拐进{p}，{event}。", "站在{p}门口，{event}。",
                "进入{p}的这一刻，{event}。", "在{p}的过道边，{event}。",
            ),
            (
                "随后，{event}。", "再看一眼，{event}。", "再往下看，{event}。",
                "过了一会儿，{event}。", "紧接着，{event}。", "视线移过去时，{event}。",
                "同一排位置上，{event}。", "旁边的台面上，{event}。",
            ),
            (
                "我记得最后，{event}。", "离开前又看了一眼：{event}。", "临走前，{event}。",
                "回头关灯时，{event}。", "退出{p}之前，{event}。", "最后留下的画面里，{event}。",
                "合上门之前，{event}。", "记到末尾时，{event}。",
            ),
        ),
        "poetry": (
            (
                "{p}的窗边／{event}。", "写给{p}的第一行：{event}。", "{p}的纸页上／{event}。",
                "把{p}折进信封／{event}。", "目光先落到{p}：{event}。", "在{p}的角落里／{event}。",
                "从{p}这一格起笔：{event}。", "{p}的边线以内／{event}。",
            ),
            (
                "把这一格留给画面：{event}。", "换到下一行／{event}。", "另半张纸上，{event}。",
                "折痕旁边写着：{event}。", "灯影落处／{event}。", "隔着一页纸，{event}。",
                "行间空隙里：{event}。", "转向背面时／{event}。",
            ),
            (
                "合上册页以前／{event}。", "余白留给末尾：{event}。", "最后一格写着／{event}。",
                "页脚停在这一行／{event}。", "落款之前：{event}。", "把这一页夹起／{event}。",
                "记到纸尾时：{event}。", "终章这一行／{event}。",
            ),
        ),
        "popular_science": (
            (
                "以{p}的演示为例：{event}。", "先看{p}这组样本：{event}。", "本次把观测点设在{p}：{event}。",
                "在{p}的标准场景里：{event}。", "把装置置于{p}中：{event}。", "选取{p}作为观测对象：{event}。",
                "在{p}的常规记录里：{event}。", "从{p}的起始截面看：{event}。",
            ),
            (
                "把镜头留在示意区域：{event}。", "可将下一步独立记录：{event}。", "记录表还有一项：{event}。",
                "只看变化发生的位置，{event}。", "放大局部状态可见：{event}。", "继续追踪下一组读数：{event}。",
                "对照下一格样本：{event}。", "在相邻观测点上：{event}。",
            ),
            (
                "末次读数采用同一口径：{event}。", "实验记录最后保留一帧：{event}。", "本轮演示定格在：{event}。",
                "总结观测边界时可见：{event}。", "最终比对结果显示：{event}。", "本阶段采样结束于：{event}。",
                "末项数据标注为：{event}。", "闭环核验的末帧是：{event}。",
            ),
        ),
        "cyber_monologue": (
            (
                "本次巡检坐标：{p}。{event}。", "我是{p}的值班终端。{event}。", "开机时我在{p}，{event}。",
                "自检定位到{p}扇区：{event}。", "差分机日志锚点{p}：{event}。", "端口接通{p}节点：{event}。",
                "当前挂载目录为{p}：{event}。", "主线索引指向{p}：{event}。",
            ),
            (
                "我把这段缓冲写入本地：{event}。", "寄存器保留了这一拍：{event}。", "有一帧落进审计窗口：{event}。",
                "缓存区读出下一条：{event}。", "总线继续向前翻页：{event}。", "下一行日志显示：{event}。",
                "指针移到相邻地址：{event}。", "本地回放切到这一段：{event}。",
            ),
            (
                "退出前保留的回执：{event}。", "末尾署我自己的号：{event}。", "写入穿孔带末行：{event}。",
                "休眠前最后一次采样：{event}。", "归档前最后一行记录：{event}。", "断开总线前我看见：{event}。",
                "封存快照的末帧是：{event}。", "结束巡检前的附注：{event}。",
            ),
        ),
    },
    "validation": {
        "narrative": (
            (
                "说到{p}，有个细节得先交代：{event}。", "我们从{p}的入口望进去，{event}。",
                "路过{p}那段路时，{event}。", "刚在{p}站定脚，{event}。",
                "那回进到{p}里头，{event}。", "在{p}窗台附近，{event}。",
                "值班表排到{p}那天，{event}。", "绕过{p}的隔墙，{event}。",
            ),
            (
                "后来有人指给我看，{event}。", "转过身去时，{event}。", "往前迈了两步，{event}。",
                "等我抬头再瞧，{event}。", "靠里头那一段，{event}。", "紧挨着那处地方，{event}。",
                "换了个站位后，{event}。", "另一头的台架上，{event}。",
            ),
            (
                "离那地方远了，我仍想起：{event}。", "过了一夜，留下的画面是：{event}。",
                "收队清点完，{event}。", "转身走出过道时，{event}。",
                "临别回头望了一眼，{event}。", "笔记本最后记着：{event}。",
                "锁上外门那会儿，{event}。", "当天结束前，{event}。",
            ),
        ),
        "poetry": (
            (
                "{p}像没翻过去的一面／{event}。", "把{p}剪下来折起：{event}。",
                "{p}的檐下写着／{event}。", "从{p}的窗格望出去：{event}。",
                "{p}留在信纸顶端／{event}。", "用铅笔圈出{p}：{event}。",
                "{p}的轮廓以内／{event}。", "沿着{p}的灰线：{event}。",
            ),
            (
                "影子斜着落笔：{event}。", "旧页还留着一段空白／{event}。",
                "墨线拐向另一边：{event}。", "翻过这半页／{event}。",
                "夹在书签旁的是：{event}。", "两行字之间／{event}。",
                "窗格移了一寸：{event}。", "纸背透出这一句／{event}。",
            ),
            (
                "我把一角压在窗底／{event}。", "这一页最后一笔是：{event}。",
                "收笔在行末／{event}。", "折起页脚之前：{event}。",
                "留到天明的一句／{event}。", "信封封口前写着：{event}。",
                "最后一栏的注脚／{event}。", "合卷时的画面：{event}。",
            ),
        ),
        "popular_science": (
            (
                "借{p}的一次演练把过程拆开：{event}。", "假定演示设在{p}，这一步可见：{event}。",
                "将观测框架移至{p}：{event}。", "在{p}的对照条件下：{event}。",
                "先在{p}建立基线视图：{event}。", "以{p}的切片作为起点：{event}。",
                "观察{p}的初始断面：{event}。", "把传感器布设于{p}：{event}。",
            ),
            (
                "下一次取样沿用同一视角：{event}。", "现在把注意力移向另一处局部：{event}。",
                "第二组读数对应的是：{event}。", "切换至侧面通道可见：{event}。",
                "在同一时间轴上继续记录：{event}。", "将镜头对准相邻单元：{event}。",
                "下一格采样显示：{event}。", "按序列进入下一观测段：{event}。",
            ),
            (
                "结论以最后一次观测为边界：{event}。", "最后补记一个现象：{event}。",
                "末段采样以此收尾：{event}。", "整组观测的终止状态为：{event}。",
                "复核记录表的末项是：{event}。", "本次演示的收口画面：{event}。",
                "最终归档的片段为：{event}。", "观测序列结束于：{event}。",
            ),
        ),
        "cyber_monologue": (
            (
                "索引重建。坐标压缩为三字节：{p}。{event}。", "我只保留了{p}的局部地图：{event}。",
                "离线节点挂载于{p}：{event}。", "通道一指向{p}区域：{event}。",
                "待机唤醒坐标为{p}：{event}。", "本次巡检起始于{p}：{event}。",
                "日志头标记着{p}：{event}。", "读头停在{p}对应的磁道：{event}。",
            ),
            (
                "往后翻一条还是我：{event}。", "尚可向离线日志追缴一帧：{event}。",
                "校验位通过，下一条是：{event}。", "镜像区同步出新片段：{event}。",
                "队列弹出下一格信号：{event}。", "时钟脉冲推到下一拍：{event}。",
                "寄存器切到备用页：{event}。", "回放指针落在此处：{event}。",
            ),
            (
                "报告未上传，我先签字：{event}。", "关机指令之后还有一条：{event}。",
                "离线缓存的末条记录：{event}。", "断开电源前的最后读数：{event}。",
                "封箱前留在顶层的日志：{event}。", "写完这一行便转入待机：{event}。",
                "本次值守的结尾帧：{event}。", "留给下一班终端的附记：{event}。",
            ),
        ),
    },
    "test": {
        "narrative": (
            (
                "有人捎话来，让我去{p}看一看：{event}。", "我把路线改经{p}，过去后发现{event}。",
                "那天午后绕道{p}，{event}。", "推开{p}侧门进去，{event}。",
                "走到{p}的廊道尽头，{event}。", "刚在{p}放下手里的包，{event}。",
                "沿着指示牌找到{p}时，{event}。", "在{p}的拐角站住，{event}。",
            ),
            (
                "沿这条路线再走两步，{event}。", "那时没人开口，倒是{event}。",
                "顺着栏杆往里看，{event}。", "过了片刻，{event}。",
                "换到对面看过去，{event}。", "稍后一侧的架子上，{event}。",
                "顺手拨开挡板，{event}。", "目光落回正前方时，{event}。",
            ),
            (
                "至今我记得最清楚的一处是：{event}。", "临离开前，只有{event}。",
                "走下台阶前我又望了一眼：{event}。", "回到外头街口时，脑海里还是{event}。",
                "把门带上之前，{event}。", "最后抄进本子里的句子是：{event}。",
                "返程前记下的末一幕：{event}。", "收起证件离开时，{event}。",
            ),
        ),
        "poetry": (
            (
                "拂去{p}表面的灰／露出{event}。", "我借{p}的一点空处落款：{event}。",
                "{p}的石阶之上／{event}。", "把{p}描进稿纸第一格：{event}。",
                "{p}的门框框住了／{event}。", "从{p}的阴影边起行：{event}。",
                "{p}的旧名写在页眉／{event}。", "在{p}的回廊里写下：{event}。",
            ),
            (
                "一行写在背面／{event}。", "顺着折线往下读：{event}。",
                "另起一节时／{event}。", "墨点停在第二栏：{event}。",
                "隔着窗棂望去／{event}。", "页边批注写着：{event}。",
                "句读停在半途／{event}。", "转向另一侧纸面：{event}。",
            ),
            (
                "题签没有署名，只写：{event}。", "读到此处把纸折回去：{event}。",
                "最后一行留在页尾／{event}。", "盖上印章之前：{event}。",
                "抄完这一句便搁笔／{event}。", "余页只剩这一行：{event}。",
                "装订线旁的末句／{event}。", "收进档案袋前：{event}。",
            ),
        ),
        "popular_science": (
            (
                "取{p}作观测场地，先记一个现象：{event}。", "以{p}为例，第一轮观测在原地进行：{event}。",
                "将实验视角切入{p}：{event}。", "在{p}的独立测点上：{event}。",
                "针对{p}建立第一组记录：{event}。", "从{p}的基准位开始扫描：{event}。",
                "以{p}为参照系可见：{event}。", "在{p}的采样窗口内：{event}。",
            ),
            (
                "下一帧只标出发生变化的区域：{event}。", "从另一个位置观察：{event}。",
                "后续采样点记录到：{event}。", "沿同一轴线继续观测：{event}。",
                "比对相邻时段可见：{event}。", "切换观测角度后：{event}。",
                "记录序列的下一项是：{event}。", "在中间阶段可观测到：{event}。",
            ),
            (
                "最后把可重复观察的内容单列：{event}。", "示例到此时仍须注明：{event}。",
                "末轮核验停在以下状态：{event}。", "本组实验的收尾记录为：{event}。",
                "最终采样结果定格于：{event}。", "观测报告的末条结论是：{event}。",
                "全流程闭环的末帧为：{event}。", "采样表最后一项显示：{event}。",
            ),
        ),
        "cyber_monologue": (
            (
                "我醒来时，导航只剩{p}这个词。{event}。", "离线设备没有名字；我暂称此处为{p}。{event}。",
                "自检表第一行是{p}：{event}。", "接入{p}的本地端口后：{event}。",
                "当前帧来自{p}传感器：{event}。", "坐标锁在{p}这一格：{event}。",
                "重新上电后定位到{p}：{event}。", "读取{p}的初始状态：{event}。",
            ),
            (
                "信号继续向下游传递：{event}。", "输出口断开后，我仍在校对：{event}。",
                "下一条缓冲数据为：{event}。", "内部时钟跳到下一格：{event}。",
                "翻到下一段穿孔记录：{event}。", "备用通道传回一帧：{event}。",
                "审计指针推进一格：{event}。", "本地总线读出下一项：{event}。",
            ),
            (
                "发不出去的记录我写在上盖里：{event}。", "把这段交给来换零件的人：{event}。",
                "停机前最后写进磁带的是：{event}。", "这一轮值守的末条回执：{event}。",
                "切断回路前保留的一帧：{event}。", "末行校验和附着在这一幕：{event}。",
                "归档封条下的最后记录：{event}。", "待机前留存的最终快照：{event}。",
            ),
        ),
    },
}

# 80% 4-beat + 20% 5-beat => exact 4.20 beats/doc => 42,000 beats for 10,000 docs.
# Balanced tier counts across structures (each tier appears equally often).
STRUCTURES_4: tuple[tuple[str, ...], ...] = (
    ("weak", "mid", "strong", "weak"),
    ("mid", "strong", "weak", "mid"),
    ("strong", "weak", "mid", "strong"),
)
STRUCTURES_5: tuple[tuple[str, ...], ...] = (
    ("weak", "mid", "strong", "mid", "weak"),
    ("mid", "strong", "weak", "strong", "mid"),
    ("strong", "weak", "mid", "weak", "strong"),
)

FORBIDDEN_FRAME_CUES = (
    "临界", "击穿", "慌乱", "沉稳", "缓慢", "猛然", "骤然",
    "死寂", "锁死", "微幅", "剧烈", "疯狂", "炸裂", "崩断",
)


def verify_neutrality_and_disjointness() -> dict:
    # 1. Scene counts & disjointness
    assert len(SCENES["train"]) == 60, len(SCENES["train"])
    assert len(SCENES["validation"]) == 15, len(SCENES["validation"])
    assert len(SCENES["test"]) == 15, len(SCENES["test"])
    s_tr, s_va, s_te = set(SCENES["train"]), set(SCENES["validation"]), set(SCENES["test"])
    assert len(s_tr) == 60 and len(s_va) == 15 and len(s_te) == 15
    assert not (s_tr & s_va) and not (s_tr & s_te) and not (s_va & s_te), "Scene overlap across splits!"

    # 2. Frame counts, disjointness, and neutrality
    frame_sets: dict[str, set[str]] = {s: set() for s in COUNTS}
    for split, by_style in FRAMES.items():
        for style, slots in by_style.items():
            assert len(slots) == 3
            for slot_idx, opts in enumerate(slots):
                assert len(opts) >= 8, f"{split}:{style}:{slot_idx} has < 8 frames"
                for fr in opts:
                    for cue in FORBIDDEN_FRAME_CUES:
                        assert cue not in fr, f"Non-neutral cue '{cue}' in frame: {fr}"
                    frame_sets[split].add(fr)
    assert not (frame_sets["train"] & frame_sets["validation"]), "Frame overlap train/val!"
    assert not (frame_sets["train"] & frame_sets["test"]), "Frame overlap train/test!"
    assert not (frame_sets["validation"] & frame_sets["test"]), "Frame overlap val/test!"

    return {
        "scene_counts": {k: len(v) for k, v in SCENES.items()},
        "frame_counts_total": {k: len(v) for k, v in frame_sets.items()},
        "frames_per_split_style_slot": 8,
        "scenes_disjoint": True,
        "frames_disjoint": True,
        "frames_neutral_verified": True,
    }


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def u16len(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def clean_join(frame: str, place: str, event_text: str) -> str:
    # Normalise stray punctuation: some kernels were emitted as "...，" or "...，。"
    ev = event_text.replace("，。", "。").replace(",。", "。").rstrip("。")
    out = frame.format(p=place, event=ev)
    # Guard against accidental double punctuation introduced by splicing
    for bad in ("，。", "；。", "：。", "、。", "。。", ",。", ";。"):
        out = out.replace(bad, "。")
    out = out.replace("！。", "！").replace("？。", "？")
    return out


class BalancedDeck:
    """Deterministic shuffled deck guaranteeing every kernel in a (split, tier) pool is sampled evenly."""

    def __init__(self, items: list[dict], rng: random.Random) -> None:
        self._items = list(items)
        self._rng = rng
        self._buf: list[dict] = []

    def draw(self, exclude_ids: set[str]) -> dict:
        if not self._buf:
            self._buf = list(self._items)
            self._rng.shuffle(self._buf)
        for idx, item in enumerate(self._buf):
            if item["event_core_id"] not in exclude_ids:
                return self._buf.pop(idx)
        # Fallback if all remaining items in current buffer are already in this doc
        return self._buf.pop(0)


def wrap_doc(split: str, style: str, beat_specs: list[dict], provenance: dict) -> dict:
    beats = []
    cp, cu = 0, 0
    texts = [b["text"] for b in beat_specs]
    for i, b in enumerate(beat_specs):
        text = b["text"]
        par = b["director"]
        duration = round(min(6.0, max(2.0, 0.8 + len(text) / (6.2 + 6.0 * par["tempo"]))), 2)
        size = len(text)
        units = u16len(text)
        beats.append({
            "index": i,
            "start": cp,
            "end": cp + size,
            "start_utf16": cu,
            "end_utf16": cu + units,
            "text": text,
            "duration_s": duration,
            "tier": b["tier"],
            "director": par,
            "acceptable_module_ids": b["acceptable_module_ids"],
            "annotation": b["annotation"],
            "provenance": b["provenance"],
        })
        cp += size + 1
        cu += units + 1
    full_text = "\n".join(texts)
    return {
        "schema_version": SCHEMA,
        "id": f"cde-v04-{split}-{sha(full_text.encode('utf-8'))[:20]}",
        "split": split,
        "style": style,
        "text": full_text,
        "beats": beats,
        "provenance": provenance,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    neutrality_info = verify_neutrality_and_disjointness()
    kernels = [json.loads(l) for l in SPLIT_KERNELS.read_text("utf-8").splitlines() if l.strip()]

    by_split_tier: dict[str, dict[str, list[dict]]] = {s: {t: [] for t in TIERS} for s in COUNTS}
    for k in kernels:
        by_split_tier[k["holdout"]][k["tier"]].append(k)

    rng = random.Random(args.seed)
    decks: dict[str, dict[str, BalancedDeck]] = {
        s: {t: BalancedDeck(by_split_tier[s][t], rng) for t in TIERS}
        for s in COUNTS
    }

    seen_doc_texts: set[str] = set()
    summary: dict[str, dict] = {}
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for split, count in COUNTS.items():
        rows: list[dict] = []
        n_5 = count // 5  # 20% 5-beat docs, 80% 4-beat docs => exact 4.20 beats/doc
        beat_lengths = [5] * n_5 + [4] * (count - n_5)
        rng.shuffle(beat_lengths)

        for doc_idx in range(count):
            style = STYLES[doc_idx % len(STYLES)]
            blen = beat_lengths[doc_idx]
            tier_seq = (STRUCTURES_5 if blen == 5 else STRUCTURES_4)[doc_idx % 3]

            for _attempt in range(200):
                scene_i = rng.randrange(len(SCENES[split]))
                place = SCENES[split][scene_i]
                beat_specs = []
                used_cores: set[str] = set()
                used_frames: list[str] = []

                for i, tier in enumerate(tier_seq):
                    slot = 0 if i == 0 else (2 if i == len(tier_seq) - 1 else 1)
                    frame_options = FRAMES[split][style][slot]
                    cand_j = [idx for idx in range(len(frame_options))
                              if not used_frames or used_frames[-1] != f"{split}:{style}:{slot}:{idx}"]
                    j = rng.choice(cand_j)
                    frame_id = f"{split}:{style}:{slot}:{j}"
                    used_frames.append(frame_id)

                    core = decks[split][tier].draw(used_cores)
                    used_cores.add(core["event_core_id"])
                    beat_text = clean_join(frame_options[j], place, core["text"])

                    beat_specs.append({
                        "text": beat_text,
                        "tier": core["tier"],
                        "director": dict(core["director"]),
                        "acceptable_module_ids": list(core["acceptable_module_ids"]),
                        "annotation": dict(core["annotation"]),
                        "provenance": {
                            "scene_id": f"{split}:{scene_i:02d}",
                            "frame_id": frame_id,
                            "event_core_id": core["event_core_id"],
                            "holdout": split,
                        },
                    })

                doc = wrap_doc(split, style, beat_specs, {
                    "source": "v04_qwen35_9b_neutral_recombination",
                    "recipe": RECIPE,
                    "scene_id": f"{split}:{scene_i:02d}",
                    "frame_ids": used_frames,
                    "event_core_ids": [b["provenance"]["event_core_id"] for b in beat_specs],
                })
                if doc["text"] not in seen_doc_texts:
                    seen_doc_texts.add(doc["text"])
                    rows.append(doc)
                    break
            else:
                raise RuntimeError(f"Failed to synthesize unique doc for {split} idx={doc_idx}")

        rng.shuffle(rows)
        out_path = OUT_DIR / f"{split}.jsonl"
        payload = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode("utf-8")
        out_path.write_bytes(payload)
        n_beats = sum(len(r["beats"]) for r in rows)
        summary[split] = {
            "docs": len(rows),
            "beats": n_beats,
            "avg_beats_per_doc": round(n_beats / len(rows), 3),
            "styles": dict(sorted(Counter(r["style"] for r in rows).items())),
            "tiers": dict(sorted(Counter(b["tier"] for r in rows for b in r["beats"]).items())),
            "sha256": sha(payload),
        }

    # Include probe.jsonl and counterexamples.jsonl in manifest
    for extra in ("probe", "counterexamples"):
        p = OUT_DIR / f"{extra}.jsonl"
        if p.exists():
            raw = p.read_bytes().replace(b"\r\n", b"\n")
            p.write_bytes(raw)
            erows = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
            summary[extra] = {
                "docs": len(erows),
                "beats": sum(len(r["beats"]) for r in erows),
                "sha256": sha(raw),
            }

    # Update split_rule_v04.json with scene & frame metadata
    rule_doc = json.loads(RULE_PATH.read_text("utf-8"))
    rule_doc["recombination"] = neutrality_info
    RULE_PATH.write_text(json.dumps(rule_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "schema_version": SCHEMA,
        "recipe": RECIPE,
        "seed": args.seed,
        "total_train_val_test_docs": sum(summary[s]["docs"] for s in COUNTS),
        "total_train_val_test_beats": sum(summary[s]["beats"] for s in COUNTS),
        "neutrality_check": neutrality_info,
        "splits": summary,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()




