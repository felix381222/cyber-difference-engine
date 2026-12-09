"""CPU-only, deterministic synthetic Chinese beat corpus (v0.2, 10,000 docs, decoupled tension/tempo). Python 3.10+."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import sys

SCHEMA = "diffengine.beats.v1"
RECIPE = "compositional-zh-v2-decoupled"
SEED = 20261207
COUNTS = {"train": 8000, "validation": 1000, "test": 1000}
STYLES = ("narrative", "poetry", "popular_science", "cyber_monologue")
MOODS = ("COOL", "NEUTRAL", "WARM")

# Each row is a complete scene vocabulary: setting / measurable object / trace /
# piece of the surroundings / sound. Held-out rows never appear in the training set.
SCENES = {
    "train": (
        ("换乘厅", "闸机", "一圈白蜡", "末班车的灯", "磨钝的铃声"),
        ("雨棚下", "排水槽", "一截蓝线", "压低的云", "雨点弹在铁皮上的声音"),
        ("钟楼机房", "擒纵轮", "烟灰印", "圆窗的暗边", "不均匀的滴答"),
        ("废弃影院", "遮光帘", "半片金箔", "最后一排座椅", "空管里的风声"),
        ("夜班车间", "游标尺", "油膜上的指印", "安全灯", "短促的嗡鸣"),
        ("玻璃诊室", "换气阀", "纸边的裂纹", "走廊反光", "皮鞋摩擦地面的声音"),
        ("海边仓库", "绞盘", "盐析的白线", "铁门外的浪", "链节相碰的声音"),
        ("地下档案馆", "卷轴柜", "退色的索引号", "入口的玻璃砖", "纸页碰合的声音"),
        ("测绘间", "水准仪", "一滴紫墨", "远处吊车的轮廓", "划纸的沙沙声"),
        ("小剧场后台", "提词灯", "一粒铜屑", "被卷起的幕布", "散场后的掌声"),
        ("水处理实验台", "流量计", "水膜里的气泡", "透明回流管", "泵的低响"),
        ("楼顶温室", "窗控杆", "一段细麻绳", "最后一排育苗盘", "玻璃受风的颤声"),
        ("纸样室", "滚切刀", "参差的纸毛", "待裁的纸叠", "金属薄片的颤鸣"),
        ("轨道边检站", "计数盘", "偏了一格的红刻线", "拐角的警示灯", "车轮拖过铁轨的声音"),
        ("电台值班室", "调谐旋钮", "一侧的细划痕", "落地的电源线", "静电杂音"),
        ("天气站", "风速计", "一块将干的水斑", "远山的缺口", "塔架上的啸声"),
        ("老码头控制室", "潮位表", "剥落的漆面", "防浪墙背面", "空铁罐滚过的声音"),
        ("邮检室", "分拣门", "半截棉线", "一袋未封口的信", "拉链经过拐角的声音"),
        ("矿井模型室", "提升轮", "一抹石墨粉", "缩微支架", "钢索绷紧的声音"),
        ("暗房", "显影盘", "一串水渍", "黑帘下面的光缝", "慢慢落下的水声"),
        ("零件库库房", "扫码架", "盖住标签的一层灰", "对面的周转箱", "电机的回音"),
        ("电梯测试井", "限位开关", "一条擦亮的边", "井底安全网", "金属盖轻响"),
        ("船坞值守台", "缆绳滑轮", "潮气中的粉笔记号", "船腹上未合拢的板缝", "吊钩刮擦的声音"),
        ("光学演示台", "棱镜支架", "一根细如发丝的刻线", "遮光屏背面", "电源扇的嗡声"),
        ("蒸汽泵房", "压力表", "一圈焦黄垫片", "铜管弯头", "阀门泄气的嘶声"),
        ("老式排版间", "铅字架", "半枚油墨印", "校样台边缘", "铁夹弹回的脆响"),
        ("配电中枢", "继电器", "一道电弧黑痕", "绝缘瓷瓶", "低频交流嗡声"),
        ("铁路信号楼", "扳道杆", "磨白的漆号", "远端道岔灯", "钢轨传来的闷响"),
        ("钟表修理铺", "摆轮夹板", "一点松香渍", "放大镜灯罩", "细密发条声"),
        ("冷链调度室", "温控阀", "一层白霜边", "双层观察窗", "压缩机启停声"),
        ("港口灯塔室", "菲涅尔透镜", "淡淡的盐雾痕", "外圈铁护栏", "海风穿过百叶的响声"),
        ("声学消音室", "驻波管", "一道铅笔刻度", "尖劈吸音墙", "极轻的回振声"),
        ("纺织打样间", "提花针板", "几根断棉纱", "穿孔纹板带", "梭子来回的轻敲"),
        ("水文观测井", "自记水位笔", "一圈蓝黑墨迹", "石阶湿影", "井壁滴水声"),
        ("胶片洗印廊", "片门导轨", "半道划伤光痕", "片盒铁架", "齿孔走带的哒哒声"),
        ("地铁检修坑", "受电弓", "一道碳刷灰印", "坑底检修灯", "风动扳手的短响"),
        ("气象气球棚", "释压阀", "一段尼龙扎带", "顶棚滑轨", "帆布鼓风的拍打声"),
        ("图书修补室", "压书机", "一点浆糊干屑", "旧书脊列阵", "木螺杆转动的涩响"),
        ("精密天平间", "游码杆", "一粒微尘反光", "防风玻璃罩", "砝码轻落的微响"),
        ("旧式电话局", "插塞面板", "磨亮的铜孔边", "垂落的编织线", "拔插瞬间的咔嗒声"),
    ),
    "validation": (
        ("高架养护亭", "应变表", "变软的蜡封", "远处斜拉桥的影子", "钣金随风发抖的声音"),
        ("轮船厨房", "隔热门", "一条沾油的铜片", "冷却中的炉膛", "海浪拍打船壳的声音"),
        ("皮影工作室", "转台", "压平的皮革纹", "白布幕的暗角", "木轴转过的吱声"),
        ("岩洞监测口", "采样杆", "一点新落的石灰", "洞顶的积水", "水滴敲石的脆声"),
        ("河堤试验船", "浮标", "水线上的浅绿刻痕", "近处堤岸的芦苇", "踏板在浪头的敲击"),
        ("室外光伏棚", "遮阳叶片", "一排变灰的螺帽", "脚下层叠的影子", "支架伸缩的声音"),
        ("风洞控制廊", "毕托管", "一道流线烟痕", "观察窗钢框", "低沉的气流呼啸"),
        ("制图晒蓝室", "曝光滚筒", "淡蓝的显影边", "晾干架上的图纸", "定时铃的轻颤"),
        ("索道上站房", "张紧轮", "一圈黑润滑脂", "山谷雾线", "钢缆滑过托轮的响声"),
        ("古籍微缩室", "翻拍镜头", "页脚的虫蛀缺口", "压平玻璃板", "快门叶片的微响"),
    ),
    "test": (
        ("纸桥展馆", "加载框", "一小条桦树皮纸", "观众留下的空椅", "支座的轻响"),
        ("邮轮顶层", "折叠天线", "弧形的干盐痕", "缓慢离岸的吊臂", "细索振动的声音"),
        ("天文站副楼", "调焦环", "无名的铅笔箭头", "穹顶的接缝", "百叶合拢的响动"),
        ("渡口造浪池", "消波板", "短短的潮湿压痕", "下游的回水槽", "玻璃外沉闷的洪声"),
        ("舞台绳架旁", "力矩限制器", "粗糙的黄铜边", "一幅空白吊景", "柜门锁扣的响声"),
        ("停电的集市", "手推灯车", "半枚浆糊印", "橱窗内未落下的挂帘", "横梁上的一串风铃"),
        ("水闸启闭室", "开度仪", "一道铁锈水线", "闸门下游白沫", "蜗杆传动的闷响"),
        ("标本陈列库", "恒湿表", "封蜡上的裂丝", "长排玻璃柜影", "木地板微沉的吱声"),
        ("雷达校准台", "方位刻度盘", "一道细银划痕", "空旷的水泥坪", "伺服电机的轻啸"),
        ("老厂播音室", "推子滑槽", "磨掉的刻度白字", "隔音玻璃外操场", "磁带倒带的沙响"),
    ),
}

# Nominal (tension, tempo), mood, and 4 varied grammatical realizations per module.
EVENTS = {
    # --- HIGH_IMPACT_STRIKE (High T, High V) ---
    "MOD_GEAR_LOCK_SNAP": (
        .85, .81, "COOL",
        "一声干响把{o}锁在了半程",
        "{o}突然咬住，余力全挤进最后一齿",
        "运转到一半的{o}骤然卡死，连着{q}都震出回音",
        "棘爪死死扣住了{o}，{r}在瞬停里崩出细屑",
    ),
    "MOD_IMPACT_RECOIL": (
        .85, .84, "NEUTRAL",
        "{o}猛地弹了回来，{q}也跟着抖了一下",
        "一下看不见的冲撞把{o}打回原位",
        "反弹力道直接掀回{o}，{s}随即炸开",
        "{o}在硬撞后急剧回缩，把{r}震偏了半寸",
    ),
    "MOD_ALARM_SHUTTER": (
        .82, .84, "WARM",
        "{o}旁的警报急响，原本均匀的光立刻断成几格",
        "三次短鸣追上来，{o}一侧整片熄灭",
        "红灯频闪切碎了{q}的轮廓，{o}同时进入告警",
        "急促的蜂鸣压过{s}，{o}上方的快门连番闪切",
    ),
    "MOD_CORE_OVERLOAD": (
        .93, .88, "WARM",
        "{o}的读数越过上限，连{q}都被照红",
        "{o}过载；红色先顶到边缘，才有声音追出来",
        "热浪从{o}内部涌出，所有阈值在同一秒失守",
        "指示灯全线爆红，{o}的负载冲破了最后一道保护",
    ),
    "MOD_FRACTURE_GLITCH": (
        .88, .82, "COOL",
        "{r}从中间裂开，{o}的轮廓也错开半寸",
        "{o}抖成两道影，{r}干脆断成两段",
        "画面在{o}边缘撕出锯齿，{q}跟着错帧跳动",
        "信号瞬间失步，{o}与{r}在视野里劈成双影",
    ),
    "MOD_DROP_HARD_CUT": (
        .86, .88, "COOL",
        "{o}忽然下坠，{s}跟着没了",
        "只剩空位；前一刻还停在那里的是{o}",
        "失重来得毫无征兆，{o}直直跌出{q}的视野",
        "支撑猛然抽空，{o}坠落的同时一切声响截断",
    ),
    # --- WIDE_BREATHER (Low T, Low V) ---
    "MOD_RAIN_SLOW_PUSH": (
        .21, .22, "COOL",
        "雨声过后，{r}沿着{o}的边缓缓淡下去",
        "水顺着{o}往下淌，经过{r}时折了一下",
        "细雨打湿了{q}，{o}表面的水痕慢慢连成一线",
        "潮气漫过{o}，{r}在微暗的光里一点点化开",
    ),
    "MOD_EMPTY_PLATFORM": (
        .14, .16, "COOL",
        "{q}在远处不动，{o}边没有一个等候的人",
        "人已经走了，{q}和{o}之间留下好大一段空处",
        "整片场地只剩{o}立在那里，{q}显得格外空旷",
        "无人经过{o}，远处{q}的影子长长拖在地上",
    ),
    "MOD_ARCHIVE_HOLD": (
        .23, .23, "NEUTRAL",
        "只把{r}留在{o}边，等照相的人站稳",
        "没有人改动{o}，也没有人擦去{r}",
        "{o}保持着入档时的角度，{r}连位置都没偏过",
        "一切按原样封存，{o}静静停在{q}的底色里",
    ),
    "MOD_QUIET_DRIFT": (
        .17, .20, "WARM",
        "{q}下的浅影挪了一点，{o}还是原样",
        "{s}轻下去，一直到{o}边什么也听不见",
        "光线沿着{o}缓慢斜移，空气里没有多余动静",
        "{q}投下的暖影停在{r}旁，时间仿佛慢了半拍",
    ),
    "MOD_SNOW_WIDE": (
        .18, .18, "COOL",
        "薄白落满了{q}下的空地，{o}只占很小一角",
        "一片雪白漫到{q}，{o}几乎失了轮廓",
        "苍白雾气吞没了远景，{o}缩成画面里的一小点",
        "寒霜盖住了{q}与{o}，四周只余一片灰白",
    ),
    "MOD_NIGHT_WATCH": (
        .28, .29, "COOL",
        "夜深以后，光只够照出{o}旁的{r}",
        "{q}隐进暗处，只剩{s}",
        "值夜灯照得极窄，{o}在黑影里勉强留下一条边",
        "午夜过后四周沉寂，只有{o}一侧还亮着微弱反光",
    ),
    # --- DISCOVERY_REVEAL (Mid T, Mid V) ---
    "MOD_DISCOVERY_IRIS": (
        .53, .48, "WARM",
        "{r}旁露出一个小眼，尽头竟能看见{q}",
        "遮挡退开一点，才看出{o}背后还有空间",
        "缝隙慢慢张开，{o}深处藏着的{r}露了头",
        "拨开{q}边缘的阴影，{o}内侧的结构显现出来",
    ),
    "MOD_REVEAL_SCALE": (
        .53, .48, "NEUTRAL",
        "再往外数，{o}只是{q}前第一处看得见的标记",
        "看清整个边界后才知道，{o}只占很小的一部分",
        "镜头拉远以后，{o}和整片{q}的比例才真正显露",
        "原以为{o}就是全部，退后两步才看见更大的{q}",
    ),
    "MOD_KEYWORD_FOCUS": (
        .47, .48, "NEUTRAL",
        "{o}上有一处仍清晰可读：{r}",
        "别处都糊成一片，只有{r}的位置始终认得出来",
        "视线自然收束到{o}正中，{r}的细节格外扎眼",
        "满屏杂讯里，唯独{o}旁的{r}被完整保留",
    ),
    "MOD_SIGNAL_TRACE": (
        .55, .53, "COOL",
        "沿着{s}传来的方向去找，线索停在{o}一侧",
        "先从{o}左侧听见{s}，随后右侧也传来相同的响动",
        "微弱脉冲顺着线缆延伸，终点恰好落在{o}上",
        "追踪器锁住了{s}的源头，一路指回{o}与{r}",
    ),
    "MOD_DATA_UNFOLD": (
        .50, .49, "COOL",
        "报告展开到第二页，{r}才和{o}的读数对上",
        "把两张记录错开摆放，才发现它们都指到{r}附近",
        "几组曲线同时摊开，{o}的异常终于有了对应坐标",
        "索引逐行展开，{o}背后的历史读数浮出水面",
    ),
    "MOD_MEMORY_DISSOLVE": (
        .43, .42, "WARM",
        "{s}让人想起记忆里的{o}，那时还没有{r}",
        "{r}还在眼前，耳里却响起记忆中的{s}",
        "眼前的{o}与旧日画面重叠，连{q}的气味都似曾相识",
        "恍惚间{o}退成旧照，只剩{s}把思绪拉回当年",
    ),
    # --- TECHNICAL_EXPLAIN (Low-Mid T, Low-Mid V) ---
    "MOD_GEAR_DEMONSTRATION": (
        .33, .38, "WARM",
        "在演示里，{o}旁第一格移动时，第二格才开始响应",
        "只让{o}移动一格，就能看清前后两次动作的先后",
        "主动齿拨动{o}的瞬间，从动结构按固定齿比跟进",
        "把{o}拆成慢动作来看，啮合与释放的顺序一目了然",
    ),
    "MOD_DIAGRAM_PAN": (
        .32, .38, "NEUTRAL",
        "示意图从{o}左端画到右端，两边的标记共用一条基准线",
        "分别画下{o}的两端，再用{r}对齐两幅图",
        "视线沿横轴扫过整张剖面，{o}和{q}处于同一标高",
        "图纸自左向右展开，逐段标出{o}的装配公差",
    ),
    "MOD_CALIBRATION_SCAN": (
        .35, .40, "COOL",
        "先让{o}回到零位，再比对记号是否对准{r}",
        "记录{o}的初始位置，随后逐格核对偏差",
        "扫描线掠过{o}表面，读出它与{r}之间的零点漂移",
        "完成归零校准后，{o}的指针重新贴合基准刻度",
    ),
    "MOD_LAYER_EXPLAIN": (
        .34, .37, "NEUTRAL",
        "外层先对着{o}作记号，掀开之后才看见内层的{r}",
        "示意图把{o}附近分成两层；较浅的部分遮住了{r}",
        "剥离表层护盖，{o}内部的双层传动结构清晰可见",
        "上层面板负责定位{o}，下层则承接来自{q}的荷载",
    ),
    "MOD_PROCESS_STEP": (
        .37, .43, "WARM",
        "先以{r}为参照，再移动{o}，最后记录它停下时的位置",
        "先固定{o}，然后推动外框；两步并不是同时完成的",
        "整个操作拆成三拍：锁定{o}、微调{r}、复核读数",
        "按规程依次拨动{o}，每走完一格都必须等待回稳",
    ),
    "MOD_COMPARE_SPLIT": (
        .35, .42, "NEUTRAL",
        "把{o}前后两次的记录并排，差别集中在{r}附近",
        "第一次不移动{o}，第二次只移动一格，别的条件不变",
        "左右分屏对照之下，{o}的偏移量显得清清楚楚",
        "将对照组与实验组并置，唯有{r}一侧出现明显分叉",
    ),
    # --- CONTINUOUS_FLOW (Mid-High T, Mid-High V) ---
    "MOD_TRANSIT_TRACK": (
        .56, .66, "NEUTRAL",
        "{s}从{o}这边掠过去，又顺着{q}那边远了",
        "{o}沿着原定路线经过{r}，没有停下",
        "镜头紧跟{o}横向平移，一路越过{q}的边界",
        "移动中的{o}划开视线，身后只留下一串{s}",
    ),
    "MOD_CHASE_STEP": (
        .74, .78, "WARM",
        "{s}连着催了三下，总慢半步才追上{o}",
        "{o}越跑越快，紧跟着它的声响也越来越密",
        "脚步紧咬着{o}不放，{q}在两侧飞速向后退去",
        "距离被一寸寸拉近，{o}在急促节奏里无处可避",
    ),
    "MOD_ROUTINE_PULSE": (
        .52, .64, "WARM",
        "{o}每隔一会儿抬一次，{s}从不抢在前面",
        "先是{o}一动，跟着响起{s}；隔一会儿，两样都再来一遍",
        "稳定节拍驱使着{o}循环往复，连{q}都浸在同频律动里",
        "周期性脉冲准时抵达，{o}按固定节律一下下推进",
    ),
    "MOD_TURN_REVERSE": (
        .66, .72, "COOL",
        "{o}过了{r}忽然折返，{q}在另一侧重新出现",
        "原本向前的{o}退回{r}，留下一道逆着原路的线",
        "方向骤然掉头，{o}逆着惯性切回另一条轨道",
        "刚冲过{r}的{o}猛然回转，视野随之反向甩开",
    ),
    "MOD_CROWD_DRIFT": (
        .54, .65, "NEUTRAL",
        "人群经过{o}时分成两股，在{q}前又慢慢并拢",
        "从{q}这边望去，{o}旁的人一列列向右移",
        "流动的身影不断掠过{o}，画面始终保持推进态势",
        "几股动线在{o}周围交错穿行，裹挟着{s}向前涌去",
    ),
    "MOD_SEQUENCE_BUILD": (
        .72, .75, "WARM",
        "{s}一次比一次近，{o}也在逐次靠近{r}",
        "先来的是一段短声，下一段更密，到{o}附近几乎听不清间隔",
        "一层层信号连续叠加，把{o}推向越来越急的节拍",
        "节奏逐格加密，{o}与{q}之间的空隙被迅速压缩",
    ),
    # --- SUSPENSE_HOLD (High T, Low V: 悬疑/屏息/慢压迫) ---
    "MOD_NEEDLE_CREEP": (
        .82, .22, "COOL",
        "没人出声，{o}的指针一格一格爬向红区",
        "死寂里，{o}的读数缓慢越过警戒线，空气却纹丝不动",
        "所有人盯着{o}，看着那道红线极其缓慢地逼近{r}",
        "时间像被拉长，{o}的刻度每挪一毫米都沉得发慌",
    ),
    "MOD_PRESSURE_HOLD": (
        .78, .18, "NEUTRAL",
        "全场屏息，{o}承受着高压却一动不动",
        "没有人敢先动作，{o}和{q}之间紧绷得像拉满的弦",
        "压力在{o}内部不断积蓄，表面却安静得可怕",
        "{s}早已停了，只剩{o}在沉重静默里死死顶着极限",
    ),
    "MOD_LOCK_STARE": (
        .86, .20, "WARM",
        "视线死死锁在{o}发烫的接口上，连眨眼都不敢",
        "特写停在{r}的细缝前，随时像要裂开却偏偏没有",
        "近到能看见{o}表面微热变形，四周却连风声都消失了",
        "手指悬在{o}上方半寸，僵在临界点上迟迟未落",
    ),
    "MOD_SILENT_COUNTDOWN": (
        .80, .24, "COOL",
        "无声的倒数走过最后一格，{q}远处依然毫无动静",
        "没人说话，只有{o}旁的暗格默默跳完倒计时",
        "远景里的{o}孤零零立着，像在静候一场迟早落下的事故",
        "离约定时刻只剩几秒，{q}与{o}在僵持中异常安静",
    ),
    "MOD_VALVE_TREMOR": (
        .88, .25, "WARM",
        "{o}没有爆开，只在原地发出几乎听不见的低鸣与微颤",
        "承压到顶的{o}微微发抖，{r}边缘渗出一丝细雾",
        "细碎震颤顺着{o}传到掌心，整个结构停在断裂前半秒",
        "{q}寂静无声，唯独{o}在极慢的节奏里闷声颤动",
    ),
    "MOD_SHADOW_APPROACH": (
        .76, .21, "COOL",
        "暗影沿着{q}一寸寸压近，把{o}缓慢吞进黑里",
        "看不清来者，只见一道长影无声无息逼近{o}",
        "威胁没有急冲过来，而是极慢极沉地笼罩住{o}与{r}",
        "光区正被一点点蚕食，{o}在缓慢逼近的阴影中发冷",
    ),
    # --- LIVELY_PULSE (Low T, High V: 轻快/跳跃/流畅运转) ---
    "MOD_BRISK_RELAY": (
        .22, .80, "WARM",
        "{o}利落地完成交接，整个流程轻快得不带一丝滞涩",
        "几道工序绕着{o}顺畅接力，节奏明快而轻松",
        "刚送走上一批，{o}立刻轻巧切入下一轮运转",
        "手脚麻利地拨过{o}，{q}前一片井然忙碌的亮色",
    ),
    "MOD_PLAYFUL_TICK": (
        .18, .82, "WARM",
        "{o}轻巧地一跳一跳走着节拍，像踩着欢快的点子",
        "小跑的脚步掠过{q}，连{o}都跟着叮当轻响",
        "指针在{o}上俏皮地来回轻点，透着说不出的松快",
        "{s}变得清脆跳跃，{o}一格格轻快地翻过刻度",
    ),
    "MOD_QUICK_SORT": (
        .26, .84, "NEUTRAL",
        "穿孔带在{o}前飞速走纸，卡片一张张有序落槽",
        "{o}高速分拣着编号，动作密却完全不显慌乱",
        "一叠记录从{o}顺滑滑过，几秒间便归置得整整齐齐",
        "快而不乱的节奏里，{o}把杂乱物件一一送进{q}对应格口",
    ),
    "MOD_LIGHT_SHUTTLE": (
        .20, .78, "WARM",
        "身影在{o}与{q}之间轻盈穿梭，带起一阵清爽的风",
        "来往的人步子轻快，绕着{o}一轮轮顺畅往返",
        "滑车沿着{o}轻巧滑过，没有半点沉重压迫感",
        "街灯刚亮，{q}前的人群伴着{s}轻快地穿行而过",
    ),
    "MOD_CHIME_CASCADE": (
        .16, .85, "WARM",
        "清脆的报时铃连响几声，{o}旁立刻热闹起来",
        "闭馆铃一连串荡开，人们说笑着快步经过{o}",
        "{s}像一串滚落的银珠，把{q}映得格外轻快",
        "铃声接二连三响过{o}，散场的人群轻快地涌向出口",
    ),
    "MOD_BREEZE_SWEEP": (
        .24, .76, "COOL",
        "一阵爽朗的风横扫过{q}，{o}旁的纸页齐齐翻飞",
        "视野明快地掠过整排{o}，云影飞快地从地面擦过",
        "光斑随风在{o}上快速跳跃，整个画面透亮轻盈",
        "风把{q}吹得哗哗作响，{o}前的旗角利落地扬了起来",
    ),
}

IMPACT = tuple(EVENTS)[0:6]
QUIET = tuple(EVENTS)[6:12]
REVEAL = tuple(EVENTS)[12:18]
EXPLAIN = tuple(EVENTS)[18:24]
FLOW = tuple(EVENTS)[24:30]
SUSPENSE = tuple(EVENTS)[30:36]
LIVELY = tuple(EVENTS)[36:42]
POOLS = {
    "impact": IMPACT,
    "quiet": QUIET,
    "reveal": REVEAL,
    "explain": EXPLAIN,
    "flow": FLOW,
    "suspense": SUSPENSE,
    "lively": LIVELY,
}

# Disjoint sequence structures per split covering all 7 pools including suspense & lively.
STRUCTURES = {
    "train": (
        ("quiet", "suspense", "impact", "reveal", "quiet"),
        ("lively", "explain", "reveal", "lively"),
        ("explain", "suspense", "impact", "quiet"),
        ("quiet", "lively", "flow", "reveal"),
        ("suspense", "impact", "quiet", "explain"),
        ("lively", "flow", "reveal", "quiet"),
        ("quiet", "explain", "suspense", "impact", "quiet"),
        ("explain", "lively", "explain", "quiet"),
        ("quiet", "flow", "suspense", "impact", "reveal"),
        ("lively", "quiet", "reveal", "explain", "lively"),
        ("suspense", "reveal", "flow", "lively"),
        ("flow", "suspense", "impact", "lively", "quiet"),
    ),
    "validation": (
        ("explain", "lively", "flow", "reveal"),
        ("reveal", "suspense", "impact", "quiet", "lively"),
        ("quiet", "suspense", "explain", "impact"),
        ("lively", "quiet", "impact", "reveal", "quiet"),
        ("suspense", "flow", "lively", "quiet"),
        ("impact", "quiet", "suspense", "flow"),
        ("lively", "explain", "suspense", "reveal"),
        ("quiet", "lively", "suspense", "impact"),
    ),
    "test": (
        ("explain", "lively", "quiet", "impact", "reveal"),
        ("reveal", "suspense", "flow", "lively"),
        ("quiet", "suspense", "impact", "explain", "quiet"),
        ("lively", "explain", "reveal", "suspense", "impact"),
        ("suspense", "flow", "lively", "quiet", "explain"),
        ("impact", "lively", "suspense", "quiet", "explain"),
        ("lively", "flow", "suspense", "reveal"),
        ("quiet", "lively", "explain", "suspense"),
    ),
}

# Surface frames per split and register (strictly disjoint across splits).
FRAMES = {
    "train": {
        "narrative": (
            ("那天我到{p}时，{event}。", "故事先从{p}说起：{event}。", "我刚到{p}就注意到，{event}。", "推开{p}的门那会儿，{event}。", "沿着走廊拐进{p}，{event}。"),
            ("没多久，{event}。", "起初我没在意；再看一眼，{event}。", "再往下看，{event}。", "我停了一下。{event}。", "紧接着，{event}。", "视线还没移开，{event}。"),
            ("我记得最后，{event}。", "我离开前又看了一眼：{event}。", "直到天色暗透，{event}。", "回头关灯时，{event}。"),
        ),
        "poetry": (
            ("{p}不肯开口／{event}。", "写给{p}的第一行：{event}。", "{p}的钟不动／{event}。", "把{p}折进信封／{event}。", "风先抵达{p}：{event}。"),
            ("把这一格留给光：{event}。", "风退了一步／{event}。", "我用指背量了一下：{event}。", "另半张纸上，{event}。", "字迹停在折痕里：{event}。", "灯影偏了半寸／{event}。"),
            ("这句念得很轻：{event}。", "合上册页以前／{event}。", "余白留给夜色：{event}。", "最后一格没写完／{event}。"),
        ),
        "popular_science": (
            ("以{p}的假想演示为例：{event}。", "先观察{p}的这个演示：{event}。", "这次把观察点设在{p}：{event}。", "在{p}的标准模型里：{event}。", "把装置放到{p}环境中：{event}。"),
            ("把镜头留在示意区域：{event}。", "可把下一步独立记录：{event}。", "记录表还有一项：{event}。", "如果只看变化发生的地方，{event}。", "放大局部状态可以看到：{event}。", "继续追踪下一组变量：{event}。"),
            ("末次读数采用同样的观察口径：{event}。", "实验记录最后保留一帧：{event}。", "本轮演示最终定格在：{event}。", "总结观测边界时可见：{event}。"),
        ),
        "cyber_monologue": (
            ("本次巡检坐标：{p}。{event}。", "我是{p}的值班终端。{event}。", "开机时我在{p}，{event}。", "自检定位到{p}扇区：{event}。", "差分机日志锚点{p}：{event}。"),
            ("我把这段缓冲写入本地：{event}。", "人都断线了，我还在；{event}。", "寄存器没替我省掉这一秒：{event}。", "有一帧漏进了审计窗口：{event}。", "缓存区闪过一条旧脉动：{event}。", "齿轮还没停转，{event}。"),
            ("退出前没舍得删的回执：{event}。", "末尾署我自己的号：{event}。", "写入穿孔带末行：{event}。", "休眠前最后一次采样：{event}。"),
        ),
    },
    "validation": {
        "narrative": (
            ("说到{p}，有个细节得先交代：{event}。", "我们从{p}的入口望进去，{event}。", "那趟路过{p}时，{event}。", "刚站定在{p}檐下，{event}。"),
            ("后来有人指给我看，{event}。", "第一个听见动静的人没说话。{event}。", "情形一时看不明白：{event}。", "过了一会儿，{event}。", "顺着那道光望去，{event}。"),
            ("离那地方远了，我仍想起：{event}。", "过了一夜，留下来的画面只有这个：{event}。", "后来再提起这事，{event}。"),
        ),
        "poetry": (
            ("{p}像没翻过去的一面／{event}。", "把{p}剪下来折起：{event}。", "在{p}的边角起行：{event}。", "旧影落在{p}上／{event}。"),
            ("影子斜着落笔：{event}。", "旧日子还欠一截空白／{event}。", "不把末尾接成一句话：{event}。", "墨迹慢了半拍／{event}。", "隔着窗纸听见：{event}。"),
            ("我把一角压在窗底／{event}。", "这一页最后一笔没有干：{event}。", "把灯芯拧低以后／{event}。"),
        ),
        "popular_science": (
            ("借{p}的一次虚拟演练把过程拆开。{event}。", "假定演示设在{p}，这一步可直接观察：{event}。", "以{p}为对照场景：{event}。", "先看{p}内的基准工况：{event}。"),
            ("下一次取样沿用同一视角：{event}。", "现在把注意力移向另一处局部，{event}。", "先不判断成因，只记录现象：{event}。", "切入下一时间切片：{event}。", "对照参数变化可知：{event}。"),
            ("结论以最后一次观测为边界：{event}。", "最后补记一个没有被前面解释掉的现象：{event}。", "收尾阶段仍可复现：{event}。"),
        ),
        "cyber_monologue": (
            ("索引重建。设备坐标压缩为三个字节：{p}。{event}。", "我没见过{p}以外的地图；{event}。", "离线镜像挂载于{p}：{event}。", "通道唤醒于{p}：{event}。"),
            ("往后翻一条还是我：{event}。", "尚可向离线日志追缴一帧：{event}。", "权限校验稍后重启。眼下，{event}。", "时钟偏移未校准，{event}。", "穿孔卡吐出下一段：{event}。"),
            ("报告不能提交，所以我只签字：{event}。", "关机指令之后还有一条：{event}。", "归档校验码已锁定：{event}。"),
        ),
    },
    "test": {
        "narrative": (
            ("有人捎话来，让我去{p}看一看。{event}。", "我把路线改经{p}，隔着一段距离发现{event}。", "黄昏前赶到{p}，{event}。", "顺着旧路摸进{p}，{event}。"),
            ("沿这条路线再走两步，{event}。", "那时没人说出发生了什么，倒是{event}。", "我想找人作证时，{event}。", "转过拐角那刻，{event}。", "正当我准备退开，{event}。"),
            ("至今我记得最清楚的一处是：{event}。", "没人催我走，只有{event}。", "走出大门很远，{event}。"),
        ),
        "poetry": (
            ("拂去{p}表面的字／露出{event}。", "我借{p}的一点空处落款：{event}。", "把{p}摊在桌面／{event}。", "薄光照进{p}：{event}。"),
            ("一行写在背面／{event}。", "用指节敲空处，{event}。", "手不肯翻面／{event}。", "纸角微微卷起：{event}。", "声浪退到墙外／{event}。"),
            ("题签没有署名，只写：{event}。", "读到此处把纸折回去：{event}。", "页尾只剩一行灰字／{event}。"),
        ),
        "popular_science": (
            ("取{p}作假想观测场地，先记一个现象：{event}。", "以{p}为例。第一轮观测在原地进行。{event}。", "将{p}设为独立测试单元：{event}。", "在{p}中复核该力学过程：{event}。"),
            ("下一帧只标出发生变化的区域：{event}。", "从另一个位置观察：{event}。", "把两步分开记，才能看出{event}。", "保持其他条件不变，{event}。", "此时仪表示数表明：{event}。"),
            ("最后把可重复观察到的内容单列：{event}。", "示例到此时仍须注明：{event}。", "最终校验帧记录如下：{event}。"),
        ),
        "cyber_monologue": (
            ("我醒来时，导航只剩{p}这个词。{event}。", "离线设备没有名字；我暂时叫{p}。{event}。", "冷启动自{p}节点恢复：{event}。", "黑匣子首帧指向{p}：{event}。"),
            ("我能保持清醒直到这个信号过去：{event}。", "输出口断开后，我还在自己校对：{event}。", "系统要求我省略不重要的帧，比如{event}。", "总线静默半秒后，{event}。", "本地寄存器继续滚动：{event}。"),
            ("发不出去的东西我写在上盖里：{event}。", "把这段交给来换零件的人：{event}。", "封存前留下的最后坐标：{event}。"),
        ),
    },
}


def json_bytes(obj: object, *, line: bool = False) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":") if line else None,
                       indent=None if line else 2, allow_nan=False) + "\n").encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def u16len(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def read_catalog(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    modules = {mod["id"]: mod["director_constraints"] for mod in json.loads(raw)["modules"]}
    for mid in EVENTS:
        if mid not in modules:
            raise ValueError(f"catalog missing module {mid}")
        mod = modules[mid]
        if mod["shot_scale"] not in ("EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"):
            raise ValueError(f"{mid} invalid shot_scale")
        for key in ["tension_range", "tempo_range"]:
            lo, hi = mod[key]
            if not 0 <= lo <= hi <= 1:
                raise ValueError(f"{mid} invalid {key}")
    return modules, sha(raw)


def params(rng, mid, catalog):
    t, p, mood, *_ = EVENTS[mid]
    constraints = catalog[mid]
    def bounded(x, key):
        lo, hi = constraints[key]
        x = min(hi, max(lo, x))
        ilo = math.ceil(max(lo, x - .055) * 1000 - 1e-9)
        ihi = math.floor(min(hi, x + .055) * 1000 + 1e-9)
        return rng.randint(ilo, ihi) / 1000 if ilo <= ihi else x
    return {"tension": bounded(t, "tension_range"), "tempo": bounded(p, "tempo_range"),
            "shot_scale": constraints["shot_scale"], "mood": mood}


def wrap_doc(rng, split, style, texts, mids, catalog, provenance):
    beats, cp, cu = [], 0, 0
    beat_seeds = [rng.getrandbits(64) for _ in texts]
    for i, (text, mid) in enumerate(zip(texts, mids, strict=True)):
        par = params(random.Random(beat_seeds[i]), mid, catalog)
        duration = round(min(6.0, max(2.0, .8 + len(text) / (6.2 + 6.0 * par["tempo"]))), 2)
        size = len(text)
        units = u16len(text)
        beats.append({"index": i, "start": cp, "end": cp + size,
                      "start_utf16": cu, "end_utf16": cu + units, "text": text,
                      "duration_s": duration, "director": par, "recommended_module_id": mid})
        cp, cu = cp + size + 1, cu + units + 1
    text = "\n".join(texts)
    return {"schema_version": SCHEMA, "id": f"cde-{split}-{sha(text.encode())[:20]}",
            "split": split, "style": style, "text": text, "beats": beats,
            "provenance": provenance}


def synthesize(rng, split, style, catalog):
    scene_i = rng.randrange(len(SCENES[split]))
    struct_i = rng.randrange(len(STRUCTURES[split]))
    scene = dict(zip("porqs", SCENES[split][scene_i]))
    sequence = STRUCTURES[split][struct_i]
    texts, mids, frames, variants = [], [], [], []
    for i, group in enumerate(sequence):
        slot = 0 if i == 0 else (2 if i == len(sequence) - 1 else 1)
        frame_options = FRAMES[split][style][slot]
        j = rng.choice([j for j in range(len(frame_options))
                        if not frames or frames[-1] != f"{split}:{style}:{slot}:{j}"])
        mid = rng.choice([x for x in POOLS[group] if x not in mids] or POOLS[group])
        n_variants = len(EVENTS[mid]) - 3
        variant = rng.randrange(n_variants)
        event = EVENTS[mid][3 + variant].format(**scene)
        texts.append(frame_options[j].format(event=event, **scene))
        mids.append(mid)
        frames.append(f"{split}:{style}:{slot}:{j}")
        variants.append(variant)
    return wrap_doc(rng, split, style, texts, mids, catalog, {
        "source": "authored_compositional", "recipe": RECIPE,
        "scene_id": f"{split}:{scene_i:02d}", "structure_id": f"{split}:{struct_i:02d}",
        "frame_ids": frames, "event_variant_ids": variants,
    })


# Authored contrasts kept out of the numbered corpus and training splits (10 pairs = 20 rows).
PAIRS = (
    ("negated_alarm", "narrative", "值夜人把耳朵贴在防火门上。",
     "警报没有响，他听见的只是楼上放回桌面的水杯。", "MOD_QUIET_DRIFT",
     "警报真的响了，门缝的光跟着一格一格熄灭。", "MOD_ALARM_SHUTTER",
     "他把巡检时间写进簿子。"),
    ("quoted_overload", "cyber_monologue", "缓冲区先送来一条未签收的调试记录。",
     "“过载”只是屏上的示例字样，我看见温度留在旧刻度。", "MOD_KEYWORD_FOCUS",
     "“过载”变成了正在发生的事，读数冲出上限，屏幕一片红。", "MOD_CORE_OVERLOAD",
     "回执只保存屏幕中央。"),
    ("simile_vs_drop", "poetry", "大理石台阶把低云搁在门槛外。",
     "坠落只是杯底的倒影，杯子仍在无人碰过的桌面。", "MOD_ARCHIVE_HOLD",
     "杯子真的坠落，椅背截断了最后一点白光。", "MOD_DROP_HARD_CUT",
     "剩下的光留给一双空鞋。"),
    ("anticipated_lock", "popular_science", "把两个支架置于同一视角，作为演示。",
     "记录写了“锁死”作为风险项，但操作员只按原方向逐格移动。", "MOD_PROCESS_STEP",
     "锁死发生在最后半格，支架猛地停下，固定端持续颤动。", "MOD_GEAR_LOCK_SNAP",
     "这一段只用于区分计划与观测，不推定新的成因。"),
    ("rain_as_filename", "cyber_monologue", "存储区亮着一枚小而暗的图标🔹。",
     "“雨”是静态档案的文件名，我原地保留它的索引。", "MOD_ARCHIVE_HOLD",
     "雨真的沿金属外壳慢慢流下，把手写的索引冲浅了。", "MOD_RAIN_SLOW_PUSH",
     "我留下这一张快照。"),
    ("benign_impact_sound", "narrative", "交接时还没人往观测窗里看。",
     "隔壁只是在重放撞击的录音，窗沿边的物件一点没动。", "MOD_ARCHIVE_HOLD",
     "撞击使窗沿边的物件弹回原处，桌脚的影子也猛地一颤。", "MOD_IMPACT_RECOIL",
     "后来有人在门口捡起一枚扣子。"),
    ("glitch_label", "popular_science", "这张示意图用两次取样演示图像差异。",
     "“故障”是图例名称，两幅原图对齐后没有出现错位。", "MOD_COMPARE_SPLIT",
     "实际图像在“故障”标记处断开，上半幅错移到了右侧。", "MOD_FRACTURE_GLITCH",
     "取样的先后顺序另有标注。"),
    ("motion_vs_memory", "poetry", "我们把那一截天光夹进了票据夹。",
     "“折返”只在多年前的声音里，我眼前仍是空站。", "MOD_MEMORY_DISSOLVE",
     "白色的车头真的折返，刚掠过的影子逐寸倒走。", "MOD_TURN_REVERSE",
     "纸夹下方记着风的停处。"),
    ("tension_tempo_decouple", "narrative", "走廊尽头的指示灯仍亮着。",
     "手术灯下，仪表指针一格一格爬向红区，没有人动。", "MOD_NEEDLE_CREEP",
     "闭馆铃一连串响起，孩子们嘻嘻哈哈地跑下台阶。", "MOD_CHIME_CASCADE",
     "值班表翻到了下一页。"),
    ("sign_vs_action_exclamation", "narrative", "门口的铁皮被雨水淋得发暗。",
     "铁皮上钉着一张纸：请勿敲击！", "MOD_ARCHIVE_HOLD",
     "她把铁皮拍得一响：“请勿敲击！”", "MOD_IMPACT_RECOIL",
     "通道里重新安静下来。"),
)


def generate_rows(seed, catalog):
    rng = random.Random(seed)
    result, seen = {}, set()
    for split, count in COUNTS.items():
        rows = []
        for i in range(count):
            for _ in range(2000):
                row = synthesize(rng, split, STYLES[i % len(STYLES)], catalog)
                if row["text"] not in seen:
                    break
            else:
                raise ValueError(f"unable to fill {split} without exact duplicates")
            seen.add(row["text"])
            rows.append(row)
        rng.shuffle(rows)
        result[split] = rows
    rows = []
    for contrast_id, style, before, quiet, lo, strong, hi, after in PAIRS:
        for role, mid, middle in (("control", lo, quiet), ("contrast", hi, strong)):
            pair_seed = seed ^ int(sha(contrast_id.encode())[:16], 16)
            rng = random.Random(pair_seed)
            row = wrap_doc(rng, "counterexamples", style, (before, middle, after),
                           (QUIET[2], mid, QUIET[3]), catalog, {
                "source": "authored_minimal_contrast", "recipe": RECIPE,
                "pair_id": contrast_id, "pair_role": role, "changed_beat": 1,
            })
            rows.append(row)
    result["counterexamples"] = rows
    return result


def require(check, msg):
    if not check:
        raise ValueError(msg)


def validate(rows_by_split, catalog):
    all_texts, all_ids, owners = set(), set(), {}
    summaries = {}
    for split, rows in rows_by_split.items():
        require(len(rows) == (len(PAIRS) * 2 if split == "counterexamples" else COUNTS[split]),
                f"{split}: wrong count")
        by_style, by_md, by_mood = Counter(), Counter(), Counter()
        pairs = {}
        for row in rows:
            text, beats, st, rid = row["text"], row["beats"], row["style"], row["id"]
            require(st in STYLES and row["split"] == split and row["schema_version"] == SCHEMA,
                    f"{rid}: invalid schema/split/style")
            require(rid == f"cde-{split}-{sha(text.encode())[:20]}", f"{rid}: invalid ID")
            require(text not in all_texts and rid not in all_ids, f"{rid}: duplicate record")
            all_texts.add(text)
            all_ids.add(rid)
            require(3 <= len(beats) <= 6 and text == "\n".join(b["text"] for b in beats),
                    f"{rid}: beat coverage")
            cursor = 0
            for i, b in enumerate(beats):
                s, e, sub = b["start"], b["end"], b["text"]
                require(s == cursor and e == s + len(sub) and e > s and b["index"] == i
                        and text[s:e] == sub and (e == len(text) or text[e] == "\n"),
                        f"{rid}: codepoint offsets at beat {i}")
                require(b["start_utf16"] == u16len(text[:s]) and b["end_utf16"] == u16len(text[:e]),
                        f"{rid}: utf16 offsets at beat {i}")
                cursor = e + 1
                require(2 <= b["duration_s"] <= 6, f"{rid}: duration")
                mid, d = b["recommended_module_id"], b["director"]
                require(mid in EVENTS and mid in catalog, f"{rid}: unknown module")
                spec = catalog[mid]
                require(d["mood"] in MOODS and d["shot_scale"] == spec["shot_scale"],
                        f"{rid}: discrete controls")
                for key in ("tension", "tempo"):
                    lo, hi = spec[key + "_range"]
                    require(type(d[key]) in (float, int) and lo <= d[key] <= hi,
                            f"{rid}: {key} outside module range")
                by_md[mid] += 1
                by_mood[d["mood"]] += 1
            if split == "counterexamples":
                p = row["provenance"]
                require(p["source"] == "authored_minimal_contrast" and 0 <= p["changed_beat"] < len(beats),
                        f"{rid}: contrast provenance")
                pairs.setdefault(p["pair_id"], []).append(row)
            else:
                p = row["provenance"]
                require(p["source"] == "authored_compositional" and p["recipe"] == RECIPE
                        and len(p["frame_ids"]) == len(beats) and len(p["event_variant_ids"]) == len(beats),
                        f"{rid}: composition provenance")
                def parse_id(value, upper):
                    key, _, tail = value.partition(":")
                    require(key == split and tail.isdigit() and int(tail) < upper, f"{rid}: corrupt provenance ID {value}")
                    return int(tail)
                scene_i = parse_id(p["scene_id"], len(SCENES[split]))
                struct_i = parse_id(p["structure_id"], len(STRUCTURES[split]))
                scene = SCENES[split][scene_i]
                structure = STRUCTURES[split][struct_i]
                require(len(structure) == len(beats), f"{rid}: invalid structure length")
                for field, value in [("scene", scene), ("structure", structure)]:
                    require(owners.setdefault((field, value), split) == split, f"{rid}: {field} leakage")
                for i, (b, frame_id, variant) in enumerate(zip(beats, p["frame_ids"], p["event_variant_ids"], strict=True)):
                    expected_slot = 0 if i == 0 else (2 if i == len(beats) - 1 else 1)
                    key, style, slot, j = frame_id.split(":")
                    mid = b["recommended_module_id"]
                    n_variants = len(EVENTS[mid]) - 3
                    require(key == split and style == st and slot == str(expected_slot) and j.isdigit()
                            and int(j) < len(FRAMES[split][st][expected_slot]) and 0 <= variant < n_variants,
                            f"{rid}: unknown surface frame or variant")
                    require(mid in POOLS[structure[i]], f"{rid}: module outside sequence")
                    frame = FRAMES[split][st][expected_slot][int(j)]
                    require(owners.setdefault(("frame", frame), split) == split, f"{rid}: frame leakage")
                    env = dict(zip("porqs", scene))
                    rendered = frame.format(event=EVENTS[mid][3 + variant].format(**env), **env)
                    require(rendered == b["text"], f"{rid}: incompatible text and provenance")
            by_style[st] += 1
        if pairs:
            require(len(pairs) == len(PAIRS), f"{split}: wrong contrast family count")
            for pair in pairs.values():
                require(len(pair) == 2 and {r["provenance"]["pair_role"] for r in pair} == {"control", "contrast"},
                        "bad contrast roles")
                a, b = (x["beats"] for x in pair)
                require([i for i, (u, v) in enumerate(zip(a, b, strict=True)) if u["text"] != v["text"]] == [1]
                        and a[1]["recommended_module_id"] != b[1]["recommended_module_id"]
                        and all(a[i]["director"] == b[i]["director"]
                                and a[i]["recommended_module_id"] == b[i]["recommended_module_id"]
                                for i in (0, 2)),
                        "contrast does not isolate middle beat")
        else:
            require(len(by_md) == len(EVENTS), f"{split}: incomplete module coverage")
            require(max(by_style.values()) - min(by_style.values()) <= 1, f"{split}: unbalanced styles")
        summaries[split] = {"rows": len(rows), "beats": sum(by_md.values()), "styles": dict(by_style),
                            "modules": dict(by_md), "moods": dict(by_mood)}
    require(set(rows_by_split) == {*COUNTS, "counterexamples"}, "split set mismatch")
    return summaries


def write(out, seed, catalog, digest):
    rows = generate_rows(seed, catalog)
    summaries = validate(rows, catalog)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for split, records in rows.items():
        name = split + ".jsonl"
        data = b"".join(json_bytes(row, line=True) for row in records)
        (out / name).write_bytes(data)
        files[name] = {"sha256": sha(data), "bytes": len(data), **summaries[split]}
    manifest = {"schema_version": SCHEMA, "recipe": RECIPE, "seed": seed, "catalog_sha256": digest,
                "planned_full_count": 10000, "generated_count": sum(COUNTS.values()),
                "independently_authored_validation": False, "llm_teacher_used": False,
                "offset_convention": "0-based, half-open; start/end=Unicode code points; start_utf16/end_utf16=UTF-16 code units",
                "files": files}
    (out / "manifest.json").write_bytes(json_bytes(manifest))
    return summaries


def check(out, catalog, digest):
    manifest = json.loads((out / "manifest.json").read_bytes())
    require(manifest["schema_version"] == SCHEMA and manifest["recipe"] == RECIPE
            and manifest["catalog_sha256"] == digest and manifest["generated_count"] == sum(COUNTS.values()),
            "manifest schema, recipe, count, or catalog mismatch")
    check_rows = {}
    for split in (*COUNTS, "counterexamples"):
        name = split + ".jsonl"
        raw = (out / name).read_bytes()
        require(raw.endswith(b"\n") and manifest["files"][name]["sha256"] == sha(raw)
                and manifest["files"][name]["bytes"] == len(raw), f"{name}: invalid bytes/hash")
        check_rows[split] = [json.loads(line) for line in raw.splitlines()]
    stats = validate(check_rows, catalog)
    for split, info in stats.items():
        entry = manifest["files"][split + ".jsonl"]
        require(all(entry.get(k) == v for k, v in info.items()), f"{split}: manifest counts mismatch")
    return stats


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("generate", "check"))
    parser.add_argument("--catalog", type=Path, default=here / "pack_src" / "scripts.json")
    parser.add_argument("--out", type=Path, default=here / "data")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    try:
        catalog, digest = read_catalog(args.catalog)
        stats = (write(args.out, args.seed, catalog, digest) if args.operation == "generate"
                 else check(args.out, catalog, digest))
    except (ValueError, OSError, KeyError, TypeError) as err:
        print(f"dataset {args.operation}: {err}", file=sys.stderr)
        return 1
    print(json.dumps({k: {j: v[j] for j in ("rows", "beats", "styles")} for k, v in stats.items()},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
