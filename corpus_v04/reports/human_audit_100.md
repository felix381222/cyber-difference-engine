# v0.4 人工抽检表（100 条分层样本）

> 抽样口径：按 7 模组分组 × 3 档位（weak/mid/strong）× 4 文风 × 3 切分集（train/validation/test）分层抽样，100 条内核零重复。按「分组 → 档位 → 张力升序」排列，便于直接核对同组内张力排序是否合理。
> 验收标准（`高效标注方案_v0.4.md` §9 里程碑 D）：人工抽检合格率 ≥ 90%。

## 分布统计

- 切分集：{'test': 30, 'train': 40, 'validation': 30}
- 文风：{'cyber_monologue': 25, 'narrative': 25, 'poetry': 25, 'popular_science': 25}
- 档位：{'mid': 34, 'strong': 33, 'weak': 33}
- 分组：{'CONTINUOUS_FLOW': 14, 'DISCOVERY_REVEAL': 14, 'HIGH_IMPACT_STRIKE': 15, 'LIVELY_PULSE': 14, 'SUSPENSE_HOLD': 15, 'TECHNICAL_EXPLAIN': 14, 'WIDE_BREATHER': 14}

## 抽检明细（请在 `human_audit_100.csv` 中填写人工结论列）

| 编号 | 集 | 文风 | 分组 / 模组 | 档 | T | V | 景别 | 色温 | 重组后节拍文本 | 人工判定 |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- | --- | --- |
| AUD_001 | val | narr | `MOD_IMPACT_RECOIL` | weak | 0.64 | 0.62 | WIDE | COOL | 后来有人指给我看，穿孔带被撕成条状，纸屑在气流中翻滚。 | [ ] |
| AUD_002 | tes | cybe | `MOD_FRACTURE_GLITCH` | weak | 0.68 | 0.76 | WIDE | NEUTRAL | 坐标锁在植物蜡叶室这一格：穿孔带崩开，缆线拉断另一侧的固定螺栓。 | [ ] |
| AUD_003 | val | poet | `MOD_DROP_HARD_CUT` | weak | 0.69 | 0.78 | MEDIUM | COOL | 夹在书签旁的是：刻度盘从墙上脱落旋转。 | [ ] |
| AUD_004 | tra | popu | `MOD_FRACTURE_GLITCH` | weak | 0.72 | 0.94 | MEDIUM | WARM | 本次把观测点设在老式排版间：膜片破碎后，指针倒飞撞碎旁边的玻璃罩。 | [ ] |
| AUD_005 | tes | cybe | `MOD_ALARM_SHUTTER` | weak | 0.73 | 0.91 | MEDIUM | NEUTRAL | 翻到下一段穿孔记录：应急制动启动机械臂强行锁定所有关节。 | [ ] |
| AUD_006 | tra | cybe | `MOD_CORE_OVERLOAD` | mid | 0.77 | 0.42 | CLOSE_UP | NEUTRAL | 有一帧落进审计窗口：铰链处冒出细密白色的蒸汽云。 | [ ] |
| AUD_007 | tes | cybe | `MOD_IMPACT_RECOIL` | mid | 0.77 | 0.90 | EXTREME_CLOSE_UP | NEUTRAL | 重新上电后定位到轮渡驾驶台：刻度盘指针被瞬间甩飞，刻度线模糊成光斑。 | [ ] |
| AUD_008 | tra | popu | `MOD_CORE_OVERLOAD` | mid | 0.79 | 0.76 | EXTREME_CLOSE_UP | COOL | 本阶段采样结束于：穿孔带在传动轴上疯狂跳动。 | [ ] |
| AUD_009 | tra | cybe | `MOD_FRACTURE_GLITCH` | mid | 0.79 | 0.55 | WIDE | COOL | 封存快照的末帧是：支架焊缝开裂，巨大横梁缓慢滑向人群。 | [ ] |
| AUD_010 | val | cybe | `MOD_DROP_HARD_CUT` | mid | 0.82 | 0.65 | WIDE | COOL | 镜像区同步出新片段：齿轮锁扣崩断，沉重飞轮垂直砸向水泥地，火花四溅。 | [ ] |
| AUD_011 | tra | cybe | `MOD_FRACTURE_GLITCH` | mid | 0.82 | 0.90 | CLOSE_UP | WARM | 我把这段缓冲写入本地：螺栓螺纹滑牙，扳手打滑震伤操作者手掌。 | [ ] |
| AUD_012 | val | poet | `MOD_ALARM_SHUTTER` | mid | 0.85 | 0.98 | CLOSE_UP | NEUTRAL | 风洞控制廊的轮廓以内／数据流在屏幕前具象化为黑色毒雾，。 | [ ] |
| AUD_013 | tes | poet | `MOD_ALARM_SHUTTER` | strong | 0.90 | 0.96 | EXTREME_CLOSE_UP | COOL | 题签没有署名，只写：穿孔带撕裂带出黑烟。 | [ ] |
| AUD_014 | val | cybe | `MOD_GEAR_LOCK_SNAP` | strong | 0.93 | 0.72 | MEDIUM | WARM | 镜像区同步出新片段：指针旋转半圈后彻底卡住。 | [ ] |
| AUD_015 | tes | cybe | `MOD_GEAR_LOCK_SNAP` | strong | 0.93 | 0.58 | EXTREME_CLOSE_UP | COOL | 当前帧来自植物蜡叶室传感器：棘爪再次精准落入凹槽深处。 | [ ] |
| AUD_016 | tes | narr | `MOD_SILENT_COUNTDOWN` | weak | 0.55 | 0.15 | CLOSE_UP | COOL | 沿这条路线再走两步，指针划过刻度盘边缘发出细微声响。 | [ ] |
| AUD_017 | tra | cybe | `MOD_LOCK_STARE` | weak | 0.56 | 0.30 | EXTREME_CLOSE_UP | WARM | 结束巡检前的附注：缆线绝缘层熔化，焦糊味在狭小空间弥漫。 | [ ] |
| AUD_018 | tes | popu | `MOD_LOCK_STARE` | weak | 0.61 | 0.22 | CLOSE_UP | NEUTRAL | 沿同一轴线继续观测：游标卡在临界位置，机械臂颤抖着无法回退。 | [ ] |
| AUD_019 | tes | poet | `MOD_VALVE_TREMOR` | weak | 0.64 | 0.28 | CLOSE_UP | WARM | 抄完这一句便搁笔／膜片中心凹陷深度逐渐接近破裂阈值。 | [ ] |
| AUD_020 | tra | poet | `MOD_LOCK_STARE` | weak | 0.65 | 0.48 | CLOSE_UP | COOL | 隔着一页纸，齿轮咬合瞬间卡死，金属齿尖崩出细微火花。 | [ ] |
| AUD_021 | tra | narr | `MOD_VALVE_TREMOR` | weak | 0.65 | 0.48 | EXTREME_CLOSE_UP | COOL | 过了一会儿，棘爪卡入齿槽时发出尖锐高频啸叫。 | [ ] |
| AUD_022 | tra | narr | `MOD_SHADOW_APPROACH` | weak | 0.66 | 0.48 | CLOSE_UP | COOL | 那天我到船坞值守台时，棘轮疯狂倒退发出尖叫。 | [ ] |
| AUD_023 | tes | narr | `MOD_SHADOW_APPROACH` | weak | 0.66 | 0.30 | CLOSE_UP | NEUTRAL | 把门带上之前，膜片颤动映出扭曲人脸。 | [ ] |
| AUD_024 | tra | poet | `MOD_NEEDLE_CREEP` | mid | 0.67 | 0.29 | MEDIUM | COOL | 把楼顶温室折进信封／铰链锈蚀断裂，指针在红区内彻底迷失。 | [ ] |
| AUD_025 | val | popu | `MOD_PRESSURE_HOLD` | mid | 0.71 | 0.32 | EXTREME_CLOSE_UP | NEUTRAL | 末段采样以此收尾：刻度盘边缘卷曲，玻璃表面出现裂纹。 | [ ] |
| AUD_026 | val | popu | `MOD_VALVE_TREMOR` | mid | 0.75 | 0.40 | CLOSE_UP | NEUTRAL | 按序列进入下一观测段：穿孔带边缘随低频震动扭曲变形。！ | [ ] |
| AUD_027 | tra | poet | `MOD_VALVE_TREMOR` | strong | 0.83 | 0.20 | EXTREME_CLOSE_UP | WARM | 行间空隙里：棘爪咬合弹簧，金属质感在强光下闪烁。 | [ ] |
| AUD_028 | tes | popu | `MOD_PRESSURE_HOLD` | strong | 0.85 | 0.08 | CLOSE_UP | NEUTRAL | 采样表最后一项显示：指针凝滞在刻度盘边缘颤抖。 | [ ] |
| AUD_029 | tra | poet | `MOD_LOCK_STARE` | strong | 0.87 | 0.36 | EXTREME_CLOSE_UP | WARM | 隔着一页纸，阀门护罩被无形力量猛地向外推挤。 | [ ] |
| AUD_030 | tra | popu | `MOD_PRESSURE_HOLD` | strong | 0.87 | 0.22 | MEDIUM | COOL | 对照下一格样本：刻度盘转速归零后剧烈抖动。 | [ ] |
| AUD_031 | val | cybe | `MOD_DISCOVERY_IRIS` | weak | 0.41 | 0.35 | MEDIUM | COOL | 写完这一行便转入待机：阀门关紧阻断最后希望。 | [ ] |
| AUD_032 | tra | popu | `MOD_MEMORY_DISSOLVE` | weak | 0.43 | 0.38 | MEDIUM | WARM | 在精密天平间的标准场景里：缆线松弛垂落，末端轻轻触碰冰冷地面。 | [ ] |
| AUD_033 | tra | cybe | `MOD_DATA_UNFOLD` | weak | 0.44 | 0.29 | WIDE | WARM | 端口接通标本制作台节点：闸门缓缓开启露出金属面。 | [ ] |
| AUD_034 | tes | cybe | `MOD_SIGNAL_TRACE` | weak | 0.44 | 0.29 | MEDIUM | WARM | 本地总线读出下一项：闸门缓缓升起露出锈蚀齿轮。 | [ ] |
| AUD_035 | tes | poet | `MOD_REVEAL_SCALE` | mid | 0.52 | 0.42 | CLOSE_UP | WARM | 植物蜡叶室的门框框住了／巨型钻头穿透地壳深处震起漫天碎石。 | [ ] |
| AUD_036 | tes | narr | `MOD_SIGNAL_TRACE` | mid | 0.52 | 0.71 | WIDE | COOL | 推开植物蜡叶室侧门进去，刻度盘旋转加速显示红色数据。 | [ ] |
| AUD_037 | tra | cybe | `MOD_REVEAL_SCALE` | mid | 0.54 | 0.52 | EXTREME_CLOSE_UP | WARM | 指针移到相邻地址：纳米虫群覆盖镜面使其迅速失去光泽。 | [ ] |
| AUD_038 | tes | narr | `MOD_DISCOVERY_IRIS` | mid | 0.55 | 0.33 | CLOSE_UP | WARM | 走下台阶前我又望了一眼：刻度盘静止，闸门后铰链无声裂开一道。 | [ ] |
| AUD_039 | tra | popu | `MOD_DATA_UNFOLD` | mid | 0.56 | 0.76 | MEDIUM | COOL | 放大局部状态可见：膜片颤动映出窗外闪电掠过瞬间。 | [ ] |
| AUD_040 | val | narr | `MOD_MEMORY_DISSOLVE` | mid | 0.61 | 0.47 | WIDE | WARM | 临别回头望了一眼，闸门关闭切断暖光投射进房间。 | [ ] |
| AUD_041 | tra | narr | `MOD_MEMORY_DISSOLVE` | mid | 0.62 | 0.48 | CLOSE_UP | NEUTRAL | 离开前又看了一眼：穿孔带穿过铰链发出沉闷低响。 | [ ] |
| AUD_042 | tra | popu | `MOD_REVEAL_SCALE` | strong | 0.66 | 0.33 | CLOSE_UP | WARM | 放大局部状态可见：滤网过滤沙尘让浑浊空气变得清澈透明。 | [ ] |
| AUD_043 | tra | cybe | `MOD_DATA_UNFOLD` | strong | 0.67 | 0.62 | CLOSE_UP | WARM | 有一帧落进审计窗口：棘爪跳跃发出清脆声响。 | [ ] |
| AUD_044 | val | popu | `MOD_REVEAL_SCALE` | strong | 0.67 | 0.29 | MEDIUM | NEUTRAL | 按序列进入下一观测段：刻度盘数字模糊显示时间已极度漫长。 | [ ] |
| AUD_045 | tra | poet | `MOD_TRANSIT_TRACK` | weak | 0.38 | 0.51 | CLOSE_UP | NEUTRAL | 余白留给末尾：游标精准对准刻度盘中心点。 | [ ] |
| AUD_046 | val | narr | `MOD_TRANSIT_TRACK` | weak | 0.38 | 0.50 | CLOSE_UP | WARM | 紧挨着那处地方，指针扫过刻度盘带来温热震动。 | [ ] |
| AUD_047 | val | poet | `MOD_ROUTINE_PULSE` | weak | 0.44 | 0.92 | MEDIUM | WARM | 墨线拐向另一边：棘爪卡死位置无法继续推动齿轮。 | [ ] |
| AUD_048 | val | popu | `MOD_TRANSIT_TRACK` | mid | 0.49 | 0.60 | EXTREME_CLOSE_UP | NEUTRAL | 复核记录表的末项是：穿孔带穿过针孔，色带连续向卷轴延伸。 | [ ] |
| AUD_049 | val | poet | `MOD_TURN_REVERSE` | mid | 0.50 | 0.86 | MEDIUM | NEUTRAL | 夹在书签旁的是：男人转身踢坏棘爪导致整台机器停摆。 | [ ] |
| AUD_050 | val | popu | `MOD_CROWD_DRIFT` | mid | 0.51 | 0.55 | WIDE | COOL | 现在把注意力移向另一处局部：缆线从头顶垂落悬在半空。 | [ ] |
| AUD_051 | val | popu | `MOD_SEQUENCE_BUILD` | mid | 0.52 | 0.88 | EXTREME_CLOSE_UP | NEUTRAL | 复核记录表的末项是：控制杆推动到底，机房内的警报声瞬间炸裂。 | [ ] |
| AUD_052 | tra | narr | `MOD_SEQUENCE_BUILD` | strong | 0.60 | 0.50 | EXTREME_CLOSE_UP | NEUTRAL | 合上门之前，齿轮咬合声由断续渐连成轰鸣。 | [ ] |
| AUD_053 | tes | poet | `MOD_TRANSIT_TRACK` | strong | 0.60 | 0.48 | MEDIUM | NEUTRAL | 题签没有署名，只写：闸门缓缓升起阻挡水流。 | [ ] |
| AUD_054 | tra | narr | `MOD_CROWD_DRIFT` | strong | 0.64 | 0.65 | MEDIUM | WARM | 随后，液压杆伸长顶起沉重的金属横梁。 | [ ] |
| AUD_055 | val | popu | `MOD_ROUTINE_PULSE` | strong | 0.65 | 0.63 | CLOSE_UP | COOL | 将观测框架移至轮船厨房：活塞往复运动挤压空气发出嘶鸣。 | [ ] |
| AUD_056 | tra | popu | `MOD_TRANSIT_TRACK` | strong | 0.65 | 0.66 | CLOSE_UP | COOL | 选取铁路信号楼作为观测对象：链条松脱后重新扣紧锁死。 | [ ] |
| AUD_057 | tes | narr | `MOD_CHASE_STEP` | strong | 0.67 | 0.77 | EXTREME_CLOSE_UP | WARM | 沿这条路线再走两步，嘴唇干裂撕开一点鲜红血痕。 | [ ] |
| AUD_058 | val | popu | `MOD_TURN_REVERSE` | strong | 0.69 | 0.78 | MEDIUM | COOL | 下一格采样显示：游标卡尺夹住游丝发出尖锐的摩擦声。 | [ ] |
| AUD_059 | tra | cybe | `MOD_CALIBRATION_SCAN` | weak | 0.30 | 0.62 | EXTREME_CLOSE_UP | COOL | 有一帧落进审计窗口：膜片撕裂导致气压瞬间释放。 | [ ] |
| AUD_060 | tra | poet | `MOD_GEAR_DEMONSTRATION` | weak | 0.32 | 0.60 | MEDIUM | WARM | 行间空隙里：齿轮组磨损痕迹在比例尺上清晰显现。 | [ ] |
| AUD_061 | tes | poet | `MOD_GEAR_DEMONSTRATION` | mid | 0.34 | 0.25 | EXTREME_CLOSE_UP | COOL | 隔着窗棂望去／细齿轮咬合时发出刺耳尖啸。 | [ ] |
| AUD_062 | tra | poet | `MOD_CALIBRATION_SCAN` | mid | 0.37 | 0.20 | EXTREME_CLOSE_UP | WARM | 目光先落到制冰车间：膜片粘连，读数永远停留在此刻。 | [ ] |
| AUD_063 | tra | cybe | `MOD_CALIBRATION_SCAN` | mid | 0.37 | 0.40 | MEDIUM | COOL | 下一行日志显示：闸门闭合，最后一缕光被切断。 | [ ] |
| AUD_064 | tra | cybe | `MOD_DIAGRAM_PAN` | mid | 0.42 | 0.72 | CLOSE_UP | WARM | 本地回放切到这一段：膜片振动频率加快直至破裂发出清脆爆破声。 | [ ] |
| AUD_065 | val | poet | `MOD_DIAGRAM_PAN` | mid | 0.44 | 0.72 | MEDIUM | COOL | 把陶瓷烧成间剪下来折起：棘爪连续撞击导致计数盘崩裂碎片四处飞溅。 | [ ] |
| AUD_066 | val | popu | `MOD_LAYER_EXPLAIN` | strong | 0.46 | 0.22 | WIDE | NEUTRAL | 末段采样以此收尾：闸门缓缓下沉淹没下方游标读数。 | [ ] |
| AUD_067 | val | narr | `MOD_COMPARE_SPLIT` | strong | 0.50 | 0.48 | EXTREME_CLOSE_UP | NEUTRAL | 转过身去时，螺杆旋转螺纹咬合太紧。 | [ ] |
| AUD_068 | val | narr | `MOD_GEAR_DEMONSTRATION` | strong | 0.52 | 0.70 | CLOSE_UP | NEUTRAL | 我们从高架养护亭的入口望进去，穿孔带卷曲缠绕卡住高速旋转轴。 | [ ] |
| AUD_069 | tra | narr | `MOD_DIAGRAM_PAN` | strong | 0.53 | 0.52 | CLOSE_UP | COOL | 在铁路信号楼的过道边，指针颤动不止，棘爪在齿轮边缘反复试探滑移。 | [ ] |
| AUD_070 | val | narr | `MOD_PROCESS_STEP` | strong | 0.54 | 0.70 | WIDE | COOL | 等我抬头再瞧，缆线突然绷紧牵拉支架发出金属颤音。 | [ ] |
| AUD_071 | tra | poet | `MOD_PROCESS_STEP` | strong | 0.56 | 0.50 | MEDIUM | WARM | 折痕旁边写着：膜片振动放大声波震碎脆弱的玻璃罩。 | [ ] |
| AUD_072 | tes | popu | `MOD_LAYER_EXPLAIN` | strong | 0.57 | 0.98 | WIDE | COOL | 本组实验的收尾记录为：铰链断裂导致悬挂重物轰然坠落地。 | [ ] |
| AUD_073 | tes | popu | `MOD_LIGHT_SHUTTLE` | weak | 0.16 | 0.68 | EXTREME_CLOSE_UP | COOL | 采样表最后一项显示：穿孔带倒卷，墨迹晕染，纸页翻飞带动光影流转。 | [ ] |
| AUD_074 | tra | cybe | `MOD_CHIME_CASCADE` | weak | 0.17 | 0.75 | CLOSE_UP | COOL | 封存快照的末帧是：膜片震颤引发连续音波。 | [ ] |
| AUD_075 | tes | poet | `MOD_QUICK_SORT` | weak | 0.18 | 0.70 | EXTREME_CLOSE_UP | WARM | 最后一行留在页尾／游标嵌入过深，金属部件发出刺耳噪音。 | [ ] |
| AUD_076 | val | cybe | `MOD_CHIME_CASCADE` | weak | 0.19 | 0.85 | EXTREME_CLOSE_UP | NEUTRAL | 报告未上传，我先签字：发条齿轮驱动秒针跳动。 | [ ] |
| AUD_077 | tes | cybe | `MOD_QUICK_SORT` | weak | 0.20 | 0.80 | CLOSE_UP | COOL | 审计指针推进一格：穿孔带在高速下撕开纸面，发出锐利声响。 | [ ] |
| AUD_078 | val | cybe | `MOD_LIGHT_SHUTTLE` | weak | 0.22 | 0.76 | MEDIUM | COOL | 寄存器切到备用页：挡板开合，气流涌动，带动纸币飞舞如蝶。 | [ ] |
| AUD_079 | val | poet | `MOD_CHIME_CASCADE` | mid | 0.28 | 0.70 | CLOSE_UP | COOL | 两行字之间／阀门手柄转动切断气流。 | [ ] |
| AUD_080 | tra | narr | `MOD_QUICK_SORT` | mid | 0.31 | 0.62 | CLOSE_UP | NEUTRAL | 在玻璃诊室的过道边，缆线拉扯导致铰链发出沉重叹息。 | [ ] |
| AUD_081 | tes | popu | `MOD_BREEZE_SWEEP` | mid | 0.32 | 0.85 | CLOSE_UP | NEUTRAL | 在中间阶段可观测到：旗帜在风中猎猎作响，旗杆剧烈晃动。 | [ ] |
| AUD_082 | val | cybe | `MOD_LIGHT_SHUTTLE` | strong | 0.37 | 0.92 | MEDIUM | NEUTRAL | 留给下一班终端的附记：齿轮飞转搅乱时间显示数字。 | [ ] |
| AUD_083 | val | popu | `MOD_BRISK_RELAY` | strong | 0.41 | 0.65 | EXTREME_CLOSE_UP | COOL | 下一次取样沿用同一视角：膜片震动发出嗡嗡声放大微弱信号。 | [ ] |
| AUD_084 | val | narr | `MOD_PLAYFUL_TICK` | strong | 0.44 | 0.70 | MEDIUM | NEUTRAL | 转过身去时，活塞在气缸内清脆快速往复。 | [ ] |
| AUD_085 | tes | narr | `MOD_BREEZE_SWEEP` | strong | 0.46 | 0.88 | CLOSE_UP | COOL | 把门带上之前，螺旋桨疯狂转动，激起水花四处飞溅。 | [ ] |
| AUD_086 | tra | poet | `MOD_BRISK_RELAY` | strong | 0.47 | 0.91 | WIDE | COOL | 转向背面时／传动轴旋转带动整个机组同步工作。 | [ ] |
| AUD_087 | tes | poet | `MOD_EMPTY_PLATFORM` | weak | 0.11 | 0.20 | MEDIUM | COOL | 页边批注写着：阀门手柄转动阻滞在中间位置。 | [ ] |
| AUD_088 | tes | narr | `MOD_ARCHIVE_HOLD` | weak | 0.12 | 0.35 | EXTREME_CLOSE_UP | COOL | 走下台阶前我又望了一眼：游标尺刻度因震动模糊不清。 | [ ] |
| AUD_089 | tra | narr | `MOD_QUIET_DRIFT` | weak | 0.13 | 0.20 | CLOSE_UP | WARM | 合上门之前，指针跳动后停住，影子在墙面上拉长变淡。 | [ ] |
| AUD_090 | tra | narr | `MOD_QUIET_DRIFT` | weak | 0.14 | 0.25 | CLOSE_UP | NEUTRAL | 推开矿井模型室的门那会儿，指针划过刻度盘边缘，发出极轻的摩擦声响。 | [ ] |
| AUD_091 | tes | narr | `MOD_RAIN_SLOW_PUSH` | weak | 0.15 | 0.38 | MEDIUM | NEUTRAL | 刚在船闸值班房放下手里的包，纸窗被风吹得剧烈拍打墙壁。 | [ ] |
| AUD_092 | tra | narr | `MOD_NIGHT_WATCH` | mid | 0.23 | 0.14 | MEDIUM | WARM | 同一排位置上，刻度盘阴影随角度变化拉长至地面。 | [ ] |
| AUD_093 | tes | cybe | `MOD_RAIN_SLOW_PUSH` | mid | 0.24 | 0.20 | EXTREME_CLOSE_UP | NEUTRAL | 内部时钟跳到下一格：铜管收缩导致接缝处渗出液体。 | [ ] |
| AUD_094 | tes | cybe | `MOD_SNOW_WIDE` | mid | 0.26 | 0.28 | WIDE | COOL | 本地总线读出下一项：闸门重重关闭，缆线勒紧周围的积雪块。 | [ ] |
| AUD_095 | tes | popu | `MOD_QUIET_DRIFT` | mid | 0.29 | 0.51 | CLOSE_UP | WARM | 以标本陈列库为例，第一轮观测在原地进行：弹簧钢片在底座旁弯曲复原。 | [ ] |
| AUD_096 | tes | poet | `MOD_EMPTY_PLATFORM` | mid | 0.30 | 0.50 | CLOSE_UP | COOL | 收进档案袋前：游标滑动记录微小位移。 | [ ] |
| AUD_097 | tra | poet | `MOD_RAIN_SLOW_PUSH` | strong | 0.35 | 0.24 | WIDE | COOL | 在电缆竖井口的角落里／雨幕尽头模糊出现黑影轮廓。 | [ ] |
| AUD_098 | val | popu | `MOD_NIGHT_WATCH` | strong | 0.36 | 0.08 | EXTREME_CLOSE_UP | NEUTRAL | 先在铁道道口房建立基线视图：游标归零确认机械处于完全静止。 | [ ] |
| AUD_099 | tra | poet | `MOD_NIGHT_WATCH` | strong | 0.41 | 0.05 | CLOSE_UP | COOL | 行间空隙里：铰链在寂静中发出低沉的金属摩擦。 | [ ] |
| AUD_100 | tra | popu | `MOD_RAIN_SLOW_PUSH` | strong | 0.41 | 0.25 | MEDIUM | COOL | 把镜头留在示意区域：金属支架在冷雨中微微弯曲。 | [ ] |
