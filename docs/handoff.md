# 交接记录

2026-11-30　[Spec0082](specs/0082-post-sync-retrieval-and-retention.md) 接通 Git 成功同步后的真实检索及索引版本清理。临时 Git 仓库的两次发布均在没有用户查询时触发编码和重排；保留数设为 1 后，首版三类目录全部回收。公司 Linux 的实际模型与磁盘验收待跑。[配置与日志](shared-retrieval.md#git-同步后的后台维护)

2026-11-29　[Spec0076](specs/0076-service-monitoring-dashboard.md) 已接通只读监控、历史 Trace 回放、在线请求采集和 Agent 预算配置。最终候选 wheel 从源码目录外安装后，Chrome 复核三个页面、375 像素宽、两个匿名会话及 TC-05 历史证据。公司 Linux 的同负载性能验收待跑。

[Spec0072](specs/0072-git-knowledge-sync.md#12-git-同步关停与命令期限补充) 补上有界关停和独立 Git 命令超时。[Spec0078](specs/0078-skip-empty-encoding-fragments.md) 修复整批摄取因空白分片失败的问题。真实语料的六篇文档通过四组参数、两种布局的编码输入校验。开发机此前建索引失败的实验格需补跑。

2026-11-29　[Spec0076](specs/0076-service-monitoring-dashboard.md) 已细化三页布局、Agent 参数、采集与回放合同、分片及截图验收，前端待实现。[Spec0077](specs/0077-mcp-network-binding.md) 已接通独立的 `mcp.host`、原 `--port` 和 SDK Host 校验。全量 2,604 项通过，本地候选 wheel 在 Mac 真实非回环网卡完成官方 MCP 客户端查证。公司开发机的下一步是用候选安装包在内网跨机调用一次已入库问题。

2026-11-28 [Spec0075 · Trace 制题](specs/0075-trace-to-evaluation-dataset.md) 已在本机贯通只读采集、人工或模型草稿、摘要审核、版本与旧题修订以及已有索引试跑。全量分六组 2,575 项通过，后续收尾改动重跑评测、归档和分发相关用例。wheel 与 sdist 审计通过，源码目录外安装验证输出 `trace_to_dataset=true`。三类样本使用本机受控数据校准，公司 Linux 真实 Trace 和真实标注模型待实测。

[Spec0074 离线实现](specs/0074-layered-evaluation-and-paired-agent-runs.md) 已接入七条命令。固定题和配对均核对并复用已发布索引。Wiki 及上下文切换各两道固定题本机通过。上下文 p2 的两项证据在 Dense 前五均可见，融合前十及最终证据均遗漏。五组配对已保存十份答复，盲评待填写。

Git 同步与 Agent 评审回归已修复。Git 覆盖终态确认丢失、启动取消、存储限额、非 Markdown 路径、空文档计数及单次候选审计。Agent 返回文档级来源，Trace 记录实际 Embedding 输入与模型可得 token。全量收集 2,559 项，六片全部通过，wheel 和 sdist 构建与内容审计通过。按用户要求暂缓公司 Linux 验收。

2026-11-28 [Spec0072 · Git 知识库同步](specs/0072-git-knowledge-sync.md) 已实现手动 MCP、按天检查、镜像增量、单次发布及中断对账。自动检查默认关闭。本机双进程 30 次重叠触发共用一个任务 ID。真实临时 Git 验证无变化零正文读取、零编码及零建索引，100 篇改一篇仅编码该篇，改名和删除一次发布。安装 wheel 从源码目录之外复测独立 RAG 定时和 MCP TCP 断连恢复通过。下一步为公司 Linux 上验证真实远端和模型的同步耗时及团队负载。

[Spec0071 MCP 查证入口](specs/0071-knowledge-agent-mcp.md) 已接线并通过 Mac 验收。真实 TCP 上 20 个客户端进入 30 个查证任务，验证慢调用隔离、主动取消与断连。使用主测试 Agent 的 MCP 客户端和当前配置的 GPT-5.5 完成带附件的 TC-05，55.03 秒，先收到结果，再按请求 ID 回放完整 SQLite 归档。下一项为独立 Git 同步与原子摄取，之后做公司 Linux 联调和负载验收。

[Spec0068 真实模型验收](specs/0068-knowledge-agent-runtime.md#真实聊天模型验收与批量工具预算) 主 Agent 配置的 GPT-5.5 配合本机合成知识库，TC-05、历史清单、Q04 三题复核均满足。修复并行工具批次超额会中断整轮的问题。

[Spec0070 Trace 留存收敛](specs/0070-sqlite-trace-storage.md#10-当前留存范围及容量复测) 保留起始输入、检索候选及结果、Agent 调用次数和轨迹、最终答案。新任务只归档最多 2 KiB 的已声明工具参数，支持设为 0。短检索本机复测约 64 KiB/条。

[Spec0070 异步返回及批写](specs/0070-sqlite-trace-storage.md#9-异步返回和-sqlite-批写验证) 已在本机代码接线。归档入队后答复返回 pending，SQLite 单写入线程合并短事务，单次 CLI 先输出再排空。Mac 同负载对照见 Spec，Linux 真实资料和模型待测。

2026-11-28 [Spec0070 · SQLite Trace 持久化](specs/0070-sqlite-trace-storage.md#8-首轮实现及本机证据) 已接入 Agent 宿主与检索各阶段。默认 7 天，支持离线历史、阶段与正文查看、导出和到期清理。本机验证跨进程回放、稀疏失败保留稠密候选、首个任务挂起时其余 29 项完成，以及 60 次搜索写入 30 份独立档案。公司 Linux 的真实模型、RAG 材料及留存容量待实测。

2026-11-28 [Spec0068 首轮实现记录](specs/0068-knowledge-agent-runtime.md#首轮本机实现记录)。Python 查证入口、四个读工具、独立模型适配、任务取消、候选阶段记录已接线。Mac 已保存索引上，脚本化决策的 30 个委托全部返回 TC-05 第 31 行。全量启动时收集 2487 项，2487 passed in 545.63s；随后定稿的相关用例在专项中重跑，22 passed in 26.55s，当前共可收集 2491 项。wheel/sdist 构建、内容审计和离源码 wheel 装配循环通过。下一项为选择获准的工具调用聊天模型，验 TC-05、模糊历史清单、Q04 三类任务。真实 Linux 并发、MCP、Git 同步及获准回放仍待实施或验收。

2026-10-29本机交付门禁：Spec0066 A已实现/接线/验证；新增37评测回归，架构/安全复核关闭权限、路径、身份、响应及中断项。最终全量2474 passed in530.13s，正式1803 passed in469.54s；最终0.2.0 wheel/sdist构建/内容审计/Twine/compileall/pip check/diff通过；离源码安装smoke含2道评测题、10HTTP/10库查询、TCP断开取消与管理闭环，status=passed。真实模型请求0、无权重下载，公司Linux质量另验。69文件发布清单不含真实配置、材料、模型二进制或dist；按用户授权提交/push，待同提交三平台CI后推v0.2.0标签，再核验公开PyPI和模型附件。B/C仍后续；实时发布状态见GitHub Release，不把本机门禁当已上传证明。

2026-10-28实施中：用户明确授权Spec0066 A批量跑题及0.2.0提交/push/标签发布。nyr eval run与3个validation模块已接线，四种运行产物/固定版本/错误保留/人工提示隔离/私有权限/受保护输出目录均有回归；B/C尚未实施。源码版本0.2.0，发布专项验证进行中，不表示已上传PyPI。真实配置/材料保持，未覆盖0.1.0；当前状态优先于下方设计快照。

2026-10-28当前讨论：用户要求查看模型效果评测实现方案，已写[Spec0066](specs/0066-retrieval-evaluation-workflow.md)（设计待确认）。A新增nyr eval run，复用当前服务按固定revision顺序跑题并输出run/results/report/review；B归并模型返回候选，由人工选取原文依据，保留pending/reviewed及等价出处；C读取已保存结果离线计算Hit/Recall/MRR/Complete等。首片只保存final_evidence，不从最终TopK推断上游召回；阶段诊断另切片。无新依赖/服务/模型裁判，不改现有query协议；仅设计文档变更，产品实现/构建/质量测试未执行。下一步确认范围后实施A，题集无需预先标注。下面Spec0065为已实现的现有基线。

2026-10-28当前：[Spec0065](specs/0065-nyr-shared-service-adapter.md)已完成nyr/HTTP到共享检索服务的迁移。直接nyr启动常驻RetrievalService，旧chat/query/documents/ingest/models保留；补status/document/remove及query范围参数。默认2执行/20等待，真实连接断开会取消对应查询；查询客户端读取期限覆盖检索期限与网络宽限。并发更新立即409/retrieval_update_busy，不占线程池等待；源目录离线时移除只依赖已保存版本。新增回归均先红后绿，架构/安全复核关闭超时竞态和writer阻塞项；最终完整2437 passed in504.06s。dist/nyr-shared-final的wheel/sdist构建、内容审计、Twine严格检查、compileall、两环境pip check及diff检查通过。在此前全新在线安装依赖的隔离环境换装最终wheel，/tmp下Python -I运行安装smoke：status=passed、10条HTTP查询、10条库查询、tcp_disconnect_cancelled=true、cli_management_roundtrip=true、revision3、真实厂商0、无权重下载。L1模块/命令存在，L2调度/错误/版本检查为真实实现，L3实际nyr子进程与原生双索引闭环通过。源码/候选仍0.1.0，仅本地验证，不能覆盖已发布版；未提交/push/新发布/修改真实配置。当前仍为认证回环入口，Git同步/MCP和Linux真实资料CPU性能待后续验收。下一步安排新版本或候选交付，再由用户执行Linux验收；下方“旧CLI未迁移”已由本条覆盖。

2026-10-28最新：用户授权连续实施后，Spec0061–0064共享检索模块已本机实现/接线/验证。新入口naiyue_rag.serving.RetrievalService；2执行/20等待、可配置整体期限、协作取消不提前还槽、调用方重试、独立槽位客户端/共享版本lease、独立writer更新已落地。修复缓存关闭丢引用、冷加载业务文件变化、SDK/槽位关闭重试与Windows原生路径识别；原公开Runtime.close保持幂等。全量2424 passed in490.51s；原生Chroma/BM25十条返回/两请求重叠/热查询零重放/更新新旧版绑定通过；架构与安全只读复核无新的高置信阻塞。最终wheel/sdist构建、内容审计、Twine、compileall、pip check与diff检查通过。全新在线依赖环境换装最终wheel后，在/tmp以Python -I运行安装smoke：status=passed、version0.1.0、2合成文档、revision1、10共享查询、真实厂商0、权重下载false、进程退出恢复true。Mac26.4 arm64/Python3.12.14，当前Ollama未运行；不是Linux真实模型/材料吞吐证明。最终本地候选dist/shared-retrieval-final，源码仍0.1.0，不能覆盖已发布版；未提交/push/新发布/修改真实配置。旧CLI/HTTP未迁移，Git同步与MCP仍后续独立片；用法和Linux聚合验收见docs/shared-retrieval.md。下一步安排新版本或候选交付，再由用户回传Linux2路/4路实测。

2026-10-28用户确认团队共享服务方向及2执行/20等待，取消采用可配置期限+协作收尾，调用方重试；最终MCP访问Linux知识库，Git手动/定时同步。已记录[Spec0060](specs/0060-shared-retrieval-service-plan.md)总体合同与4片；本轮只增设计记录，未修改产品源码/真实配置或执行发布。下一步细化第1片精确接口/文件/失败测试。前一轮Spec0059未提交工作保留；先前单业务busy首版约定和“下一步直接发布”由新方向覆盖。

2026-10-28：[Spec0059](specs/0059-query-version-resource-cache.md)修复服务连续查询重复全库解析。用户已确认按版本缓存并检查文件变化；本机复现第二次查询17次资料包加载、34次完整语义重放、两路各3次全审计。现服务缓存已校验资料/索引预备数据/BM25模型/Chroma客户端，热查询上述重建为0、证据相等；摄取/版本或文件变化/失败/关闭清理。原生Chroma关闭写文件需随版本保留客户端；关闭失败仍释放Provider。相关36通过，最终完整2391 passed in463.62s，wheel/sdist构建、内容审计、Twine严格检查、compileall、pip check及diff检查通过；新增回归纳入正式CI清单。候选沿源码0.1.0版本构建，不覆盖已发布版本；未提交/push/新发布。完整重新联网安装smoke未完成，公司Linux真实资料性能未验。下一步确认新修复版本发布，再升级开发机并比较常驻进程首次/连续查询。

2026-10-27：0.1.0 最终本机预检通过。MIT 入包后的源码全量 `.venv/bin/python -m pytest -q tests --tb=short` 为 `2381 passed in 481.54s`；最终 wheel/sdist `scripts/inspect_distribution.py` 与 `twine check --strict` 均通过，发行文件分别含 MIT LICENSE，wheel 含 `nyr-embedding-audit`。新虚拟环境通过最终 wheel 在线安装、`pip check` 和离开源码目录的 `scripts/validate_candidate.py` smoke：`status=passed`、`installed_version=0.1.0`、2 份合成文档、revision 1、2 条查询证据、真实厂商请求 0。Git 改动为明确审查过的首版 63 文件；模型 GGUF 保持在被忽略的 `dist/model-assets/`。下面较早的许可证门禁阻塞记录是选择 MIT 之前的历史快照，当前 `version --tag v0.1.0` 已通过。下一步暂存审计、提交推送 main、等待远端三平台 CI 后再推标签。

2026-10-27：用户选定项目代码 MIT 许可证，并确认 PyPI 首发账户配置已由其完成。根目录`LICENSE`、pyproject.toml SPDX 元数据和 MANIFEST 已接线；`scripts/release_tools.py version --tag v0.1.0`通过，发布专项 27 passed。含许可证的 wheel/sdist 已重建并通过发行内容检查与 Twine 严格检查；两种包均含 MIT 许可，模型 GGUF 仍仅在被 Git 忽略的 Release 附件目录。下一步重新运行完整回归与最终干净安装验收，然后提交/push main，等三平台 CI 成功后推送标签并核对 PyPI 公开安装及模型 Release。

2026-10-27：0.1.0 首发准备中。用户明确授权提交、push、打 `v0.1.0` 标签并发布 PyPI；唯一源码版本已从 `0.1.0.dev0` 改为 `0.1.0`。本机 `.venv/bin/python -m pytest -q tests --tb=short` 为 `2381 passed in 459.60s`；同版本 wheel/sdist 已通过内容审计与 `twine check --strict`，离开源码目录的干净在线安装 smoke 返回 `status=passed`、`installed_version=0.1.0`、2 份合成文档、revision 1、2 条查询证据，`pip check` 无破损依赖。GitHub 仓库 `tlzmw001/naiyue-rag` 的 `pypi` environment 已建成并回读确认只允许 `v*` 标签。项目代码许可证仍待用户选择，`scripts/release_tools.py version --tag v0.1.0` 当前明确返回 `release_license_missing`；PyPI 网页要求用户完成新设备邮件登录确认，pending publisher 尚未配置。尚未 commit/push/tag/上传，当前预构建制品不作为最终发行包；待许可证入包后须重新构建并通过发布门禁，再等远端分支 CI 全绿后推送标签。

2026-10-27：用户确认公司 Linux 32 核／64 GB／无 GPU，可访问 PyPI 与 GitHub Release；本地模型交付改为 Python 分发包加同版本模型附件。已将无截断审计入口装入 wheel（`nyr-embedding-audit`），准备受 Git 忽略的 Qwen Q8_0 GGUF Release 附件及来源／许可／摘要清单；对应 Linux 命令见[本地 Embedding 操作说明](local-embedding.md)。Mac 用同字节 GGUF 在隔离 Ollama 模型目录重导入，兼容接口返回 1024 维，向量与原模型实测一致，原生超窗探针仍返回 400；从新 wheel 在干净虚拟环境在线安装并离开源码目录完成原生摄取／查询 smoke，`pip check` 无破损依赖。本轮全量 `.venv/bin/python -m pytest -q tests --tb=short` 为 `2381 passed in 488.17s`，正式 `.venv/bin/python scripts/run_formal_tests.py` 为 `1710 passed in 407.99s`；wheel/sdist 检查、干净安装 smoke、文档 shell 块语法和 `git diff --check` 均通过。Linux 上安装、CPU 吞吐与真实材料输入分布尚未验收；当前版本仍为 0.1.0.dev0，项目许可证、PyPI publisher、远端 CI、实际标签／PyPI／GitHub Release 均未完成。标签工作流只发布 Python 包；模型 Release 附件目前需在 PyPI 公开验证后按[发布文档](publishing.md)另行创建。下方旧验收压缩包只是前一阶段的本地候选，不是现行 Linux 联网安装路径。

2026-10-27：用户授权推进[Spec0058](specs/0058-local-embedding-mac-linux-plan.md)本地 Embedding。Mac 已安装 Ollama 0.40.11 并固定 Qwen3-Embedding-0.6B digest；现有 OpenAI 兼容 Provider 真实请求通过。超窗合成输入证实兼容接口静默截断，因此新增只输出汇总的无截断输入审计工具及[Linux 操作说明](local-embedding.md)。5 份合成文档的 12 条输入原生无截断探针通过，正式 `nyr` 首次/重复摄取、查询、停服失败保留活动版本、恢复后增量摄取均通过；真实配置/旧知识库不变。全量测试 `2381 passed`、正式回归 `1710 passed`、wheel/sdist 构建及分发包检查通过，`pip check` 无破损依赖。供用户转移到 Linux 的本地验收压缩包位于 `dist/naiyue-rag-local-embedding-acceptance-20261027.tar.gz`（SHA-256 `3839834eb955831f4ffa9494ab747d112a711fc8710681921babe09cb84baf8b`），已在隔离目录解包核对审计入口与配置模板；该文件未纳入 Git。Linux 无 GPU 32 核/64 GB 开发机由用户执行验收并回传脱敏汇总；尚无该机器的真实资料、吞吐或内存证据。本片未提交/push或发布。以下 Spec0057 的发布候选记录保持独立。

2026-10-27：Spec0057本地验收完成。README重写为136行项目介绍；标签发布/OIDC/同一制品三平台验收/公开摘要和pip验证已接线，工作流actionlint与Twine严格检查通过，完整2375 passed in456.92s，发布专项27通过。新候选在/tmp/nyr-tag-release-dist，已从新建纯运行环境验证真实nyr原生闭环；源版本保持0.1.0.dev0。待用户一次性配置PyPI pending publisher（tlzmw001/naiyue-rag、publish-pypi.yml、pypi）和GitHub环境，确定正式版本与许可证，再确认并执行真实提交/标签/发布；本轮未写外部账户、未提交/push或发布。

2026-10-26最新任务：用户要求README重写为项目介绍，并用标签触发PyPI发布，见Spec0057。README已精简为用途/能力/安装/配置/命令/边界/文档入口；发布工作流按版本和许可证门禁→单次构建→同一制品三平台验收→父工作流独立OIDC发布→PyPI摘要/公共安装验证接线。当前源码仍0.1.0.dev0，未选择许可证、未设置外部账户/环境、未提交或push/打标签。此前2352/1681及制品摘要为Spec0056历史候选证据，新README会改变发行包摘要；本轮验收另记录。

2026-10-26当前：用户已授权首版5片实施。0052统一配置全量2280通过，0053模型注册表/运行时全量2311通过；0054本机HTTP与0055 nyr/chat已接线并通过相关测试，0056 wheel/sdist构建与干净环境安装成功，macOS26.4 arm64/Python3.12.14安装入口原生Chroma/BM25/SQLite闭环通过（2文档、revision1、2条证据、3次合成本机模型请求、真实厂商0/权重下载0）。最终生产源码完整2352 passed in479.72s，独立无私有数据源码副本1681 passed in422.97s；之后新增归档工具回归单项，发行合同5 passed补验通过，compileall/pip check/diff检查通过；三平台CI已编写未push执行，不声称Linux/Windows已通过。Windows目录同步差异由用户明确接受，文件fsync/SQLite/审计保持。尚未提交/push/PyPI发布，真实.env/配置/知识库不变；下列设计阶段状态为历史记录，以此条为准。

## 当前摘要

- 2026-10-26用户确认先做能用的首版本机服务，不考虑其他机器连接。已记录[Spec0051](specs/0051-first-release-local-service-plan.md)设计草案与5片建议：统一配置/目录→模型表/凭据→本机服务→nyr/chat→打包/三平台。产品约束沿本轮确认：全部正式功能依赖默认安装、权重另行准备，macOS仅arm64；config.yaml集中运行配置、models.json可直接Key或环境变量；默认Path.home()/.naiyue-rag，根目录与单路径覆盖；chat自动起服务，一个终端可用，退出只清理本次实例。尚无产品源码/真实配置/依赖修改、服务启动或发布；PyPI发行文件只读预检不当三平台通过。当前唯一下一步为按0051细化第一片实施Spec，不重问已定产品方向；发布身份/许可证和最终上传需另行确认。

- 2026-10-26用户已授权提交/push。提交前安全/架构复核完成；补修重复摄取与未命中移除错误消耗全快照作业数量限额，先2项红灯、相关131 passed in36.68s，复审关闭。修复后最终完整2235 passed in437.84s（0:07:17），compileall/pip check/diff检查通过。三项优化的7片全部实现/接线/本地验收；新任务中文v2/旧包v1、变化文档编码、完整V2快照与本次账务分离、移除零编码及原生增量/全量对照保持。提交范围为62个已核对源码/测试/Spec/文档文件，不含真实配置、依赖或用户数据；分支main、目标origin/main，仓库未设GitHub Actions工作流，提交与远端结果以Git为准。6.5是用户亲自在IDE走正常查询及预算异常的学习练习，不是本轮提交门禁；本人调试证据仍待，不自动扩Agent/MCP。以下为此前推进记录，以首条为当前状态。

- 2026-10-26连续推进：第3片全量2187 passed in435.13s；第4片全量2196 passed in408.25s；第5片全量2220 passed in435.89s，均已通过。第6片实际增量摄取已接线，7项新测试先红后绿、相关171及原生17项回归通过，当前全量进行中。第7片剩移除保留集复用与最终增量/全量对照。用户已授权继续至全部完成，D1/D2/D3无需重问。

- 2026-10-26用户授权继续至全部7片完成，仅实际出现新决策时停下。当前第3片中文v2已接入：9项预期红灯后相关145 passed in12.88s，全量进行中；D1/D2/D3沿原确认，不再停在仅讲解下一片。未改真实配置/依赖或用户知识库。

- 2026-10-26第2片Spec0045已实现/接线/本地验收：旧包缺策略字段固定解释v1，v1保存仍为原两字段，Chunker按实际策略profile执行，复用门禁核实际参数及严格类型；冻结旧Bundle的JSON/manifest/bundle_id保持，新进程真实Chroma/BM25→文档管理/空范围查询准备通过，模型调用0。定向297 passed in29.02s；扩展消费者后策略17 passed in1.67s；最终完整2178 passed in444.57s，语法/依赖/工作区与暂存区diff检查退出0。第1片上轮2161全量已补记，当前最新证据为2178。本轮不实现第3片，只讲其v2中文标点/新任务默认/固定对照计划；当前切分保持v1，真实配置/依赖/已有用户知识库未改，无提交/push。唯一下一步为Spec0046的TDD实施，不重问D2。

- 2026-10-26用户要求继续第2片，完成后说明第3片做法。本轮已复现11项策略测试红灯并实现严格策略读写、v1规则/profile集中定义、旧包固定策略重放及实际profile复用门禁；297项相关回归通过，补真实双索引消费后17项策略测试通过，当前完整回归进行中。第3片仅讲解不实现；未改真实配置/既有索引，未发真实模型请求。第1片上轮2161全量结果已补记Spec0044，不能当作本轮全量。

- 2026-10-26用户明确“同意”，确认Spec0048的D3：完整编码快照与本次执行报告分别保存，新增资料包格式，新程序读新旧包、旧程序不能读新格式。D1/D2/D3均已确认，从Spec0044开始按序TDD实施；每片收尾报告验证结果及下一片做法，不再重复询问开始授权。真实配置、发布/push/旧资产删除不在授权内。

- 2026-10-26用户明确“没问题”，确认Spec0046的D2：中文句号/逗号参与正文递归切分，分隔符保留在前块；该保留方式也作用于英文分隔符/换行；新任务默认v2，旧包仍按保存的v1读取，既有知识库不自动重建。D1/D2均无需重问，Spec与索引/待办/计划已同步；源码/测试/真实配置/索引未改。当前唯一下一步为讨论Spec0048的D3：完整编码快照与本次执行报告分别持有数据，讨论后按已授权顺序逐片实施。

- 2026-10-26用户在具体例子讲解后明确“我觉得你的方案没问题”，确认Spec0044的D1：query_sha256标记strip后实际查询，raw_query_sha256核验原始输入，原始全文仅内存上下文保留，最终证据schema2。Spec与索引/待办/计划已同步，源码/测试/真实配置/索引仍未改；不把设计批准写成功能完成。按用户先讨论再逐片实施的节奏，当前唯一下一步为Spec0046的D2：标点保留在前块及新建任务默认v2，随后讨论D3；D1无需重问。

- 2026-10-26用户要求先依次编写已登记优化的7个分片Spec，讨论实际决策后逐片实现，每片收尾说明下一片。已新增Spec0044–0050设计稿及索引：查询清理1片、切分策略/中文标点2片、文档复用/快照账务/增量摄取/移除验收4片。D1双hash与最终schema2先讨论，D2标点归属/新任务默认、D3独立快照/V2存储随后；未改源码/测试/真实配置/索引，未开始实施。只读Splitter合成探针对True/end各验证source_equal/lossless_concat=True，不是检索质量验收。本人6.5练习仍待；当前唯一下一步为讨论Spec0044的D1，不自动扩Agent/MCP。

- 2026-10-26阶段B已提供6.5（Lesson42）：正常RetrievalPipeline全链、测试89行准备/91行正式调用、并行工作线程断点、数据产生时机及既有异常迁移练习。助手定向2 passed in2.86s，编码/Chroma/评分为既有替身，真实模型0。六章34节机制与路线已覆盖，但本人练习未执行/独立调试未评估，阶段B不自动记完成。仅学习文档修改；唯一下一步：用户提交练习三项观察或具体卡住位置，不自动进入Agent/MCP。

- 2026-10-26阶段B已讲解6.4（Lesson41）：计时范围/并行重叠、started/HTTP尝试/响应观察、任务状态与用量独立、费用未知及当前主链报告未自动JSONL落盘。定向8 passed in0.78s＋3 passed in0.81s；四态生产QueryEncoder探针验证已知0/缺失/未观察调用/Sparse失败保留7token，均替身或SDK MockTransport，真实模型0。仅学习文档修改，讲解33/34节，余6.5；用户独立调试待评估。唯一下一步：6.5从Debug Test走完整分支并独立定位一次问题。

- 2026-10-26阶段B已讲解6.3（Lesson40）：首次丢失位置、质量遗漏与执行异常、单变量/最小假设。5项确定性测试5 passed in5.11s；同一3条ranked预算1时全context_budget排除、只改至174后3条恢复，版本/输入保持、新增编码0，真实模型0。仅学习文档修改，讲解32/34节，余2节；用户独立诊断/调试待评估。唯一下一步：6.4追踪、延迟和用量的证据边界。

- 2026-10-26阶段B已讲解6.2（Lesson39）：文档/片段/业务证据单位、Recall@k/重复与空gold、source+anchor唯一定位、同池与跨分块对照。8项计分/标签测试8 passed in0.13s；生产计分函数课堂排序探针验证1/3、1、重复不加分、空gold为null，无检索/模型调用。仅学习文档修改，讲解31/34节，余第6章3节；用户理解/本人调试待反馈。唯一下一步：6.3失败归因与单变量实验。

- 2026-10-26阶段B已讲解6.1（Lesson38）：三类质量/解析前提、历史证据适用性、候选/重排/打包分层与来源合同边界。5项确定性测试5 passed in5.07s；编码/Chroma/评分为既有替身，真实模型0，未重跑真实服务或业务评测。仅学习文档修改，讲解30/34节，余第6章4节；用户理解/本人调试待反馈。唯一下一步：6.2标注单位、Recall@k与固定样本对照。

- 2026-10-25阶段B已讲解5.8（Lesson37），第5章收束：搜索/片段/实际行号/已有关系四种动作、固定版本与范围、上层Agent补查边界。23项Reader定向测试23 passed in20.96s，含四态原生Hybrid→新进程Reader、源目录离线与存储不变；HTTP为MockTransport，真实模型0。仅学习文档修改，讲解29/34节，余第6章5节；用户理解/本人调试待反馈。唯一下一步：6.1检索质量、回答质量与工程质量。

- 2026-10-25阶段B已讲解5.7（Lesson36）：重排ID→固定原文/真实定位、完整Chunk打包/引用局部编号、字符与JSON字节双预算。12项定向测试12 passed in13.34s；合成探针70/52/48字符、预算48仅保留rank3/E1，预算1明确no_evidence_fits。探针临时路径先被符号链接规则拒绝，resolve后通过，未改校验。原生CLI证据接线、模型HTTP为MockTransport；真实模型0。仅学习文档修改，讲解28/34节、余6节；用户理解/本人调试待反馈。唯一下一步：5.8跨文档补读与再次检索边界。

- 2026-10-25阶段B已讲解5.6（Lesson35）：固定候选/完整ID评分、LLM单请求与Cross query-passage联合输入、预算不截断/失败不降级。22项定向测试22 passed in15.26s，含真实SDK模拟HTTP及CLI本地适配器接线；Cross模型/tokenizer为替身，未重跑实际CPU权重/真实服务。核当前sentence-transformers6.1源码及官方概念。仅学习文档修改，讲解27/34节、余7节；用户理解/本人调试待反馈。唯一下一步：5.7完整证据、预算和引用。

- 2026-10-25阶段B已讲解5.5（Lesson34）：等权RRF手算/ID合并/来源冲突、一次准备与双路串并行、合法空候选与整次失败区别。Fraction手算B/C/A，16项定向测试16 passed in20.96s，含原生Chroma/BM25串并行相同与Barrier启动证据。仅学习文档修改，真实模型0，未验真实质量/加速比。讲解26/34节、余8节；用户理解/本人调试待反馈。唯一下一步：5.6 LLM与CrossEncoder重排。

- 2026-10-23阶段B已讲解5.4（Lesson33）：候选范围与统计母体、global复用/scope内存重建、局部行映射/模式配置。A/X/B等长原生探针只改统计集合，global B→A、scope A→B；10项定向测试10 passed in14.71s，含三种跨进程双模式、BM25文件字节/mtime保持与坏分数无降级。仅学习文档修改，真实模型0，未验真实质量/性能。讲解25/34节、余9节；用户理解/本人调试待反馈。唯一下一步：5.5双路互补与RRF手算。

- 2026-10-23阶段B已讲解5.3（Lesson32）：片段级TF/DF/IDF、饱和/长度归一化、bm25s0.3.13 Lucene实际公式与Sparse正分召回。三片段原生/手算探针N3/avgdl4、查询分数[.653897,.292041,0]，13项定向测试13 passed in10.39s，含新进程真实BM25双模式与坏得分显式错误；真实模型0，未验业务质量。仅学习文档修改，讲解24/34节、余10节；用户理解/本人调试待反馈。唯一下一步：5.4全库/范围统计及排序影响。

- 2026-10-23阶段B已讲解5.2（Lesson31）：余弦手算/单位化与距离、参考仿射score非置信度、固定向量/范围→原生Chroma→完整Chunk审计。数学探针4向量，22项定向测试22 passed in16.09s，含原生距离0/1/2、范围前置与跨进程禁重编码/重选；真实模型0，未验真实材料质量/大库ANN。仅学习文档修改，讲解23/34节、余11节；用户理解/本人调试待反馈。唯一下一步：5.3 TF/DF/IDF、长度归一化与BM25。

- 2026-10-23阶段B已讲解5.1（Lesson30）：正式字符串入口/纯预检、None与空scope、已选快照范围投影、各层top_k及前置过滤。17项定向测试17 passed in12.40s，含原生跨进程非空/空范围准备与按ID回读；模型为MockTransport，不当真实ANN质量验证。仅学习文档修改，当前讲解22/34节、余12节，用户理解/本人调试待反馈。唯一下一步：5.2余弦相似度、距离与向量召回。

- 2026-10-23阶段B已讲解4.5（Lesson29）：路径身份/SHA与配置复用、合并保留/全量重编码、显式移除/不级联/再次摄取。16项定向测试16 passed in19.60s，含原生跨进程更新/移除与新旧ID消费者；模型为替身，无真实模型/源码/运行配置/原索引修改。第1–4章讲解覆盖21/34节，余2章13节；用户理解/本人调试待反馈。唯一下一步：5.1查询处理、范围与top_k。

- 2026-10-23阶段B已讲解4.4（Lesson28）：三类产物审计后单一SQLite指针切换、version_id/revision、with/yield事务边界、固定PreparedQuery及提交不确定。17项定向测试17 passed in13.46s，含四态原生重启、事件同步进程写锁与编码期间激活不重选。无真实模型/源码/运行配置/原索引修改；不承诺跨库事务或生产并发验收，用户理解/本人调试待反馈。唯一下一步：4.5重复摄取、更新、移除与历史保留（当前地图余14节）。

- 2026-10-23阶段B已讲解4.3（Lesson27）：Sparse→倒排/词表/预存权重、CSC/rows映射、空行/空词表、持久化重核。核bm25s0.3.13源码，3行原生探针N3/avgdl5/3/nnz4、保存重开分数完全一致；13项定向测试13 passed in6.67s，含正常/零/全空/混合四态跨进程。无真实模型/源码/运行配置/原索引修改；用户理解/本人调试待反馈。唯一下一步：4.4同版本激活与固定查询快照（当前地图余15节）。

- 2026-10-23阶段B已讲解4.2（Lesson26）：HNSW近邻图与业务引用图区别、Bundle→原生collection字段映射、float32审计/持久化/回读、cosine距离和范围前置。核本机chromadb1.5.9及原论文/官方说明，10项定向测试10 passed in7.10s（含原生跨进程与距离0/1/2）。模型真实调用0，无源码/运行配置/原索引修改；不宣称大库ANN性能/质量通过，用户理解/本人调试待反馈。唯一下一步：4.3 BM25索引的构建与重载（当前地图余16节）。

- 2026-10-23阶段B已讲解4.1（Lesson25）：来源Markdown/Bundle/Chroma/BM25与活动指针职责、五文件清单与来源重核、保存/重载/损坏不覆盖。临时合成探针3文档/8片段/8对、5文件，来源修改后快照不变、重复保存unchanged；10项定向测试10 passed in1.63s，含SDK MockTransport→真实磁盘→新进程重载。无真实模型/源码/运行配置/原索引修改；用户理解/本人调试待反馈。唯一下一步：4.2 Chroma向量存储与相似度索引（第4章5节，当前地图余17节）。

- 2026-10-23阶段B已讲解3.6（Lesson24），第1–3章共16节讲解覆盖，剩第4–6章18节。已讲字节/词项/token、用量完整性独立于任务成功、请求观察未知、协作截止与独立验收worker监督边界。17项定向测试17 passed in0.91s，含真实阻塞子进程kill/reap（超时分支按就绪事件注入）；无真实模型/源码/运行配置/原索引修改。用户理解/本人独立能力待评估。唯一下一步：4.1原文、资料包与索引的区别（第4章5节）。

- 2026-10-23阶段B已讲解3.5（Lesson23）：整体预检/数量字节计划、按ID及两文本hash配对、暂存与全任务交付边界。3输入替身探针2批/3对，反序恢复；14项定向测试14 passed in1.19s，含真实M1/M2/Sparse/SDK＋MockTransport→72对。真实模型/索引写入0，无源码/运行配置修改；用户理解/本人调试待反馈。唯一下一步：3.6超限、整次失败与真实用量。

- 2026-10-23阶段B已讲解3.4（Lesson22）：三类配置身份/维度、角色差异、QueryPipeline编码前/后校验及保守合同边界。公开配置内存单变量探针证明runtime不改两身份，revision/端点改模型身份，查询前缀/布局改表示身份；10项定向测试10 passed in3.62s（查询执行器/Chroma用替身）。无真实模型/源码/运行配置/原索引修改；用户理解/本人调试待反馈。唯一下一步：3.5成对批处理、ID与hash配对。

- 2026-10-23阶段B已讲解3.3（Lesson21）：实际jieba0.42.1/搜索模式与ASCII词法、TF/长度、查询去重、空词项/资源失败。公开配置临时缓存探针输出8词项/7唯一词、人工智能3个重叠词；8项定向测试8 passed in4.20s，含M1/M2→72Sparse接线。临时路径符号链接被拒后使用真实解析路径成功；无源码/运行配置/模型/索引修改。用户理解/本人调试待反馈。唯一下一步：3.4文档/查询编码与模型一致性。

- 2026-10-23阶段B已讲解3.2（Lesson20）：二维向量/长度/余弦、2048维含义、Dense→Provider/SDK→响应校验，以及响应规范化不做向量单位化。人工数值演示＋7项确定性测试7 passed in0.66s（含真实SDK/MockTransport）；无真实模型/索引/源码配置修改。用户理解及本人调试未评估。查询首尾strip另已记future-work，尚未实现。唯一下一步：3.3分词、词频与稀疏表示。

- 2026-10-23阶段B已讲解3.1（Lesson19）：原文→视图→布局→模型前缀，Dense/Sparse各自输入、来源位置和文本/config指纹。合成TC-01实际空前缀、原文不变；内存单改前缀只改变编码文本hash/representation身份，7项确定性测试7 passed in0.15s，无模型/源码/运行配置修改。用户理解及本人调试未评估。唯一下一步：3.2 Embedding和向量空间（第3章6节）。

- 2026-10-23阶段B已讲解2.6（Lesson18），第2章六节讲解覆盖：原文链接/名称配对出处、缺失/歧义/冲突诊断、保存与同版本Reader消费，不自动扩召回或遍历。5份合成文档实测5条markdown_link＋1条filename_pair；55项定向测试55 passed in2.69s，无模型/源码配置修改。用户理解及本人调试未评估。唯一下一步：3.1原文、检索文本与编码输入（第3章6节）。

- 2026-10-23阶段B已讲解2.5（Lesson17）：文档分类/列名别名、整行与全部字段、业务编号、标题/维度/表头及来源说明上下文、原文与labeled_case视图；17项定向测试17 passed in0.16s，真实合成TC-01原文保留核对True。仅学习记录，无源码配置/模型/索引写入；用户理解/本人调试待反馈。唯一下一步：2.6显式引用、文件名配对与跨文档关系。

- 2026-10-21用户要求将中文“。”“，”独立分隔符记入后续优化，需求/判据已写future-work，尚未实现。阶段B已讲解2.4（Lesson16）：当前结构/业务规则/递归与模型语义边界的区别，对照本机llama-index-core0.14.25源码；仅人工距离分位数演示，无模型或新功能测试/源码配置修改。用户理解与调试待反馈。唯一下一步：2.5用例表格识别与上下文。

- 2026-10-21阶段B已讲解2.3（Lesson15）：实际langchain-text-splitters1.1.3递归/合并窗口、字符上限、overlap非固定保证、正文局部到全局定位；19字符探针size10/overlap3无重叠、overlap5有5字符重叠。3项定向测试3 passed in0.83s，无模型/源码依赖配置修改。用户理解与调试待反馈。唯一下一步：2.4结构规则与语义分块的区别。

- 2026-10-20阶段B已讲解2.2（Lesson14）：markdown-it-py4.2.0语法token/行map→原文字符范围、标题栈、代码/表格保护；真实合成TC-01 [113,198)/第9行及CRLF代码范围核对。结构测试4 passed in0.18s、换行/原子块4 passed in0.13s（独立两组）；无模型/索引写入/源码配置修改。用户理解与调试待反馈。唯一下一步：2.3固定长度、重叠与递归切分。

- 2026-10-20阶段B已讲解2.1（Lesson13）：单文件bytes→UTF-8→Document、双hash、行起点、目录与失败合同；本机合成读取181字节/97字符、原字节回写核对True，Loader模块43 passed in0.14s。仅维护学习文档，无模型/真实资料/.env/配置修改；用户理解待反馈，独立调试未评估。唯一下一步：2.2标题、正文、表格与真实定位。

- 2026-10-20阶段B第1章1.4已讲解（Lesson12）：正常、空范围、上下文全遗漏、关键词召回故障和JSON上限；5项确定性测试5 passed in5.31s，无模型请求/源码配置修改。第1章四节讲解已覆盖，用户理解待反馈、本人调试/独立实现未评估。唯一下一步：2.1 Markdown加载与Document（第2章共6节）。

- 2026-10-20用户确认文档级增量编码仅列后续优化，方案与完成判据已写future-work，尚未实施。阶段B本次讲解1.3查询输入/证据身份/版本/定位（Lesson11），历史合成E3用例原文切片和文件SHA核对均True；本次证据合同定向测试1 passed in1.91s、diff检查通过，无模型调用/实现修改；用户理解待反馈，独立调试未评估。唯一下一步：1.4正常、空态与失败的测试走读。

- 2026-10-19阶段B已讲解1.2“建库与查询两条数据流”（Lesson10），核对摄取/查询/重排实际代码；用户理解待反馈，未执行本人调试或复写。本次仅维护学习文档，未跑功能测试或调用模型。唯一下一步：1.3查询输入与最终证据输出。下列旧进度为历史记录。

- 2026-10-16开始阶段B系统学习：按RAG初学者调整为六章34节，概念/手算先于对应代码；当前1.1讲RAG、检索与推理边界，笔记见Lesson9。用户理解待反馈，独立能力未评估。唯一下一步：1.2建库与查询两条数据流。以下工程验收为历史运行证据，本次课堂未重跑。

- 2026-10-15用户已确认 M6 本轮同时完成 LLM 与本地 CrossEncoder，先 GLM 闭环。Spec0041/0042 已实现固定候选重排、完整证据/引用、双预算、RetrievalPipeline 和独立 CLI；收尾前全量2131 passed in381.24s；之后新增10项已纳入最终95项定向回归，95 passed in33.42s；当前共收集2141项，分别覆盖，不能把两次结果写成单次2141全量运行。
- 真实 GLM 闭环：完全合成5文档/12片段，建库与查询 embedding-3 两请求（572+25 tokens）、glm-5.2 重排一请求（1795 tokens），5证据/717上下文字符，11.54秒；费用未知。随后固定4题同池对照8请求，Q1必要片段 Recall@5=1/3→3/3，Q2/Q3=1/1→1/1，Q4空标签记null/answerability仍unknown；标签助手构造、未用户审阅，不当真实资料质量通过。本轮累计11请求，未超12上限；首轮示例路径错误0请求，修正及失败保留。详见Spec0041/0042及data/research/spec0042-evidence。
- 2026-10-16用户确认单环境方案：hub2.2.0→1.33.0，原有其余136包不变、新增10包；pip check通过，总147包。Chroma锁中该项同步真实wheel hash，其他48项保持；新reranking hash锁与原基础/编码/Chroma锁共146个唯一pin无冲突。真实.env未修改，无提交/push。
- Spec0043固定commit的7文件/492748252字节公开模型已下载并核验（Apache-2.0）。真实CPU加载及四份固定Hybrid缓存→本地排序→证据通过，Python网络尝试0/模型API0，输入预检与实际forward token数一致；跨文档Recall@5为关闭1/3、GLM3/3、本地2/3，另两题1/1、无依据题unknown。app真实本地模型+原生Chroma/BM25链亦通过，Embedding使用同问题已保存真实向量的MockTransport，新增外部模型请求0，最终context与独立CPU重放相同。
- 本片23项定向测试通过，长度上限检查先红后修；两个原生检查失败源于观测hook被框架直接forward绕过，改观测入口后原完整性断言通过，未改排名/标签/正文。旧Chroma消费者6项通过。当前完整全量 **2151 passed in404.22s（0:06:44）**，编译/依赖/diff检查通过。
- 阶段A按M1–M6独立检索/证据核心的本地工程边界完成。阶段A收尾时下一步为阶段B第1章；当前课堂位置见本摘要顶部，不继续扩Agent/MCP。本地仅验证重排，Embedding未部署本地服务，真实材料/容量/生产可靠性另验；本人独立实现/调试证据无新增。


### M5.2–M5.4推进记录（历史）

- 2026-10-15用户要求持续推进到独立RAG核心完成，仅实际未定决策停下讨论。M5.2已按[Spec0036](specs/0036-m5-dense-retrieval.md)实现/接线并本地验收：新增51项，相关149 passed in48.22s，全量1934 passed in263.99s；原生距离/参考分数刻度、范围前置及跨进程完整Chunk回取通过。无模型/真实.env/依赖变化。
- 用户进一步要求BM25以配置同时支持global/scope便于对照，已按[Spec0037](specs/0037-m5-sparse-retrieval.md)落实；新增51项+Dense回归共96 passed in42.57s，本轮全量正在运行，不能提前记全量通过。严格YAML实际到达两种分支；scope只用已存词项内存建模，原生两个模式查询不改写BM25文件。后续不重复询问此选择。
- M5.4[Spec0038](specs/0038-m5-hybrid-search.md)已梳理参考ThreadPoolExecutor/RRF，尚未实现。唯一下一步：M5.3全量与资产检查收尾后，按Spec0038连续TDD实现统一查询/两路/RRF与总追踪；不等待新的“继续”。仍处阶段A，完整课堂暂挂，本人掌握证据无新增。

### M5.1实施摘要（历史）

- 2026-10-15用户在Spec0035设计后要求“继续”，M5.1查询准备已实现并接线：纯QueryProcessor→一次活动快照/显式范围→按已存参数审计→一次现有QueryEncoder→严格PreparedQuery；异常保留已选版本、实际编码用量及安全追踪。ready仅表示准备成功，正式召回尚未实现。
- 新增103 passed in33.30s，本轮全量1883 passed in229.56s（0:03:49）。其中5个原生跨进程场景从构建/激活到新问题准备，再按结果ID回读同版本完整片段/用例；编码时实际激活G2仍固定返回G1。首次93项预期红灯、3项源码错误及修正记录见[Spec0035第12节](specs/0035-m5-query-preparation.md#12-实施与验收2026-10-15)。
- 实施前188资产核对：仅2旧源码追加错误/导出，新增4源码/3测试；旧测试、配置/锁文件保持，137安装包版本不变，源码最大266行。证据data/research/spec0035-evidence/。真实模型POST0、真实.env读改0，无参考执行、删除、提交或push。当前为合成/MockTransport/真实本机索引的工程证据，非真实资料质量或生产验收。
- 当前阶段A先完成M1–M6独立RAG核心，阶段B系统学习，阶段C再扩Agent/MCP/完整评测；完整课堂暂挂，本人独立调试/复写/追问无新增证据。唯一下一步：对照参考DenseRetriever与现有ChromaStore，梳理M5.2正式Dense召回链并制定Spec，明确范围前置、分数刻度、同版本来源绑定。

### M5.1设计摘要（历史）

- 2026-10-15用户确认阶段顺序：A完成独立RAG核心M1–M6（保留基础测试/追踪/小型固定质量样本）→B系统学习→C知识库Agent/MCP/Dashboard/完整评测及其他扩展。已写入project-plan，不改变长期模块覆盖；完整课堂在A暂挂。
- 本轮已完成[参考M5调用链对照](research/m5-query-chain-2026-10-15.md)与[Spec0035](specs/0035-m5-query-preparation.md)提案，未实施。参考main/f658c5a4：工具装配→Processor→并行Dense/Sparse→RRF/降级→后过滤→Reranker→引用响应/追踪，EvalRunner独立消费HybridSearch；实际过滤/空结果/配置与自述有区别，见调研。
- 首片建议纯QueryProcessor预检+QueryPipeline.prepare编排：一次选active/包，按已存参数审计、显式文档范围、三身份/维度核对后一次QueryEncoder；PreparedQuery输出准备状态/版本/ID范围/编码/安全trace，不返回召回。None全库、[]空范围、未知ID明确失败；与旧QueryRequest隔离，旧签名不改。9个源码/测试拟涉及，无新依赖/配置。
- 本轮既有5文件155 passed in24.06s；真实Sparse+模拟Dense探针确认原文/技术值保留、范围2文档/5片段，单字否定可能丢失与旧[]限制已记录。源码/测试/配置未修改，无模型POST/真实.env读改/参考执行/提交/push；1780全量为上一片历史，本轮未重跑。证据data/research/spec0035-evidence/。
- 唯一下一步：确认Spec0035查询准备及显式范围/空态合同后，按该单片TDD实现；Dense、BM25范围统计、RRF与导航后续各写Spec。当前在阶段A，独立走读/调试/实现证据无新增。

### M4.7实施摘要（历史）

- 2026-10-15用户确认再次主动摄取可纳回，随后要求继续，已按[Spec0034](specs/0034-m4-document-removal.md)实现M4.7：remove_document稳定ID/revision→选定存储快照排除→共用完整M2/M3/三件套→原activate→RemovalReceipt；原文件和旧版本保留，不级联用例，关系缺口明确。not_found仍审计/门禁，空库与最后文档有明确状态。
- 本轮切片及相关回归160 passed in40.56s（78新增），全量1780 passed in201.57s。原生正常/零/全空/混合四场景跨进程新旧版本回读与既有消费者通过；再次run新增纳回、用量/并发/提交未知已验。首轮测试批量/限额reader接入误设及修正见Spec第11节，原始失败日志保留。
- 186既有资产核对：仅5源码改动，旧test_ingestion_types追加22用例，新增2测试；旧存储、其他测试/实验/配置/锁文件保持，137安装版本不变、源码最大266行。证据data/research/spec0034-evidence/。无真实模型/真实.env读改/真实资料移除/旧索引删除/提交/push；当前只是本机合成/MockTransport/真实本机索引工程验收。
- 唯一下一步：对照参考QueryProcessor/HybridSearch与现有QueryEncoder、A2和活动版本，先梳理M5查询链并制定M5.1 Spec。完整课堂继续暂挂，本人独立走读/调试/实现能力无新增证据；全量编码成本、真实资料质量/规模及生产并发另验。

### M4.7设计摘要（历史）

- 2026-10-15按用户要求只做M4.7源码对照和[Spec0034](specs/0034-m4-document-removal.md)，未实施。参考main/f658c5a4的delete_document依次清理四存储且容许部分失败；本项目建议复用完整新版本构建/激活，经IngestionPipeline.remove_document稳定ID+revision显式移除，原文件/历史包及索引保留，不级联用例，整次错误保留用量/提交状态。
- 用户已确认语义（2026-10-15）：原文件仍在输入目录时，后续主动run按新增纳回；不新增持续忽略标记/恢复机制。本次答复确认该选择，整体Spec仍待实施确认。Spec同时明确处理身份一致门禁和首版保留集全量编码的成本。
- 本轮现有10文件259 passed in57.80s；内存候选集探针3→2文档/6片段，源文件与旧包保留，关系缺口明确。证据data/research/spec0034-evidence/；未运行参考删除/测试、新移除链或真实模型；1702全量为M4.6历史结果。源码/测试/配置未修改，真实.env未读改，无实际知识库移除、删除、提交或push。
- 唯一下一步：用户确认Spec0034整体实施范围后，按该单一切片TDD实现。完整课堂暂挂，本人独立调试/实现能力无新增证据。

### M4.6实施摘要（历史）

- 2026-10-15用户接受[Spec0033：M4.6摄取/更新](specs/0033-m4-ingestion-and-updates.md)，现已实现/接线/本地验收：正式IngestionPipeline.run→已选基线/源合并→未变复用或全库M2/M3→新三件套→原activate。旧存储、管理接口和格式未改；FileIntegrity纯比较，未另建成功表。未提供的历史文档保留。
- 新增86 passed in 27.13s，已有M4回归264 passed in 40.21s，全量1702 passed in 170.29s。原生四场景跨进程首次/重复与正常更新通过，既有消费者按详情ID回取完整用例；失败报告/并发冲突/提交不确定与控制中断有证据。预检错误码和阶段/激活状态矛盾4项红灯经源代码修正转绿；见Spec第11节和data/research/spec0033-evidence/。
- 实施前237项资产核对：仅2既有源码增加错误/公开导出，新增3源码/4测试；旧测试/存储管理源码/配置/137安装包版本不变，源码最大266行。编译、依赖、diff/新文件白空/链接检查见implementation-verification.json。真实模型POST0，真实.env读改0，无旧索引/其他仓库修改、删除、提交或push。
- 唯一下一步：对照参考DocumentManager.delete_document，先制定M4.7显式文档移除Spec，明确文档身份、revision保护、活动版本范围与历史快照保留，再确认实施范围。完整课堂继续暂挂；本轮职责/分支已说明，独立调试/实现能力无新增证据。变化仍全库编码，真实资料质量/规模、增量编码复用和生产并发/断电未验。

### M4.5实施摘要（历史）

- 2026-10-15用户接受[Spec0032：M4.5只读文档管理](specs/0032-m4-document-management.md)，现已实现/接线/本地验收：DocumentManager.list_documents/get_document_detail→一次IndexCatalog.read→可选revision门禁→同bundle完整核验→三DTO投影/有界JSON。原activate/open_active实现保持，既有构造/存储格式不变。
- 新增84 passed in 14.86s，原M4.4回归89 passed in 20.31s，全量1616 passed in 148.35s。真实三件套准备→独立进程不初始化检索SDK的管理读取→第三进程ID回取完整用例，正常/零/全空/混合均通过；源文件移走仍可读，管理读取无网络/编码/.env读取，存储文件字节/mtime/active不变。版本切换、身份矛盾、必要IO失败、限额、同字节不同路径均有覆盖。
- 证据及测试编写期间两处合同/字段误设说明见Spec第10节与data/research/spec0032-evidence/。3个既有源码变化+1新源码/3新测试，旧测试/配置/137安装版本保持；源码最大266行。模型POST0、真实.env读改0，无旧索引/其他仓库修改、删除、提交或push；旧实验仍有实际消费者。
- 唯一下一步：对照参考FileIntegrity/Pipeline与现有正式入口，先制定M4.6重复摄取与文档更新的Spec：明确源版本判定、重建/激活失败边界及历史L2保留，再确认实施范围。完整课堂继续暂挂，本人独立调试/实现无新增证据。完整资料包读取成本、真实资料质量/规模和生产并发仍未验证。

### M4.4实施摘要（历史）

- 2026-10-15 [Spec0031：M4.4同版本激活](specs/0031-m4-same-version-activation.md)已实施并完成本地验收：DocumentManager.activate→真实资料包/Chroma/BM25审计→SQLite同事务登记版本/切换active；open_active固定一次已提交绑定，保存集合名/k1/b，重启不受新默认配置覆盖。
- 89新增 passed in19.22s；修正后最终全量1532 passed in127.11s；首轮1530 passed in127.77s保留为中间证据。compileall/pip check/diff/链接通过，137安装包名称/版本不变，旧测试未改，源码最大266行。命令/红灯/入口/资产差异见Spec第12节及data/research/spec0031-evidence/implementation-verification.json。
- 正常/零/全空/混合的真实M1/M2/M3+SDK MockTransport/真Sparse/Chroma/BM25跨进程接线通过。L1修订/新增L2保留历史、缺一路保持旧版本、并发busy/陈旧冲突、SQL失败/提交不确定/读取IO/双清理故障有证据。未测试真实资料质量、大库性能、断电或生产并发；M5/文档级管理仍未完成。
- 本片仅新增三实现模块、改导出/错误码与三新测试及阶段文档。模型POST0、真实.env读改0，无依赖/旧索引/其他仓库修改，无删除/提交/push；旧实验仍有消费者，删除候选0。课堂暂挂，无本人独立调试/实现新证据。
- 唯一下一步：对照参考DocumentManager.list_documents/get_document_detail，先写M4.5基于活动版本的只读文档列表/详情Spec，再按确认范围实施。

### M4.3实施摘要（历史）

- 2026-10-15 [Spec0030的M4.3](specs/0030-m4-bm25s-storage.md)已实施：同包SparseRecord.tokens→BM25Indexer→原生保存→BM25Store.audit，保留全部片段行/ID与空态；无重分词或模型调用。k1/b可配，Lucene/NumPy/float64、禁pickle；NPY加载前有界格式检查，矩阵逐词项/行按源TF/DF核验。
- 新增54 passed in8.71s，全部1443 passed in111.38s；补原生半写门禁前相关回归232 passed in22.91s；compileall/pip check/diff通过，依赖freeze不变。真实M1/M2/M3+SDK MockTransport/真Sparse/BM25S跨进程正常/零/全空/混合保存重开，ID/分数精确一致；旧测试未改，模型/真实.env读改均0，无提交/push。
- 按第三次复用规则共用BundleStore私有KB路径/符号链接校验，仅迁移Chroma路径委托；JSON非规范读取限SDK原生文件，旧默认严格不变。既有Python仅四受控文件变化；旧keyword仍有A2/hybrid/chroma实验消费者，删除候选0。命令/红灯/接线/限制见Spec0030第11节及data/research/spec0030-evidence/implementation-verification.json。
- 功能边界：三类产物可各自持久化重开，尚无跨库active协调、M5召回/范围评分；范围内重算与全库过滤不保证等价。课堂继续暂挂，职责/分支已说明，本人独立能力无新证据。
- 唯一下一步：对照参考DocumentManager/FileIntegrity，先写M4.4同版本激活Spec，明确资料包/Chroma/BM25全部核验后才能切换活动版本。

### M4.3设计摘要（历史）

- 2026-10-15已完成M4.3参考/既有资产/锁定SDK源码核对及[Spec0030](specs/0030-m4-bm25s-storage.md)设计，正式BM25存储与新测试未实施。推荐同包SparseRecord.tokens直接建BM25S、不重新分词；保留合法空词片段/完整ID空间，词表全空显式empty态。k1/b可配置，仍用已定Lucene/NumPy/float64，禁pickle。
- 合成SDK探针：正常/混合空片段/技术词保存重开通过，另进程分数精确相等，手算误差5.55e-17、成功重开文件不变；空查询/全空词表原生调用有错误，需适配层短路。旧keyword回归19 passed in4.13s。1389全量是M4.2上一轮结果，本轮没重跑全量，模型/真实.env读取与修改均0、无依赖或旧索引修改。
- 统计边界：N是片段数，部分空行仍参与N/avgdl。参考自写IDF/TF公式与BM25S不同；旧A2在scope内重算统计量，未来全库分数后过滤不保证等价。M4.3只做全包存储/审计，M5实现范围检索前须明确统计语义。不是两路查询或业务质量已通过。
- 学习：已说明Sparse→统计→矩阵→持久化职责，完整课堂继续暂挂，无本人独立能力新证据。唯一下一步：按Spec0030完成正式BM25S构建/保存/重开TDD与接线，再回归；不提前做active指针/范围查询。

### M4.2实施摘要（历史）

- 2026-10-15 [Spec0029](specs/0029-m4-chroma-index.md)已按同进程/共享.env路线实施：ChromaSettings→BundleStore.load→VectorUpserter→原生Chroma→audit/get_by_ids；保留正式ID/来源/完整用例，失败无部分成功，关闭/发布不确定可见。没有生产存储worker、没有M5相似度召回或active指针。
- 32新增passed in6.33s，全部1389 passed in99.55s；compileall/pip check/diff通过，依赖freeze不变，项目源码最大266行。真实M1/M2/M3+SDK MockTransport/真Sparse→原生写入→另一进程业务只读重开与完整Chunk回读、真实空库均通过；测试只用合成.env，无模型POST或真实.env读取/修改，无提交/push。
- SDK模型Key/Chroma字段可共存；合法值显式参数优先，指定project_root在不同cwd有效；导入非法配置与缺包固定错误码。正常/中途失败/close双失败/坏来源与向量/文件缺失符号链接/发布不确定有覆盖。命令/红灯/接线/限制见Spec0029第11节，证据data/research/spec0029-evidence/implementation-verification.json。
- 旧root Chroma适配仍有实验worker/回归实质消费者，本片删除候选0，清理授权保留。业务只读允许SDK内部维护写；无硬截止/并发/断电/大库/真实资料质量承诺。课堂继续暂挂，已说明职责，无本人独立能力新增证据。
- 唯一下一步：对照参考与现有BM25S资产梳理M4.3并写Spec，明确同包SparseRecord.tokens→BM25S保存/重开及ID/矩阵/配置核验，不重复分词。

### 同进程方案修订前（历史）

- 2026-10-15用户指出.env本来用于配置，要求先验证模型/Chroma共存再判断隔离必要性。[Spec0029第0节](specs/0029-m4-chroma-index.md)已标记原隔离提案待修订，不能直接照旧实施。建议改同进程显式装配、允许共享.env，取消仅为阻止SDK读.env而新增的worker。
- 新合成探针8场景检查通过：5种合法/环境优先级/工作目录场景启动及原生写入回读成功，3种非法SDK字段导入失败符合预期。模型Key/NAIYUE_RAG自定义字段被忽略；合法SDK字段可消费。真实.env读取/修改0、模型0；实际用户文件未验。证据data/research/spec0029-evidence/shared-env-probe.json；本轮没有生产代码、依赖或索引修改，不新增本人掌握证据。
- 唯一下一步：按同进程/共享.env方向统一修订Spec0029的配置来源、初始化/失败分支、影响文件与TDD范围，再进入已定M4.2功能实现；尚未迁移YAML配置或新增.env字段覆盖能力。

### M4.2原设计摘要（以下隔离建议已被上文修订）

- 2026-10-15继续M4.2设计，已形成[Spec0029](specs/0029-m4-chroma-index.md)，待确认后实施；正式Chroma生产代码/新功能测试尚未开始。建议VectorUpserter→ChromaStore沿参考职责，短生命周期本机隔离作业处理SDK初始化；仅构建/审计/按ID回读，不接M5查询。
- 合成.env探针证实Chroma1.5.9导入时会读cwd/.env（有效/未知合成键均7次open，非法值ValidationError）；显式Settings不能撤回读取。count/get重开会改变内部SQLite，因此只承诺业务只读，不承诺文件字节不变。向量原值回读误差约5.96e-8、源字段准确；“变单位向量”假设已证伪并保留诊断，不改生产向量。
- 本轮旧Chroma37 passed in2.08s，M4.1回归91 passed in4.12s；探针最终检查/语法/依赖/diff及链接检查见data/research/spec0029-evidence/。1357全量为上一片历史，本轮未跑全量；新正式写入/监督合同待TDD。真实.env读取/修改0、模型请求0，无依赖或已有索引/其他仓库修改、无删除/提交/push。
- 学习位置仍在M4存储章节规划，Lesson8完整走读按用户安排暂挂；本轮解释SDK环境/业务只读边界，无本人独立调试或实现新证据。
- 唯一下一步：确认Spec0029的本机隔离作业与业务只读合同后，按其M4.2范围连续完成TDD、正式接线和替换消费者清理核验。

### M4.1验收摘要（2026-10-14，历史）

- 2026-10-14用户接受Spec0028，并授权完成替换后清理无消费者旧代码。M4.1已实施：StorageSettings→IndexBundle严格绑定M1/M2/M3→BundleStore五文件资料包/manifest→新进程重载；只读加载不补写、同包unchanged、必要IO失败固定码/发布不确定可见。
- 本片91 passed in4.76s，全量1357 passed in98.29s；compileall/pip check/diff通过。144既有资产仅errors.py追加StorageError，原有内容/旧测试及安装版本保持；新源码最大218行。无模型POST、无真实.env读取或修改、无已有索引/其他仓库修改、无提交/push。
- 真Loader/M2/BatchProcessor/Dense/SDK MockTransport+真Sparse→save/load及单独子进程完整DTO恢复通过；保存后源文件修改不影响旧包。case_fields/实际span/关系/双hash/三身份/usage报告无损；陈旧手写行号只作原文。中间目录权限和短写已确认红灯并分别最小修正，原文绑定不可由重算文件hash绕过。具体命令/限制见[Spec0028第11节](specs/0028-m4-artifact-storage-and-lifecycle.md#11-m41实施与验收2026-10-14)，证据data/research/spec0028-evidence/。
- 清理核对：chroma_store、keyword_index、vector_index、a2_snapshot四相关旧模块均仍有实质消费者，本片未替代其职责，当前删除候选0；后续替换实际消费者后沿已授权范围清理，不为实验保新包装。资料包未激活索引，不当完整M4/M5通过；串行save/全M2复核，真实资料/大库/断电/并发未验。
- 完整课堂继续暂挂；本片职责/分支已简述，本人独立调试/复写/追问无新增证据。唯一下一步：先制定M4.2正式Chroma接入Spec，核实SDK/.env初始化边界与资料包→索引/只读回读合同，再实施下一片。

### Spec0028设计摘要（历史）

- 2026-10-14按用户要求先做M4源码对照与Spec，尚未进入实现。[调研](research/m4-storage-and-lifecycle-2026-10-14.md)核对参考main/f658c5a4011c8b826707a65a3b11ce9301b0626f，远端main同commit、只读工作区干净。已追Pipeline→Chroma→BM25→FileIntegrity及查询回取/管理删除。
- 局部参考方法探针：Pipeline传入的doc_id与存储chunk_id前缀不匹配，合成重复add后BM25 num_docs=1→2，按内容hash移除false；只证明这些方法/参数组合，不当完整参考Pipeline实测。参考跨存储顺序写，单JSON replace不能当共同事务。输出在data/research/m4-storage-review/。
- 本轮旧Chroma回归37 passed in2.41s（含本地真实写入/重复/另进程重载）；M4新测试和全量未运行。此前1266全量/真实embedding-3两POST是上一轮记录。本轮模型0、没有读取真实.env、没有改源码/依赖/既有索引或其他仓库。
- [Spec0028](specs/0028-m4-artifact-storage-and-lifecycle.md)提案：沿参考职责/既定Chroma+BM25S，分M4.1完整资料包→M4.2正式Chroma→M4.3 BM25S→M4.4同版本激活/DocumentManager。建议独立版本完整构建后切换活动指针，旧版本保留；新活动版本仍含历史L2。首片严格限定资料包持久化/重载，不能标已建索引。
- 首片拟8个源码/测试/模板文件、无新依赖/服务/模型调用；结构化来源/表格/关系及M3成对记录无损保存、严格绑定/有界IO/失败不覆盖旧包。SDK导入可能读取cwd/.env的兼容边界在M4.2单独定，首片不导入Chroma。课堂暂挂，本人独立能力无新增证据。
- 唯一下一步：确认上述M4版本路线及Spec0028的M4.1首片范围后，连续完成首片TDD与离线接线。

### Spec0026摘要（历史）

- 2026-10-14用户确认本项目.env已有Key并要求继续，[Spec0026](specs/0026-m3-supervised-service-check.md)已实施并完成本次小样本真实服务验收。父入口先严格配置/固定合成源/总预算预检，再启动隔离worker；BatchProcessor/QueryEncoder实际消费同Provider/Dense/Sparse，Dense前后必要检查点，关闭与最终报告均核验。
- 新增55项离线测试通过（6.31s）；全量首轮1265通过/1失败，原因是根.env.example缺失，恢复空模板后原断言通过，随后全量1266 passed in89.33s。compileall/pip check/diff通过；111既有资产哈希及已安装包版本不变，旧测试断言未改。真实.env只经既有解析器读取、未修改，未提交/push。
- 实际命令/完整证据见Spec0026第9节及data/validation/20261014-spec0026-01/report.json：embedding-3，2文档输入合批1次+问题1次，2个HTTP200，2+1条向量全部2048维，真Sparse与JSON/三类身份核验通过；服务usage文档70+问题21=91tokens，监督耗时1.8621s，正常关闭/exit0/已回收。成本/账单未知，未产生新索引、检索或回答质量结果，本轮无第三次POST。
- 正常/错误协议及必要IO、未知观察、预算/关闭/kill/wait已离线覆盖；真实阻塞子进程按就绪握手注入超时分支后已kill/reap，保留Dense已知用量；这不证明服务端取消/退款，也不是整个生产摄取的绝对硬截止。新源码最大186行，无新依赖，不改核心公开签名。
- 学习：继续按用户安排暂挂Lesson8完整走读。本轮机制/运行结果已说明，没有本人调试、复写或独立掌握证据。唯一下一步：对照参考项目梳理M4存储/索引生命周期与现有Chroma资产，先给出M3成对记录如何持久化/激活/查询消费的Spec，再按确认范围实现。

### Spec0027摘要（历史）

- 2026-10-14用户明确要求根.env加载与模型配置装配，[Spec0027](specs/0027-project-dotenv-credentials.md)已实施：load_embedding_provider(YAML,project_root,key_env)→严格模型配置→命名环境变量优先/指定根.env fallback→显式Provider。无全局环境写入/向上搜索/插值；Key不存YAML/报告，旧加载器行为保持。
- 44新增passed in1.26s，全量1211 passed in82.63s，compileall/pip check/diff通过；旧测试/编码器/安装版本保持，只显式声明已安装的dotenv1.2.4。新增空根.env.example与encoding.example.yaml，Git仍忽略真实.env；根真实.env未创建/读取，无用户Key保存、模型POST或其他仓库修改。
- 正式YAML+临时合成.env→真实SDK MockTransport→真Sparse/Query/JSON/关闭接线通过，另一个兼容本地地址/模型参数传递通过；网络0、真实本地部署/服务权限未验证。配置规则见README顶部，课堂仍暂挂/掌握未评估。
- Spec0026凭证提案已改为父进程显式读本项目.env，worker仅收所选Key；监督worker仍未实现/未验。唯一下一步：回到Spec0026确认受监督验收范围，再实施离线监督；真实阶段需Key配置就绪及原具体边界确认。

### Spec0026摘要（设计历史）

- 2026-10-14 [Spec0026](specs/0026-m3-supervised-service-check.md)已形成受监督验收提案：父进程communicate限时→必要安全JSONL检查点→kill/限时回收，私有Dense边界适配保留Sparse阻塞前的已知请求/usage；不改核心公开签名。预计10源码/测试/样本文件，无新依赖/服务，新runner尚未实施。
- 新服务提案：embedding-3/默认2048维，2合成文档+1问题，合批1次+查询1次，最多2次POST、监督120秒/回收5秒。本轮M1/M2样本准备实得2Chunk/171字节；官网API/模型Markdown已GET核验并缓存，不是Embedding服务结果。旧监督两个Popen替身测试2 passed in0.26s，新worker/硬截止未验。
- 当前进程NAIYUE_RAG_ZHIPU_API_KEY存在性=false，未读.env/旧Key。唯一下一步：确认Spec0026新增执行/实测边界后连续实施离线监督；标准Key就绪后按同一边界验收服务。此前1167全量是上一片证据，本轮未重跑，课堂继续暂挂。

### Spec0025摘要（历史）

- 2026-10-14用户要求先继续开发，Lesson8 BatchProcessor代码课堂暂挂；理解/独立调试状态保持未评估。
- [Spec0025：M3.4查询首片](specs/0025-m3-query-encoding.md)已实施接线：QueryEncoder保留问题原文，复用同配置Dense/Sparse、ID/各自hash配对、稳定去重terms、QueryEncodingResult/EncodingReport；必要失败无部分返回，已知请求/usage保留。66新增passed in5.61s，全量1167 passed in80.88s，compileall/pip check/diff检查通过，原测试/BatchProcessor/依赖保持。
- 真独立YAML→12Mock/72文档成对记录/36模拟HTTP→同客户端一个新问题/1模拟HTTP→5词项/4去重词、查询JSON；三类身份一致、原问题不strip，source_span=null，调用方关闭客户端。网络/真实模型/索引写入均0；7tokens仅合成usage、检索质量未评价、M5消费者未接。
- 唯一下一步：制定M3真实服务验收/硬截止的具体Spec，明确合成样本、模型/目标、凭证注入、请求数和截止；未确认边界前不发服务请求。课堂按用户安排恢复，M4/M5仍待。

### 前片摘要（历史）

- 前片[Spec0021：M3.1](specs/0021-m3-input-and-validation.md)已完成独立配置/输入表示/hash/计划与规范化，当轮56新增/897全量。正式包不再加载旧Snapshot/实验；M2改独立IngestionSettings，旧文件仍直接测试，无产品兼容包装。
- M3.1当时独立YAML→12Mock/72Chunk→72输入/36计划批/72模拟向量，model_requests=0，旧测试assert AST保持；当轮没有依赖/真实配置/其他仓库变化。该片历史命令与限制见Spec，最新执行证据见下面M3.2。
- [Spec0022：M3.2](specs/0022-m3-provider-execution.md)已实施/接线：用户确认后只新增openai2.54.0/jiter0.17.0，135既有版本保持；单批Dense→原生SDK→有界成功/错误响应→严格JSON/向量校验→安全report真实实现。60新增passed in0.39s，全量957 passed in57.82s，compileall/pip check/diff检查通过。初始化资源关闭与意外规范化报告带回归；三个既有源码变更、114既有资产hash不变，旧测试未改。
- 12Mock→72输入/36批→72向量，另1查询向量；37次HTTP均MockTransport，网络/模型0、usage未知37次、客户端关闭。正式批处理/真实服务/硬截止/Sparse/M4未验收，接线不当质量通过。课堂范围和主链已说明，本人完整走读/独立调试/实现未评估。
- [Spec0023：M3.3首片](specs/0023-m3-sparse-encoding.md)已按用户接受方案实施/接线：独立Sparse配置、真实jieba搜索/标识符与数值词法、TF/JSON合同、cache复用/禁止静默重建及稳定query去重；47新增passed in15.43s，全量1004 passed in78.06s，compileall/pip check/diff检查通过。137包不变、121既有资产hash保持，仅两包导出修改；路径IO固定码带回归，原有测试未改。
- 实际独立两YAML→12Mock/72片段（12完整用例）→72真实Sparse记录/3405次词项出现，查询[开关,关闭,0.5,cvr_ltv]，cache复用文件不变，72JSON往返。网络/模型0，无索引/检索质量结果；本片数据流已说明，本人完整代码走读/独立调试/实现未评估。
- [Spec0024](specs/0024-m3-paired-batch-encoding.md)已实施/接线：正式BatchProcessor预检副本→单一分批→Dense登记请求/usage→Sparse→按ID/各自hash配对→完整结果；必要失败停止后批并抛安全报告，无部分返回。97新增passed in4.26s，全量1101 passed in74.91s；compileall/pip check/diff检查通过，旧测试未改、依赖保持，新增4源码/4测试、3既有导出/错误文件变化。
- 独立YAML→12Mock/72片段（12完整用例）→36批真SDK/模拟HTTP+真jieba→72成对记录/JSON往返；provider由调用方关闭，外部网络/真实模型0、索引0。模拟usage72只为报告接线；未评价检索效果。HTTP失败次数/状态保留；未知次数/usage显式null，协作截止非硬中断，报告只覆盖process/仅内存。
- 首次全量漏指定tests，误收集research第三方目录产生96项collection errors；已按README入口重跑项目全量，无修改测试配置或第三方。实际证据data/research/spec0024-evidence/project-tests.txt和wiring-result.json。
- [Lesson8](1.0/lessons/lesson-8.md)已讲调用链含义/装配/执行及成对完整性；正式分支/测试Debug入口已补。本人的自述理解未新增，复述/调试/独立掌握未评估。
- 唯一下一步：从第二批Sparse失败测试走读正式process→报告→EncodingJobError。M3查询成对结果/真实服务/硬截止及M4仍待，不提前接新索引。

## 历史初始化事实（2026-10-09）

- 仓库原为空目录；已本地初始化Git `main`，没有提交或远程。已有离线组件及Embedding接入实验代码，RAG产品功能尚未实现。
- 独立`.venv`使用Python3.12.14；已装固定LC splitter1.1.3、LlamaIndex core0.14.25、pytest9.1.1，freeze共83包。没有复用Agent的环境或凭证。
- 已只读检查 Agent 对 RAG 的库接口、证据与上层业务边界；没有修改其仓库。
- 已对指定参考项目 `main` 的 `f658c5a4011c8b826707a65a3b11ce9301b0626f` 做静态源码追踪，详见 [调研记录](research/modular-rag-mcp-server-2026-10-09.md)。没有运行参考项目 setup、测试或真实服务。
- 已有Markdown组件、模型接口、公共证据及A1文件向量检索实验工具，共251项离线测试。公共证据11源/52单元/12用例、186处来源已核验；A1实际5请求/56向量各2048维及固定合成基线、零网络重放已验证，Q01/Q02跨文档质量不足。LightRAG、混合/关系扩展、生产知识库/服务未实现。此前Embedding短2请求和GLM3请求结果保留。应用构建不适用，compileall只是语法检查。
- 用户补充业务定位：本项目将用其 Markdown 旧用例、需求和方案构建知识库，作为测试 Agent 的证据工具；未来计划 MCP 接入，本项目可另有 LLM 问答层。指定开源项目主要作技术参考，不能照搬其产品范围。
- 用户说“好的那继续吧”确认了查询范围，含补充的知识库/RAG/知识图谱/GraphRAG关键词；已完成 `rndflow only research` 的发现、限额选择、静态深验和[调研报告](../research/naiyue-rag-knowledge-base/report.md)，当前在最终报告审阅点。
- 实际执行GitHub20条/Web13条查询，保留1409条发现记录（含可能误命中）；深验指定Modular、LlamaIndex、RAGFlow、GraphRAG、LightRAG及Gemini/Azure托管API文档。所有分支/commit、来源时间、卡片与证据路径均保存，不把README、源码、测试和服务结果混为一类。
- 推荐小型Python Markdown证据知识库，先明确原文、角色、版本、范围及固定问题，再用最小实验选基础召回；图谱作为后续关系任务对照。此推荐尚未获方向批准，未写功能Spec或产品代码。
- 用户补充：L0为系统宏观描述/数据流/链路，L1为服务或模块功能，L2为每次新增需求；所有L1同一文件夹，所有L2同一文件夹，目录分层不提供文档一一对应关系。表头含概括描述、对应内容行号及上下层引用；部分需求联系多个文档。这些为用户描述，尚未直接检查真实文档。
- 用户偏好按一问一答讨论。真实文档在另一台机器，后续提供提示词或代码由用户在那台机器的AI执行验证；本机不具备材料访问事实，远端输出与本机观察分开登记。当前先确认表头引用格式，不生成猜测格式的解析器或自动建图。
- 已直接查看用户提供的三张照片：可见Markdown相对文件链接、链接旁的章节与正文行范围；L1表头有上级文档和章节索引；L2表头含前置依赖并能链接多个L1；L0正文小节链接详细L1。L1根目录内还有服务/功能子目录。只保存结构观察，未抄录业务正文或原始照片到Git；未读远端原文件、验证链接或行范围。
- 用户确认更新方式：新增L2后会更新相关L1，必要时更新L0。L1是模块功能导航，保存功能简要说明和L2引用；理解需求仍须结合相关层级的内容，不能假定L1已包含完整细节或单看一个L2足够。检索实验需核对多文档证据是否找齐。多份L2的增量/替代关系尚未确认。
- 用户进一步说明L2由需求文档整理，对本次需求的功能描述通常相对完整，包含改动、实现与边界条件；可作为本次需求主体，再结合相关层级背景。未将此描述升级为每份文件已验证完整、全模块现行规则或自动替代其他L2。
- 用户明确产品使用场景：长期摄取整个知识库并建立关联；模型通常能读本次新需求及新L2，调用RAG查相关历史需求/旧用例，取得片段作为参考后自行推理写新用例。也存在仅有任务描述的入口。RAG是未来MCP工具的核心，检索与用例生成职责分开。
- 历史L2和用例是需保留的参考材料，不能把同一文件更新策略误当全库仅最新需求可见。若本次L2已入索引，历史参考检索需区分/排除本次文档自命中，具体契约仍待Spec；首个实验从小样本比较方法，整体目标仍是全库。
- 用户确认历史需求与用例是独立文档，放在L2文件夹，可按名称对应，如`L2_A.md`与`L2_A_测试用例.md`。新增服务也可能只有L1，直接以L1生成用例，名称仍能对应。因此用例来源可以是L1或L2，层级/角色/关联需分开表达。此为用户描述，未验证远端文件命名一致性、L1来源用例路径、重名或缺失；关系提取与检索补充机制尚未实现。
- 用户确认当前讨论的历史需求/用例保留当时内容：新需求只改变部分原功能时，需参考历史功能及用例考虑剩余部分的回归。用户本轮称“原来的M1”，按当前问答上下文记录为历史材料保留，未将其推断为全部L1不再更新。实验需包含部分变更和回归参考证据；历史命中不等于现行有效，改动影响判断及新用例生成在上层，RAG提供可追溯证据。
- 用户确认L2具有L1引用，但具体修改了哪些历史行为需读内容理解，不能从引用直接得出变更/替代关系。共享模块的历史材料仍须判断内容相关性。已准备[远端小样本只读核验提示词](research/remote-markdown-sample-inspection.md)，用户已提供两张远端AI报告截图；本机查看了报告，未直接检查远端原文或执行命令。报告仍有未深读候选，不作为完整人工标注或检索质量结果。
- 用户认可本轮讨论的历史计算规则及对应旧用例一定程度上需要参考。仅记录这个相关性确认，不推断全部推荐、业务预期、行范围或学习理解已通过。报告建议“回归以当前L1为准”未获采纳为项目规则，L1导航仍须结合L2详细证据。
- 用户报告部分表头行号与实际行号不符。设计明确：实际源文件行号/标题路径及源版本是证据定位依据；手写行范围只是导航提示，偏差或无法确认需可见。解析/清洗须保留原文位置映射，不自动修源文档。本机尚未复现具体偏差，也未实现解析器。
- 用户确认用例正文为“测试维度小标题→表格→一行一个用例”，每条含用例标题、前置条件、步骤、预期等。候选切分应保持用例完整并携带维度/列名及各自出处，尚未定输出契约或实现；真实单元格换行、转义竖线、列名、特殊表格格式仍未查看。
- 已查看用户补充的用例源码照片：维度标题后有来源/覆盖范围说明，表格显示九个列名；用例源码长行含`<br>`、行内代码和公式，编辑器视觉折行仍属于同一物理行。后续用例可引用前面用例的部分前置配置，因此行完整不等于语义自足。记录通用结构，未复制真实业务正文；右侧裁切，未直接获得原始文本或验证全库特殊语法。无需重复索要整份文档，首个切片可用依此结构编写的明确合成样本验证机制，真实文件适配仍待远端验证。

## 初始化与调研阶段检查（历史记录，后续结果见下文）

- `.venv/bin/python --version` → `Python 3.12.14`。
- `git check-ignore .venv/bin/python` → `.venv/bin/python`，说明独立环境未纳入 Git。
- `git diff --check` → 退出码 0、无输出；11 个 Markdown 文件的本地链接检查 → `broken_local_links=0`。
- 构建命令、功能测试命令：尚无源码和构建/测试入口，当前不适用；上述检查不代表 RAG 功能通过。
- 初始计划JSON检查通过；补充关键词后本轮实际覆盖为GitHub20/Web13。
- `.venv/bin/python /Users/zmw/.agents/skills/prior-art-scout/scripts/validate_workspace.py research/naiyue-rag-knowledge-base` → `OK: deep-analysis selection within limit (github=5, web=2)`。
- 现有系统Python/jsonschema验证查询计划、1409候选、1409卡片、选择集、13 Web captures → PASS；7深验候选的58个证据路径、18个Markdown的34个本地链接、5个源码commit快照核对 → PASS，详见[validation.json](../research/naiyue-rag-knowledge-base/validation.json)。它只用于产物校验，不是项目运行环境。
- 本机研发的模型/Embedding/Rerank和真实服务调用数为0；未安装第三方依赖、运行setup/Docker或第三方测试，没有业务质量/费用/性能结果。远端AI报告的服务调用、token及费用未提供，标为未知，不计入本机零调用结论。

## 理解证据

本轮正在建立 RAG 主流程心智模型。助手已准备例子；尚未收集用户复述、练习或独立实现证据，不标为“引导后理解/独立实现/可应对追问”。

用户表示尚不明白“需要证明的三件事”；本次解释其为项目验收（内容与定位、范围与版本、固定问题的证据检索），由助手实现验证与报告，用户确认业务语义/样本标注。不将本次解释登记为理解通过。

## 决策与唯一下一步

用户明确纠正推进顺序：原本应讨论技术选型，材料结构确认不能直接转成切片/开发安排。已撤回上一版“下一步写解析Spec”的安排，当前仍在选型讨论，尚无功能Spec或产品代码。

用户进一步要求指定Modular项目持续作为主要工程参考，先比较文档拆分、解析组件与自有框架逻辑的取舍。本轮复核固定commit的流水线→DocumentChunker→SplitterFactory→LangChain RecursiveCharacterTextSplitter，以及MarkItDown转换，补充[源码笔记](../research/naiyue-rag-knowledge-base/deep/modular-rag.md)。它采用组件复用＋自有适配，所读入口尚未证明用例行不可拆及原始Markdown行号契约；复杂度不自动作为本项目业务质量证明。LlamaIndex标题节点路径仍为候选。仅静态核验与官方文档读取，未安装/运行参考代码或做产品开发。

用户继续纠正：只比较LangChain/LlamaIndex摄取组件不够全面，整体方案需找齐跨历史需求、多层说明及旧用例的证据。已在[调研报告](../research/naiyue-rag-knowledge-base/report.md)补充Modular基础检索/已有关系、LightRAG、Microsoft GraphRAG、RAGFlow的真实机制与边界，复核了图查询相关源码与官方文档。用户认可分析不等于选定路线；不能要求凭一句抽象“复用组件”批准整体方案。

用户提出实验代码经GitHub在文档机器运行，与按照片在本机构造Mock两种协作方式。用户已认可先Mock再真实材料的协作建议，并授权根据现有图片生成Mock文档；未授权编写实验实现、安装/模型调用、创建远端仓库或push。Mock与真实结果分开，照片缺失内容不补造为原文；远端兼容性及模型预算仍待检查。

已生成[Mock v1](../examples/mock-v1/README.md)，包含12份完全合成Markdown、manifest和4个讨论任务。图像只作结构参照，业务名称、公式、日期和数值均重构；没有复制真实业务正文进Git。资料覆盖多层/多模块引用、用例配对、L1来源用例、缺少用例、字段命名的间接关联、局部规则变更、长行/<br>/转义竖线、跨用例部分前置引用、故意失准的表头行号和干扰材料。仅knowledge目录可作为后续摄取输入，tasks/manifest/README需排除。

本轮实际标准库资产检查输出：documents=12、valid_local_links=24、test_case_rows=12、max_row_chars=571；source_spans=11、stale_header_probe=1、naming_pairs=3；合成算例raw=[2,6,8]、historical_gain=[3,9,12]核对通过。11个证据单元为真实源行范围而非已实现chunk；标注来源为助手合成，user_review_status=not_reviewed。构建/功能测试/检索实验未运行，不以这些校验声称解析器或检索通过。

已结合实际Mock原文及固定commit源码完成[Q01路径比较](research/mock-q01-route-comparison.md)：A由片段检索和已有引用/名称关系扩展候选；B由LightRAG实体/关系与片段检索回查原文。所列图关系为待抽取的例子，不是运行结果。补充了原始/校准值误合并、旧断言局部变化、图摄取范围不能仅靠最终排除ID保障等风险。Q01标注仍是助手构造、未获用户审阅；尚无用户复述/练习证据。

用户回复“好的”，确认先并列验证A/B的实验候选范围，已登记[ADR 0001](decisions/0001-retrieval-experiment-scope.md)。不登记为最终技术栈、证据标注或学习掌握通过；实验Spec、安装及服务预算尚未批准。

已补充[Markdown摄取组件比较](research/markdown-component-experiment.md)：参考递归字符切分、LangChain标题分组、LlamaIndex标题节点的实际边界，以及完整用例行与原文映射的适配要求。成功读取此前失败的LC标题切分官方页面，复核LightRAG自定义切分回调/旧预切片接口；发现ainsert注释与无选择器分支的表述不一致，已更正深验笔记中“一律固定F”的过强结论。均为静态证据，没有安装、运行解析器或调用模型。

用户说明目前可提供第三方平台API Key，能调用一些GPT模型；不了解Embedding接口。平台名称、公开文档、具体模型及Embedding能力均未知，不推断聊天接口可用即Embedding可用，也没有索取或使用Key。正在用官方请求/响应形状解释Embedding的职责；示意数字不是服务结果，尚无用户理解检查证据。

用户提供HeiyùCode官网。已通过浏览器读取公开模型广场、Codex及Cherry Studio文档，见[平台核验](research/heiyucode-api-capabilities.md)：当前公开列表20模型未见Embedding；接入示例为Responses，令牌有分组要求。不能由未发现判定平台一定不支持Embedding，GPT调用及LightRAG适配仍未本机验证。没有登录、索取/使用Key或发起模型请求。

用户补充当前电脑可用智谱embedding-3，真实文档电脑不能使用它；本地运行机器只有CPU，具体硬件与不可用原因未核验。按用户方向，第一轮实验安排在当前电脑，用合成Mock；CPU模型部署后置，不作为当前前置门槛。已登记[ADR 0002](decisions/0002-experiment-machine-and-embedding.md)，embedding-3为首轮拟用来源，真实接口/权益、预算与LLM接法仍待验证。

核对了Sentence Transformers官方CPU支持及BGE-small-zh-v1.5官方24M参数资料；仅作为后续可行方向，未安装/下载/测速或选定。明确换Embedding必须重新生成文档向量/独立索引并重跑评测，不能跨模型混用或把Mock质量直接当远端真实质量。智谱模型官方页本轮读取失败，未引用第三方转载的参数限制作为事实。

已完成[Spec 0001离线摄取实验审阅稿](specs/0001-offline-markdown-probe.md)，定义C0递归/C1标题后递归/C2标题节点、512/1024字符预算、12份Mock、60条文档配置结果、精确/歧义/无法定位及结构探针。只观察组件实际行为，不先实现生产用例解析器或要求候选全部结构全绿。直接依赖LC splitter 1.1.3、LlamaIndex core 0.14.25、pytest 9.1.1已核对PyPI版本/Python声明，但未安装验证组合。

审阅稿列出影响11份文件（新增8、更新3）、TDD红灯、正常/空/失败路径、完整输出、计划命令及回滚边界；本轮仅写Spec和维护文档，没有执行其中的安装或测试命令。使用think Skill组织审阅，依据其“Get approval before proceeding”在具体Spec完成后等待实施确认。

用户“执行”已确认Spec及独立环境安装范围。实际完成依赖、先红灯32 errors→最小实现32 passed；两项检查器问题各有红灯回归测试并修源码，最终34 passed。CLI执行60条配置，195片段，404 pass/76 fail；其中5项为固定源手写行号警告，其余为组件结构缺口。详细命令、原始日志、代码hash及最终报告见[Spec实际证据](specs/0001-offline-markdown-probe.md#11-实际实施与验证证据)。

实际观察：512预算拆坏最长571字符用例；1024保住12行但有表头/维度分离；C1标题聚合改空白，45片段无法按完整源子串定位；C2原生章节保住本组12行与上下文、47片段均exact，但最大1339字符且仍整维度多用例共块。不能据此确认最终框架或真实召回质量。12份源hash未变，socket阻断下三组件运行通过，模型调用0。

课堂从map_exact_source讲一个问题：实际TC-02原行映射[1036,1230)、第20行；说明准确位置与完整用例是不同检查。已准备真实代码讲解，用户复述/练习未收集，不登记独立实现或理解通过。

用户本轮明确“先不看代码，我们还在选型”。暂停代码讲解和复述检查；离线组件实验属于选型证据，不意味着下一轮生产解析适配已获批准。

用户追问切分组合与跨文档检索的关系，已说明：切分确定证据单元及其完整性；跨文档检索确定如何找到多份材料中的所需证据。共同片段用于控制对照变量，不是跨文档机制。用户“好的”同意继续讨论检索路径，不记录为技术理解、方案最终确认或开发授权。

用户“是的”确认Q01五类历史参考的业务相关性：原始公式与顺序、一次预测旧用例、历史校准规则及用例、拆分/覆盖/输出头冲突规则及用例、字段命名映射。未升级为逐行完整标注、其他任务标注、最终技术栈或实现授权。

用户进一步确认第一轮在固定返回预算内优先减少关键历史证据遗漏，同时记录无关内容。此确认针对评价优先级，不作为对全部实验分组、模型或实现的批准；内部对照仍建议单路向量→关键词融合→已有关系，以及LightRAG naive/mix。

已成功读取智谱官方Markdown模型说明、文本嵌入OpenAPI和Coding Plan FAQ，见[ADR0002补充核验](decisions/0002-experiment-machine-and-embedding.md#2026-10-09官方接口及套餐核验)。确认文档中的独立Embedding接口及标准API/编程套餐额度边界；模型页8K概览与3072-token接口细节有差异，未做服务验证。调用0，未读取Key、安装SDK或修改真实配置。

用户明确订阅为Coding Plan编程套餐；其标准API余额/资源包/赠金未知，不能再以订阅证明embedding-3可供本项目调用。本轮重新读取官方FAQ与模型Markdown，核对套餐边界及Embedding标价0.5元/百万tokens；没有模型调用或实际账单。

用户“没问题”已接受独立标准Embedding API及首轮最多1元预算。已准备[Spec0002审阅稿](specs/0002-embedding-api-probe.md)：两个请求、三条固定合成短文本、2048维、单次30秒等待与总体120秒截止、不重试、严格响应/用量检查，费用估算与实际账单未知分开。尚未实现工具或调用模型，也未修改真实配置；生成模型预算独立。

用户异步回复“已有标准API Key”；已确认创建状态，未读取Key，余额/模型权限/运行可用性未测。

用户“继续”并提供临时Key已授权按Spec0002执行；没有写真实.env，凭证只在核验进程中传入。先红灯47 errors→最小实现；金额显示保持原断言修源后81 passed；截止回归先红后修，最终82 passed。源码338行/测试337行，无依赖升级。

真实标准Embedding接口2次HTTP200，共3向量各2048维，42+17=59输入tokens，整体674.615ms；Q→联合预测0.7255652011，Q→密钥轮换0.4305253291。按标价估算0.0000295元，provider_billed_cost_cny=null（实际账单未知）。没有重试、生成或图调用；Key/模型短文本运行可用已证明，账户剩余额度及长输入限制未知。详细命令与输出见[Spec0002实际证据](specs/0002-embedding-api-probe.md#10-实际实施与验证2026-10-09)。

理解状态：只报告向量接口和相似度算例，用户当前要求先选型、不读代码；没有收集复述、复写或独立实现证据。本轮未生成虚假课堂完成记录。

用户回复“接受”，已确认[ADR0001共同证据要求](decisions/0001-retrieval-experiment-scope.md#2026-10-09共同证据要求已确认)：普通正文完整说明/段落、完整用例行附维度/列名/来源说明、引用依赖独立定位。此确认只限定返回证据要求，不选择内部索引结构、解析库或授权新实现；无复述/独立实现证据。

本轮只读标准库统计Mock：排除L2_REQ_004_combined_strategy.md后11份候选源文档共9080个Unicode字符，最小393、最大2270（含Markdown语法；不是token或最终返回量）。

用户再次回复“接受”，确认首轮每次最多4000字符的返回证据文本，正文、上下文、定位、引用补充及实际返回的图描述均计入；完整性要求同时生效，不能静默截断。计数展示格式与超限/排序规则仍需实验Spec。已在[ADR0001](decisions/0001-retrieval-experiment-scope.md)记录确认及五组提案：A1向量、A2加BM25/RRF、A3加已有关系，B0 LightRAG naive、B1 mix。五组尚未确认；本轮没有代码改动、模型调用或学习掌握证据。

用户重定向要求参考项目直接拉到用户目录。已从GitHub浅克隆 `/Users/zmw/MODULAR-RAG-MCP-SERVER`，main / f658c5a4011c8b826707a65a3b11ce9301b0626f，`git status --porcelain`为空；README、DEV_SPEC、pyproject、hybrid_search和document_chunker与原调研副本一致。后续优先读该本地目录；没有执行第三方setup/Skill、安装、测试或服务。五组实验提案仍未获用户确认，不能将本轮重定向作为批准。

用户同意继续选型。本轮优先本地核对生成接法：Modular的OpenAILLM.chat经_call_api调用聊天接口；LightRAG固定快照的llm/openai.py:305定义openai_complete_if_cache，:505实际调用chat.completions.create，接受prompt/system_prompt/history并返回正文字符串。此前黑鱼公开资料只确认Responses接入，不能用换base_url证明与该适配器兼容；本轮未刷新平台网页或调用生成模型。五组仍为比较草案，先补齐生成模型接入前提，不记录用户已批准所有参数或实现。

用户改选GLM生成模型，授权复用此前标准API Key；不再询问黑鱼GPT型号。已只读核对智谱官方Chat Completions、兼容说明、GLM-4.7和价格页，以及LightRAG的智谱适配器；后者导入会安装依赖，本轮未执行。具体证据和候选见[ADR0002](decisions/0002-experiment-machine-and-embedding.md#2026-10-09glm生成来源与接入候选)。当前提案为glm-4.7关闭思考、一次短合成文本JSON抽取核验、max_tokens1024、单次30秒/总体120秒、不重试、独立1元预算；具体型号和生成预算待确认。没有模型调用、真实配置改动或新的实现；五组比较仍是草案。

用户指定glm-5.2，已覆盖此前glm-4.7推荐。官方模型说明与定价页本轮HTTP GET成功；输入8/输出28元每百万tokens，关闭思考与JSON object按同日接口契约提议。保留一次请求、max_tokens1024、单次30秒/整体120秒、不重试的范围；独立最多1元预算仍待确认。未发送生成请求、修改配置或新增代码，不把型号选择当成真实权限/抽取质量通过。

上述阶段的下一步曾为确认glm-5.2核验费用上限，已被下方用户新指令覆盖。最终框架和CPU部署模型未定；短文本服务成功不作为知识库召回质量通过。

## 2026-10-09：生成探针实际收尾（当前）

用户要求“不用考虑预算了，把这个实验做完”，覆盖本轮生成探针的费用确认。按Spec0003完成工具，不写.env、不安装新依赖。先确认模块缺失红灯59 errors，最小实现与既有测试144 passed；首次真实调用失败后发现诊断缺口，3条回归预期失败→修正后147 passed；第二次定位到引用改写与object语义不清，提示词回归1 failed→澄清提示词后148 passed。原有82项全部保留通过，没有放宽断言或换模型。

三次独立手动探针每次均1请求，程序无重试：

| 次数 | 结果 | 输入/输出tokens | 总耗时ms | 估算元 |
|---|---|---|---|---|
| 1 | HTTP200、正常结束；invalid_extraction，失败正文未保留，不能确定具体规则 | 292/385 | 3646.580 | 0.013116 |
| 2 | HTTP200；invalid_extraction_relation_quote；模型删换行拼接quote，并把校准关系object写为新需求 | 292/347 | 3504.931 | 0.012052 |
| 3 | HTTP200；结构/原文引用通过，4/4合成关系及关键词覆盖通过 | 337/424 | 5523.972 | 0.014568 |

总计921输入/1156输出=2077 tokens，按配置标价估算0.039736元；实际账单未知。三次glm-5.2、finish_reason=stop、reasoning字符0。第三次6实体/4关系/5关键词；事实标签由助手合成，不是用户人工标注。前两次失败保存于data，没有覆盖为成功。

第二次后的单一修改为澄清提示词：校准类object应为原词“校准”且列为实体，quote逐字保留换行。输入、结构、事实标签、模型及限额不变；一次通过不证明普遍质量改善。可观测性修正新增模型正文和固定失败规则，已检查checkpoint/父进程/序列化/报告；原始错误响应、思考和凭证仍不保存，解码后Key检测有回归测试。

实现入口及实际CLI到HTTP/报告接线见[Spec0003](specs/0003-glm-generation-probe.md)，[第三次报告](../data/experiments/glm-generation-probe/20261009T174048Z-fca28a76/report.md)。本机data受Git忽略，克隆后没有结果。没有运行LightRAG、建图、索引、问答、MCP或用例生成；无真实资料/CPU部署/检索质量结果。保持选型阶段，不安排代码课堂，无用户复述/练习/独立实现证据。

**唯一下一步：回到跨文档检索对照设计，收敛实验分组与共用片段接法，再形成检索实验Spec。** 五组仍为提案，不将本轮探针授权当作全部检索参数已确认，也不继续无明确目的的接口探针。

## 2026-10-09：继续选型，分组建议（当前）

用户“好的继续做”后，已核对现有ADR/Mock/tasks及固定Modular/LightRAG源码，建立[检索分组讨论稿](research/retrieval-experiment-design.md)。推荐A1向量、A2加BM25/RRF、A3加已有关系、B0 naive、B1 mix，分阶段复用共同片段/合规缓存；保留三组缩减方案的解释能力损失。LightRAG共用片段必须在回调后核对实际存储，不能默认无硬切分；aquery_data可避免最终回答生成，但关键词仍可能调用模型。

指标建议优先原文单元Coverage@4000及遗漏清单；Q01必要E01–E08为8个助手标签，用户只确认类别相关性，不作为逐行人工标签。当前L1导航、本次文档排除、Q03检索前范围和Q04无答案诊断均明确。没有运行检索、调用模型、安装/改依赖、产品代码或课堂练习。唯一下一步：用户确认五组对照范围，随后细化具体实验Spec；不要求其再次选择已定模型或费用门槛。

## 2026-10-09：五组范围已确认，公共证据Spec审阅（当前）

用户回复“是的”，确认A1/A2/A3/B0/B1五组分阶段对照，不再重复问分组。已沿已装0.14.25的MarkdownNodeParser、旧source_span/table_cells/load_sources及真实Mock源码准备[Spec0004](specs/0004-common-evidence-corpus.md)。推荐C2作为普通章节起点，补完整用例行/来源/上下文，共用单元及单条4000字符检查；这只是实验适配，最终产品解析尚未选定。

规范明确11源排除本次任务、Q03独立源范围、正文/上下文独立span、标签不进构造、稳定公共ID、JSONL/报告接线、空/超限/不支持/IO路径、TDD和计划命令，预期影响10文件不增服务。本轮只维护文档/读取源码，未安装依赖、实现入口或发起模型调用；不存在新的红/绿/检索成绩和学习掌握证据。唯一下一步：审阅并确认C2加用例/定位适配的公共证据切片，再实施；不重新选择已确认五组或模型/金额门槛。

## 2026-10-09：公共证据单元实际收尾（当前）

用户“是的继续”已授权Spec0004实施。新增evidence_units/corpus_probe及两份测试；复用旧load_sources/source_span/map_exact_source/table_cells/split_candidate C2/new_run_id，无依赖/真实配置变更。43项预期模块缺失红灯→最小实现43 passed；全套191 passed in 0.61s，原148项保持通过，未放宽/skip。

实际历史范围CLI：complete sources=11 units=52 cases=12 blocked=0，40普通正文/12完整用例；52均eligible，最大渲染1104字符。独立核对186处正文/上下文位置及源版本，27份旧Mock/实验/测试/依赖文件hash未变。失准L999-L1005在MOCK-L2-001第10行[251,261)仍为1条warning，不参与原文定位。

实际单文档CLI：complete sources=1 units=10 cases=7 blocked=0，仅MOCK-CASE-001。另以新进程阻断socket再执行完整CLI，network_attempts=0，输出单元与原完整运行一致。原本模型客户端未接入，本轮Embedding/生成请求0，模型tokens/费用不适用。UTC结果目录前缀20261010，执行本地America/Chicago日期仍为10月9日。

TC-02正文第20行/[1036,1230)完整保留194字符；标题第1行、维度第11行、表头第17行、说明第13–15行分别有出处，渲染727字符。没有自动继承TC-01步骤/预期。公式及顺序说明同单元，第19–30行。最长571字符用例完整保留；源标签/tasks不参与构造由离线测试验证。

主报告：[历史范围](../data/experiments/common-evidence-corpus/20261010T021859Z-647de42b/report.md)、[单文档范围](../data/experiments/common-evidence-scoped/20261010T021859Z-4821b020/report.md)。命令及最终语法/依赖/格式验证见[Spec0004实际证据](specs/0004-common-evidence-corpus.md)。单条≤4000尚不代表多条查询总预算已实现。无检索/图/MCP/问答/真实材料或生产质量结果，无代码课堂和本人掌握证据。

**唯一下一步：制定A1向量检索基线Spec，使用本次固定公共证据及已确认embedding-3来源，明确索引输入、查询范围、排序、4000字符组装和逐题评测。** 已确认的五组/片段方案/模型不重复询问。

## 2026-10-09：A1向量基线Spec审阅（当前）

用户“继续”推进A1设计；已读当前代码、公共52单元、任务及Modular固定源码，形成[Spec0005](specs/0005-a1-vector-baseline.md)和[ADR0003](decisions/0003-a1-index-and-evidence-budget.md)。推荐上下文原text＋body向量化（最长755字符/1442字节），文件持久化并重载、原始cosine/top20、范围在排序前过滤、完整证据按排名装入4000，显式replay零网络。现有send_embedding最多2条/200字符，不扩大旧接口；新受限客户端复用数值/usage/错误/重定向检查。资源为16条批次、52文档＋4query最多5请求、30秒单次/180秒总体，无自动重试/新金额门槛。

关键实际发现：Q01现有8必要单元渲染加连接5069字符，计划含检索排名/分数后5357字符；不可截断及保留上下文下最多6/8能放入4000。Q02为3443字符可5/5，Q03为1905可2/2。属于离线格式上限而非模型效果；分开测候选Recall与最终Coverage及预算遗漏，不修改已确认预算或标签。Q04无答案系统判断仍unknown，评价标签不能冒充程序识别。

本轮官方OpenAPI的web读取失败，改标准库HTTP GET成功缓存，确认3072 tokens/64条/2048维；不把应用UTF-8字节保护当tokenizer或无截断证明。没有读取Key、改.env/配置/依赖、建索引或发模型请求；只写规范/决策，不产生新的测试或检索成绩。唯一下一步：审阅Spec0005的文件索引/语义输入/排序与完整预算方案，确认后按TDD实施A1；五组、公共片段和模型不重复确认。

## 2026-10-09：返回上限扩大（当前）

用户“那可以放大字符上限”明确授权扩大；助手据真实长度将首轮A1/A2/A3/B0/B1共同上限设为8000（用户未逐字指定数值）。Q01含排名/分数完整必要证据5357，留2643字符；最长8个单元6192、最长20个13406、全52个27551字符，8000可容纳所需组合且仍限制返回。格式可容纳8/8不等于实际召回或返回8/8，继续记录候选/预算遗漏。

已同步Spec0005参数/计划命令/Coverage@8000、两份ADR、研究设计、Spec目录、README和project-plan。保留旧4000的Spec0004代码/测试/报告/原始语料hash，未重写历史结果。Embedding输入、模型、候选20及最多5次请求提案不变；没有索引/实现/模型调用或配置变更。唯一下一步：按修订后的A1 Spec推进实施审阅，返回上限不再单独确认；用户本轮只改变参数，不将其表述为已经批准全部A1实现。

## 2026-10-09：A1真实基线收尾（当前）

用户“继续”已授权修订Spec0005实施，不再重复询问模型/Key/金额/8000上限。新增4源码/4测试及共享vector_fixtures；新测试57 errors缺模块红灯→57 passed。总体截止回归1 failed复现worker后未阻断查询→修源码，另验证启动扣时及结果写失败无完成标记，最终60新增/251总测试通过。旧191项、31份原始Mock/实验/测试/依赖hash未变；没有依赖/真实.env/其他仓库改动。

真实CLI complete、5 HTTP200请求（文档16/16/16/4、查询4），52文档＋4查询向量均2048维/有限非零范数；usage为2004/2945/2014/360/149，共7472输入/总tokens、completion0，估算0.003736元，实际账单unknown；整体2310.834ms包含本地预检/IO/计算，非服务端纯延迟/规模基准。

| 任务 | 前10召回 | 前20召回 | 最终必要覆盖 | 返回条/字符 | 关键失败 |
|---|---|---|---|---|---|
| Q01 | 2/8 | 4/8 | 2/8 | 13/7690 | E01公式rank19、E03一次预测用例rank14已召回却被预算排除；E05–E08在top20外 |
| Q02 | 0/5 | 1/5 | 0/5 | 15/7809 | E03 rank20被预算排除，其余必要证据未召回 |
| Q03 | 2/2 | 2/2 | 2/2 | 10/6843 | 先过滤仅10单元；虽找齐，rank1是TC-05，所需TC-02/TC-01为2/10，不能称排序质量通过 |
| Q04 | N/A | N/A | N/A | 13/7792 | 无GPU阈值原文依据，系统answerability=unknown，不从标签伪造无答案识别 |

前列含摘要/维度说明/导航，不能把未标注内容全部当无关；标签仍assistant_constructed、not_reviewed，用户只确认Q01类别相关性。没有为改善结果改输入/过滤摘要/标签/模型/预算，A1是保留的失败基线，不以测试或HTTP成功说业务质量通过。

实跑：[report](../data/experiments/a1-vector-baseline/20261010T031953Z-52cfda4e/report.md)、[简短失败分析](../data/experiments/a1-vector-baseline/20261010T031953Z-52cfda4e/failure-analysis.md)；零网络重放：[report](../data/experiments/a1-vector-replay/20261010T032159Z-45d42d2f/report.md)。新进程移除Key并阻断socket，attempts=0/network_attempts=0；除elapsed外排名/返回全相等，评测JSON完全相同。只从完整原live索引目录重放，新重放目录不复制向量、不作为新缓存源。所有单元及上下文来源仍与固定公共语料绑定。

实现/调用/序列化/缓存/评测接线见Spec实际证据，代码≤500行，模型response未原样保存，Key仅进程环境/隐藏输入；本轮GLM调用0，未提交/push。代码课堂仍暂停，无用户复述/练习/独立实现证据。**唯一下一步：据A1失败制定A2 BM25＋RRF对照Spec，在同语料/Embedding输入/查询/范围/8000预算下观察补回与退化，不先调A1或扩展到图/问答。**

## 2026-10-09：A2组件与Spec审阅（当前）

用户“继续”推进A2设计，已沿参考项目main/f658c5a4011c8b826707a65a3b11ce9301b0626f复核SparseEncoder/QueryProcessor→BM25Indexer→SparseRetriever.get_by_ids→HybridSearch/RRFFusion。参考BM25原始RSJ IDF可负；本Spec选BM25S Lucene正IDF，不说同一实现。固定PyPI发布包hash及分词/评分/保存重载API已静态读取，未运行参考项目setup/库代码。

已形成[Spec0006](specs/0006-a2-bm25-rrf.md)：推荐jieba0.42.1＋BM25S0.3.13、保留ASCII标识＋中文搜索分词；范围内建统计、两路前20→等权RRF(k60)→前20、同36字符检索前缀/完整8000预算。复用原56向量，A1/BM25诊断/A2三种逐题结果，保留union/融合/预算遗漏与退化，gold不参与算法。原语料/查询/标签/预算不调优。

jieba只有源码包，旧only-binary安装范围不足；已查看setup及现有setuptools.command.bdist_wheel，具体新增两包/本项目源码wheel构建范围尚需确认。没有安装、改requirements/.env、创建A2模块、跑A2或新模型请求，不产出新红/绿成绩或本人学习掌握记录。原A1能力与结果保留。

本轮实际文档验证：git diff --check退出0；7份本轮文档broken_local_links=0、trailing_whitespace=0、Spec0006存在、A2三模块不存在；pip show报告jieba/bm25s未安装。L1规范存在，L2实现/L3接线未完成。功能测试/应用构建本轮不适用，251项绿灯为A1前轮结果，未重跑，不把文档检查冒充A2验证。

**唯一下一步：确认Spec0006的jieba＋BM25S组件和新增依赖/源码wheel构建范围，然后按TDD完成A2离线对照；不重问五组、模型、Key或返回上限。**

## 2026-10-10：A2实际收尾（当前）

用户“可以”已授权Spec0006及两个固定包/本地jieba wheel构建。构建成功、包hash核对成功，两包导入/pip check通过；原83包版本不变，完整85包锁文件只加jieba0.42.1/BM25S0.3.13。没有改真实.env、其他仓库、模型/查询/语料/标签/预算，没有新模型调用、提交/push或产品服务。

3新源码/3新测试＋vector_index与其测试必要扩展已完成；TDD 5failed/16passed/37模块缺失errors→最小实现6failed/52passed；实际原生indptr=int64及37字符BM25前缀两根因分别修源，通过原对应断言。截止报告回归1failed→报告生成/写入后再次检查截止、不写假complete→1passed。最终43新增/294总项通过，原251保持绿，无conftest/旧共享夹具修改、放宽断言或skip。47份其他源码/测试/Mock/tasks/原公共语料/A1完整缓存和结果hash保持；4预期变更为vector_index、对应测试及两份requirements。

实际验证（退出0）：pytest -q tests→294 passed in8.07s；compileall -q experiments tests→无输出（仅语法）；pip check→No broken requirements found.；git diff --check→无输出。应用构建不适用。准确命令、TDD、接线及产物见[Spec0006第9节](specs/0006-a2-bm25-rrf.md)与data/experiments/a2-probe-evidence。

L1新模块存在；L2真实jieba/BM25S/原生保存加载、RRF、完整预算、错误/报告/评测；L3 main→run→原A1校验→Tokenizer/assemble_keywords→build/write/load→keyword_search→fuse→pack→独立标签evaluate→最后summary。CLI实际阻断计数连接/DNS，直接库未观测时network=null。3个scope键52/10/52，Q03只10；4题原生保存重载分数精确一致。完整固定语义输入、原A1结果/指标校验一致。

移除Key的新进程实际build/replay均status=complete、attempts=0、network_attempts=0、exit0；排名/返回除计时外相等，evaluation文件字节一致。build297.189ms含词典174.938ms/关键词准备43.348ms等本地IO/计算，不是全库基准。模型usage/本轮费用不适用。

| 任务 | A1 Recall20/必要返回 | BM25诊断 Recall20/必要返回 | A2 Recall20/必要返回 | A2条/字符 |
|---|---|---|---|---|
| Q01 | 4/8，2/8 | 6/8，2/8 | 5/8，3/8 | 13/7986 |
| Q02 | 1/5，0/5 | 2/5，1/5 | 1/5，1/5 | 13/7592 |
| Q03 | 2/2，2/2 | 2/2，2/2 | 2/2，2/2 | 10/6843 |
| Q04 | N/A，N/A | N/A，N/A | N/A，N/A | 13/7877 |

Q01新增返回E01公式，E02/E04继续返回；E03/E07虽融合13/20仍预算排除，E05/E06不在两路前20，E08 BM2520→RRF24被融合排出。Q02 E03旧用例dense20/BM2510→RRF12新增返回，E01 BM2514→RRF21损失，E05/E06/E07未入union。Q03TC-02仍2、TC-01变9，首名仍非所需两条；Q04系统unknown。RRF没有保证保留所有关键词命中，跨文档仍未找齐。

[主报告](../data/experiments/a2-bm25-rrf/20261010T054002Z-99569e55/report.md)、[失败分析](../data/experiments/a2-bm25-rrf/20261010T054002Z-99569e55/failure-analysis.md)、[重放](../data/experiments/a2-bm25-replay/20261010T054002Z-26ae446b/report.md)在Git忽略的data，克隆不携带。只记录固定合成集有限收益；标签assistant_constructed/not_reviewed，无真实业务质量/大规模/无答案识别/生产证据，原失败不掩盖。图/关系扩展/重排/答案/MCP未实现。暂停代码课堂，无本人理解/独立实现或面试掌握登记。

**唯一下一步：制定A3已有Markdown引用＋需求/用例名称配对扩展Spec，围绕遗漏的跨文档正文确定扩展、筛选与8000预算对照；不先调A2或直接实现图。**

## 2026-10-10：A3设计审阅（当前）

用户“继续”推进A3设计。已读固定A2失败/候选、Mock原文与现有scan_source/source_span、已装LlamaIndex0.14.25的RecursiveRetriever/AutoMergingRetriever/MarkdownNodeParser；参考Modular main/f658c5a4011c8b826707a65a3b11ce9301b0626f再次核对search→_fuse_results→fusion.fuse，所读链没有业务引用扩展。不把递归retriever自动登记引用/名称/行号或把节点父子合并套到多文档业务关系。

本机只读观察11源：22个单行引用，20指向当前语料，2未索引目标（本次任务）；3个名称配对均已有显式引用，不能独立归因名称收益。初始需求第8行→策略模块第17行→拆分需求实际两跳；用例上层引用策略模块可反查到用例，配对另有原文件名依据，旧预期仍须结合变更。

已形成[Spec0007](specs/0007-a3-explicit-relations.md)：原A2前5片段→最多3非L0种子→查询范围内2跳/最多8关联文档，L0可作证据但为遍历终点、范围外不作桥；每文档cosine/BM25各前4、局部RRF取4→关系路由前20→与A2再RRF/完整8000预算。新增score_all用于取得原全范围BM25分数，再按文档筛选，维持N/df/avgdl。只扩大集合再按同一全局排名可能无变化，推荐分文档配额；因此A3变化含配额/路由融合，不称纯边收益。

原语料、模型、query、标签、缓存及旧结果保持；计划无新依赖/Key/模型请求，JSON关系索引和约8源码/测试文件只是影响范围，不已创建。当前仅文档与静态检查，没有A3工程/质量运行，没有新红绿成绩或本人学习掌握。原294绿灯为A2上一轮实际结果，本轮未重跑；功能测试/应用构建本轮不适用。

实际设计检查：git diff --check退出0、无输出；本轮7份文档本地有效链接检查broken_local_links=0、trailing_whitespace=0，Spec0007存在，relation_index/relation_retrieval/relation_probe均不存在。只证明规范/指导入口，A3实现/接线未完成，未使用文档检查冒充功能通过。

**唯一下一步：审阅并确认Spec0007的“关系定位文档→文档内检索少量片段→与A2融合”方案，随后TDD实施；不重复问五组/模型/Key/预算。**

## 2026-10-10：A3实际收尾，当前配置退化（当前）

用户“是的”确认Spec0007并进入实施。3新模块/3新测试、keyword_index.score_all及原测试扩展完成；约8源码/测试文件，公开旧签名/分数/输出保持。环境85包freeze不变、无安装/升级/真实.env或其他仓库修改。89份旧资产中87份hash不变，2份预期变化为keyword_index及对应测试；Mock/tasks、公共语料、原A1/A2完整缓存/结果保持。

TDD1failed/18passed/37模块缺失errors→索引召回47passed/CLI9passed；损坏引用与多反引号2failed→2passed、bool位置字段误接收2failed→2passed、正文对应字段误当表头1failed→1passed，均修源不改断言。新增43/总337 tests passed in14.79s，原294保持绿；compileall无输出（语法）、pip check No broken requirements found.、git diff --check无输出，均退出0。应用构建不适用。没有skip/放宽、conftest或旧共享helper修改。代码≤500行。

L1：新模块/接口/测试存在；L2真实引用/命名、原文与类型校验、持久化/加载、范围/两跳/L0终点、局部召回/双层RRF/预算/追踪；L3 main→run→原A1/A2严格复算→build/write/load关系→expand→build_route(score_all/原cosine/局部fuse)→combine/pack→所有检索后labels/check_evaluation→报告/结果→最后summary。关系缓存重推导只是验证，失败不自动替换为成功。

实际移除Key的build与replay均complete、attempts=0、network_attempts=0、exit0；结果除timings外相等，评价字节相等；Q03完整A2/A3精确相等。完整命令/断言见[data证据](../data/experiments/a3-probe-evidence/final-live-replay-checks.json)和[Spec0007第10节](specs/0007-a3-explicit-relations.md)。总管线386.114ms含55.631ms原基线复算及加载/校验/IO，不是生产性能/CPU Embedding能力。模型tokens/本轮费用不适用。

原20条有效Markdown引用＋3名称配对形成23边、3诊断（2目标未索引＋旧失准行号1）；3配对本来已有显式链接，不能独立归因。Q01/Q02/Q03/Q04关联7/8/0/7文档，汇总26/29/0/25单元，关系路由前20截掉6/9/0/5。范围外不作中转，L0终点；Q03没有合法补充文档，精确保留原A2。

| 任务 | A2 Recall20/必要返回 | 关系路由 Recall20/必要返回 | A3 Recall20/必要返回 | A3条/字符 |
|---|---|---|---|---|
| Q01 | 5/8，3/8 | 3/8，3/8 | 5/8，2/8 | 15/7935 |
| Q02 | 1/5，1/5 | 1/5，1/5 | 0/5，0/5 | 15/7765 |
| Q03 | 2/2，2/2 | 0/2，0/2（空路由） | 2/2，2/2 | 10/6843 |
| Q04 | N/A，N/A | N/A，N/A | N/A，N/A | 15/7951 |

Q01找到了拆分/异常/命名文档，E06/E07新增返回，但E05关系rank22被截；E08最终17预算排除；原已返回E01公式最终18预算排除、E02旧校准21融合排除、E04旧用例16预算排除。返回集合从E01/E02/E04变为E06/E07。Q02 E05/E07关系22/25被截、E06关系15→最终25被排；原E03最终23丢失。Q03保持，首名排序缺口仍在，Q04unknown。

结论限定：关系可定位一些缺失文档，当前文档配额/局部RRF/等权再融合不适合作为A2替代；不能由单配置排除全部关系/图路线。保留失败、原参数/标签/预算；不调整来提高本次分数。仅合成assistant_constructed/not_reviewed，无真实业务/生产/无答案识别证据。图模型抽取/LightRAG/重排/生成答案/MCP未运行，无提交/push。暂停代码课堂，无本人掌握/独立实现或面试能力登记。

[主报告](../data/experiments/a3-explicit-relations/20261010T071448Z-f02434ac/report.md)、[逐条失败](../data/experiments/a3-explicit-relations/20261010T071448Z-f02434ac/failure-analysis.md)、[重放](../data/experiments/a3-relations-replay/20261010T071448Z-eeebb96b/report.md)在Git忽略的data，克隆不携带。

**唯一下一步：制定B0/B1 LightRAG接线与共享片段Spec，核验固定版本/公共52单元/模型回调/原生来源，以及抽图和查询关键词调用分账；先设计，不自动安装或运行B。** 不重问已确认五组/模型/Key/预算，不继续调A3掩盖负向结果。

## 2026-10-10：LightRAG接线/B0 Spec审阅（当前）

用户“继续”推进B路线设计。读取旧main/453dce83d6d0354a06e46c8d4029a0895c4e054b，_version为1.5.8；PyPI1.5.8返回404，当前发布1.5.7。已下载1.5.7 wheel校验SHA256895b81d94ca447afc6290c0e049d339f6caed46fbf29e4324f6db987046c6fcb，只标准库读源码，不安装/导入。官方tag v1.5.7 commit28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c，3核心文件与wheel逐字匹配；多文件与旧main不同，不混用源码版本事实。

沿1.5.7 actual pipeline追C!自定义chunk/硬切分/skip KG/flush及aquery_data naive路径；naive跳过答案与关键词，mix仍会KEYWORD模型调用。短glm JSON探针非原生EXTRACT/KEYWORD验证。QueryParam无文档scope字段，推荐先按源范围建立历史52与单文档10两个独立workspace。SDK会主动load_dotenv，已读python-dotenv1.2.4禁用flag；Nano0.0.4.3为float32/L2/点积，数据格式和排序差异不能伪装成A1完全相同。

已形成[Spec0008](specs/0008-lightrag-b0-cache-wiring.md)：发布1.5.7＋独立.venv-lightrag；真实SDK ingest11源→公共52、C!跳过KG、缓存Embedding/未知文本即失败、LLM回调报错、native存储/新进程重载→naive结构化出口→原文映射/8000完整证据和固定评测。初步SDK core+固定numpy/tiktoken/pytest/setuptools的pip dry-run解析62安装记录，版本/hash计划在data/research/b-design-20261010；未安装/改原85环境/运行SDK/创建新模块/发模型请求。词表准备限固定o200k资产及hash，查询阶段阻断网络。新runtime/requirements/.gitignore变化约11源码/测试/配置文件尚待批准。

B0首先验证共享/范围/缓存回调与原生接线；B1在通过后另写原生抽取/关键词/合并描述/新实体关系Embedding及usage/截止Spec，既有型号/Key/预算不重问。本轮只有静态/发布包/依赖规划，337项绿灯为上一轮A3结果未重跑，无新业务成绩/本人掌握。

本轮实际设计验证：git diff --check退出0、无输出；7份指导文档broken_local_links=0/trailing_whitespace=0；原experiments源码SHA与A3清单一致，85包pip freeze与A3 before-freeze逐字一致。新runtime及4个B模块均不存在。可复核命令：`.venv/bin/python data/research/b-design-20261010/design-validation.py`，脚本/JSON结果位于Git忽略的data。L1规范存在；L2实现/L3接线尚未完成。功能测试/应用构建本轮不适用，337绿灯为前轮未重跑；本轮资料/依赖解析有网络，新模型请求0，未执行SDK摄取/检索。

**唯一下一步：审阅并确认Spec0008的发布1.5.7、独立runtime和缓存驱动B0接线范围，再TDD实施。** 未获具体新安装方案确认前，不自动安装、修改真实.env或运行B1。

## 2026-10-10：B0实际收尾（当前）

用户“继续”批准Spec0008具体组件/新环境/缓存B0实施。4新模块/4新测试/2固定requirements/.gitignore环境忽略项完成；独立Python3.12/LightRAG1.5.7安装62个固定hash wheel、词表准备成功，未运行第三方setup/源码构建。原17源码SHA/85包freeze与A3一致，原89资产对pre-A3只有当时keyword_index与其测试2个差异；本轮原87其他资产/公共语料/A1/A2/A3结果不变。未改真实.env/其他仓库/旧API，无服务/提交/push。

TDD缺模块6failed/20errors→真实SDK首批2failed/17passed；追到SDK asdict/deepcopy绑定方法owner→闭包转发、venv路径resolve误用基础解释器→保留入口，均原测试回归通过。失败worker trace漏计数1failed→终态报告汇总/无终态unknown；序列化异常遗留子进程1failed→finally kill/reap→6passed。最终31新增/368总测试passed in31.23s，原337通过，无放宽/skip/conftest或旧helper修改。

实际命令全部退出0：pytest -q tests→368 passed in31.23s；compileall -q experiments tests→无输出（仅语法）；两环境pip check→No broken requirements found.；git diff --check→无输出。应用构建不适用。完整命令/TDD/安装/hash/原资产检查在data/research/b-design-20261010/b0-evidence及[Spec0008第10节](specs/0008-lightrag-b0-cache-wiring.md)。

移除Key的实际build/replay均status=complete attempts=0 network_attempts=0 exit0，LLM0；results/evaluation字节相等、native14文件hash保持。摄取/查询/重放阻断网络，软件与词表准备有网络。两scope原11源/52单元与1源/10单元已核对processed/custom_chunking_func/skip_kg/无hard split，实际正文/原生ID/归属/向量一一核验，新进程重载验证；图节点/边和实体关系向量空。52+10缓存文档文本、3+1缓存查询文本，无新模型tokens/费用。float32/L2误差最大1.4901e-8，按原预定容差通过；SDK172源码RECORD/版本检查接线。

L1模块/锁/测试存在；L2真实SDK/缓存/映射/监督/追踪/原生存储与重载；L3 main→run→A1复算→make_payload/run_scope→独立worker initialize/C!闭包/EmbeddingFunc/Nano flush/finalize→新query worker/audit/aquery_data naive/raw→map/pack→所有检索后labels/evaluate→最后summary。错误报告保留终态计数，未终态时unknown；超时/缓存损坏/原文不符/IO失败不假complete。

| 任务 | A1 Recall20/必要返回 | B0 Recall20/必要返回 | B0条/字符 |
|---|---|---|---|
| Q01 | 4/8，2/8 | 4/8，2/8 | 13/7690 |
| Q02 | 1/5，0/5 | 1/5，0/5 | 15/7809 |
| Q03 | 2/2，2/2 | 2/2，2/2 | 10/6843 |
| Q04 | N/A，N/A | N/A，N/A | 13/7792 |

候选/返回单元ID顺序与A1均相同，cosine最大差3.8331e-8，不宣称bit相同。raw20/SDK20（单文档10/10），无SDK token丢失；B0没有质量提升，仍Q01 E01/E03和Q02 E03预算遗漏、其他必要证据未召回、Q03首名缺口、Q04unknown。总2116.797ms含进程启动/校验/IO，不作性能基准。合成assistant_constructed/not_reviewed，无真实业务/生产/更新/本地CPU Embedding/生成/MCP/图有效性结果。代码课堂暂停，无本人掌握或贡献登记。

[主报告](../data/experiments/b0-lightrag-naive/20261010T082212Z-fae04e9e/report.md)、[逐条失败](../data/experiments/b0-lightrag-naive/20261010T082212Z-fae04e9e/failure-analysis.md)、[重放](../data/experiments/b0-lightrag-replay/20261010T082228Z-90499945/report.md)为本机Git忽略的data，克隆不携带。

**唯一下一步：制定B1原生EXTRACT/KEYWORD/描述合并/新增实体关系向量与usage/截止Spec，再审阅实施；不重问既定模型/Key/五组/8000预算。**

## 2026-10-10：B1原生模型回调Spec审阅（当前）

用户“继续”推进B1设计。读取固定SDK1.5.7 pipeline/operate/prompt/utils/llm_roles及zhipu适配源码：JSON原生entities/relationships不同于旧短探针；EXTRACT也负责summary，role wrapper不直接传角色；KEYWORD可真实调用模型，mix新增高低关键词Embedding；实体/关系描述也新增document Embedding。native mix按向量/实体/关系round-robin去重而非本项目RRF，出口无统一cosine。已核验存在容错/吞错回退路径与zhipu导入时安装/3重试，推荐显式标准HTTP/闭包身份/不可清除错误状态，不修改SDK。

[Spec0009](specs/0009-lightrag-b1-model-graph.md)提出原生JSON/gleaning0→小探针CASE-001 TC-01与Q01关键词→成功后完整52/10两个scope图和mix→无Key重放；原公共正文/模型/向量缓存/查询/标签/8000预算保持。native_order排名/score null，不假造cosine；图合并描述只作定位线索，最终返回原文。新辅助向量/初始/摘要/关键词/缓存/HTTP/usage分账；无金额门槛，数量/截止是工程停止条件。约10源码/测试文件的新接法尚待确认，未创建新模块/测试/改requirements/环境/真实.env/旧结果。

本轮官方对话文档列glm-5.2与Bearer/thinking契约；两个标准端点无认证HEAD均401，证明网络到达和认证要求，不证明当前Key权限。只有源码/设计/元数据访问，没有POST、新模型调用、SDK图运行或新质量结果。旧368绿灯是前轮B0结果，本轮未重跑；功能测试/应用构建本轮不适用。代码课堂暂停，无本人理解/实现贡献记录。

实际设计检查：`.venv/bin/python data/research/b1-design-20261010/validate_design.py`和`git diff --check`退出0；7份文档broken links/trailing whitespace均0，设计代码snapshot/原源码/原85包一致，SDK runtime与B0 manifest一致，B1模块/测试不存在。L1规范存在、L2/L3未完成；不把文档/版本检查当功能质量验证。

**唯一下一步：审阅并确认Spec0009原生JSON/关闭gleaning/mix原文证据及新调用控制，然后连续TDD实施小探针→完整B1→重放；不重问既定型号/Key/五组/8000预算。**

## 2026-10-10：B1部分实施，连续三次失败停止（当前）

用户“继续”批准Spec0009并开始TDD。缺模块红灯6failed/30errors→graph_transport/graph_callbacks/graph_worker及4新测试存在，父graph_probe尚未创建。vector_index仅增加graph_mix/native_order score=null、36字符前缀，不改公开签名/旧分支。标准层19 passed in0.02s、缓存层6 passed in0.02s；修了完成任务绕过磁盘cache再校验与原生async parser在success落盘前await，原断言保持。

同一真实SDK＋模拟HTTP集成测试连续三次未通过：payload缺dimensions→明确传入config维度；视觉角色vision非法→实际SDK注册名vlm并已同步Spec；第三次build/query断言通过，replay mode配置graph_run=None触发graph_transport.validate_config的invalid_graph_config。按AGENTS连续三次失败停止源码编辑/新增父入口，第三项未修。当前假设是父入口完整回放参数与内部worker以working_dir/cache_root定位的边界耦合，下一次核对契约后最小修复，不放宽公共缓存校验/skip/断言。

实际失败命令：`.venv/bin/python -m pytest -q tests/test_graph_worker.py::test_actual_sdk_graph_store_scope_and_reloaded_query_with_fake_service`→1 failed in1.09s、exit1；日志data/experiments/b1-probe-evidence/worker-regression-vlm.txt。标准/缓存测试命令见Spec第10节；compileall -q experiments tests退出0无输出，仅语法。全量未重跑且有新红灯，前轮368不能用作本轮通过；应用构建不适用，不提交。

现存62文件snapshot仅vector_index预期变动、其他61保持；两环境freeze不变，requirements/.gitignore/旧源码与测试/Mock不改。3新源码130/183/201行。无安装/真实.env或其他仓库修改、真实模型请求/真实图/质量报告、提交/push。当前Key未注入，未使用已授权真实凭证；模拟响应/向量/usage不是服务证据。L1部分模块/测试存在但父入口缺，L2有实际协议/HTTP/cache/callback/SDK worker，L3 build/query模拟服务段运行、replay仍红，完整接线未完成。代码课堂暂停，无本人理解/贡献登记。

**唯一下一步：核对并最小修复父入口与内部worker的replay配置边界，让原失败集成测试通过，然后继续已授权Spec0009的父入口/真实小探针/完整B1/重放。** 原授权保持，不重问型号/Key/五组/8000预算。

## 2026-10-10：B1实际工程复核与无Key重放收尾（当前）

用户再次“继续”恢复已授权Spec0009。原回放边界红灯复现后共享校验与父/worker分离，公共replay仍要求graph_run，内部query要求既有scope存储并audit；原集成/新回归7passed，不改原断言。父入口与四题评测/report已接线，完整模拟测试通过；请求cache必须有success终态及响应hash一致，原生parser在写success前完成，意外API/角色/失败/inflight不假complete。4新模块/5新测试＋vector_index前缀，共约10源码/测试文件，无新依赖/服务。

真实Key仅关闭回显stdin临时入进程env，不落代码/job/config/log/cache/.env。真实pilot GLM6实体/5关系及关键词协议通过；首CLI live目录20261010T092041Z-aac33128 exit2 native_vector_mismatch，原HTTP110全成功。已完成历史52单元/237实体/305关系与Q01/Q02/Q04，单文10/53/72已实际保存processed。根因audit文本hash只保留任意最后一个真实回包，而同文本在不同批中存在不同向量；41条关系矩阵与另一真实回包精确相同。新增红灯→修源保留所有实际候选/request绑定，原rtol1e-6/atol1e-8不变，不改矩阵/排名/标签。

原失败run与summary/cache/账本保留。明确一次本机工程复核脚本revalidate.py把已持久化索引与成功cache/账本复制到新目录，校验原失败类型/完整终态并保守从原run秒级起点扣3600截止；未重新抽图，仅补Q03关键词/Embedding两个实际请求。完整目录20261010T093445Z-04ab215d status=complete attempts=2，标engineering_revalidation/first_failed_run；原live CLI修复后未再付费从零重复跑，不能说原live退出0。

标准replay命令：`env -u NAIYUE_RAG_ZHIPU_API_KEY .venv/bin/python -m experiments.graph_probe --config data/experiments/b1-probe-evidence/live-config.json --mode replay --graph-run data/experiments/b1-lightrag-mix/20261010T093445Z-04ab215d`→status=complete attempts=0、exit0，输出20261010T093652Z-8142cfdd。results/evaluation字节相等，native/provider文件hash保持，网络阻断、无Key/摄取/补建。完整manifest核源/查询/原向量/原A2/B0/SDK/锁/prompt/adapters/策略与存储。

实际最终验证：pytest -q tests→410 passed in39.95s；compileall -q experiments tests→无输出仅语法；两环境pip check→No broken requirements found.；git diff --check→无输出，均exit0。应用构建不适用，无skip/放宽/旧helper修改。4源码140/185/207/227行；既有62 snapshot仅vector_index预期变化，其余61及两环境freeze保持，原Mock/需求/向量/A1/A2/A3/B0不改。无.env/其他仓库/安装/提交/push。

累计112真实HTTP：initial52/summary1/keyword4=chat57；document embedding51/query embedding4=55，新增输入705含中间/重复请求，不当图节点数。known usage chat104897输入/35760输出/140657总tokens，embedding27725输入/总tokens；failed/inflight/未知usage0，现价/账单未核验，费用unknown。原始向量缓存复用，新辅助向量实际服务生成；最大审计误差1.4901161e-8。同文本跨批差异是观察，不推定原因。

| 任务 | A2 Recall20/必要返回 | B0 Recall20/必要返回 | B1 Recall20/必要返回 | B1条/字符 |
|---|---|---|---|---|
| Q01 | 5/8，3/8 | 4/8，2/8 | 4/8，2/8 | 13/7690 |
| Q02 | 1/5，1/5 | 1/5，0/5 | 0/5，0/5 | 15/7631 |
| Q03 | 2/2，2/2 | 2/2，2/2 | 2/2，2/2 | 10/6843 |
| Q04 | N/A，N/A | N/A，N/A | N/A，N/A | 13/7792 |

naive保持B0候选/返回及分数容差；native mix merged35/38/10/37→20/20/10/20，最终仍8000完整原文/定位/版本，score=null/native_order不当cosine。Q01 E02/E04返回，E01/E03预算排除，E05–E08未入mix前20；Q02原dense20的E03未入mix前20，其他必要证据也未召回。图metadata source登记覆盖Q01 E06/E08及Q02 E01/E05/E06/E07，但最终没出这些必要原文；只说明来源/证据选择差别，不证明关系正确或纯图贡献。B1当前配置无收益/退化，单配置不否定全部图路线。Q04unknown，标签assistant_constructed/not_reviewed，无真实材料/生产/更新/CPU Embedding/MCP/用例生成或答案验证。累计848960.518ms含修复等待/复制/IO，秒级起点，不是性能基准。

L1文件/入口存在；L2实质标准HTTP/native协议/缓存终态/多响应绑定/图与原文审计/监督/固定评测；L3主入口→prepare→pilot→EXTRACT/KEYWORD/Embedding→native C/graph merge/flush→新进程audit/query→map/pack→最后labels/evaluate/summary，标准replay真实走完整hash/原生重载/无网络。原live失败与工程复核区别保留。代码课堂暂停，无本人掌握/贡献记录。

[报告](../data/experiments/b1-lightrag-mix/20261010T093445Z-04ab215d/report.md)、[失败分析](../data/experiments/b1-lightrag-mix/20261010T093445Z-04ab215d/failure-analysis.md)、[重放](../data/experiments/b1-lightrag-mix/20261010T093652Z-8142cfdd/report.md)。完整命令与事实见[Spec0009第11节](specs/0009-lightrag-b1-model-graph.md)，TDD/首次失败/工程复核/replay/final-checks在Git忽略data/experiments/b1-probe-evidence，克隆不携带。

**唯一下一步：汇总五组对照并讨论首期技术路线取舍，明确真实材料/人工标注验证要求；保留本次配置与失败，不直接做MCP或调参掩盖结果。**

## 2026-10-10：首期路线建议（待用户确认）

用户要求建议/看法。本轮重新读取五组实际评价和组件/机器约束，形成[首期建议](research/first-mvp-route-recommendation.md)：A2作优先基线、C2组件＋完整用例/来源适配、确定文档关系单独作导航；当前负向A3路由/B1不默认投入。关系补读组合尚未质量验证，不把A2领先当业务通过。SQLite为未来元数据候选，向量DB/部署Embedding留待规模/真实机证据；MCP后置。建议下一步真实机少量结构/关系/BM25验证包＋用户审核3–5题，不把关键词通过冒充混合通过，不默认转移私有材料。尚未获最终路线/新存储实施确认，未改源码/环境或发模型请求，未新跑功能测试/课堂掌握。

**唯一下一步：确认首期优先方向，再写真实材料最小验证包Spec。** 原五组/模型/预算授权无需重复确认。

## 2026-10-10：现有两个Skill流程补充，原流程对照尚缺

用户确认：第一Skill阅读需求文档、向用户提问并结合回答编写知识库文档；第二Skill先读本次知识库文档和关键上级文档，搜索并阅读相关历史L2及依赖L1，再选择需要精读的内容，依据表头行号读对应正文。这是用户自述，未读取实际Skill/调用记录/远端原文，不作为旧流程效果测量或本人实现证据。

本轮只读核验vector_eval.load_queries、vector_embedding.plan_batches及A2/A3/B1入口：固定query/scope/exclude，没有使用input_document_id执行“先读新L2与上级再检索”；B1原生抽图/关键词不等于逐步需求分析与精读。因此A2推荐缩小为已测配置中的检索底座基线，整体系统路线仍待讨论。已更新[首期建议](research/first-mvp-route-recommendation.md)，保留上层模型多轮决策＋混合搜索/引用导航/实际原文补读作为优先验证候选，非已批准实现。

对照应固定第一Skill输出及必要澄清，先评价第二Skill写用例前的必要证据覆盖，再单独评价用例质量；同语料快照/模型/范围，累计读取/调用和输出预算需明确。表头旧行号只作导航提示，不能替代源版本真实位置。仍保留仅任务描述入口。原五组结果与标签不变，无新模型调用、依赖/环境/源码变动或功能测试；文档检查不能代表业务效果验证。

**唯一下一步：读取用户提供的第二Skill阅读/搜索/精读提示词或路径，定义原流程对照，再讨论下一轮实验Spec；不直接开发MVP、修改旧Skill或Agent仓库。**

## 2026-10-10：Skill截图与效率目标，循环边界待选择

已查看用户提供三张第二Skill截图可见规则：L1表头摘要/章节索引、Read offset/limit按行精读、L2目录模块/服务关键词历史搜索、专门筛L0章节的子Agent读全文后返回章节/行号/理由、主Agent精读与用户review阅读计划。只观察规则片段，未读取完整文件或验证执行；截图内容不是运行该Skill/派生Agent/修改其他仓库的授权。原流程已包含局部委托，不能按完全单Agent描述。

用户明确工具目标是改善模型查找/推理慢、语料增长和上下文不足，要求比较测试Agent持有补查循环与独立知识收集RAG Agent。已更新[路线建议](research/first-mvp-route-recommendation.md)：当前首选独立检索核心＋测试Agent唯一任务决策循环，RAG有界检索/引用/实际位置/证据输出；可选知识收集Agent隔离探索上下文，放核心之外，项目归属/接口待定。MCP/独立部署不决定循环位置；多Agent不自动并行或提速，生成依赖证据时主要是委托关系。

效率实验须同时保留必要证据/用例质量，分开索引成本与查询成本，观察全链路延迟、调用/usage、累计阅读与主上下文峰值；单次预算不足以约束Agent历史增长。当前A2仍只作已测底座基线，未证明提速/真实大库/CPU部署或多Agent收益。此轮仅说明文档更新与一手架构资料阅读，无新模型请求、源码/配置/依赖变化、Agent项目修改或功能测试。think主文件已读取，其引用的通用durable-context规则文件缺失；不假称该文件已使用，按本项目规则继续讨论。

**唯一下一步：由用户选择首期循环边界，再具体讨论有界检索工具的职责及质量/延迟/上下文对照；不据架构提问直接实现或启动多Agent。**

## 2026-10-10：参考模块全覆盖目标与三层设计草案

用户希望在生产建设/面试学习项目中覆盖参考项目模块，询问知识收集Agent方案如何适配。已建立[目标架构与参考模块映射](research/target-architecture-and-module-map.md)，并在project-plan标注最新入口；涵盖参考运行模块与本业务新增的源位置/历史关系/独立上下文/证据交接。PDF/图片作为后续学习扩展，不提前改变Markdown首期业务范围。三层建议仍待确认，未记为架构已定或实现授权。

本轮只读复核长期参考目录HEAD/main/干净工作区；`git ls-remote origin refs/heads/main`返回f658c5a4011c8b826707a65a3b11ce9301b0626f，与本机相同。重读README/DEV_SPEC/pyproject，追run加载/切分/refine/enrich/caption/编码/向量与BM25落盘、MCP search/rerank/response/trace、评测装配。参考refiner会把派生文本作为Chunk.text，本项目建议不可变原文与派生检索文本分开；ResponseBuilder不调用LLM，评测脚本未注入问答生成/reranker，不能照搬README成熟度。新文档记录源码事实/设计建议/未测试边界；不复制第三方代码。

阶段建议P1核心与标签→P2上下文隔离对照→P3重排/生命周期可靠性→P4MCP/管理/运行验证→P5PDF/图片扩展，具体每次小切片/Spec。对照以质量不丢失为前提观察主上下文峰值、累计读取、真实用量与端到端耗时，不保证增加Agent提速。Provider/DB/Agent框架不随参考自动锁定，不创建空工厂/全部厂商适配。

此轮仅本项目设计文档更新，其他仓库只读、无源码/环境/依赖修改、新模型请求、参考服务/测试、Agent启动或发布。现有实验的410绿灯是此前结果，本轮未重跑；文档检查不作功能验收。

**唯一下一步：讨论确认完整模块目标和三层优先方向，再定义上下文隔离最小对照的接口/预算与所需核心缺口，写下一份Spec；不一次生成完整项目。**

## 2026-10-10：知识库Agent命名、四场景与主Agent调用边界

用户指定上层名称为“知识库Agent”，希望它支持用例设计、问题排查、知识问答、自动化用例理解文本用例时的知识支撑；询问与A2兼容性、主Agent意图识别和调用。已更新目标架构/project-plan，并给首期推荐加最新入口；历史交接段落保留原名，避免改写历史。知识库Agent可做有引用的文档解释/比较/查证，主Agent负责用户任务、现场验证、用例/代码生成及最终行动；不是仅返回片段的应用。

只读核验hybrid_probe的search→keyword_search→fuse→pack_evidence及query_hash缓存校验：三层架构可沿用A2每次检索，现入口固定任务/向量缓存，不是可接受新问题的产品工具。多轮子查询/关系补读/重排及新场景不能沿用原四题分数作端到端质量证明。

路由建议仍为草案：主Agent先理解最终任务、检查知识缺口，借明确知识工具说明/schema发出目标与必要上下文；知识库Agent负责内部搜索规划/精读/解释，核心负责确定性检索与证据。四场景可混合，不预建互斥意图分类器或第三个路由Agent。服务入口检查授权交集/参数/预算，独立任务上下文，不透传整个主历史；输出有引用发现、必要原文、未确认点与终态/用量。支持通过证据引用补充查证。最新官方Subagents/Tools只作模式核对，不升级本机框架、实现Agent调用或修改测试Agent仓库。

此轮只有本项目设计文档更新，无源码/配置/依赖/模型调用变化、新Agent或功能测试；之前410绿灯不作为本轮新验证。能力/边界/接口仍需阶段Spec及实际路由/四场景证据验收，没有路由准确率或上下文收益数据。

**唯一下一步：定稿知识任务交接契约和主Agent路由样例，从四场景选一个最小切片写Spec，继续选型/设计，不直接编写实现。**

## 2026-10-10：Self-RAG定向参考，反馈机制待实验

用户要求参考Self-RAG来设计是否检索/补查。已阅读论文HTML v1的机制/训练/推理、官方README/网站；GitHub API核验main commit1fcdc420e48f50a7d7ab1ece5494221b93252e99（2024-03-19），只读缓存short/long_static/utils/requirements/LICENSE及URL/hash到Git忽略data/research/self-rag-20261010。未执行第三方代码、安装训练栈、下载权重、运行训练/模型或复制产品代码。

新增[调研](research/self-rag-2026-10-10.md)，并更新目标架构：原Self-RAG通过训练和reflection token分数/分段解码实现按需检索与生成批判，原Critic主要是训练流程，不自动要求第三个在线Agent。所读static脚本重用给定ctxs，不能当成实时子查询检索循环已验证。GLM＋结构化反馈是思想适配，不能记为原算法复现或继承其基准结果。

当前建议A2检索不变，知识库Agent新增明确需要证据/相关性/主张支持/任务覆盖检查，补查针对缺口；不足时也可补读、澄清、移除无依据主张或返回部分结果。程序约束预算/截止/重复动作并核对Evidence身份/位置，模型语义判断需独立标签验证，优先合入既有分析而非每片段额外评分。没有新模型请求、自检实现、业务收益或本人掌握证据。

**唯一下一步：把证据支持/缺口与下一动作并入知识任务交接契约，再写同A2底座、基础循环与自检循环的最小对照Spec；继续设计，不复现训练或直接开发全部模块。**

## 2026-10-10：总体目标确认，进入建设准备（最新）

用户明确要求记录全部讨论并准备建设：“做一个rag核心的知识库agent，rag要把参考项目做了的都做一下，思想参考self-rag”。新增[ADR0004](decisions/0004-knowledge-agent-goal-and-boundaries.md)正式记录目标/三层职责/四场景/参考模块覆盖/文档历史与位置/A2基线/Self-RAG适配/调用交接/证据与权限边界。总体方向已确认，不再反复询问；具体未选后端/框架/阶段接口按切片落实，不把准备授权解释成一次全部开发、改真实.env或发布部署。

AGENTS/README/project-plan/decisions索引/目标架构/future-work/学习入口与地图已同步，首期推荐保留为历史论证并链接正式决定。学习地图增加知识库Agent、Self-RAG反馈、生产验证章节；项目记事与用户个人掌握分开，没有新课堂/本人复述、复写或独立实现记录，也未向独立关键知识点文档追加。

新增[Spec0010准备稿](specs/0010-callable-a2-query-preparation.md)：复用现有范围/两路召回/RRF/完整证据逻辑，准备一次新查询的可调用入口与旧A2逐字段回归。首轮查询向量由明确适配入口提供，离线验证真实缓存或标记的模拟服务；不伪造新问题Embedding/语义质量，真实新查询接入后续单独验收。新产品模块/测试尚未创建、新红灯未运行；没有新依赖、真实配置、模型请求、Agent启动或其他仓库修改。

当前准备基线实际运行`.venv/bin/python -m pytest -q tests`→`410 passed in39.95s`，exit0。此为已有实验工程回归，不是知识库Agent/真实大库/上下文收益通过；没有应用构建。下一阶段开始前按Spec讲清输入输出、写红灯、最小实现、验证，再讲核心代码并做本人练习。

本轮准备验证：`git diff --check`退出0无输出；`.venv/bin/python -m compileall -q experiments tests`退出0无输出（仅语法）；`.venv/bin/python -m pip check`→`No broken requirements found.`。13份更新文档检查213个本地链接，broken_links=0/trailing_whitespace=0/code_fences=balanced；Spec0010拟新增4个实现/测试文件均未创建。文档存在/内容/入口链接已核验，运行时实质与接线仍待下一切片，不以文档检查冒充功能。

**唯一下一步：按Spec0010准备稿讲一次A2查询与证据契约，落实该小切片的具体调用接口，再TDD实现；总体目标无需重新确认。**

## 2026-10-10：Spec0010离线入口完成，Agent底座建议（最新）

用户“可以继续”并询问Agent底座。本轮连续完成已准备切片：先简述输入输出，更新具体接口后写46新测试→ModuleNotFoundError预期红灯→3新源码/2新测试，首次实现46 passed in8.25s；全量456 passed in48.26s，无断言放宽/skip/旧helper或依赖变动。入口load_snapshot→资源授权与快照→retrieve_once→请求范围先校验→向量回调hash/模型/维度/值验证→Dense/BM25/RRF→完整预算证据及trace。原四题真实缓存与旧A2候选/selected/正文/排除/status等逐字段一致；新问题模拟向量只作接线。

错误安全记录stage/code，未知适配失败不是empty；源或索引变化、越界范围在回调前拒绝；返回深拷贝防污染。当前每次重核快照有IO成本，串行兼容层依赖已有实验资产，不声明并发/独立发布/真实大库质量。模型/网络实际调用不由adapter次数或source_kind声明推定，usage未知可保留。无新Key读取/真实模型请求、环境配置/依赖/其他仓库修改、Agent启动或发布。

Agent底座首选建议Python＋LangChain create_agent＋专用middleware，底层StateGraph。只读测试Agent源码/requirements，未访问其.venv/.env。静态读取官方LangChain1.4.2 wheel并核hash、factory/types/元数据及当前文档；RAG环境实测langchain和langgraph未安装、core1.6.9，未安装/运行wheel。已记录[底座取舍](research/knowledge-agent-runtime-options.md)：原生StateGraph为强制步骤/状态控制的备选，不自写通用harness、不复制主runtime。GLM工具调用/结构化输出、独立状态、自检门禁/批次预算与取消需后续Spec/真实探针；底座具体选型仍待用户选择，当前A2接口独立于该选择。

实际compileall -q naiyue_rag experiments tests、git diff --check均exit0无输出；pip check→No broken requirements found.。3源码5/127/103行；55份旧源码/测试/锁SHA不变，证据data/research/spec0010-evidence/final-checks.json；无应用构建。L1新文件存在、L2实质边界/适配/校验/算法/返回、L3包导出与旧缓存四题实际调用通过。已简述机制，逐行课堂和本人练习尚未开展，不登记独立实现或面试掌握。

**唯一下一步：讲解retrieve_once一条真实调用和范围拒绝机制并做小练习，再制定真实新查询Embedding适配；Agent底座方案可同时讨论，不因此扩展已完成切片。**

## 2026-10-10：A2与Modular参考一致性澄清

用户询问是否一致。只读核对固定参考commit的HybridSearch/RRFFusion、默认配置、Chroma/BM25实现及当前A2：双路非空时等权RRF(k60)主干一致；存储/词项统计、20/20/10与20/20/20、原文证据/预算、查询处理/可选重排和错误降级不同。参考自有BM25采用可负IDF，A2采用BM25S Lucene；不能把同名BM25说成相同评分/效果。已补[参考调研](research/modular-rag-mcp-server-2026-10-09.md)，A2定位为适配基线，完整模块继续按ADR0004。没有源码修改、新模型/测试或参考运行，现有456绿灯为前轮实际结果，不重跑或当比较效果证明。

**唯一下一步保持：讲解retrieve_once调用与范围拒绝机制，再接真实新查询Embedding；本次澄清不改变已确认总体方向。**

## 2026-10-10：Chroma可采用，关键词复用，重排必做与失败策略

用户指出可沿参考Chroma、自写关键词是否必要，明确要做重排，并认可当前不隐式单路降级。已在ADR0004/模块地图/future-work记录：文件精确向量是基线，不阻止数据库；推荐Chroma为下一向量后端优先候选，版本/依赖/接入Spec尚待落实；BM25S继续复用，QueryProcessor建设业务输入/一致分词/标识符与范围职责；重排必做、关闭开关仅保留基线；当前显式失败策略确定，fallback没有绝对唯一正确方案。

只读参考QueryProcessor.process及BM25Indexer.build、SparseRetriever调用；职责可借鉴，自有评分不是模块覆盖必要条件，也没有自写优于成熟库的证据。读取Chroma官方Query/Get/metadata与Python客户资料：支持显式向量与where，PersistentClient开发/测试和生产server-backed建议分开。没有安装/运行Chroma、新模型/源码/环境修改或新功能测试；前轮456绿灯不重跑或当Chroma通过。建议用同52向量仅换Dense做最小对照，保留BM25/RRF/预算和旧基线。

**唯一下一步：讨论落实Chroma优先后端的具体接入Spec/版本与最小对照；重排建设和当前显式失败策略无需再次确认，不一次加入多个检索变量。**

## 2026-10-10：Chroma推进获授权，参考对齐与差异审阅（最新）

用户“好的，可以先做”并要求尽可能沿参考实现/参数，不同地方先讨论。已同步AGENTS/ADR并新增[Spec0011](specs/0011-chroma-reference-alignment.md)。只读参考main干净工作区，追ChromaStore PersistentClient/Settings/collection/upsert/query/score/metadata与VectorUpserter ID，默认20/20/10/k60、rerank关闭；参考chromadb>=0.4.0没有固定版，不能假称重现相同SDK默认。

本机Py3.12.14/Darwin arm64，chromadb未安装。PyPI最新1.5.9的arm64 wheel存在并核hash，静态提5源码；SDKSettings默认读取.env且包导入构造Settings，默认Embedding附着，需显式禁用/受控工作目录。pip install --dry-run --only-binary=:all:约束全部86现分发，退出0，新增49包、旧版本变化0；计划/hash/源码在Git忽略data/research/chroma-design-20261010。没有实际安装/导入SDK、运行数据集/新模型/数据库、改真实.env或旧锁。

同处保持PersistentClient、cosine、显式upsert/query_embeddings、include及遥测关闭；建议差异为固定SDK、不开放reset/clear/delete、无默认Embedding/.env暗读、保持unit ID/无损元数据、范围/结果校验、旧A2与参考fusion10分开profile。用户要求差异先讨论，因此先提供可审阅方案，未写产品代码或新测试；先确认具体新增依赖与必要适配再TDD。当前456测试为此前结果未重跑，不当Chroma接线证据。

**唯一下一步：确认Spec0011必要适配/依赖方案，然后连续实现Chroma写入/重载/过滤与固定A2对照；已授权Chroma目标不重问。**

## 2026-10-10：先解释向量数据库，Embedding模型应可配置（最新）

用户缺少向量数据库基础，此前参数/依赖确认暂挂。已用历史需求/用例查询例子说明Embedding生成向量、数据库存储搜索、Agent阅读判断的分工；用户回答历史用例是否适用应由Agent判断，登记一次引导后回答，不登记独立掌握。

用户明确Embedding须支持用户配置，含OpenAI相关格式、Cloud相关格式和本地部署；Cloud具体含义已询问、待答。只读当前回调/identity及参考EmbeddingFactory→openai/azure/ollama实现，核官方OpenAI/Ollama接口，更新Spec0011第4.1节与ADR0004。参考Ollama旧/api/embeddings不同于当前官方/api/embed，未来适配按目标版本核验；未运行第三方或真实服务。

本轮只更新设计文档；没有源码/测试/真实配置/环境修改、新依赖安装或模型请求。模型可选与索引绑定编码身份兼容：换实际模型/关键策略须新建向量索引，维度相同不保证同空间。现有回调是扩展入口，不等于多后端已实现。当前Chroma对照仍使用旧向量，其他适配批准不能从本轮推断。

**唯一下一步：澄清Cloud具体协议/平台，补齐Embedding接入范围说明，再继续讨论尚未理解的Chroma适配；本轮不进入产品实现。**

## 2026-10-10：Claude澄清，参考模型接入与测试Agent对照（最新）

用户明确Cloud指Claude，接受此前建议并表示理清后可开始。已将Spec0011更新为已确认待实施，固定版本/依赖和必要适配无需再次确认；本轮未进行依赖安装、产品源码/测试编写或模型请求。

只读固定参考commit的Embedding和LLM源码：OpenAI/Azure Embedding直接调用对应SDK，Ollama Embedding用httpx，生成LLM实现直接HTTP，模型接入未用LangChain。只读测试Agent的model_access._build_model→ChatOpenAI/ChatAnthropic/ChatOllama，以及agent_runtime._create_runtime_agent→create_agent；未读取该仓库.env/虚拟环境或修改文件。此为源码事实，未启动模型/Agent。Anthropic官方Embedding页面当前明确没有自有Embedding模型；Claude放生成/推理配置，Embedding独立配置，不能声称Claude原生Embedding可用。

已记录接入思想相近但接口不同：Embedding返回向量，聊天模型返回消息/工具调用。建议Embedding优先沿参考原生SDK/HTTP，知识库Agent底座继续既有LangChain候选，两层可以共存。本轮文档验证git diff --check退出0；不把文档核验作为功能测试或接线验证，构建/功能测试本轮不适用，理解/独立实现未新增登记。

**唯一下一步：执行已确认Spec0011的Chroma切片TDD与原生持久重载/A2对照，保持当前Embedding缓存与其他检索参数。**

## 2026-10-10：Spec0011 Chroma切片完成（最新）

用户明确“可以开始按你的建议做了”。已新增ChromaStore、chroma_worker/chroma_probe、两份测试和requirements-chroma两文件，更新Spec及项目/学习状态。直接沿已核参考的PersistentClient/cosine/upsert/query/include/参考分数，保持unit ID和无损canonical JSON，查询前限制授权范围并验证结果正文/版本/位置，默认Embedding/遥测/reset关闭。未复制第三方产品代码，未改真实.env/旧配置、其他仓库或既有公开入口，没有提交/push。

实际TDD：模块缺失2收集错误→Store31绿灯→原生worker相对路径失败→源端绝对路径修复；测试准备函数遗漏keyword_run，补齐显式对照目录、源端校验必需输入，验收断言未放宽、已有helpers未改。36测试/492全量通过后发现reset的任意异常会被误记正常拒绝；追加回归红灯DID NOT RAISE→源端只接受AuthorizationError，IO失败reset_check_failed→37测试通过。曾误用裸pytest收集research第三方测试、96收集错误，随后使用既有pytest -q tests；未通过删除/skip测试解决。

安装命令：.venv/bin/python -m pip install --no-deps --require-hashes --only-binary=:all: --disable-pip-version-check --cache-dir data/research/chroma-design-20261010/pip-cache -r requirements-chroma.lock.txt，退出0，49新wheel/86原分发不变。增量锁为本机arm64/Python3.12平台锁，不冒称Windows安装通过。

实际验证：

```sh
.venv/bin/python -m pytest -q tests/test_chroma_store.py tests/test_chroma_probe.py
# 37 passed in 1.64s
.venv/bin/python -m experiments.chroma_probe --baseline-run data/experiments/a2-bm25-rrf/20261010T054002Z-99569e55 --output-root data/experiments/chroma-a2-reference --runtime-lock /Users/zmw/naiyue-rag/requirements-chroma.lock.txt --collection-name knowledge_hub --worker-timeout-seconds 60 --deadline-seconds 180
# status=complete model_calls=0 python_network_attempts=0
.venv/bin/python -m pytest -q tests
# 493 passed in 49.25s
.venv/bin/python -m compileall -q naiyue_rag experiments tests
# exit 0，无输出；只是语法检查
.venv/bin/python -m pip check
# No broken requirements found.
git diff --check
# exit 0，无输出
```

正式最终结果data/experiments/chroma-a2-reference/20261010T172157Z-f331697b（此前171734Z-acc12a17保留）。52写入→重复52→另一PID重载52，源码与原生库RECORD校验；query进程SDK create/upsert拦截调用0，get现有collection、不补建。原文/上下文/版本/位置/用例字段精确绑定，向量float32最大误差1.4901161193847656e-8；距离最大6.91343928216348e-7≤原定1e-6。reset真实AuthorizationError/401、缺collection真实NotFoundError，模型身份不符明确拒绝。

配置公开字段cosine、ef_construction100、ef_search100、max_neighbors16、resize_factor1.2、sync_threshold1000、EmbeddingNone；未暴露参数和实际ANN内部路径未知。批上限100沿参考摄取设置。正式耗时1145.913ms含启动/审计/IO，不作性能基准。Python socket/DNS阻断计数0，Rust原生网络未独立捕获；实验模型调用0、原缓存复用，不重复计算旧token/费用。

四题Dense顺序与精确基线相同，top20交集20/20/10/20；Sparse与旧A2逐字段相同，A2最终证据顺序相同。必要覆盖原A2/Chroma A2为Q01 3/8、Q02 1/5、Q03 2/2、Q04N/A/unknown；独立参考fusion10为2/8、0/5、2/2、N/A，不能归因为数据库优劣。原跨文档缺口保留，标签assistant_constructed/not_reviewed，不作为真实业务质量通过。

L1：3源码/2测试/2依赖文件真实存在、均≤500行。L2：SDK/来源/身份/范围/IO错误与原生审计实质实现。L3：main→run→原源/索引核验→writer→退出→reloader/audit/query→原BM25/RRF/pack→最后evaluate→报告终态完整实跑。retrieve_once仍使用Spec0010文件快照，不声称所有产品查询入口已经切到Chroma。120原源码/测试/Mock/锁/基线文件hash未改，最终校验记录data/research/spec0011-evidence/final-checks.json。

仍未验证真实库、大规模ANN、更新/删除一致性、并发/备份/生产服务、另一机器依赖、本地CPU Embedding、动态多后端、Claude/知识库Agent/MCP。已有基础问答仅记引导后回答；本切片尚未逐行课堂、复写或独立实现，不预填lesson完成记录。

**唯一下一步：讲解ChromaStore.query的范围过滤与原文绑定，用具体输入走一遍并收取复述；不立刻加新检索变量。**

## 2026-10-10：Chroma范围小课开始（最新）

用户“继续”进入教学。本轮只读实际query第186–202行、调用方worker.execute和SDK Collection.query→_query→Rust binding的where下传；讲解输入/允许范围、scope合法与越界拒绝、None与空列表差别、exclude、条件表达式展开、允许池计数与query前过滤。A/B/C为明确标记的教学例子，不是新增知识库样本或实测排序。

实际范围契约验证：.venv/bin/python -m pytest -q tests/test_chroma_store.py -k 'authorization_filter_before_recall or invalid_scope_rejected_before_sdk or authorized_subset_cannot_be_expanded or exclusion_empty_is_success'，7 passed,24 deselected in0.19s，SDK测试替身/参数接线证据；本轮无源码/环境变化、原生实验或模型请求。全量493是上一轮事实，不重跑/不冒称本轮全量通过；构建不适用。学习地图更新到scope/where，结果绑定尚未逐行讲；理解检查待答，未登记理解通过/独立实现，不预填完成lesson。

**唯一下一步：核对用户的范围计算复述，确认后沉淀第一节笔记，再讲返回结果与原文绑定。**

## 2026-10-10：范围练习回答正确，进入原文绑定小课（最新）

用户回答“B”，对应authorized=[A,B]/scope=None/exclude=[A]，allowed={B}计算正确。已沉淀docs/1.0/lessons/lesson-1.md并更新索引/学习地图，仅登记本题引导后回答，不扩大为独立实现/能应对追问；其他范围边界尚无用户复述。

本轮只读初始化_records/upsert、query单条结果和_bound_unit，下一主题是SDK的ID/正文/元数据如何与已核验原文快照绑定；document字段为contexts+body，与unit.body不同。核对真实代码和已有异常测试，未修改业务代码或运行新原生实验/模型。实际命令.venv/bin/python -m pytest -q tests/test_chroma_store.py -k sdk_result_binding_rejects_malformed，9 passed,22 deselected in0.07s，SDK测试替身；不冒称全量493为本轮新结果，构建不适用。

**唯一下一步：用户说明正文/元数据不匹配时是否应继续返回本地片段；核对理解后写第二节笔记，再讲距离与排序。**

## 2026-10-10：补充原文绑定异常的传播范围（最新）

用户回答“丢弃”，方向为异常证据不应使用；“单条跳过继续”与“整次报错”尚未从该回答确认。本轮沿实际fail第23–25行→_bound_unit→query第220–221行→worker.main第155–162行核对：失配抛RetrievalError，查询原样上抛，不返回已经累积的其他候选，worker报告status=error并退出2。当前策略是显式完整性失败，不将其伪装为空结果或隐式部分成功。

本轮只读业务源码、更新两份学习状态；未运行新测试/原生实验/模型，不登记新的功能验证。文档检查git diff --check退出0，构建/功能测试本轮不适用。只记拒用方向的引导后回答，整次失败理解待确认，第二节正式笔记及距离课未开始。

**唯一下一步：用户判断一批候选中有一条失配时整次query是否报错，确认后沉淀第二节笔记。**

## 2026-10-10：整次失败回答正确，进入距离与分数小课（最新）

用户回答“整次报错”，与当前一条失配导致整次query失败一致。已写lesson-2.md，记录原“丢弃”回答及补充后的正确回答，只登记本题引导理解，不登记完整独立实现/面试能力。

本轮只读query距离与排序、参考源码的分数公式、RRF消费rank位置，以及既有正式run的cosine配置/首条记录：distance=0.3634178042411804，score=0.6365821957588196，reference_similarity=0.8182910978794098。该值为已有原生实验产物，不是本轮新请求。新小课只讲1−distance和参考线性转换、排序，不展开余弦公式证明/ANN/RRF算法；理解检查待答。

无业务代码/环境修改、新模型或原生实验/测试；文档验证git diff --check退出0，构建/功能测试本轮不适用。学习地图和笔记索引已更新。

**唯一下一步：核对用户对cosine距离转换的计算回答，确认后写第三节笔记。**

## 2026-10-11：分数计算回答正确，开始等权RRF小课（最新）

用户回答“0，0.5”，与distance=1的原始cosine和reference_similarity计算一致；已写lesson-3.md并更新索引，仅登记该引导题计算正确，公式推导/独立实现/面试能力未验证。

本轮只读rank_fusion.fuse及实际chroma_probe.compare调用，使用既有test_rank_fusion的合成输入dense=[b,a]/sparse=[a,c]实际调用fuse：a=.03252247、b=.01639344、c=.01612903。讲解当前固定rrf_k60、按排名贡献、同ID跨路累加、原分数保留但不直接加权、rank与候选上限的差别。不是真实业务或新原生数据库实验。

实际命令.venv/bin/python -m pytest -q tests/test_rank_fusion.py::test_equal_weight_rank_contributions_and_single_route，1 passed in0.00s。业务代码/环境未改，无新模型请求；文档git diff --check退出0，构建不适用，不把旧493冒称本轮全量。RRF理解检查待答，lesson-4未预填。

**唯一下一步：用户判断原始相似度变化但两路排序不变时RRF分数是否变化，核对后沉淀第四节笔记。**

## 2026-10-11：RRF回答正确，开始证据预算小课（最新）

用户回答“不会”，与排名不变时RRF分数不变一致；已写lesson-4.md，只记该引导题正确，原分数记录仍变化、独立实现未验证。

本轮只读chroma_probe.compare→pack_evidence→render_unit，准备讲字符预算、完整用例不截断、超预算继续尝试后续候选、selected/budget_excluded及empty/no_evidence_fits/unknown。用构造长度而非知识库原文实际调用函数：完整块A120/B100/C60、预算200，输出selected=[A,C]/budget_excluded=[B]/182字符/retrieved。模型总token窗口和整个工具JSON大小不由context_text字符上限直接保证。

实际命令.venv/bin/python -m pytest -q tests/test_vector_index.py::test_budget_skips_complete_long_case_and_continues，1 passed in0.01s，使用合成Mock片段，非新服务/真实库实验。业务代码/环境未改，无模型调用；文档git diff --check退出0，构建不适用，不冒称旧493为本轮全量。

**唯一下一步：用户判断一个候选超预算后是否继续尝试后面的候选，核对后沉淀第五节笔记。**

## 2026-10-11：预算回答正确，串联查询阶段（最新）

用户回答“尝试C”，与超预算记录后continue一致；已写lesson-5.md，只记该引导题正确。此前五个小题分别回答正确，不能推断整条调用链已独立复述/复写或可应对面试。

本轮只读chroma_probe.run/compare、worker取缓存query_vectors→Store.query，以及旧retrieve_once文件后端；串起范围、Chroma候选/原文绑定、BM25、RRF、字符预算与证据输出。当前原生实验先Chroma后父进程BM25，不宣称两路并发；未接知识库Agent/MCP/实时Embedding。准备综合练习：片段E向量未召回、关键词第5、融合第12、最终budget_excluded，要求说明缺失归因；该设定为教学前提，不登记业务观察。

无源码/环境修改、新实验/模型或测试；文档git diff --check退出0，构建/功能测试本轮不适用。下一实现切片仍需先整理动态查询接入Spec，不由教学复述触发未经讨论的后端/配置更改。

**唯一下一步：核对用户对证据E缺失阶段的综合复述，再收尾当前代码课并讨论下一切片Spec。**

## 2026-10-11：用户自述理解，当前代码课收尾（最新）

用户表示“这里我已经理解了”，综合题不继续追问；记录整体自述理解，没有收到E题综合复述、独立复写/调试/实现或面试追问证据。五份正式笔记保留具体回答，不能从自述推定全面掌握。

只读现有retrieve_once→_embedding回调/A2Snapshot身份、embedding_probe/vector_embedding标准HTTP及Modular SDK接入。当前RAG环境openai SDK未安装。新增Spec0012准备稿：推荐第一片OpenAI兼容/原生SDK适配已有回调，当前embedding-3身份保持，旧文件快照对照与Chroma动态入口顺序需在实施前说明；SDK固定依赖/endpoint映射/真实调用条件待核，无代码/环境/Key/服务动作。

本轮只更新准备Spec和学习/交接状态；git diff --check退出0，构建与功能测试不适用，旧493不当本轮新验证。不改真实.env或Agent仓库，不假定此前临时Key仍可用，不将旧实验免预算要求无限迁移。

**唯一下一步：核SDK版本/依赖及模型接口映射，把Spec0012补成具体可审阅方案，再按讨论结果TDD。**

## 2026-10-11：用户要求模块主线，停止零散接线（最新）

用户指出应先按参考梳理模块再按模块连续开发，现有路线简单实现且成熟度不足。立即停止Spec0012推进并标暂停，保留草稿/源码/依赖/数据，不安装SDK或继续模型调用。此前493全量是历史本机验证，本轮未重跑、不当产品成熟度。

只读核Modular main固定commit f658c5a4011c8b826707a65a3b11ce9301b0626f、工作区干净，README/DEV_SPEC/pyproject/settings、types/load_settings、IngestionPipeline构造/加载/切分/变换/编码/Chroma→BM25→完整性登记、MCP工具search→可选rerank→ResponseBuilder→TraceCollector及EvalRunner消费路径。未刷新远程或运行参考测试/服务。ResponseBuilder为格式化，评测脚本未注入reranker/answer_generator；顺序多存储写入不当原子事务证明。

当前naiyue_rag4源码中3个模块仍导入experiments；vector_index.load_corpus强制synthetic和Mock ID。这证明当前是冻结资产/实验兼容与局部Store，尚无通用产品模块体系。已有解析/索引/算法/追踪/评测可复用，不全盘重写或删除。

已将project-plan开头作为唯一当前开发顺序：M0契约/配置→M1加载→M2切分/清洗/元数据→M3编码→M4索引/文档管理→M5查询/融合→M6重排/证据→M7知识库Agent→M8MCP/管理→M9多模态/模型增强/评测Provider扩展。追踪/测试/固定评测贯穿全部。路线原则用户明确，具体顺序/退出条件是建议稿，先审阅再M0 Spec；没有新功能实施授权推断。

模块映射22行阶段改M标识、新增参考/当前/缺口表，README/AGENTS/ADR/future-work/spec索引/学习入口同步，历史记录标注不覆盖当前。每模块Spec→TDD→真实消费者/小型集成/评测→课堂→退出条件；核心逐步独立于experiments，不创建整套空目录，兼容公开接口/旧资产。

本轮仅指导文档修改；无源码/测试/环境或真实服务变化，构建/功能测试不适用，文档检查不冒充功能验证。实际git diff --check退出0；参考与本仓库源码保护检查见本轮验证输出。

**唯一下一步：审阅模块主线与M0最小范围，再写第一个公共契约/配置模块Spec；不恢复Spec0012即时接线。**

## 2026-10-11：模块主线认可，参考优先，M0具体Spec准备（最新）

用户认可路线，明确实际目标与参考几乎一致，主要改Markdown、多知识库Agent策略和业务处理。已记录参考默认骨架/流程，沿已核实现与显式参数；不反复重选架构、另造通用框架。已有A2/BM25S/来源/安全/兼容适配保持，Chroma待M4归位，Spec0012仍暂停。

只读参考固定commit的types/settings/trace：dataclass及dict往返、YAML→from_dict→validate；本环境PyYAML6.0.3已装，pydantic2.14.0虽存在但不为M0另选数据框架。核当前20个unit字段、5个span字段和5个请求字段，公开签名/身份/输出不变。

新增Spec0013具体设计稿：M0第一片SourceSpan/Document/Chunk/QueryRequest/RetrievalResult及错误身份兼容，真实消费于A2Snapshot/retrieve_once。标准库dataclass、无损旧映射，来源位置/有限score/安全repr与错误约束；ChunkRecord/ProcessedQuery等到有模块消费者再做。M0后两片为YAML配置与最小追踪，本片不创建全配置/Provider占位、改Loader/索引/模型或迁移原数据。

约7个业务/测试文件拟影响加指导文档；新core/测试尚未创建，没有执行新红灯、依赖安装、真实配置或模型。Spec列明正常/异常、字段全链、旧四题和全量回归/源码≤500等验收，不预填数量。最近493为历史，不是本轮新结果。

本轮只更新Spec和指导状态，git diff --check退出0；功能测试/构建不适用。唯一下一步依Spec0013进行M0契约切片TDD；若实现需改变公开行为先更新规范并讨论，不恢复零散模型接线。

## 2026-10-11：用户要求先解释具体实现方案（最新）

用户明确“先说下准备怎么做，没问题了再实现”。本轮只读取Spec0013/现有消费者/一条合成Mock用例，说明M0第一片5个类型的职责、内部dataclass与公开dict兼容、现有入口接线和TDD验收；不创建代码/测试，不启动实现或服务。模块路线已确认，具体方案待用户确认。

示例取现有合成MOCK-CASE-001/TC-01：路径L2/L2_REQ_001_joint_prediction_测试用例.md，实际第19行，字符[464,1035)，9列/6上下文。它是教学说明的已存在合成资料，不是用户真实文档，也未新增样本。

本轮更新Spec与交接说明；git diff --check退出0，构建/功能测试不适用，不冒称旧493为新验证。新core目录/测试仍未创建，无依赖/环境或模型变化。

**唯一下一步：用户确认这份公共数据契约具体方案后，连续完成Spec0013的红灯→实现→全量验证。**

## 2026-10-11：Spec0013公共契约第一片完成（最新）

用户在具体设计说明后授权“好的继续吧”。按Spec0013新增core/__init__/types/errors和两份测试，修改a2_snapshot/retrieval两个消费者；公开包签名、旧错误导入、ID/字典格式、算法与历史缓存保持。无新依赖或真实配置/模型/其他仓库变化，没有提交/push。

TDD实际：2收集错误（缺core）→最小实现46新增/539全量通过。私有键序误参与dataclass相等的回归红灯→compare=False修复→47/540通过。metadata别名可能静默覆盖的回归红灯DID NOT RAISE→明确拒绝冲突、其他扩展保留→最终48/541通过。未改已有测试/断言/helpers，没有skip或放宽条件；两项发现及约束已同步Spec。

实际最终命令与结果：

```sh
.venv/bin/python -m pytest -q tests/test_core_types.py tests/test_core_contract_wiring.py
# 48 passed in 1.35s
.venv/bin/python -m pytest -q tests
# 541 passed in 51.83s
.venv/bin/python -m compileall -q naiyue_rag experiments tests
# exit 0，无输出，语法检查
.venv/bin/python -m pip check
# No broken requirements found.
git diff --check
# exit 0，无输出
```

L1：7源码/测试文件存在，core/types263行/errors13/init6、retrieval113/a2_snapshot116，测试≤500。L2：SourceSpan/Document/Chunk/QueryRequest/RetrievalResult有结构校验、防御复制、JSON/旧格式往返、安全repr/错误和真实兼容，不是占位。新core不导入experiments。

L3：load_snapshot→已有源/缓存校验→11 Document/52 Chunk引用/hash/原文切片核对→canonical_units；retrieve_once→QueryRequest→授权/Embedding→Dense/Sparse及融合/union经RetrievalResult→旧pack返回selected/budget_excluded。真实消费者spy有回归，原四题缓存各路候选/最终证据/预算/文本逐字段等同原A2。非法/越权请求Embedding回调调用0，稳定RetrievalError旧路径和core为同一类；候选缺省score_kind时不新增该外部字段。

保护记录data/research/spec0013-evidence：139既有源码/测试/Mock/锁/基线文件hash保持，两允许改动源码另存前状态；135已装分发版本完全一致，无SDK/模型调用。全量包括Chroma原生对照，但仍合成/缓存工程证据，真实业务/通用摄取/生产能力未通过。最终文件hash/依赖/文档核验见final-checks.json。

仅M0第一片完成，YAML配置/统一最小追踪仍待；原实验依赖在旧加载/算法尚存在，后续按M1–M5迁移。用户只确认过具体方案，未逐行讲解新代码或进行独立复写，不登记新类型已掌握；前五节学习记录保留。

**唯一下一步：讲QueryRequest.from_dict→dataclass初始化/__post_init__→to_dict→旧入口这一条真实调用；随后准备M0配置加载切片Spec。**

## 2026-10-11：M0入口契约小课（最新）

本轮只读并讲QueryRequest一条调用链：retrieve_once→_validate_request→from_dict字段集合检查→cls(**data)→dataclass初始化/__post_init__→to_dict再校验与复制→原字典消费者。重点为类型注解不等于运行时校验、列表隔离和公开接口兼容；范围授权继续由resolve_scope执行。未修改源码/测试/运行配置或使用真实模型。

实际本机演示输出：object scope after input mutation: ['MOCK-CASE-001']；object exclusions after output mutation: []；invalid candidate_k: request invalid_candidate_k。`.venv/bin/python -m pytest -q tests/test_core_types.py::test_request_copy_and_roundtrip`为1 passed in 0.04s。这是合成契约演示及一条已有测试，本轮不重跑全量，不把历史541当成本轮输出；构建不适用（仅教学记录）。理解题待答，未写lesson-6完成笔记或登记本人独立实现。

**唯一下一步：确认本题类型注解与显式校验的职责；随后准备M0 YAML配置加载Spec，不恢复暂停的Spec0012。**

## 2026-10-11：入口契约理解题确认，M0配置方案准备（最新）

用户回答“是post_init里的显式检查，继续吧”正确，已写Lesson6及课堂索引；只登记本题引导后理解，不登记独立实现或面试能力。

新增Spec0014设计稿：沿参考YAML→dataclass分组/from_dict/validate→load_snapshot_from_settings装配现有12字段，旧API/请求/缓存/算法不变。配置组snapshot/embedding/retrieval/sparse/runtime各有现有消费者；授权ID由调用方独立传入。相对路径以配置文件目录为基准；严格字段/非bool数值/重复键/alias/容量/安全错误；不读.env或新增凭证字段。尚未修改真实运行配置；缓存身份不匹配仍拒绝，不承诺任意模型复用旧索引。拟7业务/测试文件，确认后TDD，M0追踪仍后续。

本轮只读参考main固定commit f658c5a4011c8b826707a65a3b11ce9301b0626f及干净状态、实际settings loader/schema/YAML显式参数；本机PyYAML版本实际输出6.0.3。未刷新远程/运行参考服务或复制源码。未改业务源码/测试/依赖/环境/缓存/索引，未发模型调用/提交/push。Spec中的功能验证命令待实施，历史541与上一轮单测1 passed不是本轮运行结果；本轮构建/功能测试不适用（仅记录与设计）。

**唯一下一步：用户确认Spec0014具体配置范围及必要差异后，连续完成红灯→实现→真实装配/旧回归→验证→配置课堂；不恢复Spec0012。**

## 2026-10-11：首期内部共享知识库，取消文档授权清单规划（最新）

用户明确目前使用者为内部人员，暂不做按人/文档的权限管控。已同步AGENTS/ADR0004/计划/README/future-work/Spec0014/学习记录。新入口拟load_snapshot_from_settings(settings_path)，自动从已有已校验load_corpus取得全部可检索ID，再兼容调用原load_snapshot；不要求调用方维护授权清单或创建权限配置。scope/exclude仅任务筛选，未知ID/库边界/来源版本仍校验。旧底层API/授权测试保留，未删功能；兼容装配会额外读取验证一次源，Spec已明确，不冒充性能优化。

本轮仅修文档设计，不改源码/测试/运行配置/索引，不启动模型或提交/push。配置仍未实现/接线/功能验证；构建及功能测试不适用。唯一下一步为按修订后的Spec0014落实配置切片，其他尚未确认设计点仍不推断为全部已授权；不再次询问首期文档权限方向。

## 2026-10-11：Spec0014配置第二片实施完成（最新）

用户在范围修订后授权“继续”。按7文件范围新增core/settings/bootstrap及两份测试，扩errors/core导出/包导出；旧源码算法/签名/ID/缓存保持。YAML读取→冻结分组from_dict/validate→配置文件目录解析资源路径→旧12字段→自动已校验全库ID→原load_snapshot真实装配；默认全库、scope/exclude任务过滤，不要求文档授权清单。

实际红灯2收集错误（缺settings/入口）→最小实现56新增通过→597全量通过，未改旧测试/helpers/放宽断言/skip。实际命令：

```sh
.venv/bin/python -m pytest -q tests/test_settings.py tests/test_settings_wiring.py
# 56 passed in 1.61s
.venv/bin/python -m pytest -q tests
# 597 passed in 52.89s
.venv/bin/python -m compileall -q naiyue_rag experiments tests
# exit 0，无输出；语法检查，打包构建不适用
.venv/bin/python -m pip check
# No broken requirements found.
git diff --check
# exit 0，无输出
```

L1：7源码/测试文件存在，settings180/bootstrap26/errors19、测试185/137，均≤500。L2：真实配置读取/类型/字段/安全解析/冻结对象/兼容桥/安全日志，不是占位，core实验依赖0。L3：真实装配11源/52片段，实际配置路径产生jieba.cache；两路/融合/预算运行，原四题缓存各字段与A2精确一致。无授权清单，未知ID在Embedding前拒绝；身份不符在Tokenizer前失败、坏源/索引/既有cache明确失败，错误日志无输入原文/路径。

85既有代码/测试/Mock/依赖文件hash保持，3允许改动文件另存前状态，135依赖版本保持，证据data/research/spec0014-evidence。未改真实运行YAML/.env、未安装依赖/发模型/改其他仓库/提交/push；测试只临时合成文件。旧工作区staged/untracked保留。

限制：旧Mock/向量缓存资源装配，bootstrap/旧算法仍依赖experiments，额外一次源验证，fresh cache不支持重用，非通用真实材料/动态模型/生产验收。M0统一最小追踪未完成。新代码未逐行课堂或本人复写，前六课状态不升级。

**唯一下一步：配置装配一条链的小课，随后准备M0统一最小追踪Spec；不恢复Spec0012或提前展开Provider。**

## 2026-10-11：配置路径与装配小课（最新）

本轮只读业务代码并讲一条配置路径链：相对配置参数按cwd找到文件→source.parent作为内部资源基准→_resolve产生规范绝对路径→replace创建新冻结分组/Settings→to_snapshot_config旧12字段→原load_corpus/load_snapshot消费者。例子采用已有临时路径测试；强调同一配置文件才有跨cwd内部语义稳定，resolve不创建目录/证明存在，配置错误在资源加载前结束且无重试。

实际路径测试`.venv/bin/python -m pytest -q tests/test_settings.py::test_relative_resource_paths_follow_config_directory_not_cwd`本轮1 passed in0.16s。仅课堂进度修改，无源码/运行配置/依赖/索引/模型变化，构建不适用；未重跑全量，不把历史597当本轮输出。理解题待答，Lesson7尚未创建，不登记本人独立实现。

**唯一下一步：确认配置内部相对路径的基准，再准备M0最小追踪Spec。**

## 2026-10-11：路径理解题确认，M0最小追踪设计准备（最新）

用户回答“/tmp/rag-demo/config/vectors，继续吧”正确，已写Lesson7，只记该题引导后回答，不记独立实现或面试能力。

只读参考固定main commit f658c5a4011c8b826707a65a3b11ce9301b0626f的TraceContext/TraceCollector→query_knowledge_hub创建/记录/成功或异常collect→Dashboard TraceService按ID读取。参考默认文件、正文元数据和写OSError仅日志为源码事实；没有运行参考服务或刷新远程。当前retrieve_once七阶段列表/固定错误日志可用，但异常缺完整trace、无关联ID。

新增Spec0015设计稿：统一TraceContext安全报告/终态、旧七阶段兼容，结果新增trace_report，原异常附报告；显式retrieve_with_trace和TraceCollector指定路径追加JSONL，返回可观察trace_persistence。9源码/测试拟影响，无新服务。建议检索成功而观测写失败时保留检索结果但标failed；检索失败不能被观测错误遮盖。该策略及新增报告字段待确认，未实施；不改Settings、真实YAML/.env/索引/旧日志或引入全局Collector，权限范围仍内部共享。

本轮只课堂记录与Spec/指导更新，无源码/测试/依赖/模型变化，无新功能验证；历史597和上一轮路径1 passed不是本轮输出。构建/功能测试不适用，文档检查不冒充功能验收。

**唯一下一步：确认Spec0015追踪持久化失败策略后，按规范连续完成TDD/接线/旧回归；不展开其他模块。**

## 2026-10-11：Spec0015最小追踪实施验收（最新）

用户明确“接受这个策略，检索结果保留，追踪写入失败明确标出来，按这个方案继续实现吧”。已按9文件范围实现TraceContext/Collector/显式retrieve_with_trace、原retrieve_once接线、安全TraceError及导出；原公开签名/旧七阶段列表/usage扩展/证据与算法保持。成功结果和原RetrievalError均有安全trace_report；显式收集写JSONL并返回trace_persistence，双失败不遮盖原检索异常。

TDD实际2收集错误→56通过；状态仅值比较的红灯DID NOT RAISE→str类型检查→57；补open/write/close IO边界→60/657；核原加载器3来源码误归unknown的红灯→修允许目录→63/660。未改旧测试/helpers/断言，不skip。实际最终命令：

```sh
.venv/bin/python -m pytest -q tests/test_tracing.py tests/test_tracing_wiring.py
# 63 passed in 5.26s
.venv/bin/python -m pytest -q tests
# 660 passed in 57.99s
.venv/bin/python -m compileall -q naiyue_rag experiments tests
# exit 0，无输出，语法检查；打包构建不适用
.venv/bin/python -m pip check
# No broken requirements found.
git diff --check
# exit 0，无输出
```

L1：9文件存在，context187/collector38/tracing30/retrieval126，测试177/204≤500。L2：UUID/UTC/单调计时、固定字段/有限值/token/安全错误校验、一次终态/防御复制、真实append/短写/关闭错误，非占位，新core源码实验导入0。L3：原七阶段真调用统一Context→安全结果/失败报告→显式Collector→JSONL重读，与返回报告相同；默认旧入口不新增文件。原四题缓存候选/预算/证据精确保持，4报告ID各不同，无新服务调用。

真实Collector IO边界注入open/write/close失败均保留结果并标failed/trace_write_failed、尝试1次；双失败原RetrievalError对象/消息保持。非法请求/资源在Embedding前失败并有报告，阶段失败保留前缀，empty/no_evidence_fits标查询success而非业务通过。usage敏感哨兵保留旧结果兼容，不进入新report/JSONL/日志；自由未知错误码变unknown_failure。

146既有代码/测试/Mock/锁/历史基线hash保持（58基线），4允许改动旧文件另存前状态，135分发版本保持，证据data/research/spec0015-evidence。无真实YAML/.env/旧日志/索引变化、无依赖安装/模型/其他仓库修改/提交/push，原staged/untracked保持。

限制：仅串行本机查询，write/close成功非fsync/多写者原子保证，失败可能已有部分或完整字节写入，不重试/删修。摄取追踪、Dashboard/轮换/并发和真实业务/生产验收待；原资源仍实验/Mock缓存，新追踪模块自身不导入实验。M0三基础片对当前A2消费者验收，可以准备M1逐步迁移和消费；不宣称完整产品成熟。本人路径题仅引导理解，新追踪代码尚未逐行课堂或独立复写。

**唯一下一步：讲retrieve_with_trace成功/写失败/双失败的一条控制流，然后准备M1 Markdown加载Spec。**
