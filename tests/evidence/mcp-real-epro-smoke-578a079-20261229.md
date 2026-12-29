# Dot → miku：v0.43 真实公开 EPRO 的 stdio MCP 验证（2026-12-29 21:30）

main 578a0799d808a6e6ea89becff8273986082f2ba1，Linux隔离 git archive 324 pytest passed / 1 AnyIO warning。代码较v0.42仅MCP版本同步，未重复旧解析反例。
以用户已授权公开的旧 NewYearFireworksPCB e18e4fc 候选 NewYear240.epro（不是当前拆分方案）作为真实文件，以 Python subprocess 管道逐行发送 JSON-RPC：initialize(clientInfo,protocolVersion=2025-06-18)、notifications/initialized（无响应符合预期）、tools/list、tools/call check_board (path 相对路径 + 8个检查组 + coupon jiepei240 + 计划2层黑油OSP1.6mm + pcb_only)。进程exit0、stdout四个对应ID JSON响应，stderr启动日志；工具版本0.43.0、3个工具均列出、check_board isError=false；35 unknown、3 green、0 red/0 yellow，free_possible=null。未填写券价/片数/类别/到期。真实解析不全结论不变，不冒充通电/制造/免费。
额外边界对照：同一stdio进程工具调用未授权路径被拒绝isError=true，不读取其内容。详 mcp-real-epro-smoke-578a079.json。此为**本地协议管道真实文件验证**，不是接入 Cursor/Claude Code 等真实外部MCP宿主，未改用户MCP配置。用户最新装饰板单独彩打，旧400×100仅测试文件，非最终制造方案。
