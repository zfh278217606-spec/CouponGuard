# CouponGuard MCP 冒烟与真客户端联调证据

#嘉立创EDA AI生态热身赛

## 状态（如实标注）

- **已实测**：本地 stdio 冒烟（2026-12-29，v0.43）。
  用管道向 `mcp_server.py` 逐行发送 JSON-RPC 请求、逐行读
  响应，跑通 `initialize` → `tools/list` →
  `tools/call check_board` 三步。
- **已实测（真客户端）**：官方 MCP Inspector CLI
  （`@modelcontextprotocol/inspector --cli`，2026-12-31，v0.91）
  作为外部客户端跑通 `tools/list`（3 个工具）与
  `tools/call check_board`（`examples/bga-trap.json`，退出码 0，
  约 2 秒，含 emoji 的 🔴 报告完整返回）。
- **已实测（真客户端，暴露 bug → v0.91 修复）**：Antigravity CLI
  （Google，`antigravity-client v1.0.0`，2026-12-31）经 stdio
  接入：`initialize` → `tools/list` → `tools/call check_board`
  均已发出，但 v0.90 服务端在 Windows 默认 cp936 控制台下响应
  含 emoji 时 `stdout.write` 抛 `UnicodeEncodeError` 崩溃，客户端
  等 3 分钟超时（`context deadline exceeded`）。v0.91 改为写
  UTF-8 字节并统一切 stdio 为 UTF-8 后，该账号配额已用尽
  （`RESOURCE_EXHAUSTED: Individual quota reached`），复验只到
  `initialize`（serverInfo 0.91.0）+ `tools/list` 正常，未复跑
  `tools/call`。
- **部分**：gemini CLI 作为客户端连上并完成 `initialize` +
  `tools/list`（`gemini-cli-mcp-client`，protocolVersion
  2025-11-25），但该版 gemini CLI 个人账号被 Google 停止支持
  （`This client is no longer supported for Gemini Code Assist
  for individuals`），未执行 `tools/call`。
- **未做**：Cursor / Claude Code 等端到端（模型自动选工具并
  完成调用）联调；不宣称「开箱即用接入任意智能体」。
- 协议版本：本端支持 `2025-06-18`（客户端报其他版本时回退）。
  Antigravity CLI 会先探 `server/discover`（2026-07-28 草案），
  服务端回 `-32601 未知方法` 后自动退回 `initialize`，流程正常。
  冒烟中 `initialize` 未传客户端版本时回退到 `2025-06-18`。

## 冒烟方法（可复现）

在仓库根目录执行（纯标准库，零依赖）：

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"check_board","arguments":{"path":"examples/bga-trap.json"}}}' \
  | timeout 10 python3 mcp_server.py
```

注意：`path` 受白名单约束（默认当前工作目录 +
`mcp_server.py` 所在目录），在仓库根目录运行即可读
`examples/` 下样本；工程在别处时启动加
`--allow-root <工程目录>` 或设环境变量
`COUPONGUARD_MCP_ROOTS`。

## 冒烟结果（2026-12-29 实测）

进程退出码 0，stdout 共 3 行 JSON-RPC 响应，启动日志
走 stderr（`[couponguard-mcp] CouponGuard MCP Server
启动（stdio）`），不污染协议流。

1. `initialize`（id=1）：返回 `protocolVersion`
   `2025-06-18`、`capabilities: {"tools": {}}`、
   `serverInfo: {"name": "couponguard", "version":
   "0.43.0"}`（v0.43 起；冒烟首测时为 0.39.0，
   本版已同步版本号）与中文 `instructions`。
2. `tools/list`（id=2）：返回 3 个工具
   `check_board` / `explain_rule` / `list_rules`，
   各带 description 与 inputSchema。
3. `tools/call check_board`（id=3，输入合成样本
   `examples/bga-trap.json`）：`isError=false`，
   报告结论为 🔴「免费券大概率失效 / 必须改版或付费」，
   命中 `[SMT-BGA-04]` 0.4mm BGA 球距废券级红灯与
   `[PCB-ENIG-FEE]` 沉金工艺费黄灯，并带
   「不能白嫖的部分」清单（纯白嫖判定 🔴 不能纯白嫖，
   价格未官方核对保持 unknown、引导去官网计价器核），
   与 CLI 同输入结论一致。

## 真客户端联调（2026-12-31，v0.90/v0.91）

### 1. 官方 MCP Inspector CLI（成功）

命令（仓库根目录；服务端纯标准库，Inspector 由 npx 拉取）：

```bash
npx -y @modelcontextprotocol/inspector --cli python3 mcp_server.py --allow-root . \
  --method tools/list
npx -y @modelcontextprotocol/inspector --cli python3 mcp_server.py --allow-root . \
  --method tools/call --tool-name check_board --tool-arg path=examples/bga-trap.json
```

结果（2026-12-31 实测，v0.91）：

- `tools/list` 退出码 0（约 2 s），返回 `check_board` /
  `explain_rule` / `list_rules` 三工具
- `tools/call check_board` 退出码 0（约 2 s），
  `isError: false`，`examples/bga-trap.json` 报告为 🔴
  （`SMT-BGA-04` 废券级红灯 + `PCB-ENIG-FEE` 沉金工艺费黄灯，
  与 CLI 同输入一致），`serverInfo` 0.91.0，规则 2026-12-29

### 2. Antigravity CLI（真客户端，暴露 v0.90 崩溃）

`agy mcp add couponguard python mcp_server.py --allow-root .`
后以 `agy --print` 非交互运行，客户端自报
`antigravity-client v1.0.0`、请求协议版本 `2025-11-25`：

1. `server/discover`（2026-07-28 草案）→ 服务端
   `-32601 未知方法`，客户端自动退回
2. `initialize` → 服务端回 `protocolVersion 2025-06-18`、
   `serverInfo 0.90.0`
3. `notifications/initialized` → `tools/list`（3 工具）正常
4. `tools/call` id=4 `check_board`
   `{"path":"examples/bga-trap.json"}` → **无响应**：服务端在
   Windows cp936 控制台下写含 🔴 的响应抛
   `UnicodeEncodeError: 'gbk' codec can't encode character
   '\U0001f534'`（本地同参数复现，rc=1）；客户端 3 分钟后发
   `notifications/cancelled`（`context deadline exceeded`）

修复（v0.91）：`emit` 直接向 `stdout.buffer` 写 UTF-8 字节，
`main` 启动时把 stdin/stdout/stderr 统一 `reconfigure` 为
UTF-8；`PYTHONIOENCODING=gbk` 下同请求不再崩、中文入参正确
解析（`tests/test_mcp_utf8_v091.py`）。修复后 Antigravity CLI
复跑只到 `initialize`（serverInfo 0.91.0）+ `tools/list`，
该账号当日配额用尽未完成 `tools/call` 复验。

### 3. 其他客户端尝试（未作为成功证据）

- gemini CLI：连接握手 + `tools/list` 成功；模型调用被 Google
  拒绝（个人版停止支持该客户端），未执行 `tools/call`
- Codex CLI 0.166：`codex mcp add` 注册后模型侧未拿到该 MCP
  工具（`initialize` 有响应但未进入 `initialized`/`tools/call`，
  模型改用 shell 直连 stdio 冒烟）；不计入真客户端工具调用证据

样本为合成验收案例（真实踩坑参数），不是真实工程；
真实 `.epro` 经 MCP 调用待 dot 复跑后补证据。

## 待补证据

- [x] 一家真实 MCP 客户端配置接入日志：官方 MCP Inspector CLI
  的 `tools/list` 与 `tools/call check_board` 退出码 0 记录；
  Antigravity CLI 协议握手/工具列表/`tools/call` 请求记录
- [ ] 端到端（模型自动选工具）真客户端调用成功：待 Antigravity
  CLI 配额恢复后复跑 `tools/call`，或接入 Cursor / Claude Code
- [ ] 真实 `.epro` 工程经 MCP `check_board` 的报告
  （脱敏，`--allow-root` 路径不入公开材料）
- [x] 协议版本与 MCP 官方规范逐项核对记录：见
  [MCP 协议规范逐项核对](MCP_PROTOCOL_CHECK.md)（2025-06-18 基础协议/
  生命周期/stdio/Tools 共 23 项；v0.94 修复「通知被回包」与
  「非法请求 ID」两处违规）
