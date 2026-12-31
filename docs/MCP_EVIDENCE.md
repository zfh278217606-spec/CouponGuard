# CouponGuard MCP 冒烟与真客户端联调证据

#嘉立创EDA AI生态热身赛

## 状态（如实标注）

- **已实测（真客户端连接/握手，v1.36）**：Claude Code 2.1.358
  在隔离临时 `CLAUDE_CONFIG_DIR` 下注册本地 stdio MCP `couponguard`，
  `claude mcp get/list` 均显示 `√ Connected`，并通过透明日志代理捕获
  真实客户端发出的 `initialize`（clientInfo `claude-code` 2.1.358，
  请求协议 2025-11-25，服务端回 2025-06-18）→
  `notifications/initialized` → `tools/list`（返回 `check_board`、
  `explain_rule`、`list_rules` 3 工具）。该临时配置未登录
  （`claude -p` 返回 `no_credential` / `Not logged in · Please run
  /login`），未完成模型自动 `tools/call`，不计端到端模型调用成功；
  详见文末「Claude Code 2.1.358 ...」节。
- **已实测**：本地 stdio 冒烟（2026-12-29，v0.43）。
  用管道向 `mcp_server.py` 逐行发送 JSON-RPC 请求、逐行读
  响应，跑通 `initialize` → `tools/list` →
  `tools/call check_board` 三步。
- **已实测（真客户端）**：官方 MCP Inspector CLI
  （`@modelcontextprotocol/inspector --cli`，2026-12-31，v0.91；
  v1.04 用 Inspector 2.21.0 复验：`tools/list` 3 工具、
  `tools/call check_board` 带 `path=examples/bga-trap.json`、
  `coupon=enig`、`bill=true` 返回 `coupon_type`/`bill`/
  `cost_breakdown`，rc=0 约 2 秒）作为外部客户端跑通
  `tools/list`（3 个工具）与 `tools/call check_board`
  （退出码 0，含 emoji 的 🔴 报告完整返回）。
- **已实测（真客户端端到端：模型自动选工具，v1.04）**：Codex CLI
  0.166.0（model gpt-6.3-astra，`codex exec` 无头）注册
  `couponguard` MCP 后，模型自行发起 `mcp: couponguard/check_board
  started → completed`，返回「结论：🔴 免费券大概率失效 / 必须改版
  或付费；SMT-BGA-04 level=red；bill.admission=standard」，用时
  19.9 s、26,693 tokens、rc=0。此前 v0.90 的「模型没拿到工具」根因
  已定位：无头 `approval: never` 会以「MCP tool call requires
  approval, but approval policy is never」自动拒绝 MCP 调用；
  在 `~/.codex/config.toml` 的 `[mcp_servers.couponguard]` 下设
  `default_tools_approval_mode = "approve"` 即自动放行（仅该服务
  工具，无需绕过沙箱）。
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
- **部分（Cursor 3.36.4 配置发现，2026-12-31 v1.28）**：以
  `--user-data-dir` 指向隔离临时 profile 启动本机 Cursor 3.36.4，
  打开含 `.cursor/mcp.json`（`couponguard` stdio 服务，绝对路径
  `python.exe` + `mcp_server.py --allow-root <repo>`）的工作区；
  Cursor `window1/exthost/.../Cursor Structured Logs.log` 记录
  `[MCPService] Found 2 servers on startup` 与
  `Server status update: project-0-cg_cursor_ws-couponguard -> disconnected`、
  `State transition: project-0-cg_cursor_ws-couponguard none → disconnected`
  （metadata `serverName: couponguard`）——即 Cursor 已从项目配置
  发现并注册该 server，但临时 profile 未登录、未发起 Agent 请求，
  客户端停在 disconnected，未启动子进程，未进入 `initialize` /
  `tools/list` / `tools/call`；未改动用户日常 Cursor profile，进程
  已退出清理。本项只算「配置被发现」的部分证据，不计入真客户端
  工具调用成功；Claude Code 本机未安装，未测试。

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

## 可复现探针脚本（v1.67）

仓库提供纯标准库探针 `tools/mcp_stdio_probe.py`：通过真实管道启动
`mcp_server.py`，发送 `initialize` → `notifications/initialized` →
`tools/list` → `tools/call check_board`（默认 `examples/bga-trap.json`），
校验 3 行响应、协议版本、3 个工具、`isError=false` 及红灯
`SMT-BGA-04`/🔴，输出单行 JSON 摘要并以退出码 0/1 表示成功/失败。

```bash
python tools/mcp_stdio_probe.py
# 预期：{"ok": true, ..., "tools": ["check_board","explain_rule","list_rules"], "has_red_bga": true}
```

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

- [x] Cursor 3.36.4 项目配置发现记录（部分，v1.28）：隔离临时
  profile 下 MCPService 发现并注册 `project-...-couponguard`
  （status disconnected，未握手/未工具调用，不计入端到端成功）
- [ ] Claude Code / Cursor 已登录 Agent 会话内自动选工具并
  `tools/call check_board` 成功记录（本机：Cursor 仅 GUI/agent
  终端入口无无头 CLI，Claude Code 未安装）
- [x] 一家真实 MCP 客户端配置接入日志：官方 MCP Inspector CLI
  的 `tools/list` 与 `tools/call check_board` 退出码 0 记录；
  Antigravity CLI 协议握手/工具列表/`tools/call` 请求记录
- [x] 端到端（模型自动选工具）真客户端调用成功：Codex CLI 0.166.0
  （gpt-6.3-astra）2026-12-31 v1.04——`codex mcp add couponguard --`
  注册，`[mcp_servers.couponguard]` 加
  `default_tools_approval_mode = "approve"` 后，`codex exec` 模型
  自动调用 `couponguard/check_board` 并给出正确结论（详见下节
  「v1.04 Codex CLI 端到端工具调用记录」）；Antigravity CLI 与
  Gemini CLI 因配额/停止支持仍不计入
- [ ] 真实 `.epro` 工程经 MCP `check_board` 的报告
  （脱敏，`--allow-root` 路径不入公开材料）
- [x] 协议版本与 MCP 官方规范逐项核对记录：见
  [MCP 协议规范逐项核对](MCP_PROTOCOL_CHECK.md)（2025-06-18 基础协议/
  生命周期/stdio/Tools 共 23 项；v0.94 修复「通知被回包」与
  「非法请求 ID」两处违规）

## v1.04 Codex CLI 端到端工具调用记录（2026-12-31）

环境：Windows 11，Codex CLI 0.166.0（`%APPDATA%\npm\codex.cmd`），
model gpt-6.3-astra，`approval: never`，sandbox workspace-write。
CouponGuard v1.03.0（本轮起 1.04.0，MCP 代码无改动）。

注册（一次）：

```powershell
codex mcp add couponguard -- "C:\Users\Ra\AppData\Local\Programs\Python\Python313\python.exe" `
  "C:\Users\Ra\.bohrium\desktop\prod\sessions\362dc89d-381c-45f0-8580-b92fed5cf9f4\bohrium\CouponGuard\repo\mcp_server.py"
# 并在 ~/.codex/config.toml 的 [mcp_servers.couponguard] 段落补一行：
#   default_tools_approval_mode = "approve"
```

第一次（未加 approval 行）被拒的原文：

```
mcp: couponguard/check_board started
mcp: couponguard/check_board (failed)
MCP tool call requires approval, but approval policy is never
结论未获取。`check_board` 调用需要审批，当前审批策略 `never` 自动拒绝了此次调用。
```

加 `default_tools_approval_mode = "approve"` 后重跑：

```powershell
cd repo
codex exec --skip-git-repo-check -C . "<提示：只调用 couponguard MCP 的 check_board，path=examples/bga-trap.json，coupon=enig，bill=true，回报结论行与 SMT-BGA-04 级别>"
```

实际输出（节选，rc=0，19.9 s，26,693 tokens）：

```
codex
I’ll call `check_board` with your exact parameters and check the conclusion, rule level, and bill admission.
mcp: couponguard/check_board started
mcp: couponguard/check_board (completed)
codex
结论：🔴 免费券大概率失效 / 必须改版或付费
Yes, findings contain SMT-BGA-04 with level=red, bill.admission=standard.
```

要点：模型没有用 shell 读文件，只经 MCP 工具拿到带 emoji 的中文
报告并正确抽取结论、SMT-BGA-04 红灯与 `bill.admission=standard`；
证明 stdio 握手、工具发现、调用与 UTF-8 输出在真实客户端端到端
可用。样本为合成验收案例，不是真实工程；真实 `.epro` 经 MCP 调用
仍待 dot 补证据。撤销注册：`codex mcp remove couponguard`。

## Claude Code 2.1.358 真客户端连接与握手（2026-12-31，v1.36）

- 环境：本机 Node/npm 可用，临时目录安装
  `@anthropic-ai/claude-code@2.1.358`（`claude --version` 输出
  `2.1.358 (Claude Code)`）；未改动用户真实 Claude 配置，使用隔离
  临时 `CLAUDE_CONFIG_DIR` 与临时工作目录。
- 注册：`claude mcp add --scope local couponguard -- python
  C:\...\repo\mcp_server.py`（首轮直接注册）+ `claude mcp get
  couponguard` 返回 `Status: √ Connected`、`Type: stdio`；
  `claude mcp list` 输出 `couponguard ... - √ Connected`。
- 握手证据：为确认真实客户端不只是拉起进程，用临时透明日志代理
  （仅把 stdin/stdout 逐行 tee 到临时日志后转发给真实
  `mcp_server.py`，不改服务端代码）重新注册，`claude mcp get` 复测
  `√ Connected`，捕获到：
  1. 客户端先发 MCP 2026-07-28 的 `server/discover` 探测
     （id `server-discover-probe-1`），本服务未实现，返回
     `-32601 未知方法：server/discover`；
  2. 客户端回退标准 `initialize`：`clientInfo.name=claude-code`、
     `version=2.1.358`、请求 `protocolVersion=2025-11-25`；服务端
     返回 `protocolVersion=2025-06-18`、`serverInfo={name:
     couponguard, version: 1.35.0}`、`capabilities.tools`；
  3. 客户端发 `notifications/initialized` 与 `tools/list`（id=1），
     服务端返回 3 个工具：`check_board`、`explain_rule`、`list_rules`。
- 边界：`claude -p` 在隔离配置下返回 `is_error: true`、
  `api_error: "no_credential"`、`result: "Not logged in · Please run
  /login"`，因此**未完成** Claude Code 模型自动选工具并执行
  `tools/call` 的端到端调用；本地 stdio 冒烟、Inspector 2.21.0、
  Codex CLI 0.166.0 的模型调用证据见上文，不互相冒充。临时目录与
  代理仅用于取证，未写入仓库配置；真实账户未登录、未消耗额度。
