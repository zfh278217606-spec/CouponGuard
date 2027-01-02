# CouponGuard 证据链索引

#嘉立创EDA AI生态热身赛

本页是「哪些结论有证据、哪些还待确认」的一页索引。每条标注
状态：**已验证**（有实测/官网原文）、**部分验证**（关键环节
已实测、仍有未定版项）、**待确认**（未核对，工具里报灰灯，
不写成事实）。合成样本与真实证据严格分开标注。

## 1. 官网逐券核对（已验证，2026-12-29）

来源：嘉立创领券中心 https://www.jlc.com/coupons 及帮助文档、
立创商城优惠券中心、3D 打印免费页，2026-12-29 只读核对
（未领券、未下单），v0.38 回填 `coupons.py`，`--coupons`
可逐项看来源与核对状态。

- OSP 免费打样券：1-6 层，尺寸 ≤10×10cm、免费 5 片，
  样板限量 2 层 ≤20 片 / 4-6 层 ≤10 片
- 沉金券：2-4 层及 6 层；符合限定券范围（含沉金面积 ≤20%）
  可按官网政策抵扣至0元，单面不支持；实收待核。旧 2/4/6 层
  ¥30/¥40/¥50 记录未获官网出处，不认定必自付或必为0元。
- 通用券：不限设计软件的免费打样券（OSP 通用券 1–6 层、
  沉金通用券 2–4 层与 6 层），与 EDA 专用券相对；
  上月 PCB 实付 ≥¥20 且订单已发货可领（未达 ¥20 只能领
  EDA 专用券），每月 2 张、30 天有效（2026-11-17 规则页
  与 2026-11-28 领券页复核，v1.05/v1.06 回填）
- 元器件券（立创商城）：¥15 满 ¥16 等档位（其余档位以券面为准）
- SMT 券：盲盒实际权益与适用范围以券面和下单页为准；
  经济型 SMT 三项元件红线见 [范围证据](docs/SMT_SERVICE_SCOPE.md)，
  不将服务不支持等同制板券失效。
- 3D 打印券：X 树脂免费券每月 1 张，尺寸 ≤100×100×50mm
- **查不到现行券种**：彩色丝印券、CNC 券在官网未找到现行
  说明，工具里如实标注「查不到」，不编造额度
- 活动券为活动记录口径，**待官网核对**

捷配三档（已验证，2026-12-29，v0.41 回填）：来源捷配官网
https://jiepei.com/Activity/newfree.html 只读核对。

- 240 档：单双面/铝基 5 片、样板费 ≤¥240
- 400 档：四层 3 片、样板费 ≤¥400，企业专享
- 600 档：六层 3 片、样板费 ≤¥600，企业专享
- 共同：每月领 2 张、企业每月可用 2 张/非企业 1 张、
  当月有效、不支持拼版、禁用开源复刻/键盘/工艺品/
  洞洞板/无电气连接板、板材不含铜基/高频/HDI/FPC/无卤

## 2. dot 真机证据（部分验证）

历史真机证据来自嘉立创 EDA 专业版 V4.1.140，原始脱敏证据保留在证据分支的 `tests/evidence/`（main 不含私人原件与账号信息）。当前技术门槛与固定公开证据见 [真实工程回归状态](docs/REGRESSION_STATUS.md)。下文 v0.11–v0.49 条目为历史验证阶段，不能代替最新回归。

已实测确认（v0.11 据此修复解析器）：

- 真实文件形态：`.eprj2` 为 SQLite；`.epro` 为 ZIP
  （含 `project2.json`、`*.epru`、`*.epsb`）；`.epru` 为
  JSON Lines 数组记录（COMPONENT/PAD/LINE/VIA/ATTR 等）
- 图层代码：1=Top、2=Bottom、3=TopSilkscreen、
  7=BoardOutline（旧候选）、11=MultiLayer；
  真实 .epro 板框 POLY layer=11（v0.42 据此提取）
- 坐标单位已定版（dot 实测，2026-12-29 复跑）：
  PCB 数组记录 1 单位=1 mil=0.0254mm（40×30mm 板
  POLY 原始 1575×1181、VIA 4119/2455.8/12 与 Gerber
  钻孔 104.6226/62.37732mm、T01C0.30480 严格相等）；
  旧 0.1 mil 表述撤回；DRC marker pos 单位独立不套用
- 官方 PCB DRC 结果为嵌套分类树（分类 → 叶子），
  归一化不得丢叶子（探针 `--require-flat` 作回归门禁）
- 真实工程跑通 CouponGuard 并输出分级报告；
  官方示例板（STM32 核心板）板框超 10×10cm 被正确判红

仍待 dot 复跑定版（工具里灰灯，不假绿）：

- PAD/LINE/VIA/NET 字段布局的逐下标含义
  （v0.42 已按 DOCTYPE/PCB 文档归属提取，完整性仍灰灯）
- pins 提取、官方 DRC 端到端调用通道
- 官方样本实为 X86 非 STM32，2366 元件封装缺失未改善

## 3. 假绿灯修复（已验证，v0.39）

dot 拿真实板（400×100mm、54 器件）与各版本做回归，
抓到十项「该灰/该红却报绿」的 P0 问题，v0.39 逐项修复，
新增 `tests/test_dot_regression_v039.py`（10 个）锁定：

- 层数下界：禁用模板层 `use:false` 不计、BOTTOM=2 计入
  （此前误判 33 层）
- `.epro` 成员无后缀时按内容嗅探（此前直解析 0 文档）
- 拼板/丝印/进阶/外壳检查：任一条记录核心字段不全报灰，
  已知红灯不被未核阈值或不完整条目吞掉
- 捷配券判定隔离嘉立创 100mm 红线（400×100 券内板
  不再误红）；缺数量/类目/到期或负值报灰，不再判可纯白嫖
- MCP `check_board` 接受 panel/silkscreen/advanced/mech
  检查组（此前拒绝）

修复后全套 308 个测试通过（v0.41 后 316 个）。dot 20:46
复跑确认多项 PASS 并指出剩余 5 项，v0.42 逐项修复
（SILK 红不吞/MECH 缺高度灰/LAYER 模板不计层/
.epro POLY layer11+DOCTYPE 归属/捷配 DRC 文案与平台名），
全套 324 个测试通过；v0.42 修复效果待 dot 再复跑，
未回报前不宣称「真实板全绿」。

## 4. MCP 接入（部分验证，v1.65 当前口径）（v1.66 修正端到端证据分级）

- 已实现：纯标准库 JSON-RPC over stdio，工具
  `check_board` / `explain_rule` / `list_rules`，支持
  下单参数、券种参数与各检查组；路径白名单
  （`--allow-root`）、单行请求上限、错误走 isError；
  MCP 与 CLI 同输入同结论有自动化测试覆盖（含版本/
  协议/UTF-8/官方 DRC/订单参数等专项）。
- 真实客户端证据（按层级区分，互不冒充）：
  - **官方 MCP Inspector CLI 2.21.0（v1.04 复验）**：作为外部客户端
    跑通 `tools/list`（3 工具）与 `tools/call check_board`
    （`examples/bga-trap.json`、`coupon=enig`、`bill=true`，rc=0，
    返回含 emoji 的 🔴 报告与 `bill`/`cost_breakdown`）。
  - **Codex CLI 0.166.0（model gpt-6.3-astra，无头 `codex exec`，v1.04）**：
    注册本地 stdio MCP 后模型自行发起
    `mcp: couponguard/check_board started → completed`，返回
    「🔴 免费券大概率失效 / 必须改版或付费；SMT-BGA-04 level=red；
    bill.admission=standard」，rc=0，约 19.9 s；属模型自动选工具
    的端到端真客户端成功。无头 `approval: never` 曾自动拒绝 MCP 调用，
    在 `[mcp_servers.couponguard]` 设 `default_tools_approval_mode="approve"`
    后放行（仅该服务工具），根因与修复见 `docs/MCP_EVIDENCE.md`。
  - **Antigravity CLI（v0.91 修复）**：曾发出 `initialize`/`tools/list`/
    `tools/call` 但 v0.90 在 Windows cp936 stdout 写 emoji 崩溃；v0.91
    改 UTF-8 字节后因账号配额耗尽只复验到 `initialize`+`tools/list`，
    `tools/call` 未复跑；gemini CLI 同样只完成 `initialize`+`tools/list`。
  - **Claude Code 2.1.358（v1.36）**：隔离 `CLAUDE_CONFIG_DIR` 注册后
    `claude mcp get/list` 显示 `√ Connected`，日志代理捕获
    `initialize`（clientInfo claude-code 2.1.358，请求协议 2025-11-25，
    服务端回 2025-06-18）→ `notifications/initialized` → `tools/list`
    （3 工具）；未登录（`no_credential`）未完成模型自动 `tools/call`，
    不计端到端模型调用成功。证据见 `tests/test_mcp_claude_evidence_v136.py`。
  - **Cursor 3.36.4（v1.28）**：隔离 profile + `.cursor/mcp.json` 下
    结构化日志记录 `Found 2 servers on startup`、`couponguard -> disconnected`，
    仅证明配置被发现/注册；临时 profile 未登录、未启动子进程、未进入
    `initialize`，进程退出清理，未动日常 profile。
- **待确认**：Cursor / Claude Code 尚未在登录的真实客户端内完成
  端到端模型工具调用；真实 `.epro` 经 MCP 调用未测；协议版本仍待
  与官方规范逐项核对。联调完成前不宣称「开箱即用接入任意智能体」，
  也不冒充实机/硬件安全认证。

## 5. Benchmark（合成口径与真实口径分开，v1.102.0 当前）

- 合成变异样本（`benchmark/RESULTS_SYNTHETIC.md`）：
  36 个变异样本 TP=34 / FN=2 / FP=0 / TN=30，
  Precision 1.000、Recall 0.944（Wilson 95% CI 见结果文件）；
  2 个漏检均为 stub 阈值未核对的 strict 灰灯，如实计入。
  缺陷按已知规则形态注入，只验证逻辑自洽，**不宣称真实工程检出率**。
- 真实公开样本（与合成分开计分，`benchmark/RESULTS_REAL.md`）：
  已登记 **20 块**第三方公开工程（12 个上游仓库，固定提交/
  SHA-256/许可，原件未改写）；v1.56 历史登记 findings 223 条
  （灰 **219/223=0.982**，Wilson95% [0.955, 0.993]，绿 4）；
  当前 v1.99.99 CLI 实测 findings **696 条全部 unknown（696/696）**，
  红黄绿均为 0，解析成功 20/20，最严重灯色与预期一致 20/20；
  预登记缺陷 0，Recall/Precision 无样本（不报 0/1），**不计算准确率**；
  提取率为记录识别口径而非准确率。
- 多 PCB 段样本当前实测：IOX-77 54 条 finding 全灰（含 45 条
  SMT 间距灰按 13 个审查组展示，机器 JSON 54 条全保留；提取
  3249/3551，记录识别率91.4954%而非准确率）；Micro-Profilometer 9 条全灰（提取 2297/2507
  不变）；旧 v1.32/v1.37 板框双绿仅为历史测量，已在
  `benchmark/real_samples.json` 备注标明。
- 规范见 `docs/REAL_BENCHMARK.md`；其余真实工程/作者副屏底板
  待接入（预案 `docs/BASEBOARD_TEST_PLAN.md`，结果未预设）。

## 6. 其他待确认清单（工具里一律灰灯）

- DFM/拼板/丝印/进阶/外壳等几何阈值：未逐条官网核对，
  strict 模式只报实测值
- I2C 地址表、BQ25640 外围要求：待逐器件数据手册核对
- 价格：除已核对的沉金工艺费等官网明码外，
  「不能白嫖的部分」价格一律 unknown，
  引导去官网计价器核，不估算
- 立项审核状态、演示视频：进行中，见 README 验收表
