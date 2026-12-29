# CouponGuard 隐私说明

#嘉立创EDA AI生态热身赛

一句话：**工程文件只在本机解析，不上传；无遥测、无账号、
无云端。** 下表逐项对照当前代码核实（v0.19，2026-12-29），
未实现的一律标「规划」，不写成已有。

## 逐项核实表

| 声明 | 状态 | 代码依据 |
| --- | --- | --- |
| 纯本地运行，零第三方依赖 | ✅ 已实现 | 全仓仅 Python 标准库；无 `requests`/`urllib`/`socket`/`http.client` 等网络模块导入（grep 全仓 `.py` 核实） |
| 工程文件不上传 | ✅ 已实现 | 解析器只读本地文件（`eprj3_parser.py` 的 `open(...,"rb"/文本)`、`.epro` ZIP 内存只读不落盘）；无任何发送代码 |
| 无遥测/埋点/崩溃上报 | ✅ 已实现 | 无 analytics/sentry/telemetry 代码；不写日志文件（MCP 日志走 stderr，`mcp_server.py`） |
| 无账号、无登录、无云同步 | ✅ 已实现 | 无账号体系代码；规则在本地 `rules.toml`，不联网更新 |
| HTML 报告离线单文件 | ✅ 已实现 | `html_report.py` 内嵌 CSS、无 http/https 外链、无外部 src/href；只在用户显式 `--html <path>` 时写本地文件 |
| MCP 只走本地 stdio | ✅ 已实现 | `mcp_server.py` JSON-RPC over stdin/stdout，不开端口；路径白名单（默认 cwd+仓库目录，`--allow-root`/`COUPONGUARD_MCP_ROOTS` 追加） |
| 唯一子进程：探测官方 CLI | ✅ 已实现（如实披露） | `drc_bridge.probe_lceda()` 仅在显式 `--official-drc` 时对 PATH 中的 `lceda-pro` 等候选跑 `--help`（超时捕获），不传工程数据；官方 DRC 内部 API 通道尚未接通，无 raw 时灰灯 |
| 环境变量读取 | ✅ 已实现（如实披露） | 仅 `COUPONGUARD_MCP_ROOTS`（MCP 白名单追加），不读其他环境变量、不外发 |
| 写文件范围 | ✅ 已实现 | 仅用户显式指定的 `--html` 报告路径与 demo 输出目录；不写缓存/配置到用户目录 |
| 报告含工程信息，分享需自查 | ⚠️ 用户责任 | 报告含位号/网络名/坐标等工程内容；公开分享前请自行脱敏（Issue 模板已含脱敏提醒） |
| 规则/价格在线更新 | 📋 规划（未实现） | 当前 `rules.toml` 与价格快照均为本地文件、人工核对回填；若将来做在线更新，将在此先声明来源与开关，默认不静默联网 |
| 可选匿名使用统计 | 📋 规划（未实现） | 当前无；若将来引入，必须默认关闭、显式 opt-in，并在此列明采集字段 |

## 用户自查方法

- 断网运行全部功能（CLI/HTML/MCP/benchmark/demo）均可完成。
- `grep -rnE "urllib|requests|socket|urlopen" --include="*.py" .`
  应无网络调用命中（测试中的 `subprocess` 仅本地跑 CLI）。
