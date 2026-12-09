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
| AUD_001 | val | cybe | `MOD_CORE_OVERLOAD` | weak | 0.62 | 0.47 | CLOSE_UP | NEUTRAL | 时钟脉冲推到下一拍：游标滑过主尺末段，操作员把它推回起始刻位。 | [ ] |
| AUD_002 | tes | cybe | `MOD_CORE_OVERLOAD` | weak | 0.63 | 0.50 | EXTREME_CLOSE_UP | COOL | 自检表第一行是雷达校准台：齿轮咬合时缺了一齿，机器照旧转完这一圈。 | [ ] |
| AUD_003 | tes | narr | `MOD_DROP_HARD_CUT` | weak | 0.64 | 0.61 | MEDIUM | NEUTRAL | 沿这条路线再走两步，缆线从卡扣里溜出，沿着地面甩成一道弯。 | [ ] |
| AUD_004 | val | poet | `MOD_GEAR_LOCK_SNAP` | weak | 0.68 | 0.68 | EXTREME_CLOSE_UP | WARM | 夹在书签旁的是：棘轮齿尖跳过一格，弹簧片顺势弹直，锁舌轻快滑入槽底。 | [ ] |
| AUD_005 | tes | poet | `MOD_IMPACT_RECOIL` | weak | 0.68 | 0.50 | EXTREME_CLOSE_UP | NEUTRAL | 一行写在背面／反弹簧一缩一伸，撞锤头轻磕在限位块上晃了两下。 | [ ] |
| AUD_006 | tes | narr | `MOD_CORE_OVERLOAD` | weak | 0.70 | 0.33 | MEDIUM | NEUTRAL | 那天午后绕道邮轮顶层，活塞推到底又缓缓退回，缸体温度稳在中段。 | [ ] |
| AUD_007 | tes | cybe | `MOD_FRACTURE_GLITCH` | mid | 0.74 | 0.47 | EXTREME_CLOSE_UP | NEUTRAL | 发不出去的记录我写在上盖里：铰链咬住最后一毫米，盖板边缘的横裂停在那里。 | [ ] |
| AUD_008 | tes | narr | `MOD_CORE_OVERLOAD` | mid | 0.78 | 0.68 | WIDE | NEUTRAL | 推开矿区调度廊侧门进去，整排继电器噼啪连响，节奏轻快一路推进。 | [ ] |
| AUD_009 | tes | cybe | `MOD_GEAR_LOCK_SNAP` | mid | 0.80 | 0.29 | MEDIUM | COOL | 末行校验和附着在这一幕：铰链缓慢合拢，门缝里的光被削成一条线。 | [ ] |
| AUD_010 | val | cybe | `MOD_CORE_OVERLOAD` | mid | 0.85 | 0.26 | CLOSE_UP | COOL | 尚可向离线日志追缴一帧：指针屏着呼吸，一寸一寸逼近那道熔断红线。 | [ ] |
| AUD_011 | tra | narr | `MOD_FRACTURE_GLITCH` | strong | 0.86 | 0.57 | MEDIUM | COOL | 紧接着，斜齿轮把断齿甩出壳外，机身侧向撕开一道长口。 | [ ] |
| AUD_012 | tes | popu | `MOD_DROP_HARD_CUT` | strong | 0.92 | 0.82 | CLOSE_UP | COOL | 比对相邻时段可见：滚珠从轴承里挤出来，坠落时撞翻一排零件盒。 | [ ] |
| AUD_013 | val | cybe | `MOD_CORE_OVERLOAD` | strong | 0.93 | 0.82 | WIDE | WARM | 回放指针落在此处：铰链被热浪顶开，闸门反砸回来撞塌了导轨。 | [ ] |
| AUD_014 | tes | poet | `MOD_CORE_OVERLOAD` | strong | 0.94 | 0.19 | CLOSE_UP | WARM | 在邮轮顶层的回廊里写下：熔芯一点点发白，光在玻璃罩里凝住不散。 | [ ] |
| AUD_015 | tra | cybe | `MOD_IMPACT_RECOIL` | strong | 0.95 | 0.68 | MEDIUM | WARM | 总线继续向前翻页：凸轮转过死点，顶杆回抽过来打在护板上。 | [ ] |
| AUD_016 | val | cybe | `MOD_NEEDLE_CREEP` | weak | 0.55 | 0.47 | EXTREME_CLOSE_UP | COOL | 校验位通过，下一条是：指针悬在刻度边缘，红区还隔着两格。 | [ ] |
| AUD_017 | val | poet | `MOD_VALVE_TREMOR` | weak | 0.60 | 0.43 | CLOSE_UP | COOL | 墨线拐向另一边：游标读数一次次对不上，尺面被划出浅白的痕。 | [ ] |
| AUD_018 | val | cybe | `MOD_LOCK_STARE` | weak | 0.61 | 0.71 | WIDE | COOL | 关机指令之后还有一条：两人穿过机库长廊，臂下锁匣随步伐轻晃，轮影在墙面拉长又缩短。 | [ ] |
| AUD_019 | tes | poet | `MOD_SILENT_COUNTDOWN` | weak | 0.61 | 0.75 | EXTREME_CLOSE_UP | NEUTRAL | 页边批注写着：小锤哒哒连敲三下，铜片弹回原位清脆收声。 | [ ] |
| AUD_020 | tes | poet | `MOD_SHADOW_APPROACH` | weak | 0.62 | 0.64 | CLOSE_UP | WARM | 天文站副楼的门框框住了／穿孔带滑过读头，孔洞的光斑在墙上排成一线。 | [ ] |
| AUD_021 | val | poet | `MOD_PRESSURE_HOLD` | weak | 0.64 | 0.89 | EXTREME_CLOSE_UP | NEUTRAL | 把高架养护亭剪下来折起：小锤哒哒哒连敲六下，把读数敲得整整齐齐。 | [ ] |
| AUD_022 | val | cybe | `MOD_VALVE_TREMOR` | mid | 0.68 | 0.15 | EXTREME_CLOSE_UP | WARM | 写完这一行便转入待机：卡钳的嘴夹住薄壁，指腹能感到那层壳在颤。 | [ ] |
| AUD_023 | val | popu | `MOD_NEEDLE_CREEP` | mid | 0.71 | 0.71 | CLOSE_UP | WARM | 切换至侧面通道可见：拨杆啪啪连拨三下，指针轻巧弹回零位，收工。 | [ ] |
| AUD_024 | val | poet | `MOD_PRESSURE_HOLD` | mid | 0.78 | 0.12 | CLOSE_UP | COOL | 旧页还留着一段空白／表针贴着零位纹丝不动，膜片在表窗后慢慢鼓胀起来。 | [ ] |
| AUD_025 | val | cybe | `MOD_SILENT_COUNTDOWN` | mid | 0.78 | 0.61 | CLOSE_UP | COOL | 镜像区同步出新片段：皮带开始打滑，转速跳过操作者给的刻度。 | [ ] |
| AUD_026 | tra | poet | `MOD_NEEDLE_CREEP` | strong | 0.81 | 0.22 | MEDIUM | NEUTRAL | 最后一格写着／指针已经爬上红线内侧的弧面，铜壳深处齿轮的咬合声变得又慢又黏，像在吞口水。 | [ ] |
| AUD_027 | tes | poet | `MOD_SHADOW_APPROACH` | strong | 0.81 | 0.36 | MEDIUM | NEUTRAL | 读到此处把纸折回去：暗影贴着墙根缓缓压近，齿轮的咬合声越来越沉。 | [ ] |
| AUD_028 | tes | popu | `MOD_SHADOW_APPROACH` | strong | 0.87 | 0.82 | EXTREME_CLOSE_UP | WARM | 从另一个位置观察：最后一枚齿崩掉，齿轮的整圈咬合随即松开。 | [ ] |
| AUD_029 | tra | poet | `MOD_SILENT_COUNTDOWN` | strong | 0.89 | 0.71 | MEDIUM | NEUTRAL | 换到下一行／穿孔带缠进滚轮，一路把后面的纸带全撕开。 | [ ] |
| AUD_030 | tes | popu | `MOD_LOCK_STARE` | strong | 0.91 | 0.15 | EXTREME_CLOSE_UP | WARM | 下一帧只标出发生变化的区域：临界灯亮起前那一秒，整台机器屏住了呼吸。 | [ ] |
| AUD_031 | val | narr | `MOD_REVEAL_SCALE` | weak | 0.42 | 0.58 | WIDE | COOL | 当天结束前，最后一枚齿轮咬合到位，机房在视野里缩成一块铁。 | [ ] |
| AUD_032 | tes | narr | `MOD_DISCOVERY_IRIS` | weak | 0.43 | 0.50 | CLOSE_UP | NEUTRAL | 那时没人开口，倒是滑轮空转了两下，钢索在槽里慢慢归正。 | [ ] |
| AUD_033 | tra | popu | `MOD_SIGNAL_TRACE` | weak | 0.43 | 0.85 | MEDIUM | NEUTRAL | 把装置置于楼顶温室中：机械臂夹住穿孔带快速一扯，断口整齐，卷盘顺势转了两周。 | [ ] |
| AUD_034 | tra | popu | `MOD_MEMORY_DISSOLVE` | weak | 0.50 | 0.22 | MEDIUM | WARM | 本轮演示定格在：扳手扣上螺母，腕子先试了半寸行程。 | [ ] |
| AUD_035 | tra | popu | `MOD_KEYWORD_FOCUS` | weak | 0.51 | 0.36 | MEDIUM | WARM | 把镜头留在示意区域：绞盘松了半圈，闸门上的红漆字被水泡得发胀。 | [ ] |
| AUD_036 | tra | narr | `MOD_DATA_UNFOLD` | mid | 0.58 | 0.57 | MEDIUM | WARM | 旁边的台面上，小齿轮空转两圈后突然咬住主轴，整排齿条开始往前推。 | [ ] |
| AUD_037 | val | poet | `MOD_DISCOVERY_IRIS` | mid | 0.60 | 0.26 | EXTREME_CLOSE_UP | COOL | 影子斜着落笔：铜制光圈一齿一齿收拢，缝隙里那点光被缓缓掐灭。 | [ ] |
| AUD_038 | tra | poet | `MOD_KEYWORD_FOCUS` | mid | 0.60 | 0.26 | EXTREME_CLOSE_UP | COOL | 目光先落到玻璃诊室：对焦筒内壁的螺旋纹路一寸寸咬合，金属摩擦声被压得极低，镜头仍在逼近。 | [ ] |
| AUD_039 | tes | poet | `MOD_REVEAL_SCALE` | mid | 0.62 | 0.29 | CLOSE_UP | COOL | 页边批注写着：缆线缓缓放长，吊钩沉向井底那点微光。 | [ ] |
| AUD_040 | val | cybe | `MOD_KEYWORD_FOCUS` | mid | 0.63 | 0.12 | CLOSE_UP | COOL | 封箱前留在顶层的日志：冷汗沿着铜壳边缘缓缓滑落，无人敢动。 | [ ] |
| AUD_041 | tra | narr | `MOD_MEMORY_DISSOLVE` | strong | 0.65 | 0.54 | CLOSE_UP | COOL | 进入信号中继站的这一刻，游标自己往下滑，手追上去时已经慢了半拍。 | [ ] |
| AUD_042 | tes | narr | `MOD_DISCOVERY_IRIS` | strong | 0.66 | 0.19 | MEDIUM | NEUTRAL | 至今我记得最清楚的一处是：中景里虹膜环缓慢转动，叶片一片压一片地叠合，暗处浮出刻度。 | [ ] |
| AUD_043 | tra | popu | `MOD_KEYWORD_FOCUS` | strong | 0.66 | 0.68 | MEDIUM | NEUTRAL | 在相邻观测点上：穿孔带绕过滚轮，纸边印的批次号跟着抖成波浪。 | [ ] |
| AUD_044 | tra | poet | `MOD_MEMORY_DISSOLVE` | strong | 0.66 | 0.43 | MEDIUM | NEUTRAL | 目光先落到零件库房：胶片在铜壳内缓缓鼓起气泡，深褐色影像正一层层剥落。 | [ ] |
| AUD_045 | tes | narr | `MOD_TURN_REVERSE` | weak | 0.35 | 0.82 | CLOSE_UP | WARM | 回到外头街口时，脑海里还是穿孔带绕过黄铜导轮，他手腕一翻便核对背面那排孔位。 | [ ] |
| AUD_046 | val | poet | `MOD_CROWD_DRIFT` | weak | 0.40 | 0.64 | EXTREME_CLOSE_UP | WARM | 窗格移了一寸：穿孔带慢慢转，孔眼一个一个从人们脚边经过。 | [ ] |
| AUD_047 | val | cybe | `MOD_CHASE_STEP` | weak | 0.44 | 0.57 | MEDIUM | NEUTRAL | 尚可向离线日志追缴一帧：铰链转开一寸，脚步顺着门轴的方向拐弯。 | [ ] |
| AUD_048 | val | narr | `MOD_ROUTINE_PULSE` | weak | 0.44 | 0.59 | CLOSE_UP | WARM | 换了个站位后，铰链把铁门送回原位，一天里第无数次开合。 | [ ] |
| AUD_049 | tra | poet | `MOD_ROUTINE_PULSE` | mid | 0.47 | 0.81 | MEDIUM | NEUTRAL | 隔着一页纸，缆线绷紧又松开，节拍和换班的钟点对齐。 | [ ] |
| AUD_050 | val | cybe | `MOD_SEQUENCE_BUILD` | mid | 0.48 | 0.22 | EXTREME_CLOSE_UP | COOL | 镜像区同步出新片段：发条上到尽头，手指还搭在钥匙上没松开。 | [ ] |
| AUD_051 | val | cybe | `MOD_ROUTINE_PULSE` | mid | 0.50 | 0.45 | MEDIUM | NEUTRAL | 索引重建。坐标压缩为三字节：水库溢洪廊。阀芯拧到底，一天的供水就这样交出去。 | [ ] |
| AUD_052 | tes | popu | `MOD_CHASE_STEP` | mid | 0.51 | 0.92 | WIDE | WARM | 取老厂播音室作观测场地，先记一个现象：整排抽屉啪啪依次弹开，纸卡翻飞着落进托盘。 | [ ] |
| AUD_053 | tes | narr | `MOD_CROWD_DRIFT` | mid | 0.51 | 0.82 | EXTREME_CLOSE_UP | WARM | 那天午后绕道矿区调度廊，齿轮嗒嗒咬合连转，铜屑轻跳着落进托盘。 | [ ] |
| AUD_054 | val | cybe | `MOD_SEQUENCE_BUILD` | mid | 0.51 | 0.85 | MEDIUM | WARM | 校验位通过，下一条是：摇柄两圈带过，纸卡啪啪翻完一叠。 | [ ] |
| AUD_055 | tes | popu | `MOD_TRANSIT_TRACK` | mid | 0.51 | 0.71 | CLOSE_UP | WARM | 在中间阶段可观测到：拨杆一推到底，卡榫啪地咬合，流程干净收尾。 | [ ] |
| AUD_056 | tes | poet | `MOD_ROUTINE_PULSE` | mid | 0.52 | 0.95 | WIDE | WARM | 页边批注写着：缆线在滑轮上来回三趟，吊斗正好装满。 | [ ] |
| AUD_057 | tra | narr | `MOD_CROWD_DRIFT` | strong | 0.63 | 0.50 | CLOSE_UP | WARM | 沿着走廊拐进配电中枢，游标被推过红线上方，整排肩膀同时绷紧。 | [ ] |
| AUD_058 | tra | popu | `MOD_ROUTINE_PULSE` | strong | 0.66 | 0.79 | CLOSE_UP | COOL | 在相邻观测点上：滑轮咬住缆线，吊斗在最高处悬了整整一拍。 | [ ] |
| AUD_059 | tra | narr | `MOD_DIAGRAM_PAN` | weak | 0.24 | 0.71 | CLOSE_UP | WARM | 离开前又看了一眼：齿轮咬住最后一齿，整排齿牙缓慢地转过去。 | [ ] |
| AUD_060 | tra | cybe | `MOD_COMPARE_SPLIT` | weak | 0.28 | 0.92 | EXTREME_CLOSE_UP | COOL | 总线继续向前翻页：微距镜头下，两枚对比齿轮的齿尖同步咬合，冷光在齿面快速滑过。 | [ ] |
| AUD_061 | tra | poet | `MOD_PROCESS_STEP` | weak | 0.28 | 0.71 | CLOSE_UP | NEUTRAL | 合上册页以前／棘轮爪弹过一齿，连杆顺势把滑板推到下一个工位边缘。 | [ ] |
| AUD_062 | tra | narr | `MOD_DIAGRAM_PAN` | weak | 0.31 | 0.92 | WIDE | WARM | 在雨棚下的过道边，六枚小齿轮哒哒咬合转动，整幅示意图眨眼间就拼齐了。 | [ ] |
| AUD_063 | tes | poet | `MOD_PROCESS_STEP` | weak | 0.31 | 0.33 | CLOSE_UP | WARM | 页边批注写着：膜片被气压顶起，边缘刚离开座圈。 | [ ] |
| AUD_064 | val | narr | `MOD_CALIBRATION_SCAN` | weak | 0.32 | 0.43 | EXTREME_CLOSE_UP | COOL | 那回进到室外光伏棚里头，光阑收小两档，基准线在黑底上细成一根亮丝。 | [ ] |
| AUD_065 | tra | narr | `MOD_DIAGRAM_PAN` | mid | 0.42 | 0.22 | EXTREME_CLOSE_UP | COOL | 在船坞值守台的过道边，铅笔尖抵住刻度线，沿着纸面极缓地拖出灰痕，木屑在笔尖处慢慢堆积。 | [ ] |
| AUD_066 | val | cybe | `MOD_PROCESS_STEP` | mid | 0.42 | 0.36 | EXTREME_CLOSE_UP | COOL | 寄存器切到备用页：凸轮顶杆缓缓抵住阀片，金属表面被压出一圈细密凹痕。 | [ ] |
| AUD_067 | tra | popu | `MOD_CALIBRATION_SCAN` | mid | 0.45 | 0.26 | CLOSE_UP | COOL | 总结观测边界时可见：螺旋杆缓缓拧进最后一牙螺纹，扫描尺的薄影在焦面上慢慢收拢定住。 | [ ] |
| AUD_068 | tra | popu | `MOD_PROCESS_STEP` | mid | 0.45 | 0.26 | CLOSE_UP | COOL | 在钟表修理铺的标准场景里：弹簧蓄力后顶起棘爪，爪尖悬在下一齿上方迟迟不落。 | [ ] |
| AUD_069 | tra | popu | `MOD_DIAGRAM_PAN` | strong | 0.54 | 0.57 | CLOSE_UP | COOL | 把装置置于钟表修理铺中：门闩滑进孔里，外面那只手正好按在木板上。 | [ ] |
| AUD_070 | tes | narr | `MOD_CALIBRATION_SCAN` | strong | 0.57 | 0.50 | EXTREME_CLOSE_UP | COOL | 推开轮渡驾驶台侧门进去，游丝一颤，整条刻线在焦面上被拉成锯齿。 | [ ] |
| AUD_071 | tes | popu | `MOD_PROCESS_STEP` | strong | 0.57 | 0.68 | MEDIUM | COOL | 后续采样点记录到：穿孔带断成碎段，散落底板，接头全部错乱。 | [ ] |
| AUD_072 | tra | poet | `MOD_GEAR_DEMONSTRATION` | strong | 0.58 | 0.29 | WIDE | COOL | 合上册页以前／整排齿轮缓缓错位半格，沉重的咬合声迟迟未落。 | [ ] |
| AUD_073 | tra | poet | `MOD_BREEZE_SWEEP` | weak | 0.15 | 0.54 | EXTREME_CLOSE_UP | NEUTRAL | 灯影落处／穿孔带绕过滚轮，孔眼一格一格亮过窗边。 | [ ] |
| AUD_074 | tra | poet | `MOD_BREEZE_SWEEP` | weak | 0.18 | 0.89 | CLOSE_UP | NEUTRAL | 另半张纸上，游标猛地滑过最后一道刻线，读数迅速翻动一直冲进红区边缘。 | [ ] |
| AUD_075 | val | popu | `MOD_LIGHT_SHUTTLE` | weak | 0.18 | 0.50 | MEDIUM | WARM | 末段采样以此收尾：膜片轻轻鼓起，蒸气把一屉热包子托上摊台。 | [ ] |
| AUD_076 | tes | narr | `MOD_PLAYFUL_TICK` | mid | 0.26 | 0.96 | WIDE | NEUTRAL | 走下台阶前我又望了一眼：缆线绷直又松开，滑轮跟着一路小跑冲回起点。 | [ ] |
| AUD_077 | val | cybe | `MOD_QUICK_SORT` | mid | 0.26 | 0.85 | MEDIUM | NEUTRAL | 尚可向离线日志追缴一帧：滚轮压住纸头，把整叠单据一张张分开送出去。 | [ ] |
| AUD_078 | val | poet | `MOD_PLAYFUL_TICK` | mid | 0.28 | 0.52 | CLOSE_UP | NEUTRAL | 影子斜着落笔：游标卡在两道刻线之间，手指推着它慢慢滑过去。 | [ ] |
| AUD_079 | tra | popu | `MOD_QUICK_SORT` | mid | 0.35 | 0.54 | EXTREME_CLOSE_UP | WARM | 末次读数采用同一口径：齿轮组空转半圈，铜屑落进托盘边沿的细缝里。 | [ ] |
| AUD_080 | tra | narr | `MOD_PLAYFUL_TICK` | strong | 0.36 | 0.54 | EXTREME_CLOSE_UP | COOL | 进入轨道边检站的这一刻，卷簧在壳里一圈圈收紧，最后发出轻微的嗒声。 | [ ] |
| AUD_081 | tra | poet | `MOD_CHIME_CASCADE` | strong | 0.45 | 0.61 | WIDE | WARM | 把这一格留给画面：铰链脱出座孔，整扇门斜挂在框边。 | [ ] |
| AUD_082 | tes | popu | `MOD_PLAYFUL_TICK` | strong | 0.45 | 0.73 | EXTREME_CLOSE_UP | COOL | 最后把可重复观察的内容单列：卡爪在齿面上打滑了一下，随即重新扣紧。 | [ ] |
| AUD_083 | tes | cybe | `MOD_BRISK_RELAY` | strong | 0.46 | 0.68 | CLOSE_UP | COOL | 切断回路前保留的一帧：轴承干涩地尖叫起来，整排滚筒开始打滑。 | [ ] |
| AUD_084 | tra | popu | `MOD_CHIME_CASCADE` | strong | 0.47 | 0.54 | CLOSE_UP | NEUTRAL | 可将下一步独立记录：缆线断口散成乱丝，绞轮兀自空转。 | [ ] |
| AUD_085 | tes | popu | `MOD_LIGHT_SHUTTLE` | strong | 0.48 | 0.82 | WIDE | NEUTRAL | 下一帧只标出发生变化的区域：缆线一端脱钩，满筐橙子沿着坡道滚下去。 | [ ] |
| AUD_086 | tra | narr | `MOD_QUICK_SORT` | strong | 0.48 | 0.62 | EXTREME_CLOSE_UP | COOL | 再往下看，膜片边缘裂开一道细缝，气流从那里嘶嘶漏走。 | [ ] |
| AUD_087 | tes | narr | `MOD_ARCHIVE_HOLD` | weak | 0.07 | 0.26 | EXTREME_CLOSE_UP | WARM | 走下台阶前我又望了一眼：旧标签的胶面在指腹下试粘一下。 | [ ] |
| AUD_088 | val | cybe | `MOD_QUIET_DRIFT` | weak | 0.09 | 0.71 | MEDIUM | NEUTRAL | 读头停在风洞控制廊对应的磁道：黄铜连杆推着滑块滑过导轨，两端夹具顺势扣紧到位。 | [ ] |
| AUD_089 | tra | cybe | `MOD_ARCHIVE_HOLD` | weak | 0.15 | 0.75 | EXTREME_CLOSE_UP | WARM | 本次巡检坐标：蒸汽泵房。铜夹一弹一合，旧卷唰地滑进抽屉，卡槽清脆咬住。 | [ ] |
| AUD_090 | tra | cybe | `MOD_SNOW_WIDE` | mid | 0.18 | 0.92 | WIDE | COOL | 结束巡检前的附注：雪粒被风一阵阵卷过窗台，轻快又干净。 | [ ] |
| AUD_091 | tra | popu | `MOD_QUIET_DRIFT` | mid | 0.23 | 0.92 | WIDE | COOL | 对照下一格样本：闸门升到一半，水流把整条槽道推得发白。 | [ ] |
| AUD_092 | tra | cybe | `MOD_RAIN_SLOW_PUSH` | mid | 0.24 | 0.27 | CLOSE_UP | COOL | 结束巡检前的附注：阀门松了四分之一圈，水压把雨声压得更低。 | [ ] |
| AUD_093 | tra | popu | `MOD_NIGHT_WATCH` | mid | 0.29 | 0.22 | EXTREME_CLOSE_UP | COOL | 放大局部状态可见：冷汗沿着铜壳缓缓滑下，在刻度线上凝成一颗迟迟不落的珠。 | [ ] |
| AUD_094 | tra | popu | `MOD_SNOW_WIDE` | mid | 0.29 | 0.19 | CLOSE_UP | COOL | 最终比对结果显示：雪粒悬在齿轮齿间，久久不肯落下。 | [ ] |
| AUD_095 | val | narr | `MOD_QUIET_DRIFT` | strong | 0.31 | 0.61 | CLOSE_UP | COOL | 当天结束前，齿轮崩掉一颗牙，指针滑过半圈才勉强停住。 | [ ] |
| AUD_096 | tra | narr | `MOD_NIGHT_WATCH` | strong | 0.38 | 0.54 | WIDE | COOL | 进入蒸汽泵房的这一刻，整排值守灯次第转暗，最后一点光在窗上停住不动。 | [ ] |
| AUD_097 | val | popu | `MOD_SNOW_WIDE` | strong | 0.38 | 0.15 | EXTREME_CLOSE_UP | NEUTRAL | 按序列进入下一观测段：放大镜下雪粒卡进齿轮咬合缝隙，棱角抵着金属齿面迟迟不肯坠落。 | [ ] |
| AUD_098 | tra | cybe | `MOD_SNOW_WIDE` | strong | 0.41 | 0.43 | EXTREME_CLOSE_UP | WARM | 有一帧落进审计窗口：游标抵住止挡，弹簧压到最紧，行程到头。 | [ ] |
| AUD_099 | val | narr | `MOD_ARCHIVE_HOLD` | strong | 0.42 | 0.15 | WIDE | COOL | 靠里头那一段，红灯悬在旧卷上方迟迟不落，长影一寸寸吞掉整排台账。 | [ ] |
| AUD_100 | tra | popu | `MOD_QUIET_DRIFT` | strong | 0.42 | 0.64 | EXTREME_CLOSE_UP | COOL | 对照下一格样本：刻度盘整个裂开，指针甩到尽头撞成两截。 | [ ] |
