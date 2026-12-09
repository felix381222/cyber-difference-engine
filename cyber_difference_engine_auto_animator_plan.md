# 赛博极繁差分机自动动画生成机（Android / Kotlin）可行性调研与技术方案

> **文档定位**：技术可行性论证与总体架构设计方案（规划阶段，不含工程开发代码）
>
> **目标平台**：Android（Kotlin）
>
> **核心目标**：在不接入端侧 LLM 的前提下，以极低算力开销实现接近 7B 参数大模型的“自动导演”演出调度效果；结合 8GB 显存家用显卡可训练的低强度机器学习与确定性自动化脚本管线，呈现“赛博极繁差分机”美学。

## 1. 可行性判断与能力边界

**总体结论：高度可行（具备清晰且可控的工程边界）。**

在预设演出脚本库中完成镜头选择、转场衔接、节奏推进与特效叠加，本质上是一个**闭集多标签语义识别 + 序列约束规划**问题，而非开放域世界知识推理或长文本生成问题。

* **可达到或超越 7B LLM 的领域（约 85%–95% 导演效果）**：情绪与张力识别、强动作词瞬态响应、镜头景别与运动方向连贯性、宏观“起—承—转—合”节奏曲线控制、防视觉疲劳（避免连续重复运镜）、音画节拍卡点以及 100% 合规的脚本语法输出（零幻觉）。

* **端侧运行优势**：模型体积可压缩至 **24MB–50MB**，端侧 CPU 单句推理耗时约 **10–40ms**，无需云端 API 费用与网络连接。

* **能力边界（无法完全替代 7B LLM 的领域）**：高度隐晦的反讽/潜台词理解，以及在脚本库之外“临场发明全新分镜隐喻”。工程上通过“离线大模型教师蒸馏 + 扩展原子演出脚本库”来最大程度弥补这一边界。

## 2. 核心技术栈选型与对比

结合 2026 年 Android 生态现状与 8GB 显存训练约束，系统划分为语义理解、自动导演决策、端侧合成渲染与实时预览四层：

| 系统层级 | 推荐方案 | 端侧性能与体积 | 8GB 显存训练适配性 | 备选方案与关键避坑 |
| ----- | ----- | ----- | ----- | ----- |
| **语义理解与选剧** | [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)（24M 参数，[INT8 ONNX](https://www.modelscope.cn/models/Maiteka/bge-small-zh-v1.5-onnx)）+ [SetFit](https://huggingface.co/docs/setfit/conceptual_guides/setfit) 微调 + 本地分词 | 模型约 24MB，512 维向量，CPU 约 10–40ms/句 | 极佳（FP16 全参微调显存约 2–4GB，单轮数分钟） | TF-IDF + LightGBM 更轻（<5MB），但隐式语义泛化弱，适合作为关键词触发的冷启动兜底 |
| **端侧推理引擎** | ONNX Runtime Mobile 或 [LiteRT](https://developers.googleblog.com/litert-the-universal-framework-for-on-device-ai/) | 支持 CPU / GPU / NPU 加速，Kotlin 集成轻量 | 导出标准 ONNX / TFLite 即可 | 避免直接集成完整 PyTorch Mobile，会导致 APK 体积剧增 |
| **自动导演决策** | 效用函数（Utility AI）+ 马尔可夫状态转移矩阵 + 节拍/疲劳度惩罚 | 纯 Kotlin 确定性计算，耗时 <1ms | 无需 GPU 训练（权重可离线搜索调优） | 避免硬编码 `if-else` 规则树，否则长视频极易出现机械重复 |
| **视频拼接与导出** | [Jetpack Media3 Transformer](https://developer.android.com/media/media3/transformer/composition) + 自定义 OpenGL [`GlEffect` / `GlShaderProgram`](https://developer.android.com/media/implement/editing-app?hl=zh-cn) | 纯 Kotlin/Java 调用硬件 MediaCodec 编解码，无 JNI 负担 | 端侧运行 | **重大避坑**：`FFmpegKit` 已于 [2025 年 1 月正式退役](https://tanersener.medium.com/saying-goodbye-to-ffmpegkit-33ae939767e1)并从 Maven Central 移除二进制包（2026 年 7 月启动的 `FFmpegKitNext` 为源码级延续，维护成本高），切勿直接依赖旧版 |
| **实时交互预览** | Media3 `CompositionPlayer` + Android 13+ [AGSL (`RuntimeShader`)](https://developer.android.com/develop/ui/views/graphics/agsl/using-agsl) + Compose Canvas | GPU 实时着色，支持 60fps 差分机 HUD 预览 | 端侧运行 | Android 12 及以下机型统一回落至 OpenGL ES 管线预览 |

## 3. 总体架构：无 LLM 的“差分机自动导演”管线

系统采用“离线编译期重智能，端侧运行期重机械确定性”的架构设计，整体数据流如下：

```mermaid
flowchart LR
    A["用户输入文本与素材"] --> B["分镜节拍切分 (Beat Splitter)"]
    B --> C1["显式分词与词典特征路"]
    B --> C2["bge-small-zh-v1.5 INT8 语义向量路"]
    C1 --> D["差分机自动导演引擎 (Utility AI + FSM)"]
    C2 --> D
    E["预编译脚本库 (.diffpack)"] --> D
    D --> F["结构化演出时间轴 (Timeline DSL)"]
    F --> G["Media3 Composition + 四层程序化渲染"]
    G --> H["实时预览 (CompositionPlayer / AGSL)"]
    G --> I["硬件导出 MP4 (MediaCodec + GlShaderProgram)"]
```

### 3.1 双路文本解析（分词 + 微型语义模型）

单一路线存在明显短板：纯分词无法识别“窗外下起冷雨”对应的低饱和慢推意境，纯语义向量又容易稀释“坠落”“击碎”“警报”等强瞬态动作词。因此采用双路融合：

1. **节拍切分（Beat Segmentation）**：依据标点、转折连词、情感极性跳变以及可选的音频静音/能量点，将输入文本切分为多个 2–6 秒的“节拍单元（Beat）”。

2. **显式分词特征路**：通过轻量中文分词与自定义演出词典提取强动词、名词实体及标点强度（如 `!`、`……`、`——`），直接命中瞬态特效槽位（如震屏、机械快门闪切、故障撕裂）。

3. **隐式语义向量路**：将节拍文本送入 INT8 量化的 `bge-small-zh-v1.5` 输出 512 维句向量，完成两项任务：

   * 与脚本库中预计算的演出脚本原型向量计算余弦相似度，召回候选脚本；

   * 通过轻量多头分类/回归头预测 4 维导演控制参数：**情绪张力（Tension）**、**节奏速率（Tempo）**、**景别倾向（Shot Scale）**、**情绪色温（Mood）**。

### 3.2 确定性导演引擎（逼近 7B 导演感的核心）

小模型只负责“读懂当前这一句”，而让成片产生“专业导演剪辑感”的是序列决策层。每个原子演出脚本在库中均以结构化 DSL 描述（含运镜曲线、转场类型、叠层组件、适用张力区间与冷却时间），引擎按节拍计算综合效用得分：

$$
\text{Score}(s_t \mid s_{t-1}) = w_1 \cdot \text{Sim}(x_t, s_t) + w_2 \cdot P_{\text{trans}}(s_{t-1} \to s_t) + w_3 \cdot \text{Match}(\text{Curve}(t), s_t) - w_4 \cdot \text{Fatigue}(s_t)
$$

* **状态转移合法性（**$P_{\text{trans}}$**）**：内置剪辑语法矩阵，例如“大特写”后优先衔接“全景”或“硬切反打”，屏蔽“连续两次剧烈旋转”等破坏观感的非法转移。

* **宏观张力包络线（**$\text{Curve}(t)$**）**：为整段动画建立“起—承—转—合”的全局张力目标曲线，即使局部文案平淡，系统也会在 70%–85% 进度段自动抬升切镜频率与机械复杂度权重。

* **疲劳度惩罚（**$\text{Fatigue}$**）**：对最近 3 个节拍内使用过的脚本、转场和配色方案施加衰减惩罚，消除传统模板剪辑的重复感。

## 4. “赛博极繁差分机”美学的程序化渲染方案

“赛博极繁差分机”融合了巴贝奇机械计算美学（齿轮、穿孔卡片、游标刻度、黄铜/冷铁逻辑机构）与赛博朋克高密度信息过载视觉。在工程上，这种美学反而能**用极低算力的程序化图形掩盖静态素材拼接的生硬感**，将不同来源的素材统一在强烈的设计语言之下。

基于 Media3 `Composition` 与自定义 `BaseGlShaderProgram`，画面按四层管线合成：

1. **底层 — 素材运动切片层**：用户导入的静态图或视频片段，受导演 DSL 驱动执行 Ken Burns 缓动、轴向推拉或机械步进抽帧（如 12fps / 15fps 的机械定格质感）。

2. **中层 — 差分机程序化机械层**：纯数学参数驱动的矢量图层（啮合齿轮角速度、穿孔卡片滚动带、游标卡尺进度条、逻辑门连线）。齿轮转速与振幅直接绑定当前节拍的 `Tension` 张力值与音频能量，几乎不占用额外素材存储。

3. **顶层 — 算法透明化 HUD 与动力学排版层**：将端侧真实的分词结果、词性标签、脚本匹配置信度、虚拟寄存器状态（例如 `REG_0x4F // TENSION: 0.84 // BEAT_07`）实时绘制为边缘遥测文字与打字机字符流，让“底层自动导演的推理过程”直接转化为极繁视觉奇观。

4. **后处理层 — 统一着色器滤镜层**：预览期通过 AGSL `RuntimeShader`、导出期通过 OpenGL `GlShaderProgram` 统一施加微弱 RGB 色差、CRT 扫描线、半调网点（Halftone）、暗角与机械快门转场，确保成片质感高度一致。

## 5. 演出脚本库设计（DSL、分类体系与调度机制）

演出脚本库是整个“无 LLM 自动导演”的表达上限所在。若将运镜、转场、机械叠层、文字排版和滤镜全部写死为单一整套模板，会导致维护量爆炸且风格僵化；若完全放任五条轨道自由随机组合，又容易出现美学冲突。因此采用**三级分层 + 正交轨道 + 参数响应式绑定**的设计。

### 5.1 三级分层架构

1. **L1 原子演出原语（Primitives，约 60–90 个）**：不可再分的基础视觉/运动算子，分布在 5 条正交轨道上，每条原语只暴露 2–4 个归一化浮点参数（`0.0–1.0`）。
2. **L2 导演模组（Director Modules，约 30–50 个）**：端侧小模型与状态机直接调度的最小语义单元。每个模组由精选的 L1 轨道原语组合而成，并附带语义锚点文本、显式触发词、张力区间、冷却时间与状态转移约束。
3. **L3 风格母版（Macro Themes，约 3–5 套）**：定义整条成片的全局视觉基调（如“黄铜穿孔档案”“冷铁示波器”“猩红过载熔断”），统一约束主辅色板、字体族、基准步进帧率与最大视觉复杂度预算。

### 5.2 五大正交轨道原子脚本分类（MVP 推荐清单）

| 轨道 | 核心原子原语示例 | 暴露的可调参数 | 典型适配张力与语境 |
| :--- | :--- | :--- | :--- |
| **运镜轨道（Camera）** | 慢速推近（Ken Burns）、机械步进抽帧推镜、微幅手持漂移、瞬态撞击震屏、对角线急摇、中心缩放定格 | 缩放倍率、缓动曲线类型、步进帧率（12/15/24fps）、震动衰减系数 | 低张力用慢推/漂移；高张力/强动词用步进急推与撞击震屏 |
| **转场轨道（Transition）** | 机械快门硬切、穿孔卡片横拉遮罩、水平故障撕裂、曝光过载闪白、光学虹膜收缩、交叉叠化 | 持续时长（ms）、故障切片数、快门叶片数、色散强度 | 平缓叙事用叠化/虹膜；情绪突转与卡点用快门硬切/故障撕裂 |
| **差分机机械层（Mechanism HUD）** | 四角啮合齿轮组、顶部游标刻度尺、侧边穿孔带走纸、十字准星追踪框、逻辑门脉冲连线、模拟指针仪表盘 | 齿轮角速度、刻度密度、脉冲频率、机械层透明度 | 全程作为风格底噪存在，转速与脉冲密度随 `Tension` 动态缩放 |
| **排版遥测层（Telemetry Type）** | 等宽打字机主字幕、分词高亮关键词弹幕、边缘寄存器日志流、时间戳/帧率角标、故障乱码解码入场 | 打字速率、高亮词颜色、日志刷新频次、字距与边框样式 | 主台词走居中或下沿打字机；分词/置信度走四角极繁遥测流 |
| **后处理层（Post-FX）** | CRT 扫描线、半调网点（Halftone）、RGB 边缘色差、胶片颗粒与暗角、双色调映射（Duotone）、反色瞬闪 | 扫描线密度、色差偏移量、颗粒强度、高光溢出阈值 | 常驻轻度扫描线与颗粒统一画风；高潮节拍叠加反色瞬闪与强色差 |

### 5.3 L2 导演模组 DSL 规范示例

为了同时服务于“端侧确定性渲染”与“离线模型向量索引”，每个 L2 导演模组采用声明式 JSON 结构定义，并通过 `param_bindings` 把运行时信号实时绑定到渲染参数上：

```json
{
  "id": "MOD_GEAR_LOCK_SNAP",
  "version": "1.0",
  "group": "HIGH_IMPACT_STRIKE",
  "complexity_cost": 7,
  "semantic_anchor": "机械突然咬合锁死、剧烈冲击、警报拉响、命运齿轮强行转折、能量过载爆发",
  "trigger_keywords": ["锁死", "崩塌", "警报", "撞击", "过载", "咬合", "瞬间"],
  "director_constraints": {
    "tension_range": [0.65, 1.0],
    "tempo_range": [0.6, 1.0],
    "shot_scale": "CLOSE_UP",
    "cooldown_beats": 3,
    "forbidden_prev_groups": ["HIGH_IMPACT_STRIKE", "RAPID_ROTATION"],
    "preferred_next_groups": ["WIDE_BREATHER", "ARCHIVAL_STILL"]
  },
  "tracks": {
    "camera": { "primitive": "CAM_STEP_PUNCH_IN", "step_fps": 12, "zoom_end": 1.28 },
    "transition_in": { "primitive": "TRANS_SHUTTER_SLICE", "duration_ms": 180 },
    "mechanism_hud": { "primitive": "HUD_INTERLOCK_GEARS_AND_CALIPER", "opacity": 0.85 },
    "telemetry_overlay": { "primitive": "TYPE_DECODE_GLITCH_STAMP", "show_tokens": true },
    "post_fx": { "primitive": "FX_CRT_HALFTONE_CHROMA", "chroma_base": 0.008 }
  },
  "param_bindings": {
    "mechanism_hud.gear_rpm": "15.0 + 95.0 * beat.tension",
    "camera.shake_amp": "0.02 + 0.06 * audio.rms_peak",
    "post_fx.chroma_shift": "0.004 + 0.015 * beat.tension",
    "telemetry_overlay.reg_header": "'REG_0x' + beat.index_hex + ' // ' + token.top_verb"
  }
}
```

* **为何这种设计能逼近 7B 导演效果**：模组不是死板的“套模板”，`param_bindings` 让同一个模组在张力 `0.68` 与 `0.95` 时表现出截然不同的齿轮转速、震屏幅度与色差强度；同时 `forbidden_prev_groups` 与 `preferred_next_groups` 将剪辑师的“动静交替、远近搭配”经验固化为硬约束。

### 5.4 脚本库编译产物：`.diffpack` 资产包结构

后端将人工编写的脚本库与离线预计算结果打包为单一 `.diffpack`（ZIP 封装），Android 端只读加载，避免在手机端重复做文本编码或规则校验：

| 包内文件 | 内容与作用 | 预估体积 |
| :--- | :--- | :--- |
| `manifest.json` | 风格包元信息、版本号、兼容的引擎 DSL 版本与默认 `Macro Theme` | < 5 KB |
| `scripts.json` | 全部 L1 原语默认参数、L2 导演模组 DSL 与 L3 风格母版定义 | 50–200 KB |
| `embeddings.f16` | 使用 `bge-small-zh-v1.5` 离线预计算的 L2 模组 `semantic_anchor` 向量矩阵（FP16，512 维 × 模组数） | 50–150 KB |
| `transition_matrix.json` | 模组分组（`group`）之间的马尔可夫转移概率与非法衔接黑名单 | < 20 KB |
| `trigger_lexicon.json` | 强动词、情感词、标点模式到模组/瞬态特效的显式加权词典 | 30–100 KB |
| `shaders/` & `assets/` | 经校验的 GLSL 片段着色器源码、少量矢量路径/SDF 纹理与等宽像素字体 | 1–4 MB |

### 5.5 极繁美学防失控治理规则

* **视觉复杂度预算（Visual Density Budget）**：每个 L2 模组标定 `complexity_cost`（1–10 分），导演引擎强制约束连续两个节拍的总复杂度不得同时超过阈值（如不能连续出现两个 ≥8 分的过载画面），在“极繁信息密度”与“主体可读性”之间保留呼吸感。
* **后端离线静态体检（Pack Linter）**：后端在编译 `.diffpack` 前自动执行三项拓扑校验：（1）状态转移图无死胡同，任何模组在冷却生效后仍有 ≥2 个合法后继；（2）张力区间 `[0.0, 1.0]` × 节奏区间 `[0.0, 1.0]` 全域覆盖，不存在无模组可匹配的空洞；（3）所有 `param_bindings` 表达式语法与变量名白名单校验通过，杜绝端侧运行时崩溃。

## 6. 8GB 家用显卡离线训练与后端分工

由于后端研发可由 GPT 协助完成，推荐将**数据合成、模型微调与脚本库编译**全部前置在后端/本地 8GB 显卡上，使 Android 端保持极简与稳定：

1. **步骤一：演出脚本 DSL 定义与教师数据蒸馏（后端）**

   * 基于第 5 节的 L2 模组清单（初期 30–50 个，成熟期 60–120 个），构建标准标签体系。

   * 调用云端大模型或离线 7B/14B 模型批量合成 10,000 条左右覆盖叙事、诗歌、科普、赛博独白等文风的数据，每条标注为：`输入文本 -> 节拍切分 + 4 维导演参数 + 推荐 L2 模组 ID`。

2. **步骤二：8GB 显存本地微调与量化（家用显卡）**

   * 使用 [SetFit](https://huggingface.co/docs/setfit/conceptual_guides/setfit) 对比学习或标准多任务微调训练 `BAAI/bge-small-zh-v1.5`。

   * 24M 参数量模型在 8GB 显存下开启 FP16 混合精度训练（batch size 32–64）显存余量充足，数分钟即可完成一轮迭代。

   * 导出为 `INT8` 量化 ONNX 模型（约 24MB），并校验量化前后在验证集上的脚本命中率衰减。

3. **步骤三：脚本资产包热更新（后端编译 -> 端侧加载）**

   * 后端通过 Pack Linter 校验后，将脚本 DSL、原型向量矩阵、转移矩阵与着色器编译为 `.diffpack`。

   * Android 端无需重新发版即可加载或切换不同风格的导演包与视觉主题。

## 7. 潜在工程风险与分阶段演进路线

### 主要技术风险与规避策略

* **安卓中低端机型 MediaCodec 兼容性**：多轨混剪与不同色彩空间素材直接送入 Media3 可能导致绿屏、偏色或 OOM。规避方式是在导入阶段对素材做前置归一化（统一分辨率上限、帧率与 SDR 色彩标准），并将多层 2D 机械 HUD 预合成到单张透明纹理再输入 OpenGL 管线。

* **预览与导出视觉一致性**：AGSL（预览）与 GLSL（Media3 导出）语法存在细微差异。建议核心后处理滤镜统一沉淀为 GLSL 片段着色器，或建立一套参数完全对齐的 Shader 模板库。

### 分阶段实施路线（供后续开发参考）

1. **阶段一：纯规则差分机闭环（MVP）**

   不接入任何机器学习模型，仅用“本地分词词典 + 15 个核心 L2 导演模组 + 状态机导演 + Media3 自定义 GLSL 导出”跑通“文本 + 素材 -> 赛博差分机动画”全流程，优先验证视觉风格上限与导出稳定性。

2. **阶段二：8GB 显卡蒸馏模型接入**

   扩充至 40+ 个 L2 导演模组，完成后端教师数据蒸馏与 `bge-small-zh-v1.5` INT8 ONNX 微调，接入端侧替换纯词典打分，补齐隐式语义、情绪递进与长文本调度能力。

3. **阶段三：音画节拍联动与脚本生态扩展**

   引入轻量音频 RMS 能量与 BPM 节拍检测，实现齿轮转速、快门硬切、故障脉冲与背景音乐自动卡点，并支持 `.diffpack` 风格包热更新。