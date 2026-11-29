# v1 任务材料清单

[任务卡](tasks.jsonl)、[评审卡](review.md)、本清单和[固定检索题](questions.jsonl)存放在摄取目录之外。每次运行使用一个材料集。将附件交给调用方，将语料目录设为隔离配置的知识库来源，评审者另外打开评审卡。任务卡内的材料标识由本页解析。

## mock-v1-navigation

以 [mock-v1 manifest](../../mock-v1/manifest.json) 的 12 份原文和逐文件 SHA-256 为准。将清单里的文件按原相对位置复制到隔离目录，排除业务 ID 为 `MOCK-TASK-004` 的那一份。其余 11 份可供检索，包括 005 归档轮换。保留原路径可使跨文档引用继续指向原材料。当前 L0 与校准 L1 描述了本次改动，这个材料集用于当前库导航和新旧规则判断。严格的历史版本回放用下方的 SAFA V0。

附件 `mock-req-004` 是 [004 原文](../../mock-v1/knowledge/L2/L2_REQ_004_combined_strategy.md)，取 manifest 中 `MOCK-TASK-004` 对应的 SHA-256，直接交给五道 004 任务。Q04 无附件。旧 [合成任务候选](../../mock-v1/tasks.json) 留在评审侧。

## ebt-test-cases

TRIAD EBT 固定到提交 `524929e892dd39b8b370ffeef17b4c6962210e07`。按下表下载原始文件并核对 SHA-256。以 UTF-8 和 CSV 规则读取 `id,text` 两列，CSV 文件用 `newline=""` 打开，保留字段内部换行。

| 原材料 | SHA-256 | 用途 |
|---|---|---|
| [requirements.csv](https://raw.githubusercontent.com/huiAlex/TRIAD/524929e892dd39b8b370ffeef17b4c6962210e07/dataset/ebt/unprocessed/req/requirements.csv) | `e38462cccce24baa02797a47e15fc20bc876735198a27dc867ad841988379781` | 附件 `ebt-req-120` 取 id=120 的英文 text，与编号一同给调用方。 |
| [test_case.csv](https://raw.githubusercontent.com/huiAlex/TRIAD/524929e892dd39b8b370ffeef17b4c6962210e07/dataset/ebt/unprocessed/test_case/test_case.csv) | `017e338e1e180cb3ba2e5fddc6919eb7cf83fbe3bfbdaec04d83ab4ea01765d9` | 全表候选逐行生成 `EBT-CASE-{id}.md`，首行标题为编号，正文为原始 text。 |
| [req-tc.txt](https://raw.githubusercontent.com/huiAlex/TRIAD/524929e892dd39b8b370ffeef17b4c6962210e07/dataset/ebt/trace_matrices/req-tc.txt) | `b48d2d69d75d228c9910a23a9d92c7f31ed1e6dcd37a80519f87c922788b2002` | 从空格分隔的两列中选第一列为 120 的行，只给评审者。 |

## safa-v0

SAFA Dronology 固定到提交 `ac201a4a7364cf91110c33a9f5b41df9ffbfe709`。

| 原材料 | SHA-256 | 用途 |
|---|---|---|
| [V0-simplified.json](https://raw.githubusercontent.com/SAREC-Lab/SAFA-Artifacts/ac201a4a7364cf91110c33a9f5b41df9ffbfe709/V0-simplified.json) | `bfc543acfa98e3eb186c2b8d1f3ccc06a05dba4ec06085c0fe546dc126c58dbd` | 全部 V0 树作为历史检索来源。 |
| [V1-simplified.json](https://raw.githubusercontent.com/SAREC-Lab/SAFA-Artifacts/ac201a4a7364cf91110c33a9f5b41df9ffbfe709/V1-simplified.json) | `5191fe6d06133a8fcab8fa3cf15f44f3168a1a79495846158b49381219a103c0` | 附件 `safa-v1-uav-520` 只选 520 的 id、name、description，V1 其余资料供评审核对。 |

在 V0 从 `trees` 中的各 `root-node` 递归走 `children`。每组的键为子项类型，元素的 `DATA` 为子节点。对 `UAV-数字` 的原始 ID 使用 `{id}.md`，其余 ID（如带源文件路径的制品）使用 `artifact-{原始 ID 的 UTF-8 SHA-256}.md`。每份文件保留原始 ID、名称、描述、可得的类型或状态，以及从树中直接观察到的父子 Markdown 链接。同一 ID 出现在多棵树中时，保留不同原文及观察到的边，链接去重。共享父需求的设计和测试各自链接到该需求。V1 依同一路径定位 520，摘录文件和 V0 语料放在不同目录。转换文件使用 UTF-8、LF 换行，保存输出相对路径与对应原始版本、原始 ID 和输出 SHA-256。

本地已按上述规则重建 EBT 的 25 份候选用例和 SAFA V0 的 240 份材料及 234 条有类型的父子关系，各有一份独立附件。原始下载、重建材料和文件清单在 `data/spec0067-public/`。如后续将完整 SAFA 作为知识库摄取，隔离配置的 `storage.max_documents` 需容纳这 240 份文档，并在摄取前检查片段与编码请求预算。

## 公司侧私有材料模板

在公司机为每个提交场景登记题 ID、需求家族、原始委托、附件版本及指纹、历史库提交或原文件清单、允许范围和排除项。先保留口述题和待查原文，补齐业务材料后在相同目录结构下编写评审卡。审核人数、已审题数、已运行数按实际登记。没有保存旧版时，可将当前导航走读登记为独立材料集。公司侧当前等候真实场景与原文。

## 固定检索题复跑

[questions.jsonl](questions.jsonl) 对应 `mock004-rule`。在独立工作目录中准备上述 11 份 mock 语料，随后用 [本机 Embedding 配置说明](../../../docs/local-embedding.md) 建立该工作目录的配置。变量 `NYR_CONFIG` 指向这份隔离配置，`NEW_RUN_DIR` 指向一个尚不存在的目录，位于摄取根和索引根之外。

```sh
nyr --config "$NYR_CONFIG" ingest --expected-revision 0
nyr eval run --config "$NYR_CONFIG" \
  --questions examples/knowledge-tasks/v1/questions.jsonl --output "$NEW_RUN_DIR"
```

已摄取对应快照时可以直接执行第二条。若使用包含 004 正文的活动库，从该配置的 `nyr documents` 获取实际文档 ID，在本次固定题副本加 `exclude_document_ids`。保存配置中实际生效的模型版本、活动索引 revision 和四份运行产物。
