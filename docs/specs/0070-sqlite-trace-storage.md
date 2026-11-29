# Spec0070 · 知识库 Agent 与检索 Trace 的 SQLite 持久化

**状态**　首轮实现接线，本机证据见第 8 节。用户已确定使用 SQLite、普通查证任务默认归档输入、检索与调用轨迹、最终答复、默认保存 **7 天**。本文件定义存储与读写合同。文末的 SQLite 实验可独立运行，产品接线、真实负载及 Linux 验收列在第 7 节。[Agent 运行合同](0068-knowledge-agent-runtime.md) · [六组实验及性能门槛](0069-sqlite-trace-replay-experiments.md)

## 1. 要能查清什么

主测试 Agent 委托“新版校准规则涉及哪些旧用例”。假设第一轮搜索中 TC-05 在稠密召回排第 3，融合输出里没有它。第二轮 Agent 查到文档名、直接读第 31 行，但最终回答漏掉了该规则。次日即使知识库已发布新版，也要能在同一次任务中查清以下事实。

| 排查动作 | 应能看到的结果 |
|---|---|
| 打开任务 | 当时的问题、附件、知识库版本、最终答复或中止位置。能直接比较调用方问了什么和收到了什么。 |
| 打开第一轮搜索 | 实际 query、限定的文档、各阶段参数、输出顺序、分数及候选正文。TC-05 在 dense 中出现，在已完整记录的 fusion 输出中消失。只知道排名差集时，理由显示“未记录具体原因”。 |
| 点开后一次精读，再查看模型调用顺序 | 可看到短参数中的文档 ID 与行号、精读状态，以及哪一轮模型请求引用了这次工具回执。精读回执正文属于运行时数据。 |
| 反查意外入选的块 | 从最终证据沿同一次搜索看它的融合名次、是否经过重排、原文和进入最终上下文的位置。人可据此判断相关性。程序只记录执行事实。 |

此例为验收夹具。线上归档保存引擎实际返回的候选范围。若预期块在所有已完成召回列表中均未出现，只能报告“本次返回的候选未命中”；某阶段失败或缺测则显示“无法判断”。回放用库中当时的字节，重新跑模型或重新查现索引属于另一次实验。

## 2. 谁写、在哪里接线

检索观察在各阶段现场写入，Agent 中间件只记录模型和工具的调用事件。历史中保留起始输入、候选和最终证据，以及最终答复。[检索管线](../../naiyue_rag/query/retrieval_pipeline.py) · [Agent 中间件](../../naiyue_rag/agent/runtime.py)

| 持有者 / 采集时刻 | 事件与必须保存的材料 |
|---|---|
| 宿主在 submit 分配 task_id 后、开始取快照前 | 建 task 与根事件，同事务保存原始委托、已收到的附件、范围、期限和留存快照。取到快照再记实际 KB/revision/bundle、生效配置及版本指纹。准入前被拒的请求只进既有运行计数。 |
| Agent 在每次真正调用模型前后 | 记录本地调用序号、模型身份、等待及执行耗时、终态和可得停止原因。仅保留工具回执的事件 ID 来关联哪些调用进入这一轮。提示词、工具定义、消息正文和模型中间响应正文在运行时使用。 |
| Agent 分派工具、执行结束、将回执纳入下一次模型请求时 | 记录工具名、调用序号、发起它的模型调用及执行状态和用时。同一轮并发调用各有事件。已声明字段的 JSON 参数最多保留 2 KiB UTF-8，过长、未知字段、不可序列化时记录省略状态。原始工具业务对象和回执正文在运行时使用。 |
| RAG 做查询准备、dense/sparse 分支返回、RRF 融合完成时 | 搜索开始就建本地 search 事件，稍后取得现有 retrieval_trace_id 时补关联。保存原查询、规范化查询、有效过滤、版本、各阶段设置和耗时。每个分支在自身返回处记录有序结果；另一支失败仍能看这一支。保存实际名次、返回数量、得分及含义、原文与定位。 |
| 重排构造输入、收到评分、取 Top K 时 | 三个独立有序列表。输入用实际传给后端的 query 和 passage，包括附加上下文与 retrieval_view；评分只存后端实际提供的 ID/分数并标注其顺序含义；输出按实际选中顺序保存。发出前触发预算错误时，区分“已准备”和“已发送”。关闭重排记 skipped，同时保留实际传给装配器的选中列表。 |
| 证据装配、工具返回及任务终结 | 保存 final 有序证据（含正文、引用和上下文）、省略原因、预算及用量。终态保存最终答案和来源，并汇总已发起的模型和工具次数，计入失败调用。取消、超时、取快照失败都会形成有原因的终态。 |

RAG 核心只产生阶段事实，使用可选观察者，将请求身份传入实际执行的线程；核心无需导入 Agent 或 sqlite3。保留现有 schema 2 输出及显式候选开关。服务宿主持有同一个归档写入器，离线评测可注入观察者独立记录一次 RAG 搜索。普通 RAG 库导入不会创建归档。[混合检索](../../naiyue_rag/query/hybrid_search.py) · [重排输入](../../naiyue_rag/reranking/core.py) · [证据装配](../../naiyue_rag/response/builder.py) · [现有 Agent 入口](../../naiyue_rag/agent/__main__.py)

## 3. 文件和五张表

默认文件为 `<data_root>/traces/traces.sqlite3`，在开发机本地磁盘上。索引 catalog 继续按自己的 schema 校验。归档宿主拥有独立连接、schema 版本和事务。每个连接显式启用外键，写端启用并核对 WAL，读端只读打开已存在的归档。首次创建在单个事务中建表和设置版本；打开旧文件先读版本，遇到未知版本返回可定位错误，再由管理员决定迁移。业务正文只进入归档文件及其受同等保护的 SQLite 附属文件，运行日志仅记 ID、阶段、错误码和统计量。[现有索引 catalog](../../naiyue_rag/storage/index_catalog.py)

| 表 | 一行表示什么 | 如何使用 |
|---|---|---|
| tasks | 一次获准任务的摘要和留存期限 | 任务列表、业务终态、档案完整性、上游关联、到期清理；摘要免读大正文。 |
| events | 一个已实际观察到的时刻，如发起模型调用、工具返回或一次 dense 完成 | 同任务 seq 给出接收顺序，parent_id 指向所属调用，时间及消息序号保留实际发生和回填顺序。重发沿用同一个 event_id。 |
| candidates | 一次阶段事件的某一位结果 | (任务、阶段事件、序位) 唯一。同一块可在两次搜索及多个阶段出现，逐次保留。 |
| payloads | 一份已知格式的不可变正文 | 同格式同字节去重。源 Markdown、构造后的 passage 和最终证据分别按实际内容入库。 |
| payload_refs | 任务内某个事件按用途、顺序引用正文 | 例如 dense 完成事件的 (chunk_body, 3) 对应第 3 名的正文；tool_request 的 (arguments, 1) 对应保留的短参数。删任务后能准确查出最后一个引用是否消失。 |

以下是首版建库 SQL。时间统一存 UTC Unix 微秒，持续耗时从单调时钟取得。可选上游标识和缺失的供应方字段留空。JSON 列存版本化的小字段，长文本、附件和完整消息均走 payload_refs。

```sql
CREATE TABLE tasks (
    task_id TEXT PRIMARY KEY NOT NULL, owner_run TEXT NOT NULL,
    upstream_run_id TEXT, upstream_call_id TEXT,
    created_us INTEGER NOT NULL, last_activity_us INTEGER NOT NULL,
    finished_us INTEGER, expires_us INTEGER,
    retention_days_snapshot INTEGER NOT NULL CHECK (retention_days_snapshot > 0),
    run_status TEXT NOT NULL CHECK (run_status IN
        ('running','completed','failed','cancelled','timed_out','interrupted')),
    archive_status TEXT NOT NULL CHECK (archive_status IN ('recording','complete','partial')),
    revision INTEGER, bundle_id TEXT, summary_json TEXT NOT NULL DEFAULT '{}',
    CHECK ((run_status = 'running' AND finished_us IS NULL AND expires_us IS NULL
              AND archive_status <> 'complete')
        OR (run_status <> 'running' AND finished_us IS NOT NULL
              AND expires_us IS NOT NULL AND archive_status <> 'recording'
              AND expires_us = finished_us + retention_days_snapshot * 86400000000))
);
CREATE INDEX tasks_recent ON tasks(created_us DESC, task_id DESC);
CREATE INDEX tasks_expiry ON tasks(expires_us, task_id) WHERE expires_us IS NOT NULL;
CREATE INDEX tasks_upstream ON tasks(upstream_run_id, upstream_call_id);

CREATE TABLE events (
    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    event_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK (seq > 0),
    parent_id TEXT, kind TEXT NOT NULL, state TEXT NOT NULL,
    occurred_us INTEGER NOT NULL, data_json TEXT NOT NULL DEFAULT '{}',
    batch_digest TEXT NOT NULL, PRIMARY KEY(task_id, event_id), UNIQUE(task_id, seq),
    FOREIGN KEY(task_id, parent_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX events_parent ON events(task_id, parent_id, seq);

CREATE TABLE candidates (
    task_id TEXT NOT NULL, stage_event_id TEXT NOT NULL, rank INTEGER NOT NULL CHECK (rank > 0),
    document_id TEXT NOT NULL, chunk_id TEXT NOT NULL, source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL, location_json TEXT NOT NULL, scores_json TEXT NOT NULL,
    PRIMARY KEY(task_id, stage_event_id, rank),
    FOREIGN KEY(task_id, stage_event_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX candidates_chunk ON candidates(task_id, chunk_id, stage_event_id);

CREATE TABLE payloads (
    digest TEXT PRIMARY KEY NOT NULL, format TEXT NOT NULL, byte_count INTEGER NOT NULL,
    content BLOB NOT NULL CHECK (byte_count = length(content))
);
CREATE TABLE payload_refs (
    task_id TEXT NOT NULL, event_id TEXT NOT NULL, role TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK (ordinal > 0),
    digest TEXT NOT NULL REFERENCES payloads(digest),
    PRIMARY KEY(task_id, event_id, role, ordinal),
    FOREIGN KEY(task_id, event_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX refs_digest ON payload_refs(digest);
PRAGMA user_version = 1;
```

**事件合同。** start 和 finish 各占一个不可变事件；finish 的 parent 指向 start，阶段的 parent 指向同一次 search。每个工具分派使用本地唯一事件 ID，供应方 tool_call_id 和所属 model_call_id 放在元数据中，跨轮重复也能配对。模型请求用调用序号和回执事件 ID 回放生成轨迹。阶段状态约定为 ok、empty、skipped、failed、cancelled；应有观察缺失由归档记录为 missing，读取器保留原因。stage_event_id 唯一确定任务中的一次搜索和一个阶段。分支并行时用发生时间展示耗时，用父子关系确定因果。

**字段合同。** summary_json 保存 schema 版本、知识库标识、终止原因、总耗时、模型/工具调用数、配置指纹和归档缺项。阶段 data_json 存配置 K、实际条数、elapsed、有效范围及省略的 ID/理由等；较大清单转成带用途的正文引用。scores_json 保存有标签的原始值，例如 dense 的 distance 与 score、sparse 的 BM25、融合的两路名次与 RRF 分、重排的 provider score；未知值留空。rank 从 1 起，指该列表输出的位置，原有的业务 rank 单独保留。观察到的每一条候选与对应的 chunk_body 或 passage 引用在同一事务提交。final 的可见片段与 chunk 不同时单独引用。

**字节和引用。** digest 取 SHA-256(format 的 ASCII 编码 + 单个零字节 + 正文字节)。UTF-8 文本保留原换行，结构化消息按项目约定的确定性 JSON 编码保存，并保留数组顺序和原始字符串。读取先验长度和摘要。组件只序列化许可的业务字段，屏蔽认证头、token、凭证和模型私有推理；供应方实际返回的公开参数字符串可逐字保存。归档目录限制为服务账号可访问，路径须位于认可的 data_root 下，拒绝越界路径及符号链接绕行。用户提供的附件和需求原文按业务数据处理，保留到同一到期时间。

## 4. 多并发、提交和中断

1. 同一归档只允许一个写宿主。宿主持有随进程退出释放的操作系统文件锁，运行标识 owner_run 随启动生成。写锁对应的宿主代次须可核实。恢复结束后才发布本次 owner_run 的就绪状态。另一个宿主无法取得锁时报告占用，读取历史可以并行。进程内多项委托各自运行 Agent 循环，只在写 SQLite 的短事务处串行；模型/检索网络等待从不持有写事务。
2. 生产者按任务顺序提交不可变事件，事件键为 (task_id, event_id)。保留一个 SQLite 写入连接，按队列中已有的事件合并短事务，每批至多 32 条、约 1 MiB，单个超过 1 MiB 的事件独立提交。空闲时即开始处理。批失败后按原顺序逐条重试，由稳定键核对已提交事件，隔离损坏事件并保留其他任务。确认一律在事务提交后发出。同一 WAL 文件由 SQLite 串行接纳写事务，历史查询使用独立读连接。[SQLite WAL 并发](https://sqlite.org/wal.html#concurrency)
3. 业务答复在终态入队后立即返回 task_id 与 archive_status=pending。历史接口展示最近一次真实提交，初次写入前可能查不到，提交后可见 complete 或 partial。普通队列受事件数和字节数限制，最多为 128 个正在归档的任务预留终态位置，单个终态正文预算 512 KiB。达到上限时继续返回业务结果，归档上报 unavailable 或记录部分缺项。成功、可识别失败和超时路径均无需等待归档提交。候选的不可变原文在写线程进行 UTF-8 编码。仍可能发生变化的 JSON 内容在入队前保存快照。单次 CLI 在资源上下文内先刷出答复，退出前由宿主排空归档队列。关闭归档的宿主响应 disabled。
4. 任务结束时关闭该任务的采集入口，终态记录排在已接纳批次之后。终态事务同时写最终业务结果、缺项与到期时刻。所有适用的观察均落盘后才能标 complete；成功、失败、取消的**业务**任务均可有完整回放。中途丢过必需事件的任务保持 partial。取消时如后台检索仍在收尾，封存“至调用方截止时仍在执行”；晚到的 worker 回调计入诊断，不改终态、不复活已删记录，也不能标记为模型已收到。无法持久化到终态时，在可写恢复前保留宿主错误和上次已提交前缀。
5. 重启取得写锁后，只对前一宿主尚为 running 的记录做恢复。同一事务写 interrupted/partial、最后已知步骤和到期时间，以 last_activity_us 代替不可知的终结时刻。停机期间已超过留存窗口的任务立即隐藏，再交给批清理。退出宿主先停止接纳、封存已有任务并做有界冲刷，然后关闭连接和锁。服务不依据 PID 猜测另一个活进程已退出。只读命令先验证现有写宿主的锁、代次及就绪状态。仅该活跃宿主所属的 running 行可对外读取；无活宿主或恢复进行中时，列表隐藏遗留 running 行，直接读取返回 recovery_required，终态行仍可按期限查阅。再次启动写宿主即可按上述规则恢复，单独打开历史命令也不能无限期读到崩溃遗留的正文。

## 5. 配置、回放和删除

拟在应用 YAML 的顶层加入可省略的 trace 段，沿用现有可选 retrieval 配置的解析方式。加上序列化、模板和安装后装配验证。只有归档宿主使用这个配置。示意值为实施默认值，实际用户配置不在本次改动范围。[配置解析](../../naiyue_rag/core/application_settings.py) · [包内模板](../../naiyue_rag/resources/config.yaml)

```yaml
trace:
  enabled: true
  retention_days: 7
  database_path: traces/traces.sqlite3
  cleanup_interval_seconds: 3600
  cleanup_batch_size: 100
  max_tool_argument_bytes: 2048
```

max_tool_argument_bytes 控制 Agent 工具参数快照，设为 0 停止保存参数。检索阶段仍独立记录实际查询和过滤范围。

retention_days 为正整数，布尔值和非整数无效，算出的微秒截止须在 SQLite 整数范围内。每个任务在准入时冻结该值。普通任务从终态 UTC 时刻起计 **168 小时**；若配置 2 天，该任务计 48 小时。配置变更只影响此后接纳的任务。运行中任务不受 TTL 清理。摘要、候选、完整内容和故障轨迹同窗。

| 拟交付的本地 Python 接口 | 可观察的合同 |
|---|---|
| list_tasks(cursor, limit, filters)、read_task(task_id) | 列表按 (created_us DESC, task_id DESC) 稳定分页，支持终态和上游标识过滤。详情返回有序事件、父子关系和可取的正文引用。已接纳任务显示至本次已提交步骤。 |
| read_stage(task_id, stage_event_id, cursor)、read_payload(task_id, ref) | 阶段按 rank 分页；完整性、空结果、跳过和缺测分别显示。每次先检查所属任务的可见性和引用归属；同一 digest 被另一任务引用也不能借此读取已到期档案。 |
| export_task(task_id, destination) | 在一次一致性读快照内校验任务可见性与状态。运行中返回 busy。终态 complete 可导出待评审题；partial 仅能显式选择诊断导出，manifest 标明 diagnostic、缺失步骤与原因，样本导入端拒绝当作待评审题。文件含 manifest、schema、当时的配置与来源、回放所需的全部正文和摘要值。临时目录内写完并校验后原子发布；已存在的目标报冲突。完整样本的初始标注状态为待评审，导出物拥有独立生命周期。 |
| delete_task(task_id)、prune_expired(now_us, batch_size) | 手动仅删除具名终态任务，活跃返回 busy、已删返回 absent。自动清理按 (expires_us, task_id) 分批，返回删除任务数和实际回收正文数。只有取得对应档案写所有权的宿主执行变更。 |

拟为操作员提供本机入口 `python -m naiyue_rag.trace --config <配置> list|show|stage|export|delete|prune`。show/delete/export 要求单个 task_id，stage 另需 stage_event_id，export 另需目标目录，诊断导出须显式指定 --diagnostic。读操作可与服务同时执行；独立管理进程需要写锁，服务在用时返回 busy。运行期自动清理由服务内写入器负责。现有查证命令和 --candidate-trace 保持原用法，历史操作不注册为 Agent 工具。

**第 7 天边界。** 所有新的读操作，包括取正文、列表、阶段分页和导出，共用 `expires_us IS NULL OR expires_us > :now_us`。运行中另需满足第 4 节的活宿主条件。每次操作只取一次时钟。恰好到期即不可见，无需等下一次物理清理。已在边界前取得的一致性导出快照可完成；若删除先提交则新导出无法开始。按页读回的每一次新请求重新校验期限。

**清理事务。** 启动及之后每小时触发；每个事务最多 100 个到期终态任务，两批之间让出写入器。先选择该批 task_id 及其不同 digest，再删任务，外键级联删所属事件、候选和引用。仅在这一批涉及的 digest 中执行反连接删除零引用正文；查询走 refs_digest 索引，参数绑定。任务行和共享正文回收一起提交，崩溃后整批可重试。摘要同时过期；导出的评测样本继续独立保留。物理占用按主文件/WAL/SHM 和可复用页单列统计，删除成功按逻辑行数判定。

## 6. 表结构与保留边界的可执行实验

本段只检验上面的建库 SQL。在内存库构造 A、B、C 三项任务，B 用自定义 2 天窗口且比 A 晚结束，C 运行中。A 与 B 共享一段原文，A 另有一份独有附件。从仓库根目录运行下面的命令即可执行随后这段实验。

```sh
awk '/^```python$/{p=1;next} p && /^```$/{exit} p' docs/specs/0070-sqlite-trace-storage.md | .venv/bin/python
```

```python
import hashlib
import sqlite3
from pathlib import Path

spec = Path("docs/specs/0070-sqlite-trace-storage.md").read_text()
ddl = spec.split("```sql\n", 1)[1].split("\n```", 1)[0]
db = sqlite3.connect(":memory:")
db.execute("PRAGMA foreign_keys = ON")
def initialize(schema):
    with db:
        db.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")

try:
    initialize(ddl + "\nCREATE TABLE broken (;")
except sqlite3.OperationalError:
    assert db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone() == (0,)
    assert db.execute("PRAGMA user_version").fetchone() == (0,)
else:
    raise AssertionError("expected schema initialization to fail")
initialize(ddl)
assert db.execute("PRAGMA user_version").fetchone() == (1,)
day = 86_400_000_000
for task, retention, finish in [("A", 7, 0), ("B", 2, 6 * day), ("C", 7, None)]:
    db.execute("""INSERT INTO tasks(task_id, owner_run, created_us, last_activity_us,
        retention_days_snapshot, run_status, archive_status, finished_us, expires_us)
        VALUES (?, 'host', 0, ?, ?, ?, ?, ?, ?)""",
        (task, finish or 0, retention, "running" if finish is None else "completed",
         "recording" if finish is None else "complete", finish,
         None if finish is None else finish + retention * day))
    db.execute("""INSERT INTO events(task_id,event_id,seq,kind,state,occurred_us,batch_digest)
        VALUES (?, 'root', 1, 'task_start', 'ok', 0, 'fixture')""", (task,))
db.execute("""INSERT INTO events VALUES
    ('A','dense',2,'root','dense_completed','ok',0,'{}','fixture-dense')""")
db.execute("""INSERT INTO candidates VALUES
    ('A','dense',1,'doc-05','chunk-05','TC-05.md','fixture-sha','{}','{}')""")
for task, event, role, content in [
    ("A","dense","chunk_body",b"shared"), ("B","root","message",b"shared"),
    ("A","root","attachment",b"unique"),
]:
    key = hashlib.sha256(b"text\0" + content).hexdigest()
    db.execute("INSERT OR IGNORE INTO payloads VALUES (?, 'text', ?, ?)",
               (key, len(content), content))
    db.execute("INSERT INTO payload_refs VALUES (?, ?, ?, 1, ?)", (task, event, role, key))
db.commit()

def visible(now):
    return [row[0] for row in db.execute("""SELECT task_id FROM tasks
        WHERE expires_us IS NULL OR expires_us > ? ORDER BY task_id""", (now,))]

def prune(now):
    with db:
        expired = list(db.execute("""SELECT task_id FROM tasks WHERE expires_us <= ?
            ORDER BY expires_us, task_id LIMIT 100""", (now,)))
        touched = {row[0] for task in expired for row in db.execute(
            "SELECT digest FROM payload_refs WHERE task_id = ?", task)}
        db.executemany("DELETE FROM tasks WHERE task_id = ?", expired)
        for key in touched:
            db.execute("""DELETE FROM payloads WHERE digest = ? AND NOT EXISTS
                (SELECT 1 FROM payload_refs WHERE digest = ?)""", (key, key))
    return len(expired)

assert visible(7 * day - 1) == ["A", "B", "C"]
assert visible(7 * day) == ["B", "C"]
assert prune(7 * day) == 1 and prune(7 * day) == 0
assert db.execute("SELECT content FROM payloads").fetchall() == [(b"shared",)]
assert db.execute("SELECT count(*) FROM events WHERE task_id='A'").fetchone() == (0,)
assert db.execute("SELECT count(*) FROM candidates").fetchone() == (0,)
assert db.execute("PRAGMA foreign_key_check").fetchall() == []
assert visible(8 * day) == ["C"] and prune(8 * day) == 1
assert db.execute("SELECT count(*) FROM payloads").fetchone() == (0,)
print("PASS: atomic schema, seven-day boundary, override, active task, cascade, shared bytes, repeat cleanup")
```

## 7. 实施顺序与交付门槛

| 切片 | 先写的失败用例 | 接线与交付证据 |
|---|---|---|
| A · 单任务跨进程读回 | 旧配置省略 trace；一次合成 TC-05 问答，关闭宿主、改用新进程，只给归档路径读回。另测关闭归档、未知版本和首次建表中途注入错误后原库无残表且可重试。 | 在 storage 增加归档表、写入和基本读取；在 core/application_settings、包内模板、agent 宿主接线。问题、答案、版本、7 天截止可查；关闭时不建库，未知 schema 原样保留。 |
| B · 同一次检索的所有阶段 | dense 成功后 sparse 失败；融合淘汰、重排淘汰、重排关闭、预算省略各一例。以实际后端输入和输出作独立断言。 | 在 hybrid_search 的分支、reranking/core、response/builder 和可选候选观察者接线。逐项核对序位、分数类型、当时正文、真正发往后端的 passage 与 final；旧 schema 2 与评测输出兼容。 |
| C · 多轮工具和中断 | 同轮两个工具逆序完成、无效参数被修正、最后一轮没有工具、读取后取消、切换索引版本。 | 在 agent/runtime 模型和工具外层、serving 请求上下文接线。删除测试副本的旧索引与附件，断开模型，按第 1 节离线核对调用顺序、短参数、终态及最终证据正文。 |
| D · 管理、到期及样本导出 | 第 7 天前 1 微秒、恰好到期及之后；自定义 2 天、在途改配置、共享正文、手动删活跃任务、导出与清理竞争。 | 接本机读/管理入口、定时清理及 validation 导出。每个接口都遵守同一到期判断；导出独立可读，未评审样本不充当金标。 |
| E · 写失败与重启 | 模拟占锁、磁盘满、队列饱和、提交确认丢失、工具父事件写失败后再查另一个工具、崩溃超过留存期仅打开历史命令；取消后 worker 晚到；在事件及终态事务边界杀测试子进程。 | 故障可定位、已提交前缀可读、业务结果保持、状态与实际缺项一致；重复事件与重复清理无副作用。覆盖单写宿主与跨进程只读。 |
| F · 并发和安装后验收 | 单宿主 20 个调用方发 30 个并发委托、合计 60 次搜索，同时读历史并执行清理；首任务挂起时其余 29 项继续。 | 对照开/关归档，采 P95/P99、队列峰值和 WAL/磁盘峰值；正常组 30/30 完整且不串任务。按 100/400 委托每日两种情景估 7 天容量。执行全量回归、wheel/sdist、离源码安装，最后在公司 Linux 上跑同一协议。 |

验收明细及 P95 增量阈值沿用 [Spec0069 第 5 节](0069-sqlite-trace-replay-experiments.md#5-实验协议和通过标准)。A 是第一项可交付成果；B、C 可以在同一个已定义的事件合同上分别开发。A–F 的产品测试、打包和实机结果在各自落地后登记。回退通过宿主配置停用采集，现有索引及已存归档保留，归档库单独按版本只读打开。

## 8. 首轮实现及本机证据

- 归档写端由 Agent 宿主装配，RAG 利用请求上下文将阶段观察传过服务线程与并行召回分支。离线命令入口为 `python -m naiyue_rag.trace`。事件、候选、正文与引用同批持久化，历史页按需读正文。普通配置省略 `trace` 即采用 7 天。
- 30 项脚本化 Agent 并发中，首个任务挂住时其余 29 项完成并可回放，随后首个任务可取消并读回取消终态。另一次通过真实共享检索调度和本地合成语料执行 60 次搜索，30 项委托各有两个可独立回放的最终阶段，期间可同时读历史。稀疏分支失败的试验仍能查询稠密分支候选。脚本化 Agent 和检索端实验均无真实模型网络依赖。
- Mac 上脚本化两轮模型的单实例对照，各组预热后 10 批 × 30 项。归档关闭的 P50/P95/P99 为 34.41/36.46/36.49 ms，开启为 84.68/93.17/94.26 ms，P95 增量 56.71 ms。开启组 300 项均返回 complete。该运行的 SQLite 文件、WAL、SHM 和锁文件合计峰值 8,253,313 字节，样本重复使用短文本。
- 用注入时钟模拟 9 天，每天 100 或 400 项，每项存三条事件和一段 8 KiB 正文。第 7 至第 9 天始终分别保留 700 或 2,800 项。到第 9 天，正文全部复用时归档文件合计约 5.0/7.6 MiB，每项都有独立正文时约 11.9/34.6 MiB，均含 WAL、SHM 和锁文件。实际知识库的候选数量、长度与复用率会影响公司 Linux 上的容量，需在目标机器与真实材料上测量。MCP 入口属于后续接线。
- 本轮全量仓库测试执行 `PYTHONPATH=data/spec0068/optional .venv/bin/python -m pytest -q tests`，启动时收集的 2,506 项全部通过，用时 545.54 秒。随后补齐的改动和新增用例按专项回归核对，主专项 138 项通过，最后一次 SQLite 专项 6 项通过。最终 wheel 和 sdist 构建与内容校验通过。源码目录外安装 wheel 后，单独启动回放 CLI 读回归档，输出 `complete 2 7 days`。

## 9. 异步返回和 SQLite 批写验证

Mac 使用相同的脚本化两轮 Agent，分别从旧源码副本和当前源码运行。每种模式两轮，轮转执行顺序。每轮预热后 10 批 × 30 委托，读取每批 30 份档案验证完整性。答复延迟计至 Agent 返回，排空时间从最后一个答复计至关闭归档宿主。计数包含启动清理的短事务。

| 模式 | 答复 P95 | 末个答复后排空 P95 | 每轮事务次数 |
|---|---:|---:|---:|
| 关闭归档 | 46.27–46.93 ms | 0.00–0.01 ms | 0 |
| 原设计，每事件一事务并等待 | 83.39–95.20 ms | 0.61–0.66 ms | 3,010 |
| 对照组，只移除答复等待 | 59.55–59.84 ms | 24.79–25.83 ms | 3,010 |
| 入队即返回、批写及固定工具定义复用 | 56.53–57.13 ms | 8.59–8.74 ms | 110 |

本地回归使用线程事件将 SQLite 的终态写入挂起。在释放挂起之前检查业务端和单次 CLI 交付答复，随后核对归档完整性及返回对象与正文快照的独立性。另验证排队后续请求无法耗尽终态预留容量，批内故障会隔离至具体事件。真实模型、长正文及 Linux 磁盘上的延迟和积压仍需目标机器数据。

本轮 `PYTHONPATH=data/spec0068/optional .venv/bin/python -m pytest -q tests/test_sqlite_trace.py tests/test_knowledge_agent_loop.py tests/test_knowledge_access.py tests/test_application_settings.py tests/test_distribution.py tests/test_hybrid_search.py tests/test_reranking.py` 通过 144 项，用时 70.94 秒。wheel、sdist 构建与内容审计通过。源码目录外安装的 wheel 在挂起 SQLite 写入时返回 pending，释放后读回 complete，期限为 7 天。

## 10. 当前留存范围及容量复测

新写入的任务在根事件标注 `capture_profile=retrieval_and_calls`。历史仍按原有表和字段读回。该模式下的 `complete` 表示第 2 节所列资料完整归档。

同一组 Mac 本机样本复测，以第 10 条之后、写入宿主关闭后的 SQLite 主库增量为口径。30 条短检索档案全部完整，各保留 37 条候选记录，平均每条从 80.8 KiB 降至 63.6 KiB。60 条六次合成工具调用且回执各不相同的样本，平均从 774.48 KiB 降至 18.72 KiB。后者只测生成阶段工具回执的剔除，真实检索路径还要计入保留的候选和证据。

`PYTHONPATH=data/spec0068/optional .venv/bin/python -m pytest -q tests/test_sqlite_trace.py tests/test_knowledge_agent_loop.py tests/test_knowledge_access.py tests/test_application_settings.py tests/test_distribution.py tests/test_hybrid_search.py tests/test_reranking.py` 通过 146 项，耗时 71.24 秒。随后运行的 5 项专项也验证了设为 0 的关停参数场景。wheel 与 sdist 构建及内容审计通过。源码外安装 wheel 后，SQLite 中可核对 2 轮模型、1 次工具以及预期的归档正文种类。

## 11. 写入故障恢复

事件入队时取得独立的元数据和候选快照。SQLite 全库故障使用批级重试。仅对单事件数据错误回退到逐条隔离。终态写入失败时，在原任务的录制名额内保留一条有界补记，按原完成时刻写入业务终态和 partial。保存库恢复后可在同一宿主补记并开始正常留存计算，业务答复无需等待。关闭时持续保护排空及锁释放，随后传播调用方取消。

本轮故障回归覆盖存储恢复后补写终态及原到期时间、批级忙锁仅尝试两次而且没有逐条回退、关闭连收两次取消仍排空并释放锁、调用方修改参数后快照保持原值，以及快照编码失败时仍交付答案。修订写入路径后，最终 SQLite 与 Agent 专项 30 项通过，wheel 及 sdist 构建和内容审计通过。

## 回放字段修订

模型响应事件记录供应方已返回的输入、输出和总 token 数。无用量响应保留空值。检索准备事件的 `embedding_input` 保存实际送往 Dense 编码器的文本，包含查询前缀。用可控模型和非空前缀核对落盘数据。
