# 赛博极繁差分机：合成语料与免模型离线工具（v0.2）

本交付为 `v0.1` 的迭代升级版，完成原方案第 6 节规划的全量 **10,000 条**中文节拍标注语料（`train` 8,000 / `validation` 1,000 / `test` 1,000）以及 `v0.2.0` 规则模式脚本资产包。代码完全基于 Python 3.10+ 标准库，无需显卡与外部模型 API。

## v0.2 核心迭代项（对照 v0.1 审查结果）

1. **补全全量 10,000 条语料**：由 v0.1 的 3,334 条扩展至 10,000 条（44,218 个节拍），四类文风在各拆分中严格均衡，场景池、序列结构与外层框架在 `train / validation / test` 之间零重叠。
2. **彻底解耦“张力（Tension）”与“速度（Tempo）”**：
   - 新增 `SUSPENSE_HOLD`（高张力低速度，6 个悬疑/屏息/慢压迫模组）与 `LIVELY_PULSE`（低张力高速度，6 个轻快/跳跃/流畅运转模组）两个分组，总模组数由 30 扩展至 **42**，分组由 5 扩展至 **7**。
   - 语料中张力与速度的皮尔逊相关系数由 v0.1 的 `0.949` 降至低共线水平，高张力低速度与低张力高速度两个象限各占比均达到 10% 以上。
3. **修复呼吸组全域失真**：将 `MOD_EMPTY_PLATFORM`、`MOD_ARCHIVE_HOLD`、`MOD_QUIET_DRIFT`、`MOD_SNOW_WIDE` 收窄回 `[0, 0.56] × [0, 0.56]`，由高能 `CONTINUOUS_FLOW`、`SUSPENSE_HOLD`、`LIVELY_PULSE` 承接对应象限的安全后继，全控制域仍保持 `min_safe_successors = 4`。
4. **增强句式多样性与反例集**：全部 42 个模组的事件实现由 2 种扩充至 **4 种不同语法结构**；`counterexamples.jsonl` 由 8 组（16 条）扩充至 **10 组（20 条）**，新增“张力/速度解耦”与“标点/感叹号落点”最小对照对。
5. **修复着色器静态噪点隐患**：`pack_src/shaders/post_effect.frag` 新增 `uniform float uTime;` 驱动动态胶片颗粒，并在 `diffpack.py` 与单元测试中加入强制校验。

## 不在本交付中（与阶段二衔接说明）

- 本包仍处于 `mode: rules_only`（`embeddings: null`），未包含微调后的 `bge-small-zh-v1.5` INT8 ONNX 权重与真机 Android Media3/AGSL 验收。
- v0.2 语料虽大幅提升了句式与象限覆盖度，本质仍为组合合成种子数据（`llm_teacher_used: false`）；在 8GB 显卡正式微调阶段，建议结合真实自然文本与云端/7B 教师模型改写样本混训，以获得对开放用户输入的最优泛化。

## 快速开始与校验命令

需要 Python 3.10+。在解压后的项目根目录执行：

```sh
python3 dataset.py check
python3 diffpack.py lint pack_src
python3 diffpack.py build pack_src dist/cyber-difference-engine.diffpack
python3 diffpack.py verify dist/cyber-difference-engine.diffpack
python3 verify_integration.py dist/cyber-difference-engine.diffpack data
python3 -m unittest discover -v
```

重新生成全量语料：`python3 dataset.py generate --seed 20261207`。
