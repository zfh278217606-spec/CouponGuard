# CouponGuard MCP 冒烟证据

#嘉立创EDA AI生态热身赛

## 状态（如实标注）

- **已实测**：本地 stdio 真客户端冒烟（2026-12-29，v0.43）。
  用管道向 `mcp_server.py` 逐行发送 JSON-RPC 请求、逐行读
  响应，跑通 `initialize` → `tools/list` →
  `tools/call check_board` 三步。
- **未做**：尚未与 Cursor / Claude Code 等真实 MCP
  客户端联调。本页是 stdio 冒烟证据，**不是**第三方
  客户端联调证据，不宣称「开箱即用接入任意智能体」。
- 协议版本仍待与 MCP 官方规范逐项核对；冒烟中
  `initialize` 未传客户端版本，服务端回退到本端最新
  支持版本 `2025-06-18`。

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

样本为合成验收案例（真实踩坑参数），不是真实工程；
真实 `.epro` 经 MCP 调用待 dot 复跑后补证据。

## 待补证据

- [ ] 一家真实 MCP 客户端（如 Cursor / Claude Code）
  配置接入截图/日志：配置片段、工具列表、
  `check_board` 真实工程调用请求与响应、退出状态
- [ ] 真实 `.epro` 工程经 MCP `check_board` 的报告
  （脱敏，`--allow-root` 路径不入公开材料）
- [ ] 协议版本与 MCP 官方规范逐项核对记录
