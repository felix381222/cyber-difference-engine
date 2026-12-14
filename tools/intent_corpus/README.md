# CDE 中文导演指令：DeepSeek 改写试点

**当前交付已完成离线验证，未调用 DeepSeek API，没有真实 DeepSeek 语料或 API 用量。** `mock` 子命令生成的示例是流程夹具，不是模型输出，也不用于训练或测试评分。生成的语料、密钥和独立盲测集不进入仓库。

## 先跑离线，不需要密钥

在仓库的 `tools/intent_corpus/` 目录执行（Python 3.10+，仅标准库）：

```sh
python deepseek_corpus.py mock --out mock-local
python deepseek_corpus.py validate --out mock-local
python -m unittest -v test_deepseek_corpus
```

`mock`、`validate` 不请求网络，也不读密钥。用 `mock --repo "/path/to/cyber-difference-engine"` 还可复跑本地导演验收：工作树必须干净且与原始参考树完全相同。GitHub 上对应的提交是 `a33237eb1df79442ed14bd46b64c657c629823d6`，文件树与本地合同记录的 `11dbd81` 一致。早期离线流程样例已用该提交检查（不随仓库分发）：20 条 JSONL 分在四桶（正常 12、仅预览 2、澄清 4、阻止 2），其中 8 条为候选、12 条进入隔离。隔离包含规则不识别同义改写及无可执行轨迹需人工判定，不能将这些条目直接当负样本。

可在单独工作树保留语料合同所固定的原始参考版本，不切换当前分支。在仓库根目录执行：

```sh
git worktree add --detach ../cde-corpus-reference a33237eb1df79442ed14bd46b64c657c629823d6
```

下文示例的 `--repo` 应指向该参考工作树。

## 有可用的新密钥后，用一请求验收

在自己的可信电脑终端运行，按隐藏输入提示输入密钥，不把密钥粘贴到聊天或命令里。若执行环境已通过自己的密钥管理工具注入 `DEEPSEEK_API_KEY`，可去掉 `--prompt-key`。两种方式都不会把密钥写入结果或日志。没有真实终端时，隐藏输入路径会停止，不会回退到明文输入。

```sh
python deepseek_corpus.py live --prompt-key --repo "/path/to/cyber-difference-engine" --family quote --max-requests 1 --max-output-tokens 384 --out candidate-live-01
python deepseek_corpus.py validate --require-live --out candidate-live-01
```

首跑只改写 `quote` 家族的两个假想输入，最多 4 句。人工复核每句的引号原文、正负语义和编译结果后再扩量。不限制家族时首轮是 20 个固定种子、4 个请求、最多 40 句；设置 `--max-requests 4 --max-output-tokens 768`、使用新的输出目录。不要把首跑和全量产物直接拼接，同一 `seed_id × style` 会重复。程序不会覆盖之前的目录。未提供 `--repo` 时只做结构和词面检查，不自动标为 `verified_silver`。

- **发送范围**：仅固定改写提示词和清单中审核过的 `seed_id + canonical_text`。本地清单用 SHA-256 固定，不传目标、标签、家族、切分、仓库内容、用户材料或编译结果。
- **模型与预算**：只连 `https://api.deepseek.com/chat/completions`，用 `deepseek-flash` 的 JSON 对象模式，关闭思考，禁用重定向；硬上限是 8 请求、每次 768 输出 token、每个响应 256 KiB。命令还需显式指定更小或等同的请求和输出 token 上限。额度会影响真实费用，输入和重试也可能计费；没有向 DeepSeek 查询账户余额。
- **失败处理**：默认不重试。`--retry-once` 显式开启后，每个批次仅能额外试一次，且总请求数不增加；遇认证/账户等错误停止。空 JSON、截断、未知字段、重复键、非法文本都不会进入已接收行。部分成功时有效行即时落盘，进程返回 2，并在 `summary.json` 列出缺失的 `seed_id × style`。中断后保留已写入的记录；不做自动续跑或补齐。缺密钥、家族预算或清单校验不通过时，首次调用前即停止。
- **用量记录**：`usage.jsonl` 记录请求次数、完成状态和服务端返回的 token 数，`summary.json` 单列缺用量记录的请求。未回报的用量是未知，不当作 0。`accepted_rows` 只指格式合规并去重后保留的行，包含隔离行，不等于可训练数据。
- **训练边界**：仅由本地种子连接不可改写的目标、家族、切分。近重复按标准化字符三元组 Jaccard ≥ 0.85 标记，跨家族拒绝、同家族保留复核；保留数字、小数点、百分号和否定词。规则还比对引号、数值、单位、方向与并行/否定提示，并可对照可执行场景节点、轨道及时间组。它们不能判断所有中文同义或程序意图；`verified_silver` 也不是人工金标。所有行都写为 `train_ready:false`，离线样例和真实改写分开存放，均不得用作独立测试。

官方文档：[DeepSeek JSON 输出](https://api-docs.deepseek.com/guides/json_mode/) · [Chat Completions 请求参数](https://api-docs.deepseek.com/api/create-chat-completion/)。
