# Spec0077 · 在开发机指定 IP 上提供 MCP

## 使用场景与入口

主测试 Agent 在另一台机器，通过 Streamable HTTP 访问 Linux 开发机上的 `/mcp`。沿用 [MCP 查证与取消](0071-knowledge-agent-mcp.md)及 [Git 同步权限](0072-git-knowledge-sync.md)。新增监听配置只归这个 MCP 进程所有。服务监控页面见 [Spec0076](0076-service-monitoring-dashboard.md)。

原入口把 `service.host` 传给 Uvicorn。这个值只允许回环，外层应用和 SDK 也都只接收回环 Host。仅修改监听地址会让客户端连得上 TCP，却在 MCP 初始化时收到 403。

## 配置与数据流

在传给 `--config` 的应用 YAML 中增加可选顶层段。下面的 IPv4 是文档示例，使用时替换为开发机网卡的实际 IP。

```yaml
mcp:
  host: "192.0.2.18"
```

1. `load_application_settings` 读入一个明确的 IPv4 或 IPv6 地址并规范化。缺省时为 `127.0.0.1`，旧 YAML 可直接运行。IPv6 在 YAML 中用不带方括号、不带作用域的地址。空值、域名、URL、通配监听、组播及 IPv4 有限广播地址均在启动前报配置错误。操作系统负责验证本机是否拥有指定地址。
2. `python -m naiyue_rag.agent.mcp --config CONFIG --model MODEL --port PORT` 保留原有必填端口，合法范围 1–65535。Uvicorn 监听同一地址与端口，应用及 MCP SDK 共用由它们生成的 Host 许可表。绑定失败由 Uvicorn 报错退出。用户修正网卡地址或端口后重启即可。
3. 指定网卡时 HTTP Host 应等于 `IP:PORT`。IPv6 为 `[IP]:PORT`，按地址值匹配，允许同一地址的长写、短写和大小写。通过后按规范写法传给 SDK。端口 80 也接受省略端口的标准 HTTP 写法。缺省回环继续兼容代理转发的 `localhost` 或 `127.0.0.1` 及合法数字端口。拒绝多个 Host、其他地址或端口、浏览器 Origin。普通与同步 Bearer 凭据的授权分工沿用原实现。
4. `service.host` 继续管理本机独立的检索管理 HTTP。它的配置握手指纹只取原来的配置投影，调整 MCP 网卡不会使管理客户端和已运行的检索服务失配。已有知识库、模型注册表、索引和 Trace 可直接复用。

## 交付文件与验收

| 范围 | 实现位置 | 可观察结果 |
| --- | --- | --- |
| 配置与兼容性 | `core/application_settings.py`、`resources/config.yaml`、`service_protocol.py` | 旧配置、导出再加载、IPv6 规范化、非法值报错、修改 MCP 地址前后的管理指纹 |
| 监听和协议 | `agent/mcp.py` | 同一组地址同时驱动 Uvicorn 和两层 Host 校验 |
| 回归 | `tests/test_application_settings.py`、`tests/test_knowledge_mcp.py` | 由真实 main 开始读取配置，SDK 发现和查证成功，无凭据 401、错误 Host 或 Origin 403，普通凭据无同步权限 |
| 操作说明 | 项目 README、本 Spec | 开发机和调用机分别执行下列步骤，检查正确性与回退 |

## 开发机验收

1. 在 Linux 上用 `ip -br addr` 找到调用机可达的内网 IP，在现有应用 YAML 加入上面的 `mcp` 段。保留当前模型别名和已配置的环境变量 `NAIYUE_RAG_MCP_TOKEN`。
2. 重启 MCP。例如 `python -m naiyue_rag.agent.mcp --config ~/.naiyue-rag/config.yaml --model MODEL --port 8765`，把 MODEL 替换成已注册的聊天模型 ID。用 `ss -ltn 'sport = :8765'` 检查监听的具体网卡地址。
3. 在调用机把主 Agent 的 Streamable HTTP URL 指向 `http://192.0.2.18:8765/mcp`。可先运行 `curl -i http://192.0.2.18:8765/mcp`，不带凭据时预期是 HTTP 401 和 `mcp_unauthorized`，这一步只验证跨机 HTTP 已到达 MCP。然后在主 Agent 按现有方式注入 `Authorization: Bearer <MCP 凭据>`，先发现工具，再用 `investigate_knowledge` 查一个已入库的问题，核对答案和来源。跨机直连 HTTP 适用于受信内网；需加密的链路沿用 Spec0071 的 HTTPS 代理。
4. 回退时将 `mcp.host` 设回 `127.0.0.1` 并重启 MCP，调用方改回原 URL。整个操作无需重新摄取。

## 本机验证记录

- 修前，旧解析器拒绝新增的 YAML 段，已有 MCP 对带有效凭据的网卡 Host 返回 403。后续回归复现了 SDK 对同一 IPv6 不同合法写法的字符串匹配差异；修正后，大写、完整八组及 IPv4 映射的等价写法都能发现工具。
- `python -m pytest -q tests/test_knowledge_mcp.py tests/test_application_settings.py tests/test_sqlite_trace.py` 得到 `88 passed`。覆盖两个监听入口的配置边界、旧管理握手、查证与取消、同步凭据、IPv4/IPv6 及端口 80。
- 全量覆盖 `tests/test_*.py` 的 138 个文件，按文件名排序后分四组运行 pytest，分别为 606、693、742、563 项通过，合计 2,604 项通过。
- `python -m build` 与 `scripts/inspect_distribution.py --expected-version 0.3.0` 通过。源目录外安装本地候选 wheel，使用其启动入口，在 Mac 实际非回环网卡 IP 和临时端口启动 Uvicorn，官方 MCP 客户端初始化、列工具、调用查证并核对返回值均成功。模型和索引使用受控宿主替代。IPv6 的展开写法在已安装 wheel 的 SDK 应用层验证。公司 Linux 的跨机路由与真实知识库调用按上一节现场核验。
