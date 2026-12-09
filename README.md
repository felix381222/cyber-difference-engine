# 赛博极繁差分机 · Cyber Difference Engine

无端侧大模型的「自动导演」动画生成机的**数据与资产层**：把中文文本切成节拍、估计 4 维导演参数、由确定性引擎选择镜头模组，最后交给 Android 端渲染成片。

本仓库当前阶段：**规则模式（rules_only）**，不含训练好的神经网络权重；语料与引擎用于阶段一的纯规则闭环与阶段二微调的前置数据。

---

## 目录

| 路径 | 内容 |
| --- | --- |
| `cyber_difference_engine_auto_animator_plan.md` | 可行性调研与技术方案（总体架构、四级渲染、脚本库设计） |
| `现在该做什么.md` | 对 v0.2 交付的判断：哪些机制是空转的 |
| `返工说明书_v0.2至v0.3.md` | 返工要求（缺陷编号 → 证据 → 根因 → 验收判据） |
| `v0.3回执评审意见.md` | 对 v0.3 回执的独立复跑评审 |
| `高效标注方案_v0.4.md` | 语料的低成本标注方案与 token 预算 |
| `difference_engine/` | v0.2 交付：语料、`.diffpack` 资产包、Lint/打包工具 |
| `corpus_v04/` | v0.4 标注：2,997 条句子内核、提示词、清洗与质检脚本 |
| `teacher_corpus/` | S0 之前的早期试标样本（7 模组 × 3 档） |

---

## 当前状态

| 阶段 | 状态 |
| --- | --- |
| v0.2 语料 + 资产包 | 已交付；审计发现「标签由模组反填」，四维退化为 42 个常数 |
| v0.3 回执 | 评审**不通过**：test 集三条 `if` 即可满分；四维是「档位」的函数 |
| v0.4 内核标注 | **完成**：126 格 / 2,997 条内核 / 42 模组全覆盖 |
| v0.4 语料重组 | 待做：按 12/6/6 切分 → 10,000 文档 |
| 阶段二（bge-small 微调 + INT8 ONNX） | 未开始，需 6GB 显存环境 |

### v0.4 内核质量（对照 v0.3 的坍塌）

| 指标 | v0.3 | v0.4 |
| --- | --- | --- |
| 单一 6-gram 最高占比 | 100% | **7.1%**（均值 2.9%） |
| 模组内 tension sd | 0.011 | **0.085–0.109** |
| 模组平均张力极差 | 0.13 | **0.56（0.24–0.80）** |
| 派生档位后每格样本 | 1 | ≥8 |

---

## 复现

无需显卡，Python 3.10+ 标准库即可。

```sh
cd difference_engine
python3 dataset.py check                    # 语料自校验
python3 diffpack.py lint pack_src           # 资产包静态体检
python3 diffpack.py build pack_src dist/cyber-difference-engine.diffpack
python3 diffpack.py verify dist/cyber-difference-engine.diffpack
python3 verify_integration.py dist/cyber-difference-engine.diffpack data
python3 -m unittest discover -v
```

语料可用固定种子确定性再生：`python3 dataset.py generate --seed 20261207`。

### v0.4 内核

```sh
cd corpus_v04
python3 assemble.py         # 合并主跑 + 三轮回补，清洗出 kernels_clean.jsonl
python3 quality_report.py   # 逐模组质量报告
```

标注由外部小模型（SiliconFlow Qwen3.5-9B）批量生成，提示词固化在 `grids_*.jsonl`，可 0 token 重放审计。

---

## 设计要点

- **模型只做一件事**：读一个节拍，输出张力 / 速度 / 景别 / 色温 四个数。
- **引擎做剪辑决策**：效用评分 + 马尔可夫转移 + 冷却 + 疲劳 + 张力包络 + 复杂度预算。
- **标签必须来自文本**：四维一旦由某个隐藏变量（模组或档位）反填，模型就只能背查表。
- **闸门先行**：`corpus_lint` 的 C1–C18 会在训练前拒绝退化的语料。

## 许可

代码与数据均为本项目自建，仅用于研究用途。第三方素材（字体、着色器片段）见各目录内说明。
