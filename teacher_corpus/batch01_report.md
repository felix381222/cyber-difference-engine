# Batch01 教师语料报告

- 产出文件：`D:\Spectaculum\Baroque\teacher_corpus\batch01.jsonl`
- 规模：84 条 = 7 个模组 × 3 个档位 × 4 种句式
- 编码：UTF-8、LF；每行一个 JSON 对象；`tension` / `tempo` 固定两位小数
- 自查：PASS（84/84 行可解析，21/21 个 module-tier 组结构完整）
- 范围：只读写 `teacher_corpus/`，未触碰 `difference_engine/`

## 1. 做法与纪律

先只写 `MOD_GEAR_LOCK_SNAP` 的 12 条样张，跑 `selfcheck.py` 通过（12/12 行、3/3 组、9 个不同物件、档位 gap 0.12/0.11）后，才补其余 6 个模组。最终 84 条一次性重建并复检。

档位不是换形容词：

- **low**：将起未起、未完成、可逆、只剩余音或征兆；
- **mid**：正在发生、只完成一部分、过程尚未收束；
- **high**：已经完成、损坏或位移落地、余波还在。

`tension` 取题给档位锚点（如 0.71 / 0.83 / 0.94），同一 `(module, tier)` 内四条相同。这是刻意的：上一版的致命问题是“模组标称值 + 随机噪声”的伪精度；本批不再往标签里撒噪声，档位区分完全由 `text` 的动作完成度、后果和可控性承担。表里的“标准差 0.00”是设计选择，不是漏标；模组级标准差仍有 0.09–0.18。

`tempo` 单独按“句长、动作密度、是否连发、是否有停顿”标注，与 tension 解耦。每个 `(module, tier)` 的 4 条里都至少有一条慢句、一条快句。

## 2. 计数表（7 × 3 × 4）

| module_id | low | mid | high | 合计 |
|---|---:|---:|---:|---:|
| MOD_GEAR_LOCK_SNAP | 4 | 4 | 4 | 12 |
| MOD_QUIET_DRIFT | 4 | 4 | 4 | 12 |
| MOD_DISCOVERY_IRIS | 4 | 4 | 4 | 12 |
| MOD_LAYER_EXPLAIN | 4 | 4 | 4 | 12 |
| MOD_TRANSIT_TRACK | 4 | 4 | 4 | 12 |
| MOD_NEEDLE_CREEP | 4 | 4 | 4 | 12 |
| MOD_PLAYFUL_TICK | 4 | 4 | 4 | 12 |
| **合计** | **28** | **28** | **28** | **84** |

## 3. tension 均值、标准差与档位分离

标准差为总体标准差（`statistics.pstdev`）。每档 4 条取同一档位锚点，所以档内 `±0.00`；看分离看档均值。

| module_id | low | mid | high | 全模组 | low→mid | mid→high | 是否 ≥0.10 |
|---|---|---|---:|---:|---:|---:|---:|---|
| MOD_GEAR_LOCK_SNAP | 0.71±0.00 | 0.83±0.00 | 0.94±0.00 | 0.83±0.09 | 0.12 | 0.11 | 是 |
| MOD_QUIET_DRIFT | 0.10±0.00 | 0.28±0.00 | 0.46±0.00 | 0.28±0.15 | 0.18 | 0.18 | 是 |
| MOD_DISCOVERY_IRIS | 0.40±0.00 | 0.57±0.00 | 0.73±0.00 | 0.57±0.13 | 0.17 | 0.16 | 是 |
| MOD_LAYER_EXPLAIN | 0.25±0.00 | 0.45±0.00 | 0.65±0.00 | 0.45±0.16 | 0.20 | 0.20 | 是 |
| MOD_TRANSIT_TRACK | 0.46±0.00 | 0.68±0.00 | 0.89±0.00 | 0.68±0.18 | 0.22 | 0.21 | 是 |
| MOD_NEEDLE_CREEP | 0.60±0.00 | 0.76±0.00 | 0.92±0.00 | 0.76±0.13 | 0.16 | 0.16 | 是 |
| MOD_PLAYFUL_TICK | 0.10±0.00 | 0.28±0.00 | 0.46±0.00 | 0.28±0.15 | 0.18 | 0.18 | 是 |

最小相邻档距是 GEAR 的 `mid→high = 0.11`，仍高于 0.10；其余为 0.16–0.22。

## 4. tempo 的档内快慢

每格为“该档 4 条的最小值–最大值”，均落在模组 tempo 区间内；勾表示同时存在慢极值（≤ 区间下沿 + 25%）和快极值（≥ 区间上沿 − 25%）。

| module_id | tempo 区间 | low | mid | high |
|---|---|---|---|---|
| MOD_GEAR_LOCK_SNAP | 0.60–1.00 | 0.62–0.90 ✓ | 0.70–0.92 ✓ | 0.66–0.93 ✓ |
| MOD_QUIET_DRIFT | 0.00–0.56 | 0.08–0.46 ✓ | 0.12–0.44 ✓ | 0.14–0.43 ✓ |
| MOD_DISCOVERY_IRIS | 0.27–0.78 | 0.30–0.66 ✓ | 0.38–0.74 ✓ | 0.35–0.72 ✓ |
| MOD_LAYER_EXPLAIN | 0.20–0.74 | 0.27–0.62 ✓ | 0.33–0.72 ✓ | 0.32–0.70 ✓ |
| MOD_TRANSIT_TRACK | 0.45–1.00 | 0.50–0.87 ✓ | 0.56–0.90 ✓ | 0.54–0.92 ✓ |
| MOD_NEEDLE_CREEP | 0.00–0.56 | 0.10–0.43 ✓ | 0.12–0.42 ✓ | 0.12–0.52 ✓ |
| MOD_PLAYFUL_TICK | 0.52–1.00 | 0.54–0.88 ✓ | 0.62–0.92 ✓ | 0.60–0.96 ✓ |

## 5. Python 自查结果

命令：

```powershell
cd D:\Spectaculum\Baroque\teacher_corpus
python selfcheck.py --expect-all
```

原始输出：

```text
==============================================================================
BATCH01 SELF-CHECK
==============================================================================
file       : D:\Spectaculum\Baroque\teacher_corpus\batch01.jsonl
bytes      : 24064
lines      : 84
parsed     : 84/84
expected   : 84 lines / 7 modules

COUNT TABLE (module x tier)
module_id                  low   mid  high   sum
MOD_GEAR_LOCK_SNAP           4     4     4    12
MOD_QUIET_DRIFT              4     4     4    12
MOD_DISCOVERY_IRIS           4     4     4    12
MOD_LAYER_EXPLAIN            4     4     4    12
MOD_TRANSIT_TRACK            4     4     4    12
MOD_NEEDLE_CREEP             4     4     4    12
MOD_PLAYFUL_TICK             4     4     4    12
TOTAL                                         84

unique text        : 84/84
unique note        : 84/84
OBJECT DIVERSITY (distinct objects per module, need >=8)
  MOD_GEAR_LOCK_SNAP        9  ['传动轴', '定位销', '棘爪', '连杆', '闸杆', '齿圈', '齿槽', '齿盘', '齿轮箱']
  MOD_QUIET_DRIFT          11  ['刻度盘', '吊灯', '吊舱', '指针', '摆锤', '浮标', '滚轮', '纸带', '缆绳', '薄膜', '镜筒']
  MOD_DISCOVERY_IRIS       12  ['光圈', '挡板', '暗格', '暗箱', '管线', '继电器', '透镜', '遮片', '镜头', '齿排', '齿轮', '齿轮组']
  MOD_LAYER_EXPLAIN        12  ['凸轮', '垫片', '安全阀', '小齿轮', '总阀', '支管', '旁通阀', '棘轮', '活塞', '滑阀', '阀杆', '顶针']
  MOD_TRANSIT_TRACK        12  ['列车', '吊钩', '平板车', '托盘', '推车', '料车', '木箱', '站台', '货柜', '货车', '车厢', '闸口']
  MOD_NEEDLE_CREEP         11  ['刻度尺', '指针', '棘轮', '游标', '玻璃罩', '电流表', '表盘', '针尖', '铜壳', '限位钉', '齿轮']
  MOD_PLAYFUL_TICK         12  ['发条', '小球', '小锤', '弹片', '弹珠', '拨杆', '拨片', '摆锤', '簧片', '连动杆', '连杆', '铜片']

OBJECT DISTINCT PER (module,tier) (must be exactly 4 different values)
  21/21 groups have exactly 4 distinct objects

STRUCTURE COVERAGE (each module/tier must have all four)
  21 groups checked

TEMPO SPREAD (each module/tier needs one low and one high)
  MOD_GEAR_LOCK_SNAP       low:0.62-0.90✓  mid:0.70-0.92✓  high:0.66-0.93✓
  MOD_QUIET_DRIFT          low:0.08-0.46✓  mid:0.12-0.44✓  high:0.14-0.43✓
  MOD_DISCOVERY_IRIS       low:0.30-0.66✓  mid:0.38-0.74✓  high:0.35-0.72✓
  MOD_LAYER_EXPLAIN        low:0.27-0.62✓  mid:0.33-0.72✓  high:0.32-0.70✓
  MOD_TRANSIT_TRACK        low:0.50-0.87✓  mid:0.56-0.90✓  high:0.54-0.92✓
  MOD_NEEDLE_CREEP         low:0.10-0.43✓  mid:0.12-0.42✓  high:0.12-0.52✓
  MOD_PLAYFUL_TICK         low:0.54-0.88✓  mid:0.62-0.92✓  high:0.60-0.96✓

TENSION STATS (population std)
  MOD_GEAR_LOCK_SNAP       low 0.71±0.00 | mid 0.83±0.00 | high 0.94±0.00 | all 0.83±0.09 | gap 0.12/0.11 OK
  MOD_QUIET_DRIFT          low 0.10±0.00 | mid 0.28±0.00 | high 0.46±0.00 | all 0.28±0.15 | gap 0.18/0.18 OK
  MOD_DISCOVERY_IRIS       low 0.40±0.00 | mid 0.57±0.00 | high 0.73±0.00 | all 0.57±0.13 | gap 0.17/0.16 OK
  MOD_LAYER_EXPLAIN        low 0.25±0.00 | mid 0.45±0.00 | high 0.65±0.00 | all 0.45±0.16 | gap 0.20/0.20 OK
  MOD_TRANSIT_TRACK        low 0.46±0.00 | mid 0.68±0.00 | high 0.89±0.00 | all 0.68±0.18 | gap 0.22/0.21 OK
  MOD_NEEDLE_CREEP         low 0.60±0.00 | mid 0.76±0.00 | high 0.92±0.00 | all 0.76±0.13 | gap 0.16/0.16 OK
  MOD_PLAYFUL_TICK         low 0.10±0.00 | mid 0.28±0.00 | high 0.46±0.00 | all 0.28±0.15 | gap 0.18/0.18 OK

RESULT: PASS (all checks green)
```

额外检查（脚本已覆盖，不在上面原始输出里逐项展开）：

- 84/84 条 `text` 以 `。！？` 结尾，且不含换行、引号、括号、书名号、破折号；
- 84/84 条汉字数落在 12–34（实际最短 12、最长 22）；
- 84/84 条 `object` 出现在自己的 `text` 中；
- 84/84 条无“很 / 非常 / 极其 / 猛地 / 仿佛 / 宛如 / 某物 / 这个东西”；
- 84/84 条 `note` 非空且互不重复。

## 6. 自评最勉强的 3 条

1. **MOD_TRANSIT_TRACK / low / sound_first**：`链条连响几声，空吊钩一个接一个滑到入口。`
   勉强在 low 档却给了 0.87 的高 tempo；“一个接一个”让“将起未起”偏像“已经起步”。保留理由：空载、只到入口、尚未通过，且这是该档为拆开 tempo 与 tension 必须保留的高 tempo 样本。若人复核认为越档，可改成纯空转句（如“链轮空转得快，吊钩只在入口晃”）。

2. **MOD_QUIET_DRIFT / high / sound_first**：`最后一记齿轮声落定，刻度盘上的针停在尽头。`
   “针停在尽头”很容易被读成 NEEDLE_CREEP 的越限，而不是宽景呼吸；只能靠“最后一记……落定”和 0.43 的 tempo 把它拉回“余音”。这是七组里最可能被误分的一条。

3. **MOD_LAYER_EXPLAIN / high / ambient_action**：`蒸汽还没散，旁通阀被迫打开，主缸才没有裂。`
   三 clause 讲保护链，“才没有裂”是负结果（阻止了后果），high 档的“后果落地”不如其他条直观，更像“制约生效”。人复核时可考虑改成可见后果，例如“主缸壁的裂纹停住了”。

## 7. 盖住 module_id，读者能否排出三档顺序

能：七组各自只看三档句子，低档是将起未起、未完成或只剩余音，中档是正在发生、只完成一部分，高档是完成、损坏或位移落地，顺序不依赖程度副词。

## 8. 复现与文件

- `batch01.jsonl`：84 行训练语料。
- `build_batch01.py`：按模组/档位/句式生成 JSONL，固定两位小数、LF、UTF-8。
- `selfcheck.py`：上述全部检查，`--expect-all` 强制 7 模组 / 84 行。
- `selfcheck_output.txt`：最后一次自查的原始输出留档。

```powershell
cd D:\Spectaculum\Baroque\teacher_corpus
python build_batch01.py
python selfcheck.py --expect-all
```
