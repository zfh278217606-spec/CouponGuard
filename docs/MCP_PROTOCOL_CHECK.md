# MCP 协议规范逐项核对（2025-06-18）

#嘉立创EDA AI生态热身赛

本页记录 CouponGuard MCP 服务端（`mcp_server.py`，stdio 传输）
对照 MCP 官方规范 2025-06-18 与 JSON-RPC 2.0 的逐项核对结果，
以及核对后发现并修复的两处违规（v0.94）。

核对来源（2026-12-31 在线读取）：

- MCP 规范 2025-06-18 基础协议
  <https://modelcontextprotocol.io/specification/2025-06-18/basic>
- 生命周期
  <https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle>
- 传输（stdio）
  <https://modelcontextprotocol.io/specification/2025-06-18/basic/transports>
- Tools
  <https://modelcontextprotocol.io/specification/2025-06-18/server/tools>
- JSON-RPC 2.0 <https://www.jsonrpc.org/specification>

## 核对表

| # | 规范条目（2025-06-18） | 要求 | 本实现 | 结论 |
| --- | --- | --- | --- | --- |
| 1 | 基础协议：消息必须符合 JSON-RPC 2.0 | 每条消息 `jsonrpc == "2.0"`、有字符串 `method` | 不符回 `-32600 Invalid Request` | 符合 |
| 2 | 请求 ID 必须是字符串或整数，**MUST NOT** 为 null（比 JSON-RPC 更严） | 拒绝 null / bool / 小数 / 容器 | v0.93 之前照常执行并回显非法 id；v0.94 回 `-32600` 且响应 id 为 null | 已修（v0.94） |
| 3 | 通知 MUST NOT 带 id，接收方 **MUST NOT** 回响应 | 无 id 的消息不回包 | v0.93 之前对无 id 的 `ping` / `tools/list` / `initialize` / `tools/call` 回了 `{"id": null, ...}`；v0.94 起无 id 一律按通知处理、不回包，`notifications/*` 直接忽略 | 已修（v0.94） |
| 4 | 响应必须带对应请求 id，`result` 与 `error` 二选一 | 互斥、同 id | `_result` / `_error` 分设，id 回显合法请求 id | 符合 |
| 5 | 错误码必须为整数 | `-32700` 解析错误、`-32600` 非法请求、`-32601` 未知方法、`-32602` 非法参数 | 全部使用 | 符合 |
| 6 | stdio：消息按换行分隔，MUST NOT 含内嵌换行 | 一响应一行 | `emit` 对 `json.dumps` 结果写单行（文本内换行已转义），逐行读入 | 符合 |
| 7 | JSON-RPC 消息 **MUST** UTF-8 编码 | stdin/stdout 均 UTF-8 | v0.91 起 `emit` 直写 `stdout.buffer` UTF-8 字节，`main` 把 stdio `reconfigure` 为 UTF-8（Windows cp936 控制台曾崩） | 已修（v0.91） |
| 8 | 服务端 **MUST NOT** 向 stdout 写非 MCP 消息；日志走 stderr | stdout 仅协议行 | `_log` 写 stderr，stdout 只有 `emit` | 符合 |
| 9 | stdio 关闭：客户端关闭 stdin 后服务端退出 | 读到 EOF 退出 0 | `serve` 空行跳过、EOF `break` 返回 0 | 符合 |
| 10 | 生命周期：初始化阶段 MUST 为首个交互；客户端 SHOULD NOT 在 initialize 响应前发其它请求 | — | 服务端**不强制**首包必须为 initialize（宽松接受先到的 `tools/list` 等，与部分 SDK 一致）；不阻塞互操作 | 说明（宽松，不视为违规修复项） |
| 11 | initialize 响应必须含协议版本、能力、实现信息；版本协商：支持请求版本则回同版本，否则回自己支持的最新版 | 本端支持 `2025-06-18` / `2025-03-26` / `2024-11-05`；请求版本在列表回同版，否则回最新 `2025-06-18` | 已实现（`SUPPORTED_PROTOCOL_VERSIONS`） | 符合 |
| 12 | 支持 tools 的服务器 **MUST** 声明 `tools` 能力 | `capabilities.tools` 存在 | `{"tools": {}}`（不声明 `listChanged`，也不推送列表变更通知） | 符合 |
| 13 | `tools/list` 返回 `{tools:[{name, description, inputSchema}]}`，分页可选 | 单页 3 工具 | `check_board` / `explain_rule` / `list_rules` 均带 `description` 与 `inputSchema`；无 `nextCursor` | 符合 |
| 14 | `tools/call` 返回 `content` 内容数组与可选 `isError`；结构化输出（`structuredContent`/`outputSchema`）为可选 | 文本内容 + `isError` | `content:[{type:"text", ...}]`、工具失败 `isError:true`；不提供 `structuredContent`/`outputSchema`（JSON 文本兼容旧客户端） | 符合 |
| 15 | 错误分两类：协议错误用 JSON-RPC error（未知工具、非法参数）；工具执行错误用结果 `isError:true` | 未知工具/参数非对象 → `-32602`；执行失败 → `isError` | 已按此区分 | 符合 |
| 16 | `ping` 工具：请求回空结果 `{}` | 带 id 的 `ping` 回 `{}` | 已实现；v0.94 起无 id `ping` 按通知不回包 | 符合 |
| 17 | 取消通知 `notifications/cancelled` 等：服务端忽略即可 | 不回包 | 所有 `notifications/` 方法返回 None | 符合 |
| 18 | JSON-RPC 批量（数组）：2025-06-18 已移除批量支持 | 数组消息按非法请求拒绝 | 非对象消息回 `-32600` | 符合 |
| 19 | 畸形消息：解析错误 `-32700`；请求行上限自定 | 坏 JSON 回 `-32700`；单行上限 1,000,000 字符，超长回 `-32600` 并丢弃该行剩余后恢复协议流 | 已实现（`MAX_REQUEST_CHARS`） | 符合 |
| 20 | `_meta` 为保留字段，实现不得对保留键作假定；进度通知（`progressToken`）为可选 | 忽略 `_meta`/`progressToken`，不发送进度 | 已忽略；工具调用为同步返回，不产生进度通知 | 符合 |
| 21 | Streamable HTTP、resources、prompts、logging、sampling、elicitation、completions | 可选能力 | 未实现（stdio-only 服务器，capabilities 未声明这些能力） | 范围外 |
| 22 | Tools 安全建议（服务器 MUST）：校验输入、访问控制、限流、输出清理 | 输入校验、路径白名单、无外部命令 | path 白名单 `--allow-root`/`COUPONGUARD_MCP_ROOTS`、枚举/范围校验、输入大小上限、字段/文本预算；本地 stdio 单进程无远程调用面，**未做**速率限制（本地 stdio 无远程入口） | 大部分符合，限流说明 |
| 23 | 请求 ID 在同一会话内不得重复使用 | 客户端责任 | 服务端无状态、不检查重复 id | 说明（客户端责任） |

## 本轮发现并修复的两处违规（v0.94）

1. **通知被回包**：v0.93 及之前，无 id 的消息（如 `{"jsonrpc":"2.0","method":"ping"}`、
   `{"jsonrpc":"2.0","method":"tools/list"}`）会被当作请求，输出
   `{"jsonrpc":"2.0","id":null,"result":...}`。规范第 3 条要求接收方对通知
   **不得**回包，响应也不得凭空出现 `id: null`。v0.94 起无 `id` 的消息一律按通知
   处理并返回 `None`（不回包），`notifications/*` 仍直接忽略。
2. **非法请求 ID**：v0.93 及之前，`id` 为 `null` / `true` / `false` / `1.5` / 数组 /
   对象时照常执行并回显。规范第 2 条要求请求 ID 必须是字符串或整数、不得为 null。
   v0.94 起非法 ID 回 `-32600` 且响应 `id` 为 `null`（JSON-RPC 对无法识别 id 的错误
   响应规定）；合法字符串/整数 id 行为不变。

两处均由 `tests/test_mcp_protocol_v094.py` 3 例回归覆盖；
真客户端联调见 [MCP 冒烟与真客户端联调证据](MCP_EVIDENCE.md)。
