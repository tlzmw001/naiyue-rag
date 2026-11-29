# Spec0071 · 知识库 Agent 的 MCP 常驻入口

承接 [Spec0068 D](0068-knowledge-agent-runtime.md#8-开发顺序与评审验收)。本小片接入查证和取消。Git 同步由后续小片实现。

后续 [Spec0077](0077-mcp-network-binding.md) 在原有回环与 HTTPS 代理方式上增加了指定网卡 IP 的直连方式。

- 入口 `python -m naiyue_rag.agent.mcp --config CONFIG --model MODEL --port PORT`，使用官方 MCP 2.3.0 Streamable HTTP SDK，兼容主测试 Agent 同版本客户端。每个进程的 ASGI 生命周期持有一个 Agent、检索服务和归档写入器。SDK 处理协议和流生命周期。
- `/mcp` 所有 HTTP 请求检查 `NAIYUE_RAG_MCP_TOKEN` Bearer 凭证。应用监听 127.0.0.1，校验 Host 并拒绝浏览器 Origin。内网由管理员经 HTTPS 反向代理转发并设置回环上游 Host。SDK 应用入口使用已有 HTTP 请求大小预算。MCP token 与原有本机管理接口凭证独立。
- `investigate_knowledge` 接收问题、可选文本附件、预期 revision、请求期限和客户端生成的 UUIDv4 请求 ID。返回任务 ID、请求 ID、答复、版本、来源及归档状态。MCP 业务错误只回传已知的稳定错误码。返回正文以 Agent 自身字节上限管理，来源根据估算的响应上限按原顺序裁切，并返回数量与裁切标记。
- `cancel_knowledge_task(request_id)` 取消同一共享团队入口下的活跃委托。重号在活跃期间返回 `agent_request_in_use`，结束后可复用。HTTP 响应流断开时传播取消到对应任务。Trace 用 UUID 请求 ID 关联上游调用与 Agent task_id。短期留存规则沿用 Spec0070。
- 先验证无凭证和非法 Host、SDK 发现及真实请求、任务 Trace 关联，再用主测试 Agent 客户端跑真实查证。并发验收使用可控模型测试 20 个客户端、30 个调用，以及连接中断后其他调用可继续。公司机上的真实吞吐单独记录。

## 调用与部署约定

服务启动前，把团队共享凭证注入进程环境变量 `NAIYUE_RAG_MCP_TOKEN`。使用 `python -m naiyue_rag.agent.mcp --config <正式配置路径> --model <该配置注册的聊天模型 ID> --port <监听端口>`。进程启动时创建一次 Agent、检索宿主和 Trace 写入器。同一服务进程最多接收 30 个活跃 Agent 任务，每次委托单独保存消息、工具预算与期限。底层检索的执行和等待上限仍由 RAG 配置控制。

主测试 Agent 的服务条目使用 `transport = "streamable_http"` 和以 `/mcp` 结尾的 URL。在 `allowed_tools` 中启用需要暴露给模型的工具，例如 `["investigate_knowledge", "cancel_knowledge_task"]`。通过 `headers_env` 映射 `Authorization` 到客户端进程的凭证变量，该变量的值包含完整的 `Bearer <token>`。如果用内网 HTTPS 代理，转发上游 Host 为回环地址和端口，保留 Authorization，关闭响应缓冲，并给 SSE 流配置覆盖 Agent 期限的代理读取超时。主测试 Agent 客户端自己的连接并发上限由其 MCP 配置控制，验多调用时按需要配置 `max_concurrency`。

`investigate_knowledge` 的 `timeout_seconds` 可缩短一次任务的执行时间，最大用时受宿主期限约束。需要从另一个连接取消时，由调用方预先生成 `request_id` 并传给查证工具，随后用同一个 ID 调用 `cancel_knowledge_task`。默认答复采用结构化字段，响应内容预算为 60 KiB。过长时保留全文答案和预算内靠前的来源，`source_count` 提供原数量。若单是答复就装不下，则返回 `agent_answer_limit`。启用 Trace 时，`pending` 表示已经进入后台归档队列；可通过请求 ID 关联观察最终落盘状态。

本片影响 MCP 入口与打包、Agent 宿主抽取、测试及文档。回退时停止新 MCP 进程即可，原有检索数据格式和 SQLite 表结构沿用已有实现。单次 CLI 继续使用同一个宿主入口。

## Mac 验收记录

- 真实回环 TCP，官方客户端同时保持 30 个活跃委托。20 个客户端中有多个客户端并发发起调用。卡住第一个任务后释放其余 29 个，全部先返回。单独验证重复活动 ID、显式取消、断流和后续查证。这里使用可控任务，以事件屏障证明同时在途。
- 复用主测试 Agent 的实际 MCP 客户端、结果解析及已配置 GPT-5.5 对话适配器，访问合成知识库与本机 Ollama embedding。带需求附件的 TC-05 用时 55.03 秒，答复定位到历史用例第 31 行，修正派生值为 2、6、8，保留基础字段 0.3、7.5、15。客户端收到 19 项来源、12,475 字节投影结果。响应先返回 `pending`，关闭服务后按上游 UUID 查到同一任务为 `completed / complete`。归档含 4 次模型调用、12 次工具尝试、3 条检索的候选与输出。回放发现 4 次精读的结束行超过实际文档行数，复跑均返回 `query_invalid_request`；Agent 用已有证据完成了答复。
- 本地 wheel 和 sdist 构建与内容审计通过。离开源码目录，在安装 wheel 的环境启动 MCP CLI，以合成 Chat Completions 端点完成一次通过正式模型注册表和实际 HTTP 的查证。公司 Linux 的模型配置、HTTPS 代理与真实吞吐待验。
- `.venv/bin/python -m pytest -q tests` 在装配已声明依赖的环境中得到 `2535 passed in 557.24s`。现行 MCP 和发行包专项复跑为 `9 passed`，依赖检查输出 `No broken requirements found.`。
