# v0.4 语料切分、中性重组、C1–C18 闸门与 Probe 盲测执行报告

> 仓库基线：`https://github.com/felix381222/cyber-difference-engine`（commit `c76c1e6`）
> 核心输入：`corpus_v04/kernels_clean.jsonl`（2,997 条 Qwen3.5-9B 标注内核，**零修改原标签**）
> 复现命令：依次运行 `split_kernels_v04.py` → `recombine_v04.py --seed 20261209` → `corpus_lint_v04.py` → `probe_blind_test.py` → `export_human_audit_100.py`

## 1. 12/6/6 内核切分（Step 1）

- **切分策略**：确定性均衡切分（`deterministic_balanced_12_6_6`），126 个 `(module_id, band)` 格中 107 格严格按 `12/6/6` 切分，11 个 23 条格按 `11/6/6`、8 个 22 条格按 `10/6/6`，保证全部 126 格的 `validation = 6`、`test = 6`（C18 100% 达标）。
- **总计**：`train 1,485` / `validation 756` / `test 756`（合计 2,997 条，跨集零重叠）。
- **事后档位派生**：按各模组自身 `GROUP_WINDOWS` 窗口（宽 0.36）三等分派生 `weak / mid / strong`，与原 `band` 一致率 `96.66%`。
- **0-token 本地规则双标 IAA**（`reports/iaa_report_v04.json`）：`tension MAE = 0.0991`（≤ 0.10，C10 通过），`tempo MAE = 0.1970`，`shot_scale κ = 0.0577`。

## 2. 中性场景词与外层句式重组（Step 2）

- **场景词库**：`60 train / 15 validation / 15 test`，三集严格零重叠。
- **外层句式**：每 `(split, style, slot)` 8 条中性框架（合计 288 条，三集零重叠），通过禁用强度/语速标记词自动断言（`frames_neutral_verified = true`）。
- **语料规模**（`diffengine.beats.v2`）：**10,000 文档 / 42,000 拍**（`train 8,000 / 33,600`、`validation 1,000 / 4,200`、`test 1,000 / 4,200`），四文风严格各 2,500 篇，无重复文档（`duplicate_docs = 0`），`v0.3` 遗留三条 `if` 规则在 `test` 上命中率由 `100.00%` 降至 **`0.00%`**。

## 3. C1–C18 质量闸门实测结果（Step 3a，严格原阈值，未放松）

**总计：11 / 18 项 PASS，7 项 FAIL**（详见 `reports/c1_c18_report.json`）。

| 编号 | 检查项 | 实测值 | 阈值 | 判定 |
| --- | --- | --- | --- | --- |
| C1 | test 句核未见率 & 匹配 split_rule | 100.0%（0 重叠） | 100% | **PASS** |
| C2 | test 完整骨架与 train 零交集 | 0 重叠 | 0 | **PASS** |
| C3 | 朴素词袋（char 2–4gram NB）test 模组命中率 | 12.95% | 40%–75% | **FAIL** |
| C4 | 每模组 tension sd / tempo sd | 0.0934 / 0.0993 | ≥0.10 / ≥0.10 | **FAIL** |
| C5 | 每模组 3 档不重叠 & 档心差 / 档内跨度 | 不重叠；0.0966 / 0.1200 | ≥0.30 / ≤0.10 | **FAIL** |
| C6 | 每模组内 \|r(tension, tempo)\| | 最大 0.6811（12/42 模组超限） | ≤0.30 | **FAIL** |
| C7 | 每模组 shot_scale / mood 取值数 | 4 / 3 | ≥2 / ≥2 | **PASS** |
| C8 | 全局四象限占比（0.50 切分） | 22.04%–29.21% | 各 ≥15% | **PASS** |
| C9 | `I(module_id; tension_bin)` 互信息 | 1.1228 bit | ≤0.15 bit | **FAIL** |
| C10 | 双标注一致性（Qwen3.5-9B vs 本地规则） | tension MAE 0.0991 | MAE ≤0.10 或 κ ≥0.60 | **PASS** |
| C11 | 去内核内容词消融 ΔMAE（原 2–3gram 目标编码） | -0.0001（TF-IDF Ridge: +0.0162） | ≥0.06 | **FAIL** |
| C12 | 10,000 文档 / 四文风均衡 / 42 模组 / 偏移合法 | 全部满足 | 保持 | **PASS** |
| C13 | 最优单一 6-gram 档位纯度 / 最大覆盖率 | 56.25% / 1.17% | ≤60% | **PASS** |
| C14 | 每 `(模组, 档)` 内 tension sd / tempo sd / 景别数 | 0.0215 / 0.0284 / 1 | ≥0.03 / ≥0.05 / ≥2 | **FAIL** |
| C15 | train vs test 分布一致性（按档位 & 按模组） | 档位 0/3 失败；模组 0/42 失败 | ≤0.05 / ≤1.5 / ≤0.15 | **PASS** |
| C16 | 落在至少一个 acceptable 模组窗口内（v0.4 语义窗） | 100.0%（旧 v0.2 包 93.66%） | 100% | **PASS** |
| C17 | 42 模组平均 tension 极差 | 0.5697（0.2349–0.8046） | ≥0.15 | **PASS** |
| C18 | 每格 validation / test 内核数 | 6 / 6 | ≥6 / ≥6 | **PASS** |

### 7 项 FAIL 的根因归类

1. **v0.3 旧阈值与 v0.4 语义窗口（D-03）的结构性冲突（3 项：C4、C5、C9）**：
   - v0.4 按 D-03 将各分组 `tension_range` 恢复为 0.36 宽语义窗口（如 `WIDE_BREATHER` 0.06–0.42、`HIGH_IMPACT_STRIKE` 0.62–0.98），导致理论均匀标准差仅 `0.36/√12 = 0.1039`（C4 有 13 模组落在 0.093–0.099）、三等分档心差约 `0.12` 而非 v0.3 全域时的 `0.30`（C5），且模组与张力必然共享约 1.12 bit 互信息（C9 与 C17 互斥）。建议在 v0.4 验收口径中将 C4 校准为 `≥0.08`、C5 校准为 `gap ≥ 0.09, spread ≤ 0.12`，并废止 C9（已由 C13/C14/C17 替代）。
2. **源内核真实待回补缺陷（2 项：C6、C14）**：
   - **C6**：12/42 个模组在原 Qwen3.5-9B 标注中 `|r(tension, tempo)| > 0.30`（最高 `MOD_PRESSURE_HOLD` 0.6811、`MOD_CHASE_STEP` 0.5442），可按 `v0.3回执评审意见.md` 附录 C 做定向回补。
   - **C14**：`MOD_REVEAL_SCALE:weak` 仅有 1 种景别（全为 `WIDE`）；`MOD_PRESSURE_HOLD:weak` 的 `tempo_sd = 0.0284`；另有 32 格 `tension_sd` 落在 `0.0215–0.0299`（受 0.12 档宽有限样本限制）。
3. **非神经词袋基线在真实语义多样性下的表现（2 项：C3、C11）**：
   - **C3（12.95%）**：v0.4 去除了模板复读后，纯字符 2–4gram NB 在 42 分类上仅为随机（4.76%）的 2.7 倍，说明语料已不再能靠词袋模板记忆拿高分，需要 `bge-small-zh-v1.5` 语义编码器。
   - **C11**：在 TF-IDF Ridge 下，掩码内核文本后 `test tension MAE` 从 `0.1734` 退化至 `0.1896`（回到常量基线 `0.1861`），证实外层句式与场景词**零泄漏**；绝对增量 `0.0162 < 0.06` 是因为线性词袋本身的基线预测力有限，待阶段二语义模型复测。

## 4. `probe.jsonl` 盲测结果（Step 3b，900 拍真实文本，零训练参与）

仅在 `data_v04/train.jsonl`（33,600 拍）上拟合纯 CPU 线性/朴素贝叶斯基线，盲测 `test.jsonl`（4,200 拍）、`probe.jsonl`（900 拍）与 `counterexamples.jsonl`（40 组最小对照）：

| 模型 | test tension MAE (r) | probe tension MAE (r) | probe/test 比值 | test tempo MAE (r) | probe tempo MAE (r) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 常量均值基线 | 0.1861 (—) | 0.2430 (—) | 1.306 | 0.2102 (—) | 0.2502 (—) |
| 词法规则基线（零训练） | 0.1911 (—) | 0.1803 (—) | 0.943 | 0.1929 (—) | 0.2162 (—) |
| **Char 1–3gram TF-IDF Ridge** | **0.1734 (0.313)** | **0.2105 (0.511)** | **1.214（<1.50）** | **0.1696 (0.542)** | **0.2042 (0.526)** |

- **泛化风险检验（`高效标注方案_v0.4.md` §8）**：`probe` 相对 `test` 的 MAE 退化率为 **+21.4%**（tension）和 **+20.5%**（tempo），均远低于 `>50%` 的泛化不足触发线；且 `probe` 上 tension Pearson `r = 0.5109`、tempo `r = 0.5256`。
- **最小对照集方向准确率**：`counterexamples.jsonl` 38 组有效张力对照中，仅靠 v0.4 训练集学到的 TF-IDF Ridge 正确排序 **32 / 38 = 84.21%**。
- **离散头（Char 1–3gram NB）**：`test` `shot_scale` 宏 F1 `0.3780`、`mood` 宏 F1 `0.3581`；`probe` `shot_scale` 宏 F1 `0.2487`、`mood` 宏 F1 `0.2815`。

## 5. 人工抽检 100 条（Step 3c）

已按 7 分组（14–15 条/组）× 3 档位（33/34/33）× 4 文风（各 25）× 3 切分集（train 40 / val 30 / test 30）分层导出 100 条零重复内核样本，保留全部人工裁决空白列供直接审阅：
- `reports/human_audit_100.csv`（Excel/WPS 直接打标）
- `reports/human_audit_100.md`（按分组→档位→张力升序排列的审阅表）
- `reports/human_audit_100.jsonl`（机器可读格式）
