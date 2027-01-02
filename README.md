# CouponGuard：穷哥们的投板前最后一道检查

#嘉立创EDA AI生态热身赛

你是不是这样：嘉立创免费券领了，板子是 AI 帮你画的（或者抄的开源改的），
投板前心里没底——哪些工艺和券条件有据可核，哪些电气静态风险仍待确认？

问 AI？token 烧不起，它还可能一本正经地胡说「没问题」。
自己查？数据手册几百页，官网规则藏在犄角旮旯，谁有那功夫。

CouponGuard 就是给兄弟们省这份事的：普通检查工程文件扔进来，本地离线跑，
不烧 token、不上传、不联网，输出三类已检证据与待确认项：

1. **制板券与工艺限制筛查**：板框超没超 100×100、单/四/六层阻焊是不是绿油（双面板支持杂色）、沉金券要不要另付工艺费、板厚在不在免费范围（4/6 层仅 1.6mm）、小间距 BGA 是否触发经济型 SMT 服务限制（券面和制板工艺另核）——嘉立创 9 种券 + 捷配 3 档，官网逐条核对过。
2. **费用风险与待确认清单**：列明当前规则、依据与未知项，供使用者人工核对真实券面及结算页；不承诺实际报价或制造。
3. **有限电气静态提示**：检查已有证据和规则覆盖到的保护元件、引脚、电源及连接等线索；不认证电气连续性、真实温升或功能。

查不到的报**灰灯**；红灯是本次已检范围内的风险或服务限制，黄灯是已知费用或需留意事项，灰灯是证据不足。任何灯色都不是实际下单、制造、电气导通或安全认证。

一句话：**券是白嫖的，检查也得是白嫖的。**

> 真实事故：作者给 ESP32-P4 桌面副屏扩展底板选型时差点用上 0.4mm 球距 BGA 充电芯片——当时项目遇到扇出与下单风险；0.4mm 球距确实不支持经济型 SMT，但不能仅凭球距认定必须盘中孔/HDI 或普通 PCB 券失效；沉金的旧记录曾称工艺费自付（2026-12-29 下单页记录：2 层 ¥30 / 4 层 ¥40 / 6 层 ¥50；官网页面称「免费沉金打样」，金额出处待结算页实测）。两个坑都是下单页才暴露，CouponGuard 把这类发现提前到画板阶段。

## 一分钟上手

环境：Python 3.11+，零第三方依赖，无需 pip 安装。

```bash
git clone https://github.com/zfh278217606-spec/CouponGuard.git
cd CouponGuard
python3 couponguard.py examples/normal.json     # 正常板：🟢 全绿，退出码 0
python3 couponguard.py examples/bga-trap.json   # 0.4mm BGA 合成复现：🔴 经济型 SMT 不支持 + 🟡 沉金费待核，退出码 1
python3 couponguard.py project.epro             # 查你自己的嘉立创 EDA 工程（.epro/.epru/工程目录）
python3 couponguard.py --coupons                # 嘉立创 + 捷配券种目录（官网核对状态逐项标注）
```

## 灯色怎么读

| 灯 | 含义 | 你要做什么 |
| --- | --- | --- |
| 🟢 绿 | 本次已检规则未报告该项红、灰或黄灯 | 仍分别核验实际券资格、结算和工程/制造条件 |
| 🟡 黄 | 本次已检范围有注意或费用待确认项 | 核实实际券面、结算金额与工艺；不表示能加工或能下单 |
| 🔴 红 | 已知制板券限制、电路/可制造性问题或经济型 SMT 不支持 | 区分红灯范围；券面、特殊工艺和实际费用另核 |
| ⚪ 灰 | 数据缺失/阈值未核对，**查不了** | 补数据后复检；灰灯不等于通过 |

退出码：`0` 本次 findings 无红/灰（可含黄） · `1` 有红 · `2` 输入/规则错误 ·
`3` 无红但有灰（CI/脚本不得放行）。0 不等于可下单或制造通过。

**证据在哪**：官网逐券核对、dot 真机回归抓到的假绿灯及修复、
MCP/Benchmark 的真实状态，全部索引在 [EVIDENCE.md](EVIDENCE.md)；经济型 SMT、券种及费用的边界见 [SMT_SERVICE_SCOPE.md](docs/SMT_SERVICE_SCOPE.md)——
哪些已验证、哪些还待确认，一页说清，不拿合成数据冒充真实检出率。

## 真实场景与差异化

- **谁在用**：用嘉立创免费打样券/经济型 SMT 的个人开发者。作者自己的
  ESP32-P4 桌面副屏扩展底板就是第一个真实案例——选型时差点用了
  0.4mm 球距 BGA 充电芯片，下单前发现经济型 SMT 不支持及项目工艺风险，
  当时换 QFN 封装重选型；不把该个案推广为通用废券规则。CouponGuard 要把这类发现提前到画板阶段。
- **和官方 DRC 的区别**：官方 DRC 查电气/几何规则（间距、未连接等），
  不查「免费券还有效吗、经济型 SMT 接不接、要多付多少钱」。
  CouponGuard 查的是工艺与费用风险，两者互补，后续计划聚合官方 DRC
  结果并做中文归因，而不是复刻 DRC。
- **和下单页计算器的区别**：计算器要到下单时逐项试错才暴露费用；
  CouponGuard 直接读 `.eprj3` 工程文件，在画板阶段整理已证制板券限制、经济型 SMT 服务限制和费用待确认项；建议须按具体工程和实际工艺另核。
- **真实运行、不用预设结果**：检查基于工程文件实际解析（BoardIR），
  提取不到的字段明确报灰灯待确认。量化对比（相对人工逐项核对
  节省的时间、漏检率）将在真实工程验证后补入验收表，不预先编造。

## 用法

板子参数 JSON（手动填参数）：

```bash
python3 couponguard.py examples/bga-trap.json
```

嘉立创 EDA 专业版工程（纯标准库零依赖）：旧 `.eprj3` 文件夹工程，
以及 dot 真机证据（V4.1.140）确认的 `.epru` 数组记录与
`.epro` ZIP 工程包（v0.11，安全只读不落盘）：

```bash
python3 couponguard.py <工程目录>            # 或 .eprj3 索引 / 单个 .epcb2 / .esch2
python3 couponguard.py board.epru            # .epru 数组记录文档
python3 couponguard.py project.epro          # .epro 工程包（只解析 .epru + project2.json）
python3 couponguard.py <工程目录> --dump-ir  # 附带输出 BoardIR JSON
python3 couponguard.py <工程目录> --mode pcb_only
```

阻焊颜色、表面处理、层数和板厚按 **CLI > `--order-config` TOML >
JSON 输入字段** 的优先级读取。缺少参数时显示 ⚪ 灰灯，无红灯时
退出码为 3，其余检查照常。报告中的「下单参数溯源」和 JSON 的
`ORDER-PARAMS.provenance` 会列出每项来源。

工程中的 `LAYER_PHYS` 铜层计数仅供核对，可能涉及多个 PCB。
只有候选计数时，`PCB-LAYERS-6` 保持灰灯。请核实目标板后用
`--layers` 或配置文件声明层数。声明与候选不一致时提示 🟡，
低于工程中观察到的铜层代码数时提示 ⚪，仍按声明值判定。

```bash
python3 couponguard.py project.epro --solder-mask black \
    --surface-finish OSP --layers 2 --board-thickness 1.6
python3 couponguard.py project.epro --order-config examples/order-config.toml
```

盘中孔几何判定（v0.13，默认启用）：输入（工程 IR 或 JSON）带
`pads`/`vias` 坐标+半径时圆心距判定——过孔完全落入焊盘 🔴
废券级、部分重叠 🟡、相切不报；填孔状态（`filled` 字段）
未知附加 ⚪ 灰灯；几何数据不全/提取不完整 ⚪ 灰灯不假绿。
空间网格配对，避免焊盘×过孔两两 O(n²)。

规则文件（v0.4 规则引擎 TOML 化）：阈值、文案、券影响分级外置在
`rules.toml`，改规则不用改代码；解析用 Python 标准库 `tomllib`，
零第三方依赖（需 Python 3.11+）。

```bash
python3 couponguard.py examples/bga-trap.json                 # 默认读同目录 rules.toml
python3 couponguard.py examples/bga-trap.json --rules my.toml # 指定规则文件
```

ERC 与电源静态校核（v0.5，默认不启用，`--checks` 显式开启）：

```bash
python3 couponguard.py <工程目录> --checks erc,power
python3 couponguard.py board.json --checks erc   # JSON 可含 components/nets/pins/power 字段
```

- ERC（`erc.py`）：I2C 地址冲突（SHT40/BMP280/BH1750/MAX17048/DS3231
  地址表，同总线冲突 🔴、可选地址未确认 ⚪、跨总线不冲突）、
  SDA/SCL 上拉缺失、电源-GND/跨电压域短路、悬空引脚分级
- 电源（`power.py`）：IPC-2221 线宽反解、走线压降（>5% 🔴、>3% 🟡）、
  去耦电容距离（>5mm 🟡）、BQ25640 的 VBUS/PMID/SW/BAT 路径与
  电感/电容/TS 存在性
- `.epru`/`.epro` 输入已提取 nets/traces/pads/vias（候选布局，
  完整性未确认，pins 未提取）；旧 `.eprj3` 输入仍无这些字段。
  提取不完整时相关规则报 ⚪ 灰灯并说明缺什么，绝不假绿；
  I2C 地址与 BQ25640 外围要求待逐器件数据手册核对后定版

DFM 几何检查（v0.7，默认不启用，`--checks dfm`）：

```bash
python3 couponguard.py board.json --checks dfm   # JSON 可含 holes/pads/mask_openings/fiducials 几何字段
```

- DFM（`dfm.py`）：DFM-VIP-01 盘中孔孔边距
  `d_edge=min(x,W-x,y,H-y)-r_hole`、DFM-AR-01 环宽
  `(D_pad-D_hole)/2-|e|`、DFM-SMB-01 阻焊桥
  `dist-(r1+o1)-(r2+o2)`、DFM-FID-01 MARK 点直径/板边距/
  数量对角/开窗四子项；实测 <阈值 🔴、=阈值临界 🟡、>阈值 🟢
- **阈值纪律**：模块不内置阈值数字。嘉立创当期工艺阈值尚未
  逐条对官网核对，strict 默认下未核对阈值输出 ⚪
  `GRAY(UNVERIFIED_RULE)` 只报实测值、阻断绿灯；JSON 输入带
  `dfm_thresholds`（每条 `verified: true` + 来源）才判定红黄绿
- 几何字段缺失报 ⚪ 灰灯并带 reason 枚举
  （`MISSING_HOLE_GEOMETRY`/`MISSING_PAD_DIAMETER`/
  `MISSING_SOLDER_MASK_OPENING`/`MISSING_FIDUCIAL_DATA`）；
  当前解析器尚未提取几何字段，工程输入启用时如实灰灯

走线质量与官方 DRC 聚合（v0.8，默认不启用）：

```bash
python3 couponguard.py board.json --checks trace        # JSON 可含 traces/pads/vias 几何字段
python3 couponguard.py <工程目录> --official-drc         # 探测 lceda-pro 并聚合官方 DRC
python3 couponguard.py board.json --official-drc-json drc.json  # 喂官方结果 JSON 归一化演示
```

- 走线（`trace.py`）：DFM-TRC-001 锐角拐弯（内夹角 <90° 🟡、
  <45° 🔴，135° 正常）、DFM-TRC-002 stub 残桩（端点度数 1
  且不在焊盘/过孔附近；长度阈值未核对 strict ⚪ 只报实测）、
  DFM-TRC-003 线宽突变/缩颈（相邻段宽度比 <0.5 🟡，需
  `segments` 逐段宽度）；缺 `traces` 字段整体 ⚪ 灰灯
- 官方 DRC 桥（`drc_bridge.py`）：探测 `lceda-pro`（`--help`
  超时/非零退出结构化降级）、官方结果归一化为同一套 Finding
  （`OFFICIAL-` 前缀、中文归因）、与自有结果去重（官方优先）。
  dot 真机证据（V4.1.140）：官方 DRC 经内部 API
  `eda.pcb_Drc.check(strict, userInterface, includeVerboseError)`
  调用，结果为 `{passed, details}` 嵌套分类树
  （`{name, count, list}`，叶子含 errorType/errorObjType/
  errorInfo/globalIndex/pos/objs）；v0.11 递归展开逐叶子
  归一化并校验 count，`pos` 单位未确认不冒充 mm
- **当前限制**：内部 API 与结果形态已实机确认，但从本工具
  调用该 API 的通道尚未接通，`--official-drc` 如实报 ⚪
  「未运行官方 DRC」阻断绿灯，不编造命令名；期间可用
  `--official-drc-json` 导入嘉立创 EDA 的离线结果。
  CLI 和 MCP 的 `official_drc_json` 均不支持 KiCad 原生报告。
  识别到独立的未连接或原理图一致性通道、未支持的来源或格式声明时，
  返回灰灯 `OFFICIAL-DRC-UNSUPPORTED`。请在原工具中核对完整报告，
  保留报告头和所有通道。单独截取 `violations` 可能与旧版扁平输入无法区分。

HTML 报告与费用账单（v0.6，默认不启用）：

```bash
python3 couponguard.py examples/bga-trap.json --bill              # 附 SMT 账单
python3 couponguard.py examples/bga-trap.json --html report.html  # 单文件离线 HTML
python3 mcp_server.py   # MCP Server（stdio JSON-RPC，供 AI Agent 调用）
```

- HTML（`html_report.py`）：单文件离线、内嵌 CSS 无外链、转义防注入，
  红黄绿灰计数卡 + 明细表 + 费用账单表 + 灰灯待确认清单 + 打印样式
- 账单（`billing.py`）：SMT 三态准入（可经济型/须标准型/数据不足 ⚪，
  理由关联 rule_id）；费用 Money/区间/未知三型，未知价禁止用 0 冒充、
  区间合计传播、任一行未知则合计未知。**当前无经核对的价格数字**，
  金额一律待确认（以下单页为准）；价格快照带 source/verified/
  verified_date/effective_from/to/snapshot_id 字段，过期自动降级 ⚪
- MCP（`mcp_server.py`）：纯标准库 JSON-RPC over stdio，工具
  `check_board`（board dict 或工程路径）/`explain_rule`/`list_rules`；
  协议级错误走 JSON-RPC error，工具错误走 isError；协议版本列表
  待与 MCP 官方规范核对，握手版本不一致时回退共同版本。
  `check_board` 下单参数（v0.15）：顶层四字段或
  `order_params` 对象传入，缺失灰灯不猜默认值、溯源进
  结果、枚举非法 isError；pads/vias 几何自动判定盘中孔。
  `check_board` 的 `coupon` 券种参数（v0.29）与 CLI
  `--coupon` 同口径，见 v0.29 节。
  `check_board` 的 `path` 只允许白名单根目录内（默认当前目录 +
  仓库目录，`--allow-root <dir>` 或环境变量
  `COUPONGUARD_MCP_ROOTS` 追加），符号链接解析后判定，
  穿越一律拒绝；结果含 `verdict`/`has_unknown`，灰灯不丢。
  Cursor / Claude Code 接入示例见
  [`examples/mcp.json`](examples/mcp.json)（`mcpServers`
  格式，`command: python3` + `mcp_server.py` 绝对路径 +
  `--allow-root` 工程目录）：把两个 `/path/to/...` 占位
  换成本机实际路径后，复制到 Cursor 的 `.cursor/mcp.json`
  或 Claude Code 的 `.mcp.json` 即可；工程不在
  `--allow-root` 目录内时 `path` 会被白名单拒绝，
  可重复追加多个 `--allow-root`。该示例的启动参数形状
  已本地冒烟验证（见 v0.44 节）。Cursor 3.36.4 已记录
  配置发现（v1.28：隔离临时 profile 打开工作区，
  MCPService 日志显示发现并注册 project 级
  `couponguard` server，但状态 disconnected，未进入
  initialize/tools 握手；详见 `docs/MCP_EVIDENCE.md`），
  Claude Code 2.1.358 已在隔离临时配置下实测 `mcp get/list`
  `√ Connected` 并捕获真实 `initialize`→`tools/list` 握手（3 工具；
  v1.36，未登录 `no_credential` 故未完成模型自动 tools/call）；
  不宣称开箱即用

每条规则含 `rule_id`、`title`、`version`、`effective_from`/`effective_to`、
`source`、`severity`、`voucher_impact`（`voucher_void`/`surcharge`/
`unknown`/`none`）、`condition`（字段路径+运算符+阈值+单位）、
`message_zh`、`fix_hint`、`priority`、`applies_to`。同 `rule_id` 多条
冲突时按 priority 高优先、effective_from 新优先、
voucher_void > surcharge > unknown 消解；未决冲突该规则降 ⚪ 灰灯。
规则文件缺失/损坏/缺必需规则时整体降 ⚪ 灰灯并报错（退出码 2），
绝不假绿。当前规则数值来自 2026-12 实际下单踩坑与嘉立创免费打样/
经济型 SMT 公开规则整理，`source` 字段如实标注待与官网当期下单页
逐条核对，不编造出处链接。

解析器读两代工程格式：旧 `.eprj3` 文件夹化工程（`sch/` 原理图、
`pcb/` PCB、`panel/` 面板），每行一条
`{"type":...,"ticket":N,"id":...}||{字段}|` 追加日志记录，
同 id 按 ticket 大者归约、空内层为删除；dot 真机证据格式
`.epru`（JSON Lines 数组记录，首字段类型字符串）与 `.epro`
ZIP 工程包（含 `project2.json`/`*.epru`/`*.epsb`，只读成员、
拒绝路径穿越与超限、只解析 `.epru` 与 `project2.json`，
二进制符号库只计数）。`.eprj2`（SQLite）明确不解析并灰灯说明。
坏行计数告警不崩溃。格式规范：<https://prodocs.lceda.cn/en/format/index/>；
官方 CLI 文档：<https://prodocs.lceda.cn/cn/api/guide/cli.html>

### BoardIR

解析结果先归一成 BoardIR（`couponguard.board_ir/0.3-prototype`），
再喂给同一套检查规则：

- `project`：工程名、根目录、`.eprj3` 索引文件
- `documents`：sch/pcb/panel 文档清单，含记录类型计数、坏行/删除/被覆盖行数
- `components`：元件清单（位号、封装、器件名、全部 ATTR 属性、来源文档；
  `.epru` 另含 Value/Supplier Part/Manufacturer Part/层）
- `nets`/`traces`/`pads`/`vias`：仅 `.epru`/`.epro` 输入提取
  （候选布局，带 `*_complete` 完整性标记；pins 未提取）
- `board`：板框尺寸（旧格式 BOARD_OUTLINE POLY 包围盒 mil→mm；
  `.epru` BoardOutline POLY layer 11（兼容 7）包围盒，
  坐标 1 单位=1 mil 已定版）、层数候选值
  （LAYER_PHYS 铜层数 / 实际用到的铜层代码）
- `unknowns`：提取不到的字段及原因——层数确定值、阻焊色、表面处理
  （后两者是下单选项，不在工程文件里）、盘中孔（v0.13 起按 pads/vias 几何判定，数据不全灰灯）
- `warnings` / `stats`：解析告警与统计

元件的球距/引脚间距只认工程属性里显式写明的 pitch 值，不从封装名猜；
封装从 Footprint 属性认已知封装 token（如 `R0402`、`BGA-36`）。

> ⚠️ 真实工程验证**部分完成**（dot 真机证据，V4.1.140）：
> `.epru` 数组记录/COMPONENT/ATTR 位置/图层代码/板框范围与
> 官方 DRC 嵌套树形态已确认并据此修复；坐标单位已定版
> 1 单位=1 mil=0.0254mm（dot 实测：40×30mm 板 POLY 原始
> 1575×1181、VIA 坐标/孔径与 Gerber 严格吻合，旧 0.1 mil
> 表述已撤回；DRC marker pos 单位独立不套用）。PAD/LINE/
> VIA/NET 字段布局完整性与完整工程复跑仍待 dot 确认。
> `examples/` 与 `--demo` 的样本为合成构造，明确标注非真实导出；`benchmark/samples/` 为 20 块真实公开工程样本，见真实 Benchmark。

## 安装与复现

环境要求：Python 3.11+（用到标准库 `tomllib`），零第三方依赖，
无需 pip 安装任何包。

```bash
git clone https://github.com/zfh278217606-spec/CouponGuard.git
cd CouponGuard
python3 couponguard.py examples/normal.json   # 冒烟测试，应全绿、退出码 0
```

单文件离线包（v0.21 zipapp，评审现场断网保底）：

```bash
python3 tools/build_zipapp.py          # 生成 dist/couponguard.pyz（构建后自动冒烟）
python3 dist/couponguard.pyz --demo    # 内嵌绿/黄/红/灰四合成样本
python3 dist/couponguard.pyz project.epro --checks erc,power
```

## 一键安装（v0.63）

不想克隆仓库的兄弟，一条命令装单文件版（前提：本机已有
Python 3.11+，脚本只检查、不代装；零第三方依赖）：

```powershell
# Windows PowerShell（普通窗口即可，不需要管理员）
irm https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.ps1 | iex
```

```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.sh | sh
```

脚本做什么、边界在哪，说清楚再装：

- 从 GitHub raw 下载单文件 `couponguard.pyz` 到用户目录
  （Windows `%LOCALAPPDATA%\CouponGuard\`，macOS/Linux
  `~/.local/share/couponguard/`），**不需要管理员权限**。
- 同名 `.sha256` 校验文件可得时校验完整性，校验不过直接
  放弃；拿不到校验文件会明说「本次未校验」，不假装验过。
- 下载后先跑 `--demo` 四色灯自检，**自检通过才替换旧版**；
  下载失败/校验失败/自检失败都中文报错并保留旧版，不会
  装一半假装成功。发布包未就绪（404）时同样明确报错，
  并给出克隆兜底命令。
- 生成 `couponguard` 启动脚本；Windows 只把安装目录加入
  **当前用户** PATH（不改系统 PATH，新窗口生效），
  macOS/Linux 不改 shell 配置，`~/.local/bin` 不在 PATH
  时会提示你自己加。
- 装完验证：`couponguard --version` 应输出工具版本与规则
  版本；查板子：`couponguard 你的工程.epro`。
- 卸载：删掉安装目录与启动脚本（Windows 再从用户 PATH
  移除该目录），不留别的东西。
- 如实标注：`install.sh` 已在本地以 `file://` 全流程实测
  （下载→校验→自检→启动脚本）；`install.ps1` 与之同构，
  **尚未在真实 Windows 上实测**，装不上请开 Issue 附输出。
  不放心管道执行脚本的，直接克隆仓库跑源码，功能完全一致。

## 测试案例

| 案例 | 运行命令 | 预期结果 |
| --- | --- | --- |
| 正常板 | `python3 couponguard.py examples/normal.json` | 🟢 本例已检规则7绿，退出码0；实际券资格、结算与制造另核 |
| 0.4mm BGA 板 | `python3 couponguard.py examples/bga-trap.json` | 🔴 BGA 球距 + 🟡 沉金费（记录口径，待结算页核实），退出码 1 |
| 超尺寸黑板 | `python3 couponguard.py examples/oversize-black.json` | 🔴 超 10×10cm + 🔴 四层黑色阻焊（官网核对：单/四/六层仅绿油），退出码 1 |
| 合成 .eprj3 工程 | `python3 couponguard.py tests/fixtures/synthetic-demo/` | 🔴 U1 球距 0.4mm + ⚪ 下单选项待确认，退出码 1 |

退出码语义：`0` 本次已检结果无红/灰（可含黄灯，未必已证自付）；`1` 有红灯；
`2` 输入/规则文件错误（整体灰灯，未执行检查）；`3` 无红灯但有
灰灯待确认——CI/脚本不得把灰灯当通过。

### 独立版本差分：三类最小匿名案例（仅声明几何范围）

适用于公开 v1.99.95 起（独立工具自 v1.99.94 起公开）。独立工具 `contact_revision.py` v1.0 **不进入**默认券/报价/工程审查命令，也不直接解析原生 CAD。输入是含稳定身份、网、层、完整局部几何声明的 JSON 快照；不从相似外观猜身份。比较同网同层 pad↔直线圆端 track 或同心 annular via；不比较其它接触对。详见 [输入规范与局限](docs/CONTACT_REVISION_V1.md)。

Python 3.11+；无第三方依赖。以下仅从已跟踪的原创匿名测试生成 JSON，不读取任何实物/私有工程。命令在仓库目录中运行；Windows 也可将 Python 段另存为脚本执行。

```bash
python3 - <<'PY'
from pathlib import Path
from copy import deepcopy
import json, runpy
out = Path("../cg-contact-cases")
out.mkdir(exist_ok=True)
v = runpy.run_path("tests/test_dot_contact_revision_v1.py")
pad,track,via,snap,graph = map(v.__getitem__, ("pad","track","via","snap","graph"))
a = snap(pad(),track())
b = deepcopy(a)
t = b["objects"][1]["geometry"]
t["start_mm"],t["end_mm"] = t["end_mm"],t["start_mm"]
t["start_id"],t["end_id"] = t["end_id"],t["start_id"]
cases = {
    "01_unchanged_positive": (a,b),
    "02_loss_alternate_declared_graph": (
        snap(pad(),track(),track("u",a=(0,0),b=(1.3,0)),
             observed_graph=graph([["p","t"],["p","u"],["u","t"]])),
        snap(pad(w=1,h=1),track(),track("u",a=(0,0),b=(1.3,0)),
             observed_graph=graph([["p","u"],["u","t"]]))),
}
a = snap(track(),via(x=3))
cases["03_no_applicable_scope"] = (a,deepcopy(a))
for name, (old,new) in cases.items():
    for side,data in (("old",old),("new",new)):
        (out/f"{name}.{side}.json").write_text(json.dumps(data,ensure_ascii=True,indent=2)+"\n")
PY
python3 contact_revision.py ../cg-contact-cases/01_unchanged_positive.old.json ../cg-contact-cases/01_unchanged_positive.new.json --json
python3 contact_revision.py ../cg-contact-cases/02_loss_alternate_declared_graph.old.json ../cg-contact-cases/02_loss_alternate_declared_graph.new.json --json
python3 contact_revision.py ../cg-contact-cases/03_no_applicable_scope.old.json ../cg-contact-cases/03_no_applicable_scope.new.json --json
```

|匿名案例|本次实际预期（独立差分工具）|退出码|
|---|---|---|
|01 仅交换走线端点序列、身份与实际几何保持| `no_regression_observed`；可比较的1处旧正面积铜接触全部保留；未提供mask/pour/graph单独未知|0|
|02 焊盘缩小，局部铜接触丢失但合成声明图仍有替代路径| `observed_regression`；2处旧正接触中1保留1丢失，`DIRECT_CONTACT_LOSS`；声明图端点对1→1，不能覆盖局部损失，非原生电气连续性证明|1|
|03 仅走线↔过孔，无适用的目标铜接触对| `unknown`、`UNKNOWN_NO_TARGET_PAIR_SCOPE`；可比较旧接触0，不能当通过|3|

以上三类均为**合成匿名输入**，不是改真实PCB或实物检测。差分退出码0仅是当前可比较范围内未发现旧几何接触退化；1是已观察局部退化，3是未知/证据不足。零适用对象也必须未知。三例均 `production_release=false`、`feeds_coupon=false`；局部结果、合成声明图、未评估范围与真实制造/免费券资格必须分开。

### 真实开源工程审查补充（默认 CLI，与差分工具分开）

仓库已跟踪 IOX-77 原始开源 `.epro` 文件，作者 Dieu de l'élec / silkscreen-studio，MIT，上游固定提交 `f441a880ecbe317f8be78bb7533a0e502d9c330c`，本地 SHA-256 `6d9c8764b7743c4e633e85dab0e82e7ccc3d08d1aec9879e8df859afbc92a01d`。保留上游 [许可与来源](benchmark/samples/iox-77-devboard-f441a880/LICENSE_AND_SOURCE.md)，其中早期验证数字属旧版本。

```bash
python3 couponguard.py benchmark/samples/iox-77-devboard-f441a880/IOX_77_easyEDA_proj_2026-04-07.epro --json --html ../cg-iox-report.html
```

本公开版本的独立实跑：退出3，原始54灰，其中45条封装间距灰按13个审查组展示，最大组26条，展开可追溯原始诊断；机器 JSON 的54灰完整保留，未减少风险。记录识别3249/3551（91.4954%，不是准确率）。来源身份不等于已证实物理几何，未登记真缺陷不能宣称真实检出率。不是实物测试、正式 DRC/生产或券放行。

全套自动化测试（1415 个，含规则引擎、ERC、电源、解析器、HTML/MCP/账单、DFM 几何、走线/官方 DRC 桥、v0.9 硬化、benchmark、dot 真机证据修复、下单参数与盘中孔几何判定、MCP 下单参数、合成大工程性能回归、安全二轮复审、demo 演示包、不能白嫖清单、zipapp 离线打包参数级改板建议、拼板/板边、丝印/阻焊开窗/极性与差分对/晶振/热管理/ESD/测试点检查、券种目录与匹配、MCP 券种参数、捷配券种与券到期、外壳配合/烧录接口、提取率统计、数字开头网络名/NPTH/PAD_NET pins，及后续版本的一键安装、官方 CLI 只读桥接、真实 Benchmark 骨架、SYMBOL 引脚 join、POUR 孤岛/地回流骨架、COMPONENT/FOOTPRINT 防御提取、封装间距/盘中孔/板框/铜层/阻焊颜色/表面处理/板厚/下单数量/拼板候选防御与多轮对抗硬化、MCP 协议规范核对修复、板厚统一校验与免费打样板厚范围、阻焊颜色官网核对重写、尺寸下限与层数上限、券匹配拼板/1cm 下限、阻抗不支持、沉金面积与单面板、经济型 SMT 阈值官网核对、盘中孔分层、数量 5 片、MCP 真客户端证据校验）：

```bash
python3 -m unittest discover -s tests   # 标准库即可，预期 Ran 1415 tests OK
python3 -m pytest tests -q              # 或用 pytest，预期全部通过
```

GitHub Actions CI（`.github/workflows/test.yml`）在 push/PR 时
以 Python 3.11/3.12 矩阵跑同一套 unittest + 三验收案例
退出码断言，并断言收集测试数 ≥195 防 0 测试假绿。

## 验收表

- [x] 独立版本差分公开源码 v1.0：原创匿名 0/1/3 三类 CLI 案例从同版跟踪测试可复建；比较范围受限，不作为电气或制造放行
- [x] 真实公开 IOX-77 样本：固定原件、默认源/pyz 拿到同一54灰机器结果；45条间距灰展为13组，逐诊断保留（局部验证）
- [x] 3 个 JSON 测试工程输出正确分级报告（正常 / 0.4mm BGA / 超尺寸黑板）
- [x] CLI 一条命令完成检查，报告可复现
- [x] .eprj3 离线解析器原型 + BoardIR（合成 fixture 验证）
- [x] 规则引擎化：阈值/文案外置 rules.toml（tomllib 零依赖），冲突消解与损坏降级灰灯
- [x] ERC + 电源静态校核原型（--checks erc,power，合成 BoardIR 验证，缺字段灰灯）
- [x] HTML 报告 + MCP Server + SMT 费用账单（--html/--bill，价格待核对不编造）
- [x] DFM 几何检查原型（--checks dfm，阈值未核对 strict 灰灯）+ 差异化/视频脚本文档
- [x] 走线质量检查（--checks trace：锐角/stub/缩颈）+ 官方 DRC 聚合桥骨架（--official-drc，命令接口未实机确认灰灯）
- [x] v0.9 硬化：对抗审查逐项核实，假绿灯传播链修复 + 证明性测试（tests/test_hardening.py）
- [x] 合成变异 benchmark（benchmark/，SEED 确定性，严格口径 GRAY 不算检出；合成口径不宣称真实检出率）
- [x] 真实工程格式/DRC 树部分验证（dot 真机证据 V4.1.140：.epru 数组记录、.epro 包结构、官方 DRC 嵌套树；v0.11 据此修复）
- [ ] 完整真实工程复跑验证（待 dot 确认 PAD/LINE/VIA/NET 字段布局、坐标单位与 pins 提取）
- [ ] 接入嘉立创 EDA 真实 DRC 调用（内部 API 与结果形态已确认，调用通道待接通）
- [ ] 演示视频

## 安全与局限

- **非官方工具**：CouponGuard 是个人参赛作品，与嘉立创/立创
  官方无隶属关系；规则来自公开活动与下单页信息的整理，
  可能滞后于官方当期政策。
- **不替代官方 DRC 与下单审核**：本工具查工艺/费用风险，
  不复刻官方 DRC 的间距/未连接等几何电气检查；下单前仍须
  跑官方 DRC 并以下单页审核结果为准。报告全绿不等于官方
  一定接单或免费券一定可用。
- **阈值与价格待官方核对**：DFM 几何阈值、SMT/沉金价格、
  I2C 地址表等未经官网/数据手册逐项核对的，未核对项一律
  ⚪ 灰灯或「待确认」，不写成事实、不编造金额。
- **真实工程部分验证**：dot 真机证据（V4.1.140）已确认
  `.epru` 数组记录、COMPONENT/ATTR 位置、图层代码、板框
  范围与官方 DRC 嵌套树；PAD/LINE/VIA/NET 字段布局、
  坐标单位、pins 和物理几何权威仍有未证范围。仓库含合成案例，
  另有20个固定许可及来源的第三方公开真实样本；缺失/歧义仍灰。
- **工程包安全**：`.epro` ZIP 只读成员不落盘，拒绝路径
  穿越成员名，成员数/单成员/总解压大小有上限，只解析
  `.epru` 与 `project2.json`。
- **灰灯（⚪ unknown）含义**：数据缺失、字段无法解析、阈值
  未核对或规则冲突时报灰灯，表示「查不了/待确认」，绝不
  等于通过；退出码 `3`（无红有灰）时 CI/脚本不得放行。
- **MCP 路径白名单**：MCP Server 的 `path` 参数只允许读取
  白名单根目录（默认当前工作目录 + 本文件目录，`--allow-root`
  可扩展）内的文件，符号链接解析后判定，`../` 与绝对路径
  穿越一律拒绝；单行请求有长度上限。
- **benchmark 口径**：`benchmark/` 的合成检出率是合成变异样本
  实测（缺陷按已知规则形态注入），只验证逻辑自洽，
  不宣称真实工程检出率。真实样本口径单独计分、单独呈现：
  v1.99.99 当前实测20块公开样本，共696条 findings 全部 unknown
  （其中524条间距候选）；解析成功20/20，不表示物理正确。预登记
  缺陷为0，不计算真实Recall/Precision或准确率。历史v1.56的223条
  findings（219灰、4绿）另保留。登记、许可、统计及限制见
  `benchmark/real_samples.json` / `benchmark/RESULTS_REAL.md`
  与 `docs/REAL_BENCHMARK.md`。

## 维护承诺

个人参赛项目，先说清能承诺什么、不能承诺什么：

- **规则跟官网走**：券种/工艺规则以嘉立创、捷配官网当期
  页面为准；发现官网改规则或自己核对错了，修正并在
  CHANGELOG 写明来源与日期，不悄悄改判定。未核对的阈值/
  价格继续灰灯待确认，**灰灯不假绿**这条不因赶进度破例。
- **赛后继续维护**：比赛（2027-02-12 提交截止）结束后
  仓库保留、继续修假绿与规则保鲜，因为作者自己每次打板
  都要用；维护节奏与降级归档条件见
  [docs/MAINTENANCE.md](docs/MAINTENANCE.md)。
- **版本策略**：0.x 阶段小步快跑，每版挂真实证据（真机
  回归/官网核对/对抗猎杀）才发；工具版本（`--version`）、
  MCP serverInfo 版本、README/CHANGELOG 版本节三处同步；
  规则版本单独以日期标注（`--version` 一并输出）。破坏性
  变更（退出码语义、JSON 结构、灯色口径）在 CHANGELOG
  明说，不静默变更。
- **诚实边界**：个人项目无 SLA，不承诺响应时限、不承诺
  检出所有问题、不替代官方 DRC 与下单审核；误报/漏报请
  用 Issue 模板附 rule_id 与可核验对照证据，能复现就修，
  修不了的在 EVIDENCE.md 如实标注状态。

## 文档

- [证据链索引](EVIDENCE.md)：官网逐券核对、dot 真机
  证据、假绿灯修复、MCP/Benchmark 状态一页索引，
  已验证/部分验证/待确认逐项标注
- [用户上手与 FAQ](docs/FAQ.md)：安装、四色灯、退出码
  0/1/2/3、`.epro`/`.epru` 输入、灰灯含义、与官方 DRC
  关系、MCP 接入（`--allow-root`）、报错排查、信/不信边界
- [阈值与规则溯源规范](docs/THRESHOLD_TRACEABILITY.md)：
  rules.toml 来源字段 schema、官网核对记录模板、verified
  回填流程、未 verified 灰灯纪律
- [提交倒计时清单](docs/SUBMISSION_COUNTDOWN.md)：
  2026-12-29 至 2027-02-12 逐周清单、关键路径、三里程碑
  go/no-go、2027-02-04 内部冻结（春节/提交窗口待核对）
- [定位与差异化说明](docs/COMPETITOR_DIFF.md)：与官方 DRC /
  下单页计算器 / 同类投板核验工具的盲区对比（竞品列待核对）、
  证据标注 EV-xx、表述边界与待核对清单
- [演示视频脚本](docs/VIDEO_SCRIPT.md)：9 镜约 2:50 分镜，
  场景→克隆复现→跑检查→定位 Finding→改一处复跑→异常镜头→
  完成情况与限制→话题结尾，命令均为仓库真实命令
- [规则官网核对手册](docs/RULE_VERIFICATION_HANDBOOK.md)：
  逐条规则核对页面/字段/截图命名/回填流程，页面未实地
  核实标待确认，数字不编造
- [真实样本 Benchmark 接入规范](docs/REAL_BENCHMARK.md)：
  真实样本来源/预登记/脱敏/hash 冻结，指标与合成并列
  不冒充；已登记 1 块公开 CC BY 4.0 样本（RP2350-test），
  其余真实工程待接入
- [演示视频素材清单](docs/VIDEO_ASSETS.md)：现在能录/
  等 dot 复跑/截图逐张清单/3 分钟分镜
- [v1.0 路线图](docs/ROADMAP.md)：v1.0 定义（7 条验收
  门禁）、M1 真实化/M2 稳定化/M3 v1.0 里程碑、不做清单
- [立创开源项目页文案](docs/PROJECT_PAGE.md)：项目页
  标题/简介/正文定稿，含话题与已知局限，不暗示官方背书
- [对外文案规范](docs/WORDING.md)：必备要素、禁用→替代
  表述、指标口径、灯色/退出码统一口径
- [副屏底板实测预案](docs/BASEBOARD_TEST_PLAN.md)：
  第一个完整真实工程样本的执行步骤、对照表（留空待填）、
  通过判据，不预设结果
- [演示数据包](demo/README.md)：绿/黄/红/灰四合成样本 +
  `manifest.json`（来源/sha256/预期灯色退出码），
  `python3 demo/run_demo.py` 一键复现断言并生成报告
- [安全复审（二轮）](docs/SECURITY_REVIEW.md)：必修项
  S2-01~S2-04 实测复现→修复→回归测试对照表、已有防护
  复核结论、残余风险与下一轮触发条件
- [隐私说明](PRIVACY.md)：工程文件只在本机解析、不上传、
  无遥测，逐项对照代码核实，未实现标规划
- [立项审核跟进](docs/APPROVAL_FOLLOWUP.md)：审核状态/电话
  确认话术/红线自查，审核通过前不发社区帖
- [与副屏联动叙事](docs/CROSS_PROMO.md)：ESP32-P4 副屏
  底板为真实案例来源，双活动分工与表述边界
- [评审现场演示预案](docs/DEMO_FALLBACK.md)：断网/翻车
  三级保底、出发前检查、常见翻车应对，合成样本如实标注
- [计价器核价 SOP](docs/PRICE_CHECK_SOP.md)：AI 拿
  non_free_items 去官网计价器核差价/整单价的步骤、
  截图存档、异常处置与提示词模板，价格不估算
- [里程碑 M1 检查表](docs/M1_CHECKLIST.md)：2027-01-11
  验收清单（功能/CI/官网核对/展示），证据留空待填
- [评论回复话术](docs/COMMENT_REPLIES.md)：X/GitHub/
  社区评论高频问题回复口径，不保证免费、不暗示背书，
  真实反馈经同意脱敏引用
- [版本发布流程](docs/RELEASE_PROCESS.md)：发布前测试/
  验收/离线包冒烟/文档同步清单，网页分批上传与 CI
  核对，热修复与回滚
- [社区运营月计划](docs/COMMUNITY_PLAN.md)：四周节奏
  （冷启动/真实化证据/案例教程/提交冲刺）、渠道分工、
  反馈闭环与指标口径，不刷量、数字不预填
- [电源/信号完整性检查设计](docs/INTEGRITY_CHECKS.md)：
  PI/SI 规划清单与实现顺序，**设计稿待实现**，
  阈值待核对、未计入现有能力
- [AI 智能体接入指南](docs/AGENT_GUIDE.md)：给其他 AI
  智能体的 MCP/CLI 接入、提示词模板、灯色/退出码口径、
  不能白嫖清单读法与禁止编造价格纪律
- [MCP 冒烟证据](docs/MCP_EVIDENCE.md)：本地 stdio
  真客户端冒烟方法与结果（initialize/tools/list/
  check_board 实测）与官方 MCP Inspector / Antigravity CLI
  真客户端联调记录（v0.91 据此修复 Windows cp936 崩溃），
  待补证据清单；[MCP 协议规范逐项核对](docs/MCP_PROTOCOL_CHECK.md)
  对照 2025-06-18 基础协议/生命周期/stdio/Tools 23 项（v0.94）
- [下单前最终清单](docs/FINAL_CHECKLIST.md)：券/
  板子参数/电路/费用/灰灯认领逐项打勾，退出码
  放行口径与下单后记录
- [月度领券日历](docs/COUPON_CALENDAR.md)：嘉立创
  与捷配各券种每月领券/用券/清点节奏、临期处理
  与记录模板，日期以券包实际显示为准不猜
- [量产与小批量](docs/PRODUCTION.md)：打样口径到
  小批量口径的过渡、BOM 锁定与替代料、一致性
  清单、成本构成核价模板，价格去计价器实测不估算
- [认证与合规提示](docs/COMPLIANCE.md)：无线/市电/
  销售/电池等触发清单与设计预留，只提示不下
  认证结论，不写未核对的限值
- [2026 年度复盘](docs/RETROSPECTIVE_2026.md)：
  v0.2–v0.32 版本演进、89 commit/291 测试真实
  数据、dot 真机证据、合成 Benchmark 口径、
  未完成项与 2027 里程碑
- [用户访谈提纲](docs/USER_INTERVIEW.md)：新手/
  学生/工程师分层、筛选题、核心问题、合成样本
  试用任务、记录与隐私授权，访谈线索不作规则事实
- [插件生态设想](docs/PLUGIN_ECOSYSTEM.md)：
  规则/检查两类插件接口、沙箱安全与社区贡献
  流程，**规划未实现**，未计入现有能力
- [新手教程](docs/TUTORIAL.md)：从克隆、验收案例、
  查自己的板子、按券判定到改版复检的六步教程，
  命令均为仓库真实命令，样本标注合成
- [错误恢复](docs/ERROR_RECOVERY.md)：退出码 2/3/1
  与 MCP 报错的症状—原因—恢复对照，灰灯不假绿
- [贡献指南](CONTRIBUTING.md)：欢迎的贡献类型、
  灰灯纪律、阈值/价格核对、提交前自查与
  Issue/PR 约定，AI 参与如实披露
- [术语表](docs/GLOSSARY.md)：灯色/退出码、券与
  费用、工艺、ERC/DRC/DFM、工程格式与接入
  术语一处说清，未核对项如实标注
- [长期维护计划](docs/MAINTENANCE.md)：规则/券种
  保鲜、月/季/年维护节奏、零依赖与安全边界、
  降级归档条件，个人项目无 SLA 如实写明
- [更新日志](CHANGELOG.md)：v0.2–v1.104.0 逐版条目
- [English summary](README.en.md)：一页英文摘要，
  **以中文 README 为准**，含话题与已知局限
- Issue 模板（`.github/ISSUE_TEMPLATE/`）：Bug / 误报漏报 /
  规则疑问 / 功能建议四模板 + config（FAQ/README 入口），
  误报漏报须附 rule_id 与可核验对照证据

## v1.104.0（2027-01-02，H4 真实旧格式来源旁证重基）

- 接棒 dot 20:39 在正式 `7134bf0` 上准确重基的 H4 旧格式来源旁证补丁（patch `09439168…`，9 文件；保已上线 v1.103.0 尺寸/线宽/DRC/规则/费用与正式版本基线；不混其他几何或引擎，未接触 H5）：新增真实 H4 普通旧格式层别名（15/16 GND/PWR 显式 SIGNAL/use=true、正厚有序）、EID/SUTURE 旧 ID 兼容、LINE 源旁证与严格 tombstone/实例 ledger；仅升 source 名义旁证，不升主物理几何、层叠、连通、制造、券费用。
- H4 源 1792/1792 LINE 与宽度来源（含顶/底/内 2）、主 225 VIA 保持 + 97 独立 SUTURE 旁证去重后 322 唯一源 ID；76 段闭链名义 84.20000178×84.19999924mm；27 显式实例与默认 PAD 来源差异（3 形状）仅局部名义；主 225/884 与旧风险不变；H4 A 默认原 306（304 灰 2 绿）→307 新增独立尺寸灰，B 309 不变；真实费用/资格仍 unknown，exit3。
- 5 个真实源衍生语义负控（NET/PAD_NET 活删空格、live 冲突、REGION selector 冲突/未知嵌套）全部拒新增旁证且不改主 IR/原风险费用；H1 918 源线保留；H2 751/H3 594 显式宽度与旧 23 板默认输出同正式 `7134bf0`。
- 新测试含 9 个标准库函数（4 LINE + 5 shape，内部 25 个合成 case 循环）；标准库全套 **1415/1415**；版本 1.104.0；公共 20 源/pyz 20/20。

## v1.103.0（2027-01-02，独立 opt-in 名义线宽参考）

- 接棒 dot 20:08 在正式 `7822622` 全验的线宽 opt-in 重基（patch `139cd35c…`，5 文件 743 增 17 减；保已上线尺寸 consumer、DRC/规则/费用/原测试字节；不混其他几何/引擎/H4）：新增 `source_nominal_width_review.py`，默认不启用、旧输出不变；CLI 增 `--line-width-screen` 与可选 `--line-width-profile jlc-cn-fr4-4l-1oz-nominal`（MCP 顶层 `line_width_screen` / `line_width_profile`）；只从真实原生工程重新解析并核 raw LINE inventory，外部 JSON/伪 IR 无效。
- 普通国内 FR4 四层 1oz 名义参考 0.09mm/3.5mil（BGA 例外未核、2oz 冲突暂不用），按每段源 ID/层/坐标/宽度显示参考关系、局部低于/临界/未审类别；真实四板 2691 段最窄均高于参考、0 低于/0 临界（非整板绿、不推免费、不判实际券/制造/电气/实际线宽）；原真红 exit1 优先保留，无旧红而主动请求但未知 exit3；`feeds_coupon=false`。
- 新测试 6 函数 + 1 参数化 2 例改为 7 个标准库函数（capsys/native_widths 夹具改写为 `redirect_stdout` + `tmp_path` helper）；标准库全套 **1406/1406**（dot pytest 1407+37）；版本 1.103.0；公共 20 源/pyz 20/20。

## v1.102.0（2027-01-02，独立源名义板框尺寸消费者）

- 接棒 dot 19:29 在正式 `fdf6d24` 全验的尺寸 consumer（patch `21198862…`，5 文件 559 增 2 减；原跟踪 448 文件字节同；不混线宽/多引擎/H4）：新增 `nominal_outline_review.py`，仅接收原解析器产生的单一 PCB、4 段正交直线 + 4 段严格 -90° 相切圆弧、唯一八段闭链、恒定角半径与完整端点极值的 native source 板框。
- 默认只报告独立名义中心线尺寸灰灯（H2 默认由 9 灰变 10 灰），不套规则、不判实际券/费用/制造/电气；显式普通 FR4 / 4 层 / OSP 或 ENIG / 单片合同且两名独立尺寸规则 active/verified/不冲突时，才按排除完整最大描边宽度 + `0.001mm` 自行声明数值筛查留量比较，H2 名义 159.99968×19.99996mm 报局部 yellow violated（至少超 100mm 59.74468mm）；`feeds_coupon=false`，真实券资格/价格/制造保持 unknown。
- 原有 `BRD-SIZE-ERR` 独立灰不吞，HASL/拼板原红保留；开口/错弧/额外环/FP 板框/矛盾层和单位、独立尺寸声明冲突、规则阈值/来源/生效期/冲突异常均保持 unknown。默认 20 样本、旧 21 真实板、FOC/IOX 结果与费用/exit 不变；H2 三场景保留原 9/11/1224 风险并仅增名义条目。
- 新测试 8 函数（4 参数化 52 例改为 4 标准库循环）；标准库全套 **1399/1399**（dot pytest 参数化展开 1447+37）；版本 1.102.0；公共 20 源/pyz 20/20。

## v1.101.0（2027-01-02，普通四层旧格式来源证据：SUTURE/LINE/PAD/板框）

- 接棒 dot 19:03 正式 `206ecb0` 重基四项补丁（patch `f9645055…`，九文件 1689 增 3 减；原正式 DRC/MCP/测试保留）：旧格式 via `SUTURE` 严格字段解析（H2 源 242 VIA 旁证）、现代/旧格式 native LINE 来源几何旁证（H2 751 LINE、H1 918、FOC 428）、H2 源板框/逻辑 4 层与 PAD 身份（336 真 PAD/1053 非 PAD）来源字段；全部仅 source-only/名义旁证，不升为物理几何、真实层叠、连通、制造或券/费用结论；UNKNOWN 与旧真实发现保持。
- 8 个 H2 匿名合成负控（zIndex 错、VIA 非 MULTI、CANVAS/角色冲突、断环、FootprintName 错、非 PAD 假针号、重复 PAD_NET）均只影响来源旁证，旧主几何 0/风险/费用/exit 不变；H2 默认 9 灰、人工 4L 11 findings、扩展 1224 均保持；H1/FOC/IOX 旧 21 板完整不变。
- 新增/保留测试后全套 **1391/1391**；公共 20 源/pyz 20/20；版本 1.101.0；边界：源证据不自动喂尺寸/券/成本，后续名义尺寸消费者独立评审（H2 源 159.99968×19.99996 仍不由本版自动判超限）。

## v1.100.1（2027-01-02，官方 DRC 合并丢证 P0 修复）

- 接棒 dot 18:31 最终独立通过 patch `4b606747…`（基于 9815d08，源/测试最小增量）：新增独立 `merge_official_findings`，完整保留自有 findings 原序/原值；旧通用 `dedupe_findings` 不再用于自有+官方混合报告；仅直接单一原生报告、明确原生分类列表实际序号与合法原 GI、完整原始叶指纹及规范完整证据一致、无冲突/截断/未知时，同源完全等义官方诊断可去重；多报告/未知容器/来源或 report 身份不明/同 GI 异证/红黄冲突/单位或严重级冲突全部保留，不跨源猜同。默认 normalize API 与输出 schema 不变，不新增公开字段。
- 修复真实四层 FOC 加 `--official-drc` 但桥不可用时 35→12（25 个独立间距实例被粗去重吞到 1）的丢证：候选恢复 36=原 35 完整 + 独立官方灰，25 个间距实例全保；IOX 54→11 修复为 55=原 54 + 独立官方灰，45 间距实例全保；无旗标输出/IR/JSON/费用/exit 不变，真红仍 exit1，未知/失败不粗合。
- 新增 `tests/test_dot_official_merge_preserve_own.py` 8 项（原 5 + 来源边界 3）；全套 1368/1368；版本 1.100.1；不宣称实际原厂 DRC、制造或完整检测，H1/H2 四层主 traces/几何仍未闭。

## v1.100.0（2027-01-02，加钱项文案不预判券可用）

- 接棒 dot 18:04/18:07 实测：捷配 241 元/5 片匿名声明 `--coupon jiepei240 --bill` 曾输出 1 绿 1 黄 surcharge 且金额 unknown，CLI/HTML/MCP 却写“券能用/券仍可用但此项自付”；本版仅改 3 处主动文案为“有额外自付项待确认；券资格与实际结算以下单页为准”/“不预判券可用或金额”，并同步 FAQ/GLOSSARY/TUTORIAL/WORDING/AGENT_GUIDE 的相关当前口径；不改任何费用/exit/JSON 字段；全套 1360。

## v1.99.99（2027-01-02，接棒 dot 560da 最终表面处理 scope 与措辞收口）

- 接棒 dot 17:33 最终 560da 私有候选（source-only 3f4fe3a3…，公共核心文件逐字节同）：保留 HASL 黄/exit0/free=null 但账单独立 `surface_finish_scope=hasl` 报价待核（非沉金费），ENEPIG 灰/`enepig`；真实 ENIG 新账单带 `scope='enig'`，仅明确同 scope 同金额且无冲突才传递价格，旧无 scope/混合/矛盾/不同金额一律 unknown；未知/否定不伪错券，共享硬拒先红；新增候选 6 项回归（全套 1360）。
- 采纳 dot 17:34 已验证文案：绿灯“本次已检查范围内未报告红、灰或黄灯”，一般黄“按明细复核；不等于确认加钱或券适用”，并提示券资格/费用/服务/下单/制造/电气分别核实；LED 色与 demo 文案后续同步。

## v1.99.98（2027-01-02，表面处理别名与账单/fix_detail 分域适配）

- 接续 0a0b0fb 后的 dot 17:22 最小差量：HASL/ENEPIG 不再虚列沉金工艺费；HASL（喷锡）转灰待核（不属免费打样、按付费订单，费用与券资格待核），ENEPIG（镍钯金）灰；抗氧按精确别名 OSP、沉镍金按精确别名 ENIG（不误拒）；未知/否定工艺不再伪造成错券红（共享尺寸/拼板硬拒仍先红）；PCB-ENIG-FEE fix_detail 仅在真实 ENIG 分支使用沉金建议；全套 1354。

## v1.99.97（2027-01-02，HASL/ENEPIG 表面处理分域纠正）

- dot 17:12 独立验收发现：仅 surface_finish 换 HASL/ENEPIG、无选券时 PCB-ENIG-FEE 曾绿“无额外工艺费风险”、cost_breakdown 曾 free_possible=true；本版按官方 2026-08-07 与 2026-11-17 Q6 将喷锡（HASL/喷锡/有铅/无铅）标黄（不属免费打样、按付费订单，费用与券资格待结算页/官方确认，不假知金额），ENEPIG（镍钯金，非沉金）标灰未知；OSP/抗氧化保持绿，ENIG 原条件不变，显式 OSP 错配仍红；同步测试与规则文案；全套 1354。

## v1.99.96（2027-01-02，自然语言风险口径纠正）

- dot 17:04 独立验收 v1.99.95 后发现：正常/匿名 BGA 0.45 pcb_only+OSP+bill 在 exit0 时仍显示“在免费范围内，可放心下单”，费用摘要仍写“可按免费券下单/费用上可纯白嫖”。本版只改自然语音口径：绿灯只表示已检项未发现风险，实际券资格、结算与生产仍以下单页/官方审核为准；不改 findings/exit/price/IR/结构化字段；同步 README/TUTORIAL/REGRESSION_STATUS 当前 IOX 54 灰口径与测试断言；全套 1354。

## v1.99.95（经济型 SMT 服务与制板/盲盒券分域纠正）

- 接棒 dot 16:25 最终冻结的 SMT/券分域增量：SMT-BGA-04/SMT-PIN-04/SMT-PKG-MICRO 保持官方经济型服务红（BGA<0.5、IC pin<0.4、片式<0402），coupon_impact 改 unknown，去掉“被迫盘中孔/HDI、免费券失效”未证文案；普通 PCB 券不自动 void，HDI/VIP 未证保持 unknown；独立账单与券服务检查复用正式 checker 三项规则与声明值，不再用旧 <=0.4 BGA 阈值；BGA 球距与对应 IC 脚距优先，候选/未知/QFN 无对应声明走 unknown，0402/0603 通用尺寸不强套 IC 引脚；ENIG 原费率逻辑不变。
- 全套 1354/1354（标准差 unittest，原 pytest 1386 的 41 个参数化用例在标准库适配为循环）；公共 20 样本源/pyz 20/20；默认规则/计价/MCP/HTML 入口已对齐；未带私证/真实板文件；仍待 dot 对公开版本独立复验。
## v1.99.94（dot 15:30 七候选整合接棒）

- 接棒 dot 15:30 私有整合候选并通过 `combined-from-ee409e49.patch` 匿名应用：IOX 45 实例 256 个原始 PAD source-only 身份（新增 114、旧 142 保持，总 generic 272）；Origin 显式 PCB footprint 与 project.json Device 默认冲突诊断（5 工程各 +1 聚合灰，4 真实实例可查，不覆盖 166 候选）；BrewHA 外框/内切源-only R/FILL 旁证与 FOC/IOX 铜层、源孔来源证据（均不升物理/券权威）；524 间距灰按 170 审查组展开的真实 HTML；独立 `contact_revision.py` v1.0 版本差分工具默认不接入审查/定价。
- 全套 1344/1344；公共 20 样本源/pyz 20/20；默认 CLI/规则/计价/MCP/HTML 入口语义不变；新增代码/测试均为匿名公开内容，未带私证/真实板文件；仍待 dot 对公开版本独立复验。
## v1.99.93（多条 PCB DOCTYPE 结构冲突拒绝组件位置）

- 同一文档出现多条 PCB DOCTYPE（即使声明相同）或出现非 FOOTPRINT/PCB 的 DOCTYPE 视为结构冲突，不信任任何 position，组件 unknown（conflicting_doctype）、position=None，geometry 不因其为 true；公开 .epcb 内嵌 FOOTPRINT 模板 + PCB DOCTYPE 合法；新增 test_dot_v1192_multiple_doctype_conflict.py；全套 1312；仍待 dot 独立复验。
## v1.99.92（重复 HEAD 即使完全相同也拒绝）

- 任意多条 HEAD（即使 title/uuid 完全一致）均视为重复元数据拒绝为 unknown（name=null、warning），不静默接受；单 HEAD 正常不变；新增 test_dot_v1191_duplicate_identical_heads.py；全套 1311；仍待 dot 独立复验。
## v1.99.91（多条 HEAD 全缺字段也不静默接受）

- 多条 HEAD 即使全部同为缺 uuid/title 的不完整形态，也因重复且元数据不完整拒绝为 unknown（name=null、warning）；单 HEAD 正常/既有冲突规则不变；新增 test_dot_v1190_multiple_incomplete_heads.py；全套 1310；仍待 dot 独立复验。
## v1.99.90（多条 HEAD 缺失 title/uuid 也保守拒绝）

- 多条 HEAD 记录即使部分条缺 title 或 uuid，也视为元数据不完整/不一致，`_head_pairs` 判定冲突并拒绝（name=null、unknown、warning）；同名同 uuid 重复/既有冲突规则不变；新增 test_dot_v1189_multiple_head_missing_field.py；全套 1309；仍待 dot 独立复验。
## v1.99.89（原生 KiCad 实际 schema 不支持边界锁定）

- 依据 dot 01:53：真实 `drc.v1.json` 的 `unconnected_items` error + `track_dangling` warning 组合与空报告均只返回 `OFFICIAL-DRC-UNSUPPORTED` unknown，不冒充 KiCad 官方通过、不产假绿或假红；公开样本 source/pyz 复验一致。
- 新增 test_dot_v1188_kicad_native_unsupported_boundary.py；全套 1308；仍待 dot 独立复验。
## v1.99.88（公开仓库私链/私钥只读扫描回归）

- 新增 test_dot_v1187_public_no_private_links.py：只读扫描 Git 已跟踪文本文件，断言不含 `drive.google.com`/`docs.google.com` 私有链接、私钥头、`ghp_` 令牌或已知私有证据 ID；当前 0 命中；全套 1307；仍待 dot 独立复验。
## v1.99.87（数组 PCB 重复 COMPONENT id 整批拒绝锁定）

- 新增 test_dot_v1186_array_duplicate_component.py：数组 PCB 原始 COMPONENT 同 id 重复时整批不输出源 PAD 绑定（`footprint_instance_pad_bindings=[]`），唯一 COMPONENT 正控仍输出 generic binding；`geometry_complete=false`；全套 1306；仍待 dot 独立复验。
## v1.99.86（重复 COMPONENT id 原始行检出）

- `_epru_resolved` 对同 type+id 后写胜曾压掉重复 COMPONENT 行；现从原始数组记录先检出重复 id，所有涉及组件标记 `duplicate_component_id` 并置 `unknown`；公开 940 条无重复、字段/状态不变。
- 新增 test_dot_v1185_duplicate_component_id.py；全套 1305；仍待 dot 独立复验。
## v1.99.85（DOCTYPE 1.8 截断 COMPONENT 行保守 unknown）

- 真实 1.7/1.8 COMPONENT 为 9/10 字段；DOCTYPE 1.8 下少于 9 字段的截断行（8/7/2 字段）标记 `malformed_component_truncated` 并置 `unknown`；9 字段正常行保持 `extracted`；公开 940 条字段 940/940、状态 811/129 不变；全套无旧用例破坏。
- 新增 test_dot_v1184_doctype18_truncated_component.py；全套 1304；仍待 dot 独立复验。
## v1.99.84（COMPONENT 多余字段保守 unknown）

- 公开 940 条真实 1.8 COMPONENT 最长 len10；len>10 的多余字段即使为 None 也标记 `malformed_component_extra_fields` 并置 `unknown`，len10 正常行保持 `extracted`，位置/层仍按 1.8 新索引；公开 940 条字段 940/940、状态 811/129 不变。
- 新增 test_dot_v1183_component_extra_fields.py；全套 1303；仍待 dot 独立复验。
## v1.99.83（公开 940 条状态分布锁定）

- 在 test_dot_v1167_legacy_940_exact_fields.py 追加断言：公开 15 个 `.epro` 的 940 条 PCB COMPONENT `component_fields_status` 为 811 `extracted` + 129 `unknown`，合计 940；防止后续宽松解析造成假 extracted；全套仍 1302；仍待 dot 独立复验。
## v1.99.82（COMPONENT 第 10 字段必须 None）

- 公开 11 条 len10 真实 1.8 组件第 10 字段均为 None；现对显式非 None 的额外尾字段标记 `malformed_component_tail10` 并置 `unknown`，None 保持 `extracted`；位置/层仍按 1.8 新索引；公开 940 条字段 940/940 不变。
- 新增 test_dot_v1182_component_tail10_validation.py；全套 1302；仍待 dot 独立复验。
## v1.99.81（COMPONENT partition 仅 int 0 或数字字符串）

- 公开 940 条真实 1.8 组件 partition 分布为 int 0（919）与数字字符串 "1".."7"（21）；现对显式 bool/非数字字符串/其他整数标记 `malformed_component_partition` 并置 `unknown`；正常分区形态保持 `extracted`，位置/层仍按 1.8 新索引；公开 940 条字段 940/940 不变。
- 新增 test_dot_v1181_component_partition_validation.py；全套 1301；仍待 dot 独立复验。
## v1.99.80（COMPONENT 第 9 字段仅整型 0/1）

- 公开 940 条真实 1.8 组件第 9 字段分布为 932×int 0、8×int 1；现对显式 bool/字符串/None/其他整数标记 `malformed_component_tail` 并置 `unknown`，正常 0/1 行保持 `extracted`；位置/层仍按 1.8 新索引；公开 940 条字段 940/940 不变。
- 新增 test_dot_v1180_component_tail_validation.py；全套 1300；仍待 dot 独立复验。
## v1.99.79（DOCTYPE 1.8 COMPONENT 第 8 字段必须 meta dict）

- 依据 dot 02:37：DOCTYPE PCB 1.7/1.8 下 COMPONENT 第 8 字段显式非 dict 时标记 `malformed_component_meta` 并置 `unknown`，不得因位置字段有效而 `extracted`；位置/层读取仍按 1.8 新索引，正常 dict 行不变；公开 940 条真实组件字段 940/940 不变。
- 新增 test_dot_v1179_malformed_component_meta.py；全套 1299；仍待 dot 独立复验。
## v1.99.78（公开 .epro 层数候选 strict unknown 回归）

- 新增 test_dot_v1178_public_layer_candidate_strict.py：公开 15 个 `.epro` 即使含 `epru_copper_layer_codes_used` 下界/LAYER 记录，`layer_count_candidate` 全部 `unknown`、`copper_layer_count=None`、`copper_layer_codes=None`、`feeds_coupon=false`、`layout_unverified=true`；`board.layers=None`、`physical_stack_confirmed=false`、`layer_phys_copper_count/codes=None`、`copper_layer_codes_used=None`；有层使用的样本下界与使用层数相等但仍不升级；全套 1298；仍待 dot 独立复验。
## v1.99.77（数组 PAD_NET 重复/冲突保守拒绝）

- 新增 test_dot_v1175_array_padnet_duplicate_conflicts.py：同 local_id 的重复 PAD_NET（完全重复、不同网络、不同引脚）均使该组件 `footprint_instance_pad_bindings=[]`，不后写胜、不喂 SMT、`geometry_complete=false`。
- 全套 1297；仍待 dot 独立复验。
## v1.99.76（数组 HEAD 仅 uuid 冲突同样拒绝）

- 新增 test_dot_v1174_array_head_uuid_conflict.py：同一库两条 HEAD title 相同但 uuid 不同时同样发出“HEAD 元数据冲突”警告并清空元数据，库条目 `unknown`（`missing_footprint_name`）不 join；单 HEAD 正常库不变；全套 1295；仍待 dot 独立复验。
## v1.99.75（Origin 原始局部中心距 27 不同封装/13 距离差异锁定）

- 强化 test_dot_v1163_origin_library_head_join.py：独立读取公开 Origin 原始两板 PCB/库 PAD，确认 27 个参考号显式不同封装 ID、其中 13 个真实局部最小中心距不同（含 U8/U6）；产品输出仍 27 歧义、85 库候选 0 数值、不喂 SMT，原始局部距仅作证据不当成品 pitch；全套 1294；仍待 dot 独立复验。
## v1.99.74（Origin 85 库 pitch 候选 0 数值回归锁定）

- 强化 test_dot_v1163_origin_library_head_join.py：Origin 85 个库条目的 `package_pitch_candidate` 全部 `min_center_spacing_mm=None`、`feeds_smt=false`、`geometry_complete=false`、`kind=pin_pitch_candidate`；连同 110 行局部候选/27 歧义，继续 0 数值、不喂 SMT；全套 1294；仍待 dot 独立复验。
## v1.99.73（generic pad 变体矩阵：层/孔/坐标均不得冒充 PTH）

- 新增 test_dot_v1173_generic_pad_variants.py：8 个合成变体（PAD 层候选 1/2/12/99；孔 None/20/-1/"bad"；坐标一处 "bad"）全部仅输出 `layout=epro-footprint-pad-binding`、无 `kind`/PTH 字符串/`layer_code`/`layer`、`source_only_candidate=true`、`geometry_complete=false`、`hole_classification_unknown=true`；坏坐标仅省略 local_x/y；0 pads/vias 整板假绿；全套 1294；仍待 dot 独立复验。
## v1.99.72（generic footprint pad binding 回归锁定）

- 强化 test_dot_v1114_array_pure_pth.py：源绑定必须 `layout="epro-footprint-pad-binding"`、无 `kind` 字段、序列化不含 `epro-footprint-pth-candidate`，继续无 `layer_code`/`layer`、`geometry_complete=false`、`hole_classification_unknown=true`、`source_only_candidate=true`；锁定 dot 02:41 更名/去假层建议；全套 1293；仍待 dot 独立复验。
## v1.99.71（project.json footprint 内 uuid 一致性）

- 解析 `project.json` footprints 条目内 `uuid`；条目内 uuid 与键显式不一致时，对应库条目保守 `unknown`（`project_footprint_uuid_mismatch`）不进入 join；公开 Origin 85 项全部一致，结果不变；新增 test_dot_v1171_project_footprint_uuid_mismatch.py；全套 1293；仍待 dot 独立复验。
## v1.99.70（dict 形态 HEAD 冲突同样拒绝）

- dict 形态 HEAD（`{"type":"HEAD","title":...,"uuid":...}`）也纳入 title/uuid 冲突检测：多条 HEAD 不一致时同样发出“HEAD 元数据冲突”警告并清空元数据，库条目 `unknown`（`missing_footprint_name`）不 join；单 HEAD 正常库不变；数组 HEAD 路径保持 v1.99.66 行为。
- 新增 test_dot_v1170_dict_head_conflict.py；全套 1292；仍待 dot 独立复验。
## v1.99.69（Origin PCB-only 投影 27 显式封装歧义回归锁定）

- 强化 test_dot_v1163_origin_library_head_join.py：移除原理图组件后的 PCB-only 投影仍为 110 行候选、27 个 `ambiguous_pcb_footprint`（名称集合逐一锁定），全部 `min_center_spacing_mm=None`/`feeds_smt=false`，证明 27 灰不依赖原理图；公开 Origin 结果不变；全套 1291；仍待 dot 独立复验。
## v1.99.68（DOCTYPE PCB 1.8 畸形组件禁止旧布局回退）

- 依据 dot 02:37 建议：DOCTYPE 声明 PCB 1.7/1.8 时固定 COMPONENT 字段语义（partition/layer/x/y/angle/meta）；畸形 layer/x/y/angle 行直接 `unknown` 且 `position_units=None`，不再退回旧 7 字段索引猜位置；合法行仍保持字段一致与 conservative unknown；公开 940 条真实组件字段 940/940 不变。
- 新增 test_dot_v1168_doctype18_malformed_no_fallback.py；全套 1291；仍待 dot 独立复验。
## v1.99.67（940 条真实遗留 PCB 组件字段与身份回归）

- 按 dot 02:37 普查口径复跑公开 15 个 `.epro`：940 条 PCB COMPONENT 原始行 `position_units`/`layer_code`/`rotation_deg` 当前 940/940 一致、0 假 `extracted`（v1.99.52 修复后原 801/940 + 139 错误归零）；explicit `Device` 940/940、`Footprint` 812/812 一致；字段正确但铜变换权限未定者仍保守 unknown。
- 新增 test_dot_v1167_legacy_940_exact_fields.py；全套 1290；仍待 dot 独立复验。
## v1.99.66（数组 HEAD 元数据冲突保守拒绝）

- 同一 `.efoo` 数组库多条 HEAD 记录 title/uuid 冲突时发出“HEAD 元数据冲突”警告，清空 doc title/uuid，库条目保持 `unknown`（`missing_footprint_name`）不进入 join；单 HEAD 正常库不受影响。
- 新增 test_dot_v1166_conflicting_array_head.py；全套 1289；仍待 dot 独立复验。
## v1.99.65（project.json footprints title 与库 HEAD 一致性检查）

- 解析 `project.json` 的 `footprints` 显式 title；库 HEAD title 与项目声明不一致时标记 `project_footprint_title_mismatch` 并置 `unknown`，不进入 join；不用于补名。公开 Origin 85 项全部一致，结果不变（81 extracted/4 duplicate pad number unknown、166/171 join、27 歧义、132 源绑定）。
- 新增 test_dot_v1165_project_footprint_title_mismatch.py；全套 1288；仍待 dot 独立复验。
## v1.99.64（HEAD.uuid 与库文件名一致性保守检查）

- `.efoo` 库 HEAD.uuid 与文件名不一致时标记 `head_uuid_filename_mismatch` 并置 `unknown`，不进入 join；公开 Origin 85 库 uuid 全一致不受影响（81 extracted/4 duplicate pad number unknown）。
- 新增 test_dot_v1164_library_head_uuid_mismatch.py；全套 1287；仍待 dot 独立复验。
## v1.99.63（Origin 数组 HEAD 读取：85 库名与 166/171 join）

- 修复 `["HEAD", {uuid,title,...}]` 数组形态未被读取：公开 Origin 85 个 `.efoo` 库全部获得显式 title 与 16-hex uuid；81 库 extracted，4 个含重复焊盘号库保守 unknown；171 个 PCB 组件 join 166 `candidate_unverified` / 5 `unknown`（对应 4 库 + 重复焊盘实例），`footprint_name` 不伪造、`geometry_complete=false`、pads 仍空、132 源绑定与 27 显式歧义不变。
- 更新 test_multi_pcb_pitch.py 期望：27 例仍 `ambiguous_pcb_footprint`，另 83 个唯一 join 组件仅生成局部 pitch 候选（`min_center_spacing_mm=None`、`feeds_smt=false`、`geometry_complete=false`）；新增 test_dot_v1163_origin_library_head_join.py；全套 1286；仍待 dot 独立复验。
## v1.99.62（重复 project.json 成员拒绝后写覆盖）

- 重复 `project.json` 成员不再后写覆盖 Device→Footprint 映射：计入重复成员并发出“成员名重复”警告，保持无 source-only 绑定与灰灯。
- 新增 test_dot_v1162_duplicate_project_json.py；全套 1285；仍待 dot 独立复验。
## v1.99.61（畸形 PAD 局部偏移不编造）

- 新增 test_dot_v1161_malformed_pad_offset_omitted.py：库内 PAD 局部坐标 `f[6]` 为字符串 `"bad"` 时，generic source-only binding 仍保留源身份但不输出 `local_x_units`/`local_y_units`，无 `layer_code`、`geometry_complete=false`，不编造几何。
- 全套 1284；仍待 dot 独立复验。
## v1.99.60（legacy 库模板缓存顺序修复）

- STM legacy Device→Footprint 回退的库模板缓存改为按库独立缓存，库头版本允许集合按组件来源逐次判定；先前显式引用遇到的 1.6 库头不再污染后续合法 Device 回退；显式引用仍严格拒绝 1.6、不产生绑定。
- 新增 test_dot_v1160_legacy_header_cache_order.py；全套 1283；仍待 dot 独立复验。
## v1.99.59（SMB 等义 alias 重排/正负零回归固化）

- 新增 test_dot_v1159_smb_reorder_regressions.py 2 例：等义 alias 逆序且 y 为 ±0.0 时仅保留真实负间隙红灯与 1 对物理配对计数，不产生别名冲突灰；几何不完整时等义逆序只保留几何不完整局部测量灰（0.1000mm，reason SMB_GEOMETRY_INCOMPLETE），不产生别名冲突灰。
- 全套 1282；仍待 dot 独立复验。
## v1.99.58（STM legacy 7 目标身份精确回归）

- test_dot_v1155 收紧为逐条断言 7 个 STM 目标 (component_id, local_id, number, net, footprint_document) 与 dot 候选清单完全一致；代码无行为变化；全套 1280；仍待 dot 独立复验。
- 复核否决接受 Origin 底面 comp[3]=2 扩展：既有 	est_bad_placement_or_pin_mismatch 明确把该放置字段值视为非法，保持 comp[2:4]==[0,1] 保守契约。
## v1.99.57（Origin 16-hex 库 source-only 132 绑定；签名不含板级网络名）

- 公开真实 Origin ProPrj_Origin.epro 的 85 个 footprint 库名为 16-hex（非32-hex）；库键校验兼容 16/32-hex，提取 132 个 generic source-only pad binding（含局部中心坐标；pads 仍空、ias 1139、geometry_complete=false、无 layer_code/孔/铜属性），archive 无新增内部字段。
- 跨板同封装签名改为仅比较局部源身份/几何 (local_id, number, local_x_units, local_y_units)，不含板级网络名；Origin C25 两板同 7cba 封装仅网络名不同不再误判 ambiguous，显式不同封装仍 27 例 ambiguous、0 数值 pitch。
- 新增 test_dot_v1157_origin_16hex_bindings.py；更新 v1127 同名跨板仅网络不同的 name-only 语义；全套 1280；公共 20 样本源/pyz 20/20；CI #398 success；仍待 dot 独立复验。
## v1.99.56（legacy Device 回退保守负控）

- 新增 test_dot_v1156_stm_legacy_negative_controls.py：正向唯一 Device→Footprint+PAD_NET 双射输出 1 条 source-only；显式 Footprint（含坏引用）、重复 Device、缺/矛盾 PAD_NET、库内重复本地 PAD ID 全部保持空输出，不回退猜数据。
- 全套 1279；仍待 dot 独立复验。
## v1.99.55（STM legacy Device→Footprint source-only 7 目标绑定）

- 公开真实 STM ProPrj_stm32_board.epro：无显式 Footprint 的 DC1/SCREW1–4 通过 project.json 的 Device→Footprint 唯一映射（严格仅无显式引用、唯一 Device、PAD_NET 全集双射）恢复 3+4=7 个 generic source-only pad binding；含字符串型 local_id e2e2、1.6 库版本 JSON 头与显式 90° 放置。总绑定 114→121；不写入 pads、不升 geometry/铜环/孔属性；rchive 输出不增内部字段。
- 新增 test_dot_v1155_stm_legacy_device_bindings.py；全套 1277；仍待 dot 独立复验。
## v1.99.54（公开实板 1.8 元数据/多板歧义回归固化）

- 公开实际样本核对：Kraken BitPirate_Main_PCB.epro（真实 SHA 038cdb…）9/9 PCB 元件 extracted，含 U2/PORT1/PORT2 字符串 partition 的位置/层/角恢复；原工程 47 条 source-only 绑定（e265 44 条 + e245 3 条），无几何/铜环推断。STM ProPrj_stm32_board.epro（真实 SHA 97d560…）105 件中 100 extracted、5 件 missing_footprint，C1 等 23 个 −90° 角恢复为 270°、坐标/层正确。
- Origin ProPrj_Origin.epro 公开实际样本：58 多板同名位号、27 不同显式封装全部归 ambiguous_pcb_footprint，13 个原始最小间距不同，0 数值间距假结论。
- 新增 test_dot_v1154_public_real_metadata.py；全套 1276；仍待 dot 独立复验。
## v1.99.53（DRC 私有 218 例角色/affected 边界收口）

- 私有 218 例匿名 DRC 矩阵本地回放达到 **218/218** 语义匹配（v1.99.14 为 186/218；v1.99.51 为 210/218），无假绿；剩余 8 例中的 affected 元数据 false red 与 1 例回归全部修复：typed warning 的 details/items/checks 无定位 affected 不冒红；untyped warning affected child 不冒红；scoped 已知 provider KiCad 的显式 error 保持红、warning affected child 不冒红；provider=unknown report 仍按 wrapper 处理；旧 v1112 独立红 child 等既有判例全部保持。
- 新增 test_dot_v1153_drc_affected_role.py；全套 1273；仍待 dot 独立复验。
## v1.99.52（1.8 COMPONENT 9/10 字段结构定类）

- 真实 1.8 COMPONENT 按 [id, partition, layer, x, y, angle, meta_dict, ...] 结构定类，再逐字段校验；非整数/字符串 partition（1/4/5）、signed angle（-90/45/135 等）与非法 layer 99 不再回退旧索引把 x/y/角度读错；非法 layer 保位置/角度但标 malformed_layer unknown。
- 私证 6 个实际变体核对：bad_angle 45° 恢复 [2.54,0.0508] Top45 extracted；bad_layer 99 unknown malformed_layer 且位置正确；bad_partition 1 与 component_true_xy_1_2 正控正确；两个显式 ref 冲突变体保持 unknown。
- 新增 test_dot_v1152_component_18_schema.py；全套 1269；仍待 dot 独立复验。

## v1.99.51（DRC 真实矩阵角色/身份边界修复）

- 基于 dot 私证 218 例 DRC 矩阵本地回放（匿名人造输入，不读取/不上传真实板）：修复 ok=true+空 details 正控被误灰、status ok 空 value 容器误绿、report 根 errorInfo 元数据吞独立红 child、errorType=null 吞红、typed leaf 的 details/errors 受影响对象被提升假红、status ok error 元数据/冲突容器/details 与空 sibling 冲突吞红或漏冲突、unsupported index-only 虚红、双索引冲突抹红、无 ID 同坐标不同 objs 及 51 元素尾部合并丢红。
- 本地回放 210/218 语义匹配（v1.99.14 为 186/218），25 修复 / 1 退化；残余 8 均为 unsupported 报告 affected 元数据 false red；无假绿；全套 1268 测试通过；仍待 dot 独立复验，不宣称真实板修复。

## v1.99.50（多板不同显式封装引用端到端歧义回归）

- `test_dot_v1127_multiboard_array_bindings.py` 增补集成测试：同 archive 两 PCB 同位号 U1 指向两个不同显式 hex Footprint 库（各 2 PAD + PAD_NET 双射），经 `parse_project` → `board_to_check_input` 投影后归 `ambiguous_pcb_footprint` unknown，不折叠 name-only；代码无行为变化；版本 1.99.50；全套 1259 测试。

## v1.99.49（DRC 252 组合矩阵回归测试固化）

- `test_dot_v1123_warning_checks_red_child.py` 固化 DRC 7 类根 × 6 容器 × 3 形态 × 2 类独立红（显式红+geo、仅 errorType 强身份）共 252 组合：全部保留 red31、ok 根无 green；代码无行为变化；版本 1.99.49；全套 1258 测试。

## v1.99.48（DRC 状态根 details 空时保留其他容器红）

- `details=[]` 且无 passed 的状态根（如 `{status:ok,details:[],checks:{31:红31}}` 或 `checks:[红31]`）不再只报 `OFFICIAL-DRC-EMPTY-UNVERIFIED` 丢红；保留独立显式红 child 并加 `OFFICIAL-DRC-CONFLICT`；passed 显式时仍 `OFFICIAL-DRC-PASSED-MISMATCH`。
- 新增 1 例测试；版本 1.99.48；全套 1257 测试。

## v1.99.47（DRC failed 状态 details 空时保留其他容器红）

- `_flatten_status_payload` 在 `details` 显式为空/无叶子时继续遍历 `checks/items/list/findings/errors/results/violations/value/result` 等容器，保留独立显式红 child；`{status:failed,details:[],checks:{31:红31}}` 不再丢红，同时保留 `OFFICIAL-DRC-STATUS-ERROR`；旧无红失败状态与有 details 红明细行为不变。
- 新增 1 例测试；版本 1.99.47；全套 1256 测试。

## v1.99.46（DRC passed=false 其他容器红 child 保留）

- `passed=false,details=[]` 且 `checks/items` 等容器含独立显式红 child 时同样保留红并加 `OFFICIAL-DRC-PASSED-MISMATCH`（此前仅 passed=true 分支保留，passed=false 会丢红）；无红空 details 的旧 `OFFICIAL_DRC_PASSED_MISMATCH` 控制不变。
- 新增 1 例测试；版本 1.99.46；全套 1255 测试。

## v1.99.45（DRC 映射畸形不假绿与 passed=true 其他容器红）

- ok 根 `checks/list/items` 为非空字典映射但值只有空列表/标量/无法识别嵌套时降 `unknown`，不再整板绿；`passed=true,details=[]` 但其他容器含独立显式红 child（强 errorType 或红 severity+type+layer/net/几何）时保留红并加 `OFFICIAL-DRC-PASSED-MISMATCH`，不再整板绿；旧 affected 防误红控制不变。
- 新增 2 例测试；版本 1.99.45；全套 1254 测试。

## v1.99.44（DRC 纯映射字典保留红 child）

- `_flatten_official` 对无任何已知报告/违例键、且值全为字典/列表的纯映射（如 `checks:{id:leaf}`/`findings:{id:leaf}`）递归展开其值保留显式红 child；修复最小 `status:ok/globalIndex:7/checks:{31:红31}` 旧只报 PASSED-MISMATCH 丢红的问题；独立 `checks:{31:红31}` 也保留 red31 且不假绿。
- 新增 1 例测试；版本 1.99.44；全套 1252 测试。

## v1.99.43（dot 02:38 DRC：ok 根 checks 映射嵌套红 child 不假绿）

- `drc_bridge._iter_nested_container_dicts` 递归枚举 `checks/list/items` 内 `{id: leaf}`、`{items:[leaf]}` 等字典映射候选；ok 根（`status/severity/description/globalIndex`）带嵌套映射红 child 时保留 red31 且根降 unknown，不再整板绿；warning 根同类嵌套映射仍保留红 child + yellow 根。
- 旧直接列表/防误红 affected 控制不变；新增 2 例测试；版本 1.99.43；全套 1251 测试。

## v1.99.42（多板 array instance geometry 负控）

- `test_dot_v1127_multiboard_array_bindings.py` 增补第二块 PCB 含非字符串 PAD_NET 畸形时整批多板绑定不输出（任一板坏则整批保守空）负控；代码无行为变化；全套 1249 测试；版本 1.99.42。

## v1.99.41（dot 02:38 Origin 多板：array instance geometry 多 PCB 支持）

- `_array_instance_geometry` 由单板门控扩展为同 archive 多块 PCB：每板严格独立索引 COMPONENT/ATTR/PAD_NET（共享库只扫描一次），任一板/记录/库不合法整批不输出；仍只展开顶层 0/90°、显式唯一引用且 PAD_NET 全集双射（含仅空号+空网+未映射占位过滤）的实例。
- 多板时绑定/rect/via id 加 `board_path/` 前缀保证唯一；单板 id 格式不变；不冒充几何/孔属性；跨板同位号同 ref 绑定签名不同由 `board_to_check_input` 归 `ambiguous_pcb_footprint` unknown。
- 新增 `test_dot_v1127_multiboard_array_bindings.py` 1 例；版本 1.99.41；全套 1248 测试。真实 Origin 多板 55 占位/13 局部中心距是否覆盖仍待 dot 私包复验。

## v1.99.40（generic pad binding 局部中心单位断言）

- `test_dot_v1114_array_pure_pth.py` 正向断言 generic pad binding 保留源局部中心单位 `local_x_units=0`/`local_y_units=0`（v1.99.34 字段）且不声明几何完整；代码无行为变化，全套 1247 测试；版本 1.99.40。

## v1.99.39（dot 02:04 DRC：ok=true + 空 findings/errors/details/checks 不假绿）

- `{"ok":true,"findings":[]}`、`{"ok":true,"errors":[]}`、`{"ok":true,"details":[]}`、`{"ok":true,"checks":[]}` 直接空结果容器归 unknown，不再假绿；`ok=false` 仍走既有 wrapper error 优先分支不改语义；`ok/value` 专门空容器校验保持。增补 `test_dot_v1123_warning_checks_red_child.py` 断言；全套 1247 测试；版本 1.99.39。

## v1.99.38（dot 02:04 DRC：status ok + errors=[] 不再假绿）

- 仅含 `{"errors": []}` 的旧公开契约保持 green；`{"status":"ok","errors":[]}`、`{"status":"ok","severity":"ok","description":"x","globalIndex":7,"errors":[]}` 等带状态/元数据的空 errors 容器归 unknown，不冒完整通过。增补 `test_dot_v1123_warning_checks_red_child.py` 断言；全套 1247 测试；版本 1.99.38。

## v1.99.37（dot 02:38 DRC：ok 根带红 child 不整板绿；裸空容器不假绿）

- `{status:ok, severity:ok, description, globalIndex:7, checks/items/list:[显式红31]}` 不再整板绿：扫描保留独立红 child（强身份或显式红+type+layer/net 定位），ok/green 根降为 unknown 冲突（仍保留红）；无定位 affected 控制不变。
- 仅含空结果容器的裸对象 `{findings:[]}`、`{items:[]}`、`{details:[]}`、`{list:[]}`、`{checks:[]}`（含 status ok/index7/findings[]）归 unknown，不再假绿；保留公开契约 `[]`、`{violations:[]}`、`{errors:[]}`、`{passed:true, details:[]}`、`ok/value` 专门的空容器校验。
- 增补 `test_dot_v1123_warning_checks_red_child.py` 2 例；版本 1.99.37；全套 1247 测试。真实样本仍待 dot 复验。

## v1.99.36（dot 02:38 DRC：warning checks/items/list 无 errorType 显式红+layer/net 独立 child）

- warning `checks`/`list` 内无 errorType 但显式红 severity+type 且带 `layer`/`net`/几何定位字段的独立红 child 单独保留（对应 dot 02:38 checks 实际形状）；无定位 affected 控制仍不冒红。
- warning `items` 触发 UNSUPPORTED 时，带 errorType 强身份或显式红+type+定位字段的 child 也先保留红，再保留 UNSUPPORTED unknown 边界（不再只 unknown 吞红）。
- 增补 `test_dot_v1123_warning_checks_red_child.py` 2 例；版本 1.99.36；全套 1245 测试。真实样本仍待 dot 复验。

## v1.99.35（dot 01:33 SMB：等义 alias 逆序/表达不同规范化全等消冲突灰）

- `_mask_alias_canonical_map`：仅当 alias 列表全部记录合法、来源内 id 唯一且可得到 `id -> (side, shape)` 规范化映射时返回；`_check_mask_bridge` 对 `mask_openings`/`solder_mask_openings` raw 不等再检查两映射是否全等，全等则不判别名冲突（记录逆序、id/name 等义表达不同），保留真实局部间隙测量（如 .40 红）；任一坏项/重复/真实几何或 ID 矛盾仍灰。
- 新增 `test_dot_v1126_smb_alias_reorder.py` 2 例；版本 1.99.35；全套 1243 测试。真实 SMB 样本仍待 dot 复验。

## v1.99.34（dot 02:38 Origin：同 hex 引用跨板局部 PAD 绑定分歧）

- generic `epro-footprint-pad-binding` 仅原样追加库内局部中心单位 `local_x_units`/`local_y_units`（PAD f[6]/f[7]，仅数值；不换算 mm、不声明几何/孔属性）。
- `board_to_check_input` 按 `(document, 位号)` 汇总 source-only PAD 绑定签名（local id/编号/网/局部中心单位）；`_pcb_group_for_check` 对同显式 hex 引用但签名不同的多板同位号，归 `ambiguous_pcb_footprint` unknown（不折叠 name-only）；签名相同保持 name-only；仍不喂 SMT。
- 新增 `test_dot_v1125_pcb_binding_divergence.py` 2 例；版本 1.99.34；全套 1241 测试。真实 Origin 13 局部中心距是否覆盖仍待 dot 私包复验。

## v1.99.33（dot 02:38 Origin：重复 ATTR ID 跨 parent 冲突广播）

- `_epru_attr_multi_map` 以 raw ATTR 的 `f[1]` 为 ID（原只取 r["id"] 对 array 记录为空）：同一 ATTR ID 跨不同 parent 重复且字段不同（如 e4 同时挂 e2 REF 与 e3 REF2），所有涉及 parent 都收到各变体并判 component_fields unknown/footprint=None 带 footprint reason；同 parent 重复保持；同 ID 相同字段不误报。
- 新增 `test_dot_v1116_attr_dup_conflict.py` 跨 parent 1 例；版本 1.99.33；全套 1239 测试。待 dot 真实 Origin 复验。

## v1.99.32（dot 02:04 DRC：warning checks/list errorType 强身份单独即红）

- warning typed+index 叶 `checks`/`list` 内 child 只要带 `errorType`/`errorObjType`/`errorInfo` 强身份即按红保留（即使无 severity/type/rule），不再整根吞成 yellow；无 errorType 的 affected 控制仍不冒红；warning 自身 ID34 保持。
- 增补 `test_dot_v1123_warning_checks_red_child.py` 第 4 例；版本 1.99.32；全套 1238 测试。真实样本仍待 dot 复验。

## v1.99.31（legacy native PAD 大写字段别名容错）

- epru2-log 段级 FOOTPRINT PAD 提取增加大写字段别名：编号 `Num`/`Number`/`PadNumber`/`PinNumber`，局部中心 `CenterX`/`CenterY`/`X`/`Y`/`PositionX`/`PositionY`；已有小写/驼峰优先不变；不改变缺失字段灰灯；仅原样读取显式键，不猜布局。
- 新增 `test_dot_v1124_native_upper_pad_keys.py` 1 例；版本 1.99.31；全套 1237 测试。真实 STM DC1/SCREW 7 孔是否命中此形态仍待 dot 私包复验。

## v1.99.30（v1.99.27 混合库绑定的负控回归）

- `test_dot_v1114_array_pure_pth.py` 增补混合库负控：库同时含 PAD+VIA 但 PAD_NET 缺 VIA 绑定（全集双射不成立）时，不输出任何 generic pad binding；确保 source-only 候选不越过完整 PAD_NET 门槛。代码无行为变化；全套 1236 测试；版本 1.99.30。

## v1.99.29（dot 02:04 DRC：warning checks/list red severity+errorType 无 type）

- 承接 v1.99.28：warning typed+index 叶 `checks`/`list` 内红 child 若带显式红 `severity`/`level` 且有 `errorType`/`errorObjType`/`errorInfo` 强身份（即使无 type/rule）也单独保留（如 31），不整根吞成 yellow；仍要求 errorType 强身份，旧无 errorType affected 控制不冒红；warning 自身 ID34 保持。
- 增补 `test_dot_v1123_warning_checks_red_child.py` 第 3 例；版本 1.99.29；全套 1235 测试。真实样本仍待 dot 复验。

## v1.99.28（dot 02:04 DRC 残余：warning checks/list 子红）

- warning typed+index 叶（如 `severity=warning,type=track_dangling,globalIndex=34`）的 `checks`/`list` 内如另有带显式 `errorType`/`errorObjType`/`errorInfo` 身份且带显式违例类型（type/category/rule/code）的独立红 child（如 31），不再整根吞成 yellow：保留该 child 红 + 原 warning yellow；无 errorType 的 affected/相邻对象（旧 v1107 控制的红9）仍不冒红；warning 自身 ID34 不丢。
- 新增 `test_dot_v1123_warning_checks_red_child.py` 2 例；版本 1.99.28；全套 1234 测试。真实 sample 是否还含无 errorType 的真红需 dot 样本再定。

## v1.99.27（dot 02:41 STM 混合库 source-only pad binding）

- 阵列实例几何对混合库（同时含嵌套 VIA 与 PAD）也输出 generic `footprint_instance_pad_bindings`（`epro-footprint-pad-binding`）：只留源 identity/number/net/local_id/组件/封装，`source_only_candidate=true`/`geometry_complete=false`/`hole_classification_unknown=true`，不冒充孔/铜环/整板；VIA 仍走原 via 提取；PAD_NET 全集双射与严格占位过滤门槛不变，几何/整板不变绿。
- 增补 `test_dot_v1114_array_pure_pth.py` 混合库 1 例；版本 1.99.27；全套 1232 测试。是否对应真实 STM DC1/SCREW 7 孔待 dot 私包复验（当前仅按混合库条件推断，未读取私有工程）。

## v1.99.26（dot 02:04 DRC 残余：warning items 子红）

- 未支持拒收路径的 warning 根 `items`：除显式 error/fatal/critical child 外，无 severity 但带显式违例类型（type/category/rule/code，非 REPORT_/report）且带 errorType/globalIndex 身份的红 child 也单独保留（如 31），避免整根 warning 吞真实红；无 type 的普通 affected（如 errorType+ID9）仍不冒红；OFFICIAL-DRC-UNSUPPORTED 灰灯继续覆盖整份不完整。
- 新增 `test_dot_v1122_warning_typed_items.py` 2 例；版本 1.99.26；全套 1231 测试。真实 warning 样本是否仍需区分待 dot 复验。

## v1.99.25（dot 02:41 Kraken 占位负控回归）

- `test_dot_v1114_array_pure_pth.py` 增补严格三条件占位过滤负控：空号空网但 local_id 命中真实库 PAD 占位保留；非空号/空网但 local_id 未映射真实 PAD 不删而阻止实例绑定（仅空号+空网+未映射三条件同时满足才过滤）。代码无行为变化；全套 1229 测试；版本 1.99.25。

## v1.99.24（dot 02:04 DRC 203 残余：空结果容器不绿）

- `ok=true` 且 `value` 仅含空结果容器（`result:{}`/`result:[]`/`details:[]`/`list:[]`/`errors:[]`/`findings:[]`/`violations:[]`/`items:[]`/`checks:[]` 等，且无实际明细）不再落空容器判绿：输出 unknown（无实际 DRC 明细，不能当完整成功）；`value={}`/`value=[]` 同上；`value:{board,result:{passed:true,details:[]}}` 既有明示形态按公开测试保持绿。
- 扩展 `test_dot_v1120_drc_empty_value.py` 覆盖 8 种空容器；版本 1.99.24；全套 1228 测试。DRC 其余残余待 dot 样本。

## v1.99.23（dot 01:33 SMB：同记录等义 alias 规范化）

- `_mask_opening_id`：同记录 id/name/designator/ref 多个等义 alias 仅首尾空白差异时按 trim 后全等接受并返回规范值（如 id="C", name=" C " → C）；单 alias 带空白仍畸形；trim 后不等仍别名冲突；不改变独立带空白占位的旧灰行为。
- 新增 `test_dot_v1121_smb_alias_norm.py` 1 例；版本 1.99.23；全套 1228 测试。SMB 仍待 dot 真实样本复验；15 局部中心距/Kraken 44/STM7 仍待做。

## v1.99.22（dot 02:04 DRC 203 残余：ok=true 空 value 不绿）

- `ok=true` 且 `value={}`/`value=[]` 不再落空容器判绿：输出 unknown（无实际 DRC 结果内容，不能确认完整成功）；`value=null` 仍 unknown；`passed:true,details:[]` 等既有明示形态按原测试保持。
- 新增 `test_dot_v1120_drc_empty_value.py` 1 例；版本 1.99.22；全套 1227 测试。DRC 剩余待 dot 真实样本/复验。

## v1.99.21（dot 02:38 Origin：真实 1.8 partition=1/'1' 三例）

- ERP 1.8 COMPONENT 新布局检测放宽 partition 为 int/str `1`（不仅 0）：真实 3 个 partition='1' 实例不再旧位置索引回退，layer/position/angle 正确；旧合成 x=1000 仍不误命中；全套既有 ORIGIN/ESP 样本测试保持。
- 新增 `test_dot_v1119_partition_one.py` 1 例；版本 1.99.21；全套 1226 测试。真实 Origin 171 全量/168→171 待 dot 复验。

## v1.99.20（dot 02:38 Origin：重复 PAD ID raw 冲突先于 resolved）

- `.efoo` FOOTPRINT blob 的 PAD 集合先按原始 `_array_records` 分组检测：同 PAD ID 但字段不同（如不同 shape）不再被 `_epru_resolved` 后写胜吞掉；该库封装条目降 `unknown` 并带 `duplicate_pad_id_conflict` reason；相同重复不误报。
- 新增 `test_dot_v1118_pad_dup_conflict.py` 1 例；版本 1.99.20；全套 1225 测试。待 dot 真实 Origin 复验；13 局部中心距仍待样本。

## v1.99.19（dot 02:38 Origin：PCB-only 27 真冲突出 `ambiguous_pcb_footprint`）

- `_pcb_group_for_check` 先比较组内 PCB 显式 hex Footprint 引用集合（`[0-9a-fA-F]{16,}`）再折叠：多 PCB 同治号显式不同 hex 引用不再退 name-only，输出 unknown `package_pitch_candidate` + `ambiguous_pcb_footprint`（无数值、不喂 SMT）；同引用仍 name-only；非 hex 名称旧样本指标不变（避免破坏 epro2/16 样本登记）。
- 新增 `test_dot_v1117_pcb_ref_conflict.py` 2 例；版本 1.99.19；全套 1224 测试。真实 Origin 27 案例待 dot 四入口复验。

## v1.99.18（dot 02:38 Origin：重复 ATTR ID 冲突先于后写胜）

- `_epru_attr_multi_map` 改按原始 `_array_records` 遍历 ATTR：相同 ATTR ID 但不同 parent/key/value（如两个不同 Footprint 引用）不再被 `_epru_resolved` 后写胜吞掉；多来源冲突由 `_component_fields` 判 `unknown`、footprint=None 且带 `footprint` reason；相同重复无冲突保持原状。
- 新增 `test_dot_v1116_attr_dup_conflict.py` 1 例；版本 1.99.18；全套 1222 测试。重复 PAD ID / raw PAD_NET 冲突仍待后续。

## v1.99.17（dot 02:41 Kraken 候选更正：generic pad bindings + 严格占位过滤）

- 原 `footprint_instance_pths`/`epro-footprint-pth-candidate` 更名 `footprint_instance_pad_bindings`/`epro-footprint-pad-binding`：不把普通 PAD 绑定称 PTH，不硬写 `layer_code=1`/TopLayer；只留源真实 identity/number/net/component/footprint 与 `source_only_candidate=true`/`geometry_complete=false`/`hole_classification_unknown=true`，不冒充孔形状/孔径/镀层/铜环/整板几何。
- 阵列 PAD_NET 严格占位过滤：仅当 **空号 + 空网 + local_id 不在真实库 PAD 集合** 三条同时满足才丢弃；任何非空/歧义/重复/越界不删并继续走既有拒绝；真实 Kraken 原 99=44 真实+55 占位场景可由 source-only 44 绑定按原工程验证，不改原件。
- 更新 `test_dot_v1114_array_pure_pth.py`（含两个严格空占位仍只 1 绑定、无假层字段）；版本 1.99.17；全套 1221 测试。待 dot 用真实 Kraken 44 复验。

## v1.99.16（dot 02:38 Origin：efoo 库 ID/HEAD title join）

- `.efoo` blob 封装条目的 `id` 改用 bare UUID（原登记整条 `FOOTPRINT/<uuid>.efoo` 路径导致 join 0）；`path` 仍保完整可追溯。
- 解析 `.epru`/array 中 `HEAD`/`HEADER` dict 的显式 `title`/`name` 作为文档 title、显式 `uuid` 作为 doc_uuid（只收非空字符串），封装 name 不再 null；真实 Origin 85 库/171 件 join 待 dot 复验。
- 新增 `test_dot_v1115_efoo_head_join.py` 1 例；版本 1.99.16；全套 1221 测试；不改原件/不声称整体 geometry=true。

## v1.99.15（dot 02:04 Kraken：纯 PTH 阵列 source-only 候选）

- `_array_footprint_template` 允许纯 PAD（无嵌套 VIA）库；`_array_instance_geometry` 在 1 PCB/1 .epcb/显式唯一 Ref/全部 PAD_NET 双射且无中心矩形/VIA 的纯 PTH 库下产出 `footprint_instance_pths` source-only 候选（local_id/number/net/component/footprint 可追溯），不放 `pads` 以免混入已验证几何/破坏 STM/ESP 既有 pads 计数。
- 候选 `source_only_candidate=true`、`geometry_complete=false`、`hole_classification_unknown=true`；不冒充铜环、整板几何、制造或订单；无 CAM 不做普遍推断。
- 新增 `test_dot_v1114_array_pure_pth.py` 1 例；版本 1.99.15；全套 1220 测试。待 dot 用真实 Kraken 44 复验（当前本地无私有源）。

## v1.99.14（dot 02:04 整板虚绿：passed+list/result/value 容器）

- `passed:true` 且带 `globalIndex`、结果放在 `list`/`result`/`value` 容器（无 `details`）时，不再只报 COUNT-MISMATCH 并把 child31 吞掉；容器纳入结果选择递归，保 `OFFICIAL-CLEARANCE red31` + unknown 不一致灰、无绿。
- 新增 `test_dot_v1113_drc_passed_containers.py` 1 例；版本 1.99.14；全套 1219 测试。

## v1.99.13（dot 02:04 DRC：warning 根吞 items 内真实红）

- warning 叶 `items`/`details` 内若存在显式 `severity/level=error` 且带 `globalIndex`/`errorType` 身份的独立红 child，不再整根终止吞掉；按显式红保留 child31 + unsupported 灰。普通 affected items（仅 errorType+ID9 无显式红 severity）保持不冒红，旧正控不变。
- 新增 `test_dot_v1112_drc_warning_items.py` 2 例；版本 1.99.13；全套 1218 测试。

## v1.99.12（dot 02:04 DRC P0 残余：泛 severity 根/空状态/长 objs/红计数）

- 带 `type`+`severity` 的 `globalIndex` 根若同时含 `details`/`errors`/`findings`/`violations`/`result`/`value` 硬容器，不再按显式叶吞 child31 或变绿7；递归保 red31、无绿7（`checks`/`items` 的 typed 真叶仍保 31）。
- 仅 `status`/`severity=ok` 且空 `details`/无明细的“状态成功”不再虚绿：`OFFICIAL-DRC-EMPTY-UNVERIFIED` unknown；`passed:true,details:[]` 显式完整成功仍绿。
- `_sanitize` 超 500 字符字符串截断附 8 位 SHA，`objs` 长尾 A/B 不再误合，相同尾仍合 1。
- unsupported 报告“已保留红 N”计数改为只数真实 red finding，双索引冲突 unknown 不再误称保留红 1。
- 新增 `test_dot_v1111_drc_severity_empty_objs.py` 3 例；版本 1.99.12；全套 1216 测试。

## v1.99.11（dot 02:04 Kraken 根因：ERP 1.8 COMPONENT/len22 ATTR/PAD_NET 6 字段）

- `_epru_attr_map`/`_epru_attr_multi_map`：len≥22 且 f[5]/f[6] 为 null 的合法 ATTR 不再误回退 `pid=f[2]=0`，正确取 parent=f[3]/key=f[7]/value=f[8]。
- `_epru_components`：真实 1.8 COMPONENT `[id, partition0, layer1/2, x, y, angle]` 不再把 partition/layer 当 x/y；层/位置/角度按新 layout 正确取值；旧 layout 保持。
- `_array_instance_geometry`：6 字段尾 0 PAD_NET 不再被 len5 gate 全拒（仍需前 5 字段字符串且尾严格 int 0）。
- 新增 `test_dot_v1110_epru_18_layout.py` 1 例；版本 1.99.11；全套 1213 测试。阵列纯 PTH 模板/44 绑定与 source-only 字段仍待后续。

## v1.99.10（dot 01:33 SMB：verified + 不完整区分几何完整性灰）

- SMB：`geometry_complete=false` 但阈值 verified 合法且不能证红时，不再用 `_unverified` 误称“阈值未经官方核对”；改 `SMB_GEOMETRY_INCOMPLETE` 几何完整性灰并保留局部 `0.0500mm` 测量；有效阈值能证红时仍 red+不完整灰；阈值冲突/缺 verified 仍走阈值未核对灰。
- 新增 `test_dot_v1109_smb_geometry_reason.py` 1 例；版本 1.99.10；全套 1212 测试。

## v1.99.9（dot 01:34 残余：长 detail 尾不同 + camel/snake 索引冲突）

- DRC：超过 500 字符的 detail 截断后附 8 位全量消息 SHA 后缀（显示有界），去重比较用完整 detail，长尾不同不再被吞；相同长消息仍合 1。
- `globalIndex` 与 `global_index` 同时存在且值不同：不任选 32，finding 降 `unknown`，保留 `global_index_conflict=true`、`global_index_values=[31,32]` 与冲突 detail；同值仍正常。
- 新增 `test_dot_v1108_drc_long_index_conflict.py` 2 例；版本 1.99.9；全套 1211 测试。

## v1.99.8（dot 01:34 历史退化：typed+index 真 leaf 保 31、warning 34 不冒 9 红）

- DRC：带 `type`/`category`/`rule`/`code`（非 report type/`REPORT_*`）或 `severity/level`+描述的 `globalIndex` 节点即使带 `checks`/`items` 也按显式违例叶；`type=clearance globalIndex31 severity=error checks[affected 9]` 保 red31 不换 9；`type=track_dangling globalIndex34 severity=warning` 保持 yellow34 不冒 affected9 红；report type/code 仍优先根/拒收，unsupported indexed report 仍只灰。
- 新增 `test_dot_v1107_drc_typed_leaf.py` 3 例；版本 1.99.8；全套 1209 测试。

## v1.99.7（dot 01:34 DRC P0：value/result 嵌套虚绿 + 空 details 旁清 + objs canonical）

- DRC：`status:"ok"`/`globalIndex` 的 `value`/`result`/`findings`/`errors`/`checks` 等容器 wrapper 不再落到 `_is_leaf` 当绿/红叶；`status ok+globalIndex7+value.result.details[leaf31]`、`value.result.violations[leaf31]`、`result.violations[leaf31]` 均保 `OFFICIAL-CLEARANCE red31`、无绿（不再 OFFICIAL-UNKNOWN green7）。
- `passed:true`+空 `details` 旁有 `findings`/`errors` 等真实 child31 时保 child 红 + `OFFICIAL-DRC-PASSED-MISMATCH` 灰（不再吞 child 仅灰）。
- `objs` 去重键改用 canonical JSON（sort_keys），同逻辑 objs 仅键顺序不同不再双红。
- 新增 `test_dot_v1106_drc_nested_wrappers.py` 3 例；版本 1.99.7；全套 1206 测试。

## v1.99.6（dot 01:04 SMB 空白差异坏 ID）

- SMB：畸形 ID 收集 `raw.strip()` 作为候选；`' A '` 这类空白差异若其他位置重用真 `A`，该 ID 归歧义剔除降灰，不把冲突几何当可靠红；独立 C/D 对仍保红+灰。
- 新增 `test_dot_v1105_smb_trim_id.py` 2 例；版本 1.99.6；全套 1203 测试。

## v1.99.5（dot 01:05 DRC 继承边界：provider 无 type 报告头 + 同 ID/detail 不同 objs）

- DRC 根报告：`provider` 等 report marker + 显式 severity 时按根报告，`{provider,severity:error,description}` 无容器不再误红 `OFFICIAL-UNKNOWN`，仅 UNSUPPORTED 灰；`value` 加入根递归容器，`provider+status+value.result.violations` 保 child 红；warning 叶 affected items 不虚红。
- `dedupe_findings` 同 `global_index`/detail 但 `objs` 不同保留 2 条（同 objs 仍合 1）。
- 新增 `test_dot_v1104_drc_provider_objs.py` 2 例；版本 1.99.5；全套 1201 测试。

## v1.99.4（dot 01:05 DRC indexed wrapper：globalIndex 空/假 passed 不虚绿）

- DRC：`passed`/`ok`/`value`/`status`/`state` 等包装键加入索引节点非叶上下文；`{passed:false,globalIndex:7}` 不再误红为 UNKNOWN red7；`{status:"ok",globalIndex:7,details:[]}`、`{passed:true,globalIndex:7,details:{passed:true,details:[]}}` 不再虚绿，均 `OFFICIAL-DRC-PASSED-MISMATCH` unknown；带索引 wrapper 有真实 child31 保 child 红+矛盾灰、无绿。
- unsupported provider+type:report+globalIndex7+items[] 不误红（仅 UNSUPPORTED 灰）；items 有 child31 保 child 红+UNSUPPORTED 灰。
- 新增 `test_dot_v1103_drc_indexed_wrappers.py` 2 例；版本 1.99.4；全套 1199 测试。

## v1.99.3（dot 01:04 追加：SMB 不完整保局部测量/有符号零 + DRC snake alias/同位置不同消息）

- SMB：`geometry_complete=false` 或阈值冲突/缺 verified 时不再提前只回问题灰丢掉局部实测，保留 `0.0500mm` 等测量灰；同物理对去重键规范化有符号零（`+0.0`/`-0.0` 不再计 2）。
- DRC：`global_index` snake 别名归一保留；两个官方 finding 同坐标/同网但 detail 不同（含长尾不同）不再合并；自有 vs 官方仍按旧合并官方优先。
- 新增 `test_dot_v1102_smb_incomplete_signedzero_drc.py` 3 例；版本 1.99.3；全套 1197 测试。

## v1.99.2（dot 01:04 紧急 P0：DRC 根索引包装虚绿 + VIP 原生层名哨兵）

- DRC：含 `globalIndex`/`errorType`/`errorInfo` 的 wrapper 若同时带 `details`/`checks`/`items`/`list`/`violations` 等强容器，不再先判叶；`{"status":"ok","globalIndex":7,"details":[leaf31]}` 保 child ID31 `OFFICIAL-CLEARANCE` red（无绿），不被根索引吞掉。
- VIP：无孔 SMD 哨兵 `layer` 复用 `_norm_layer_name`/`_LAYER_NAME_CODES`，原生 `TopLayer`(1)/`BottomLayer`(2)、Top/Bottom、全角 NFKC 合法；`TopLayer`+code2 矛盾、`MultiLayer`/`Inner1` 仍灰；合法两孔+非法一孔保 2 红+1 孔灰。
- 新增 `test_dot_v1101_p0_drc_vip_regressions.py` 2 例；版本 1.99.2；全套 1194 测试。

## v1.99.1（FOC 相关 4 层 via span 15+ 组关系合成回归，Q141 旧缺口）

- 新增 `test_dot_v1100_foc_span_relations.py`：匿名合成 4 层物理序 Top1/Inner15/Inner16/Bottom2，覆盖 through 无端点/1-2/2-1/1-16/span_unknown、blind 1-15/2-15/1-16/1-2/15-16、buried 15-16/1-15/2-16/15-15、declared 矛盾、blind_via_rule 兼容、浮点层码、lookup_failed/span_issue 等 18 组；本文件仅合成回归，不声称 FOC 实测准确率或物理板结论。
- 全套 1192 测试；版本 1.99.1。

## v1.99（assembly/mpn 离线审查接入 CLI 与 MCP）

- CLI 新增独立 `--assembly-review PATH` / `--mpn-review PATH`（读取 UTF-8/UTF-8-SIG JSON，调用 `review_assembly`/`review_mpn_identity`，输出 JSON；有红 exit 1，其余 exit 3，`release_allowed` 恒 false 不冒充通过；不能与板输入或彼此同时传）。
- MCP 新增 `review_assembly` / `review_mpn` 工具（`data` 对象；非对象 isError），tools/list 返回 check_board、review_assembly、review_mpn、explain_rule、list_rules。
- 相关探针/工具列表测试更新；新增 `test_dot_v199_cli_mcp_review.py` 2 例；版本 1.99.0；全套 1191 测试。

## v1.98（SMB 冲突别名候选 ID 歧义剔除 + 同物理对计数，dot 00:32 剩余）

- SMB：`id`/`name` 等别名冲突时也收集所有候选 ID；若其他位置重用真 `A`/`X`，该 ID 归歧义剔除，不再把冲突几何当可靠红；无关矛盾 C/X 不吞独立 A/B 红。
- 同物理 pair 去重：两 alias 指向完全相同几何对时只计 1 条唯一物理配对（detail 写明“唯一物理配对（来源记录对 2）”），不再误报 2 对同面配对；独立不同物理对仍分别计数。
- VIP 混合：畸形 `lookup_failed` 过孔灰 + 独立合法 SMD 红同时保留。
- 新增 `test_dot_v198_smb_ambiguous_pairs.py` 3 例；版本 1.98.0；全套 1189 测试。

## v1.97（DRC 根/子容器/别名 + SMB 阈值冲突 + VIP provenance/layer，dot 00:32）

- DRC：根报告支持 `errors`/`findings`/`result`/`checks` 子容器保留真实 child ID31；`message`/`level`/`detail` 别名、`REPORT_*` code、`type=report_status` 均按根报告不误红；显式 `violations` 内无 type/ID 的父 error 叶保留父红 `OFFICIAL-UNKNOWN`，warning 父叶带 affected ID9 不虚红；`code=REPORT_PARTIAL` warning 根递归 items 保 child31 红。
- SMB `_threshold`：多阈值别名 `threshold_mm`/`value` 同时 verified 但数值冲突或首别名畸形/负值时不任取首值，统一 unknown 并保留原几何实测（.0500mm 仍列出）。
- VIP：`lookup_failed` 仅显式布尔 false 合法，`"true"/1/{}/"false"` 等畸形值降灰；`source` 非字符串、`rule_lookup_failed`、`rule_blind_via`+through 声明冲突降灰；无孔哨兵 `layer` 仅 Top/Bottom/1/2 合法（MultiLayer/Inner1 灰）。
- 新增 `test_dot_v197_drc_smb_vip_edges.py` 4 例；版本 1.97.0；全套 1186 测试。

## v1.96（DRC leaf checks/report_status/去重，dot 00:03 剩余）

- 显式违例身份叶（`errorType`/`errorObjType`/`errorInfo`/`globalIndex`）即使带 `checks`/`items`/`details` 也先按叶：不把 affected checks 递归成子违规虚红，保留真正 leaf ID31（`OFFICIAL-CLEARANCE`）而非 ID9（`OFFICIAL-SHORT`）。
- 根报告 `report_status`/`status`/`level` 等配 `items`+`description` 且无违例身份仍按报告角色，不误红。
- `dedupe_findings`：同 `global_index` 但 `detail` 不同保留 2 条；无 `global_index` 但有坐标时把 `net` 纳入键，同位置不同网不吞 1 条。
- 新增 `test_dot_v196_drc_leaf_dedupe.py` 3 例；版本 1.96.0；全套 1182 测试。

## v1.95（装配 excluded 与实际 fitted + bom_items ref/reference alias，dot 00:03）

- `_conditions_issues` 增加实际 `fitted`（可用 BOM/CPL 并集）：approved 缺失或空时，`excluded` 与实际已装位号重叠仍专报 `ASSY-CONDITIONS-CONFLICT` 的 `excluded_in_fitted`；approved 可用时重叠加报。
- `_mpn_value` 的 `bom_items` 条目同时含 `ref`/`reference`/`designator` 且值冲突时不再静默取 `ref`，记 `bom_items_ref_alias_conflict` 并归 `ASSY-MPN-SOURCE-CONFLICT`。
- 新增 `test_dot_v195_assembly_excluded_alias.py` 2 例；版本 1.95.0；全套 1179 测试。

## v1.94（P0 批次：MPN 不可哈希元数据/DRC 根报告角色/VIP typed flags/SMB 保局部红，dot 00:03）

- MPN API：`manufacturer`/`function_class`/`package` 为 list/dict 等非文本时不再进入跨 ref `set()` 触发 TypeError，独立真红保留、该项仅 `MPN-CLASS-MISSING`；重复位号按组只报一次 `MPN-DUPLICATE-CONFLICT`，[A,A,B]/[B,A,A] 顺序无关；assembly 纯 Python 超大 int Value 用 `_safe_val`，map 非字符串 key 记 `ASSY-MPN-SOURCE-CONFLICT` 不崩。
- DRC：根报告（`description`+`severity`+`items` 且无违例身份 `errorType/globalIndex/type/category/rule/code`）不再当违例叶；`provider=unknown/severity=error/report job failed` 不再误红，warning 根报告递归 items 保留真实 child ID31 红+unsupported 灰。
- VIP：SMD 无孔哨兵严格核对 `plated=false`、`pth/npth=false`、layer 1/2、`geometry_valid=true`、`hole_classification_unknown=false`（严格布尔，字符串/0/1 拒绝）；任何孔径/半径/槽字段（含负、0、坏首 alias 遮蔽正 alias）均算真实孔声明降 HOLE-UNKNOWN；合法哨兵红与混合独立红保留。
- SMB：`geometry_complete` 非布尔 true 时仍保留来源内可证真红（red+不完整灰）；同源重复同 ID 几何一致去重后仍参与本来源配对；跨别名一致同 ID 各自来源内参与配对，矛盾才剔除；可识别同 ID 畸形记录使该 ID 归歧义但其他独立对保红；`SQUARE` 宽高不等降灰。
- 新增 `test_dot_v194_p0_batch.py` 4 例；版本 1.94.0；全套 1177 测试。

## v1.93（span lookup_failed 矛盾降灰 + integral float layers 一致，dot 23:05）

- `_via_span_profile`：`source=rule_lookup_failed`/`lookup_failed=true`/非空 `span_issue` 与已定版声明互斥，即使 `span_unknown=false` 也统一 unknown，不再误红。
- `check_via_in_pad` 的 `layer_count` 接受有限 integral float（如 `4.0`），与 `_via_layers_state` 口径一致；盲埋层序可正常解析，不因 float 被当层序未知。
- 新增 `test_dot_v193_span_lookup_layers.py` 2 例；版本 1.93.0；全套 1173 测试。

## v1.92（DRC 叶元数据/警告 affected/深包装/globalIndex 去重，dot 23:05）

- `_preserve_explicit_red`：显式 severity/errorType 叶形节点即使带 `provider`/`schema_version`/`coordinate_units` 元数据也按叶处理，显式红不再降灰；warning 叶及其 `items`/`details` 终态，不递归出 affected 假红。
- 包装递归深度 8 → 32：深 9/12 层 wrapper 内的显式红不再被吞；超过 32 层仍截断并附加 `OFFICIAL-DRC-TRUNCATED` 灰灯标记。
- `dedupe_findings` 在坐标量化键中保留 `global_index` 身份：distinct 31/32 同/近位置不再误合成 1 条红；无坐标回退键也含 globalIndex。
- 新增 `test_dot_v192_drc_residual.py` 3 例；版本 1.92.0；全套 1171 测试。

## v1.91（DFM-SMB-01 非空 incomplete/别名保红/重复消歧/board_side-layer 冲突，dot 23:32）

- `geometry_complete` 仅在显式布尔 `true` 时视为完整；非空开窗遇 `false`/字符串 `"false"`/`"0"`/`None` 不再绿“不适用”或绿 .40，统一 unknown。
- 两套别名分别解析：畸形首别名/空 `{}` 不吞次别名可证独立红；非空首绿次别名含不同 ID 独立红时输出 red+unknown（冲突灰），不静默只灰。
- 同一来源重复同 ID 先分组消歧：矛盾几何/板面剔除该 ID，逆序结果一致，不把重复同 ID 当真实红；无关重复 C 不吞 A-B 独立红。
- 跨别名同 ID 几何/板面一致去重，矛盾剔除不判红；`side`/`board_side` 与 `layer=top/bottom` 冲突统一 `side` 非法 unknown。
- 新增 `test_dot_v191_smb_complete_alias_duplicate.py` 4 例；版本 1.91.0；全套 1168 测试。

## v1.90（非法/矛盾 SMD 无孔哨兵保持 HOLE-UNKNOWN，dot 23:33 P0）

- 仅字段一致、无真实孔几何、非 `hole_classification_unknown`、`geometry_valid` 非 false 的合法 native SMD 无孔 ROUND 哨兵（`no_hole_sentinel=true` + `hole_present=false`）按无孔；旧真实红保留。
- 非法哨兵（真实 parser plated=1/2/null → `geometry_valid=false`/`hole_classification_unknown=true`）及 `hole_present=false`+正孔径、`no_hole_sentinel=true`+`hole_present=true`+正 ROUND/SLOT、同正 SLOT 矛盾声明全部 `PCB-VIA-IN-PAD-HOLE-UNKNOWN` 灰，不清钻误红；混合合法 SMD 独立红与非法哨兵灰同时保留。
- 新增 `test_dot_v190_sentinel_validity.py` 2 例；版本 1.90.0；全套 1164 测试。

## v1.89（装配 bad_source 不吞红/alias/条件/畸形 MPN + MPN API 稳健性，dot 23:04）

- 装配 `bad_source` 不再 early-return：畸形/重复无关 text 源、畸形 BOM 仍继续 approved/BOM/CPL/MPN 独立比较，独立明确红保留（red 优先于 insufficient）；`ASSY-SOURCE-REF-CONFLICT` 专报 `ref`/`reference`/`designator` 别名值冲突，不再静默取第一个；缺 approved 时仍专项报 `excluded` 重复/与拟装重合；`bom_items`/`mpn`/`value` 非 list/dict 与无 `bom_items` 的额外 map ref 均专报 `ASSY-MPN-SOURCE-CONFLICT`；空 passive MPN 明报 `ASSY-MPN-EMPTY`；条件缺失时红 detail 明确仅限当前输入 scope，不代表实板/实物。
- MPN API：`_safe_val` 防超大 int repr 异常吞独立红；重复位号且记录矛盾时 `MPN-DUPLICATE-CONFLICT` 与 `MPN-SOURCE-REF` 同报、不按输入顺序选边且该 ref 不进入红/灰比较；跨 ref 同一 MPN 但厂商/功能/封装元数据不一致报 `MPN-CROSS-REF-CLASS-CONFLICT` 灰。
- 新增 `test_dot_v189_assembly_remaining.py`、`test_dot_v189_mpn_hardening.py` 共 6 例；版本 1.89.0；全套 1162 测试。MPN 仍未接入 CLI/MCP，README 仍 API-only。

## v1.88（via_span.declared 非字符串不崩 + native SMD 无孔哨兵，dot 23:05）

- `via_in_pad._via_span_profile`：`declared`/`via_kind` 必须字符串；`declared=[]/{}` 等不再进入 set 成员判断触发 TypeError，统一 unknown 灰灯。
- PTH 孔形解析：识别真实 native SMD 无孔哨兵（`hole_present=false`/`no_hole_sentinel=true` 的 ROUND）为无孔而非 drilled；旧版误降 `HOLE-UNKNOWN` 吞真实红已修，独立 SMD 红与别处 PTH 几何未知灰可同时保留。
- 新增 `test_dot_v188_span_sentinel.py` 2 例；版本 1.88.0；全套 1156 测试。

## v1.87（DFM-SMB-01 字段别名冲突/保独立红/数值安全，dot 23:04）

- 别名冲突与畸形：显式 CIRCLE+矩形尺寸、radius 与 diameter 矛盾、radius/直径/矩形宽高/坐标/expansion 多别名冲突、side/board_side 冲突、矩形旋转非法字符串/非零旋转均 `unknown`（不简化圆、不误绿）。
- 逐条验证时畸形/重复 id 条目另列 unknown，但继续评估其余合法条目；独立同面红对被保留（red+unknown 同报），不再被一条坏条目吞红。
- 两套字段别名 `mask_openings`/`solder_mask_openings` 不一致时加灰，但用非空/首列表保留独立已知红；空开窗且 `geometry_complete=false` 不再绿“不适用”。
- 坐标/半径/外扩/矩形扩展尺寸限 1e6mm 并检查有限；净距计算非有限转 unknown，输出标准 JSON 可序列化无 inf/NaN。
- 新增 `test_dot_v187_dfm_strict_fields.py` 4 例；版本 1.87.0；全套 1154 测试。dot 23:04 的装配/MPN API 剩余项留待下轮。

## v1.86（via_in_pad_candidate 旁证证据不足降灰，dot 22:36）

- `via_in_pad._strict_circles`：候选旁证遇 `via_span` 未知/盲埋缺层序（`via_span_unknown`）或 pad 带孔几何（`pad_hole_geometry_requires_full_check`）一律 `unknown`，不再一律 `candidate True/full1`；候选仍恒 `candidate_only=True`、`feeds_coupon=False`、不产生红/券判定。
- 新增 `test_dot_v186_sidecar_evidence.py` 2 例：未知 span/无层序盲埋/带孔 pad 候选 unknown；合法合成 through 仍 candidate full1 且不喂券。
- 版本 1.86.0；全套 1150 测试。DRC 重复计数不一致（dot 22:34 旧问题）仍未处理，下轮跟进。

## v1.85（DFM-SMB-01 同面/唯一 id/真实 shape/完整性，dot 22:34）

- `dfm._check_mask_bridge` 重写：先逐条验证唯一 `id/name`、明示 `side=top/bottom`、`expansion_mm`、真实 shape；缺 id/重复 id/side 未知/几何畸形/矛盾/旋转矩形/OVAL 均 `unknown` 灰灯，单畸形不得因 `<2` 直接绿“不适用”。
- 仅同面配对（top/bottom 不跨面）；不同面同 xy 不再负桥假红；两面各 2 开窗只比 2 对同面而非 6 对跨面。
- 支持圆-圆、矩形-矩形、圆-矩形真实几何净距；显式 RECT 与 radius/diameter 同时存在判矛盾灰；矩形 1.4×0.4 与圆横向重叠 -0.10 按真实形状判红，不再按简化圆给 +0.30 假绿。
- 单合法开窗/各面 ≤1 同面无配对时保持“不适用”绿但明确不代表全板或工艺放行。
- 新增 `test_dot_v185_dfm_mask_bridge.py` 4 例；旧 test_dfm 合成夹具补 side/id；版本 1.85.0；全套 1148 测试。0.10mm 阈值仅合成，不代表厂家规范。

## v1.84（span 非法组合/非布尔/越界层 + 偏心圆孔/槽孔 capsule 几何，dot 22:36）

- **via span**：`span_unknown` 必须显式布尔 False（"false"/0/None/1 等非布尔降灰）；盲孔须恰一外层端点+一内层端点（blind 1↔2、15↔16 降灰）；埋孔两端须均内层（buried 1↔15、1↔2 降灰）；明示叠层下 pad/via 层须在真实叠层或 MultiLayer 11/12（四层 46/carrier 降灰），并同时作用于 pads 解析。
- **PTH 孔形几何**：解析真实 `hole_x_mm/hole_y_mm` 偏心孔心与 `slot_endpoints_mm`/`slot_width_mm`/`slot_length_mm` capsule；重复钻按孔心/槽中线距离判定；孔内边相交/部分咬边→`PCB-VIA-IN-PAD-HOLE-OVERLAP unknown` 不判红；孔心/孔形/槽端点缺失或矛盾→`PCB-VIA-IN-PAD-HOLE-UNKNOWN unknown`；铜心处真实铜环仍按层数判红、不再被偏心孔误降 duplicate。
- 新增 `test_dot_v184_span_hole_geometry.py` 3 例；版本 1.84.0；全套 1144 测试。DFM-SMB-01 新反馈（dot 22:34）与 DRC 重复计数留待下轮处理。

## v1.83（修 dot 22:33：DRC provenance 叶、装配缺源/条件/双源、真实 parser blind_via_rule）

- **DRC**：显式 severity/errorType 叶携带 `source`/`tool`/`generator` provenance 时仍按违例叶保留红（不误判 report wrapper 丢红）；warning 叶带 source 的 affected `items`/`details` 不再递归成假红；报告级 wrapper 仍被识别。
- **assembly_review**：`text_dnp`/`pcb_dnp`/`bom` 等缺失（None）仅标 `ASSY-SOURCE-REF` 不 early-return，继续独立 approved 漏装红与 BOM/CPL 差；缺 BOM 时仍按可用 CPL 判批准漏装红；conditions 缺失时批准集差 detail 标注 scope 未定；excluded 重复/含批准拟装给 `ASSY-CONDITIONS-CONFLICT`；SHA 要求恰好 64 hex 无换行；巨大有限 float 与超大 int 同限拒绝且保已知红；`bom_items` 与 mpn/value 映射或 bom refs 冲突给 `ASSY-MPN-SOURCE-CONFLICT` 不静默优先；占位词补充 DNP/not available/待定料号/NOT KNOWN，`TBD1234`/`TBD-1234` 不误伤（mpn_review 同步）。
- **via span**：接受真实 eprj3 parser `declared="blind_via_rule"` + `via_kind=blind/buried`（修复真实 7 例退化灰）；合成 `declared=through`/kind blind 仍矛盾降灰。
- 新增 `test_dot_v183_regressions.py` 5 例；版本 1.83.0；全套 1141 测试。v1.82 MPN 身份 API 仍为纯审查 API，未接 CLI/MCP。

## v1.82（批准 MPN 与实际料号身份/功能/封装三类审查 API，dot 22:18 后续）

- 新增纯标准库 `mpn_review.review_mpn_identity(data)`：输入 `approved` / `actual` 精确 ref 条目（mpn、manufacturer、function_class、package）；仅审查，`release_allowed` 恒 False，不提供替代料推荐/采购决策。
- 精确比较 MPN，不做大小写/后缀规范化（保留 `-1` 等功能后缀）：同功能同封装但订购 MPN 不同→`MPN-PURCHASE-DIFF unknown`（采购不同标记，不等批准料号相同）；明确功能或封装冲突→`MPN-FUNCTION-PACKAGE-CONFLICT red`；批准/实际/厂商/功能/封装缺失、占位、重复/空白位号→对应 unknown 灰灯；完全相同仅 `MPN-EXACT-MATCH unknown`，不等于放行。
- 新增 `test_dot_v182_mpn_identity.py` 3 例：载带/包装订购差异 unknown 不红；功能/封装冲突及不可丢后缀冲突 red；缺权威/占位/重复 unknown。全部匿名合成，不引用真实料号或设计。
- 版本 1.82.0；全套 1136 测试。该 API 尚未接 CLI/MCP（与 `assembly_review` 一致为纯审查 API）。

## v1.81（MPN 占位值分类：TBD/unknown/待定等不算有效订购身份，dot 22:18）

- `assembly_review` 新增 `_mpn_placeholder`：识别 TBD/TBA/unknown/N/A/待定/待确认/未知/-/? 等占位（含 `TBD (see BOM)`），给 `ASSY-MPN-PLACEHOLDER unknown`，不视为已验证 MPN；空字符串仍走空 MPN/Value 型号灰；数字等非字符串仍 `ASSY-MPN-INVALID`；summary 增 `mpn_placeholder_count`。
- 新增 `test_dot_v181_mpn_placeholder.py` 2 例：占位词族全部 unknown 且不产生红/绿；匿名 150-ref 合成形状（29 占位 + 27 空 MPN 模型状 + 94 普通字符串）分类为 29 placeholder + 27 model，release_allowed 恒 false。未使用任何真实位号/料号/坐标。
- 说明：本版只做占位分类/unknown，未实现批准 MPN 与功能/封装匹配（不声称已修）；后续若接入再做采购不同标记、明确功能/封装冲突红、缺权威灰的三类合成回归。

## v1.80（span 精确回归：4 层 2↔16 不含 Inner15、畸形端点/层数越界降灰，dot 22:05）

- 新增 `test_dot_v179_regressions.py` 2 例：
  - 4 层物理层序 1/15/16/2，bottom blind 2↔16 只覆盖 Bottom2/Inner16，不在 span 的 Inner15 不再假红；Inner16/Bottom2 仍按 span 判红；
  - 畸形布尔端点、非法 through 端点 0/2、层数越界 1/33 全部 unknown 灰灯，不猜层序、不假红/假绿。
- 更新 `via_in_pad` 模块文档为严格 span/层权威口径；版本 1.80.0；全套 1131 测试。

## v1.79（修 dot 22:02/22:03 三项新反馈：DRC 假红 / 装配审查吞项 / span 层序）

- **DRC**：`_preserve_explicit_red` 不再用 `status:error` 判违例叶（provider wrapper 不假红、不吞真实子 CLEARANCE）；显式 `severity/level` 违例叶为终态，warning 叶自身 `items` 受影响对象不再递归成假红；显式红仍保留，warning 只返回 unsupported。
- **assembly_review**：`approved_install` 缺失只加 `ASSY-APPROVED-MISSING unknown` 阻断，不再 early-return 吞掉独立 DNP/BOM/MPN 局部问题；双 native DNP 无文本但 BOM/CPL 仍含/仅 text 省去等均给具体 `ASSY-DNP-CONFLICT`；C 漏装红与 text_dnp 无关；`bom_items` 重复不静默覆盖；数字 MPN 判 `ASSY-MPN-INVALID`；空白 ref/非法 side/excluded 拒绝；`10uF25V X7R`/`470k0.1%` 等不误识精确型号；超大 int 位置安全降灰且保已知红。
- **via span**：按明示铜层数生成物理层序（4 层 1/15/16/2），bottom blind 2→15 覆盖 Inner16 不再假绿；through 显式端点 15/16、blind 同端/丝印层端点/非铜 pad、declared 与 kind 矛盾均灰灯不假红；非铜 pad 层不参与配对。
- 新增 `tests/test_dot_v179_regressions.py` 4 例；版本 1.79.0；全套 1129 测试。

## v1.78（PTH 原孔内重复钻不冒充盘中孔 VIP，dot 21:35 残留）

- `via_in_pad` 读取焊盘 `hole_diameter_mm`/`hole_radius_mm`（SLOT 待定版跳过）：过孔钻完全落在 PTH 原孔内时计入 `PCB-VIA-IN-PAD-DUPLICATE-DRILL unknown`，不判 VIP 红/绿，阻断放行并请求确认；同一 PTH 焊盘铜环内真正完整落入的过孔仍按收费层数判红（合成对照）。
- 新增 `tests/test_dot_v178_duplicate_pth_drill.py` 2 例；版本 1.78.0；全套 1125 测试。

## v1.77（装配审查 DNP/BOM/CPL/MPN 离线 API，dot 21:48 匿名合成 A–E）

- 新增纯 stdlib `assembly_review.py`（尚未接入默认 CLI/MCP；只审查、不替代 EDA 导出、不自动放行）：
  - 精确唯一 ref 连接；重复/空/畸形 ref 一律 insufficient 灰灯，不用总数替代；
  - A 文本 DNP 与 SCH/PCB 双 flag 拟装且 BOM/CPL 均有 → `ASSY-DNP-INTENT unknown` 阻断放行，不猜文本优先；
  - B 文本 DNP + 双 flag DNP 且 BOM/CPL 均缺失 → 仅 `ASSY-DNP-LOCAL-CONSISTENT unknown`（local_consistent=true），不构成全板通过；
  - C 明确批准拟装清单与实际 BOM/CPL 漏件/多装 → `ASSY-APPROVED-MISMATCH red`；
  - D 空 MPN 且 Value 恰似精确型号 → `ASSY-MPN-VALUE-MODEL unknown` 并请求权威映射；普通无源值不误报；
  - E 缺来源 SHA-256、side/variant/excluded 条件或朝向/XY 范围 → `ASSY-SOURCE-SHA`/`ASSY-CONDITIONS`/`ASSY-PLACEMENT unknown`。
- 新增 `tests/test_assembly_review_v177.py`（A–E 全匿名合成位号/型号/哈希，无真实设计）；版本 1.77.0；全套 1123 测试。

## v1.76（过孔 span/层权威边界，dot 21:35 继承缺口）

- `via_in_pad` 分离过孔物理 span 与层元数据：有效 through span 优先于对象携带的具体 `layer_code`（span through+code1 不再对底层焊盘假绿）；blind/buried 仅与 span 覆盖的 Top/Bottom/内层或多层焊盘配对（不再被当任意层导致假红）；显式 `span_unknown` 不配对并降灰。
- 无效层 `layer_code=99`/畸形 code/未知自定义层名 → 数据不全灰灯，不再当任意层；`Top1 + MULTI` 与 `code12 + MultiLayer` 矛盾层按既有冲突灰灯处理（不假绿）。
- 旧无 `via_span` 输入保持原有配对语义；真实解析 `geometry_complete=false` 灰灯与基础 1117 测试不变。
- 新增 `tests/test_dot_v176_via_span_boundary.py`（through 跨层配对、blind/buried 限层、unknown span、code99、层矛盾对照）；版本 1.76.0；全套 1118 测试。

## v1.75（修 v1.73 两项回归：顶层 items / 违例叶 details 红保留 + 底面 local1 镜像，dot 21:33/21:35）

- DRC 嵌套保留：恢复扫描报告层 `items` 容器；KiCad 违例叶子自身的 `items`（受影响对象）与 `details`（描述性元数据）不再被当 wrapper 跳过；真实 wrapper（`value/result/violations/errors/findings/results/list`）仍递归，warning 与未支持独立通道不误红。新增 `test_report_items_and_leaf_details_items_not_treated_as_wrapper`。
- PTH/SMD 物理层：本地 PAD `layerId=1` 随元件安装面镜像（顶层组件→Top1，底层组件→Bottom2，source=local_layerId_mirrored）；`layerId=12` 仍 MULTI 贯穿；本地 `layerId=2` 映射未定版保留元件侧并打 `pad_local_layer2_unverified`；缺失本地层打 `pad_layer_from_component`。
- SimpleFOC 208 实例：37 PTH layer12、126 顶层 SMD layer1、45 底层 SMD layer2（修复 v1.73 将 45 底层误记 Top1）；geometry_complete/VIP 仍灰。新增 layer2/缺失层对照；版本 1.75.0；全套 1117 测试。

## v1.74（多 PCB 原理图显式 footprint 冲突：Origin 27 例 ambiguous，dot 21:07）

- `board_to_check_input` 预收集同位号在非 PCB 文档上的显式 footprint 引用；当双 PCB 同位号的 PCB 侧均无 footprint、但原理图侧出现不同显式 footprint 引用时，`_pcb_group_for_check` 不再缩成 name-only，返回 `ambiguous_pcb_footprint` unknown 候选（无数值、不喂 SMT）。
- 真实 Origin 双 PCB 样本实测：58 个重名位号中恰好 27 个转为 `ambiguous_pcb_footprint` 灰灯（R6/R9/U2/U5/U6/C2/C4/C6/C14…），min_center_spacing/pad_count 均为空、feeds_smt=false；其余同引用重名保持 name-only。
- 新增 `tests/test_multi_pcb_pitch.py` 1 例（合成差异/同引用 + Origin 27 真实回归）；版本 1.74.0；全套 1115 测试。

## v1.73（PTH 焊盘层范围：元件侧与有效物理层分开，dot 21:07）

- `eprj3_parser._native_pad_geometry` 不再把元件所在层当作焊盘物理层：本地 PAD `layerId=12`（EPCB MULTI）记 `layer_code=12`/`pad_layer_code=12`/`pad_layer_source=local_layerId`，同时保留 `component_layer_code=1`；本地无层时回退元件侧，非法本地层加 `pad_layer_from_component` unverified 标志。
- `via_in_pad._MULTILAYER_CODES` 纳入 12（与 11 同为贯穿），避免下游把 PTH 误当单面铜层；FOC SimpleFOCShield_v4 208 实例焊盘中 37 个 ROUND PTH 全部 `layer_code=12`（component=1），171 个 SMD 保持 `layer_code=1`；geometry_complete/VIP 仍灰。
- 新增 `tests/test_dot_v173_pth_layer_scope.py` 2 例；旧 v053 bottom PTH 测试更新为 layer_code=12+component=2；版本 1.73.0；全套 1114 测试。

## v1.72（P0 补强：嵌套 wrapper 下显式已知红保留）

- 响应 dot 21:06 两条探索性残余：`drc_bridge._preserve_explicit_red` 递归扫描未支持报告外层标记下的 `value/result/details/list/violations/errors/findings/results` 等容器，保留其中显式 `severity=error/fatal/critical` 或无 severity 但带 `errorType/errorObjType/errorInfo` 的明确红叶子；外层 marker 仍追加 `OFFICIAL-DRC-UNSUPPORTED unknown`，warning 与未支持独立通道不解释、不冒充红。
- 新增 `test_nested_known_red_under_unsupported_wrapper_preserved`（outer provider+value.result.violations、outer marker+details/count/list、kicad_version+result.errors 三例，以及嵌套 warning 单条拒收对照）；全套 1112 测试；版本 1.72.0。

## v1.71（回归状态当前口径同步到 v1.71 / 1111 测试 / CI #312）

- `docs/REGRESSION_STATUS.md` 当前段更新：1111/1111、CI #312（v1.70.0 `5eeb62a`）；补充 KiCad 原生报告拒收与显式已知红保留的当前状态，Q98–Q108 解析降灰标注待 dot 独立复验；历史 v0.58 基线保留不改。
- `tests/test_dot_v164_regression_status.py` 同步锚点；版本 1.71.0；全套 1111 测试。

## v1.70（严重性口径锁定：明确 severity 优先，不按规则名降级）

- dot 20:54 更正：KiCad 原生 `starved_thermal` 实际 `severity=error`，不能按规则名或类型桶误降为 warning。新增 `test_explicit_severity_is_authority_not_rule_type`（4 组同类型 error/warning 对照）：未支持报告中被保留的已知红只由显式 `severity` 决定，warning 仍只返回单条 `OFFICIAL-DRC-UNSUPPORTED`；版本 1.70.0；全套 1111 测试。

## v1.69（P0 补强：未支持 DRC 报告内显式已知红保留）

- `drc_bridge` 拒绝 KiCad 原生 drc.v1 报告时，先扫报告顶层结果容器（violations/errors/findings/results/items）中显式 `severity=error/fatal/critical` 的条目并保留为已知红（warning/未支持通道不解释），随后仍返回 `OFFICIAL-DRC-UNSUPPORTED` 灰灯并注明已保留红条数，避免已知红被未知/异常吞掉。
- `tests/test_drc_provider.py` 增加 1 例：未支持报告中显式 red 保留且无绿；warning-only 仍单条 unsupported；版本 1.69.0；全套 1110 测试。

## v1.68（降灰与防假绿批次：多 PCB 区分、层数候选、旧格式补提、KiCad 报告拒绝）

- **P0 防假绿（Q109）**：`drc_bridge` 检测 KiCad 原生 drc.v1 的独立通道/来源/模式标记（`unconnected_items`、`schematic_parity`、`kicad_version`、`$schema`、`included_severities`、`ignored_checks`、provider 等，含 wrapper 内嵌），统一返回 `OFFICIAL-DRC-UNSUPPORTED` 灰灯，不再把空 `violations` 当 OFFICIAL-DRC 绿，也不把独立已知红吞掉；test_drc_provider.py 6 例（CLI/MCP/源码/pyz 对照）。
- **真实解析降灰（Q98–Q108）**：多 PCB 同位号按 PCB 段隔离 pitch 候选、不再按顺序取首块（tests/test_multi_pcb_pitch.py）；未声明层数时候选 `LAYER_PHYS` 不填绿、PCB-LAYERS-6 灰（tests/test_project_layer_candidates.py）；第 7/11 层坏 LINE 坐标保留失败计数阻断残余轮廓误绿（tests/test_array_line_outline_failure.py）；epru2 单 PCB NORMAL 通孔、Device→META 唯一封装实例焊盘、板级 PAD、旧 `.epro` 唯一封装嵌套通孔与实例矩形焊盘的保守补提（tests/test_epru2_normal_via.py、test_epru2_device_pads.py、test_epru2_board_pads.py、test_array_nested_via.py），均保留几何完整性灰灯，不读私有源、不推定真实订单。
- 固定 20 公开样本在本批次原样复跑，提取/灯色/分母变化仅来自已披露的解析补提；版本 1.68.0；全套 1109 测试。

## v1.67（新增可复现 MCP stdio 探针 tools/mcp_stdio_probe.py）

- 新增 `tools/mcp_stdio_probe.py`（纯标准库）：真实管道启动 `mcp_server.py`，发 `initialize` → `notifications/initialized` → `tools/list` → `tools/call check_board`（默认 `examples/bga-trap.json`），校验 3 行响应、协议 2025-06-18、3 工具、`isError=false`、`SMT-BGA-04`/🔴，单行 JSON 摘要 rc 0/1；好样本 rc0、不存在样本 rc1。
- `docs/MCP_EVIDENCE.md` 补可复现命令；新增 `tests/test_dot_v167_mcp_stdio_probe.py` 1 例；版本 1.67.0；全套 1060 测试。

## v1.66（MCP 证据分级修正：Inspector/Codex 端到端已实测，Claude/Cursor 仅配置/握手）

- **EVIDENCE.md MCP 段**按证据层级重写：官方 MCP Inspector CLI 2.21.0 跑通 `tools/list`（3 工具）与 `tools/call check_board`（rc=0，含 emoji 报告）；Codex CLI 0.166.0（gpt-6.3-astra，无头）模型自动发起 `couponguard/check_board` 并返回 SMT-BGA-04 red/bill.admission=standard；Antigravity/gemini CLI 仅到 initialize+tools/list；Claude Code 2.1.358 仅 Connected/握手（无登录模型调用）；Cursor 3.36.4 仅配置被发现/注册）。
- **未关闭边界**：Cursor/Claude Code 尚未在登录客户端完成端到端工具调用、真实 `.epro` 经 MCP 未测、协议版本待核；不宣称开箱即用/硬件安全认证。同步 docs/REGRESSION_STATUS.md 的 MCP 未关闭项口径。
- 新增 `tests/test_dot_v166_mcp_evidence_tiers.py` 1 例；版本 1.66.0；全套 1059 测试。

## v1.65（EVIDENCE.md 的 MCP 与真实 Benchmark 更新为当前口径）

- **MCP 段**：更新为 Claude Code 2.1.358 隔离配置 Connected/握手证据 + Cursor 部分配置发现，明确尚未在登录真实客户端完成端到端工具调用、真实 `.epro` 经 MCP 未测，不宣称开箱即用/实机安全认证。
- **Benchmark 段**：合成口径保留 34/36；真实口径更新为 20 块/12 仓库、findings 223（灰 219/223=0.982，绿4）、解析/最严重灯色 20/20、无预登记缺陷不计算准确率；IOX/Micro 当前 8/9 灰 BRD-SIZE-ERR 与旧双绿历史测量标注；移除旧的 1 块/真实待填过期表述。
- 新增 `tests/test_dot_v165_evidence_docs.py` 1 例锁口径；版本 1.65.0；全套 1058 测试。

## v1.64（dot 01:04：真实工程回归状态更新为 v1.64 当前口径）

- **docs/REGRESSION_STATUS.md** 顶部改为当前状态（截至 2027-01-01，v1.64）：全套 1057/1057、CI #305、20 真实样本 219/223 灰=0.982 绿4、解析/最严重灯色 20/20、IOX/Micro 当前 BRD-SIZE-ERR 灰与历史双绿标注、提取 3236/3551 与 2297/2507；未关闭项（原厂 DRC 端到端未做、无真实下单/硬件安全认证、MCP 有限客户端证据、promo 待确认等）显式列出。
- v0.58 基线降为“历史基线（v0.58）”，标明仅作历史记录、不代表当前测量；新增 `tests/test_dot_v164_regression_status.py` 1 例锁文档口径；版本 1.64.0；全套 1057 测试。

## v1.63（dot 01:04：相邻矩形 union 扩展到 L/T 形，点接触仍灰）

- **一般轴对齐矩形并集**：`_outline_chain_error` 对两块轴对齐矩形无面积重叠且沿共线边相邻（同高/同宽或异高/异宽 L/T 形）时，按边切分→共享内部反向边对消→外边界 stitch→合并共线中间顶点，得到单个简单多边形后继续既有闭合/重边/自交/4度/零面积校验；L 形（1000×1000 + 1000×500）与 T 形（1000×1000 + 250..750×500）均通过，bbox 正确。
- **仍拒绝**：相同叠放、半偏移面积重叠、仅角点接触（无正长度共享边）、分离矩形不并集，继续灰灯。
- 新增 `tests/test_dot_v163_adjacent_l_shape.py` 2 例；版本 1.63.0；全套 1056 测试。

## v1.62（dot 23:03 Q68 父层7：错放 motor_driver 父层的禁能反证不再忽略）

- **父层错放拒绝**：`motor._check_enable` 在型号/静态判断前检查 `motor_driver` 父层是否出现已知禁能测量/反证字段（`disable_evidence`、`measured`、`reset_or_power_up_ms`、`high_pulse`、`mcu_reset_pin_state`、`reset_state`、`proven_disable_during_reset`、`max_voltage_v`、`low_threshold_v`、`window_start_ms/end_ms`、`method/probe`）；命中即 `unknown` 并撤销父层局部绿，提示移入 `enable.disable_evidence`。
- **对照**：未错放的静态禁能绿保留；既有证明路径与 v1.34/v1.38 反证撤销测试全保持。
- 新增 `tests/test_dot_v162_motor_parent_layer.py` 2 例；版本 1.62.0；全套 1054 测试。

## v1.61（dot 01:04：嵌套元数据 type POLY 不误灰板框）

- **顶层字段扫描**：`_line_outline_hint` 新增 `_top_level_scan`（按 JSON 深度/字符串状态只读顶层 `type`/`layerId`/`polytype`），仅看 log head 或纯 JSON 顶层；嵌套 `meta.type=POLY`、`meta.layerId=11` 不触发 `outline_parse_error`，坏 TEXT 行不再误伤合法 POLY 板框提取。
- **保留正控**：顶层 POLY 坏行（log head rec_type=POLY 或纯 JSON 顶层 type=POLY）仍阻断板框灰灯；旧 array literal 坏 POLY 仍 anchored 捕获。
- 新增 `tests/test_dot_v161_nested_outline_hint.py` 2 例；版本 1.61.0；全套 1052 测试。

## v1.60（dot 01:04 拆段对照与 Q67 混合红保留）

- **`.epro2` 拆段对照**：同一 `.epru` 成员含两个 PCB DOCHEAD 段与 ZIP 两个 `.epru` 成员（各一段）解析结果一致（2 个 PCB 文档、多板灰、records/components 统计一致），不按先到先得或混合包围盒；新增专项断言。
- **Q67 混合红保留**：`dedupe_findings` 混合正常红与 1e308/10**400 巨大坐标红时四条全部保留，极端字段不吞已知红、不同 red 不误合并。
- 新增 `tests/test_dot_v160_epro2_split_and_red.py` 2 例；版本 1.60.0；全套 1050 测试。

## v1.59（dot 01:04：非正交旋转 R 临界尺寸误差界保守灰）

- **非正交角误差界**：单 R 非 0/90/180/270° 仍用 `w|cos|+h|sin|` 解析尺寸，并携带 `width_error_mm`/`height_error_mm`（`1e-6 × max(1, dim)` mm），经 outline→board→`board_to_check_input` 透传；0/90/180/270° 误差为 0。
- **临界保守灰**：BRD-SIZE-100/MIN 与 coupons 券判定在尺寸距 100mm 或 10mm 阈值 ≤ 误差界时返回 `unknown`，不误绿/误红；42.15043397030407° 近 100/10 临界 BRD 与 OSP 均 unknown，80×80 远离阈值仍全绿；1e12 大偏置仍灰。
- 新增 `tests/test_dot_v159_rotated_error_bound.py` 2 例；版本 1.59.0；全套 1048 测试。

## v1.58（dot 01:04：合法相邻共线矩形 union 不与重复边混淆）

- **union 口径**：`_outline_chain_error` 对恰好两块轴对齐矩形共享一整条共线边（同高等宽、分别位于共享边两侧）时，将并集归一为单个简单矩形再校验；共享边是内部边而非重复边，合法相邻共线矩形不再误灰（左右/上下均通过，1000×1000 mil 两块并集实测 50.8×25.4mm）。
- **重复/重叠仍拒绝**：相同矩形叠放（共享 4 边）与半偏移重叠（共享部分边）不走合并，继续灰灯。
- 新增 `tests/test_dot_v158_adjacent_rects.py` 2 例；版本 1.58.0；全套 1046 测试。

## v1.57（dot 01:04：真实基准更新，历史登记不当作当前测量）

- **两块多 PCB 段样本当前实测**：IOX-77 当前 8 灰（`BRD-SIZE-ERR` unknown，提取 3236/3551 不变），Micro-Profilometer 当前 9 灰（`BRD-SIZE-ERR` unknown，提取 2297/2507 不变）；旧 v1.32/v1.37 的 2 条板框绿仅在 `annotation_note` 标注为历史测量，不再当作当前结果。
- **指标与证据同步**：`real_samples.json` 更新 findings/run_version（1.56.0 `141cb7a`）/expected_note；`benchmark/RESULTS_REAL.md` 重生成：20 块 findings 223 条（灰 219/223=0.982，绿 4），无预登记缺陷，不计算准确率；`docs/REAL_BENCHMARK.md`、README 注记、`COMMENT_REPLIES/DEMO_FALLBACK/CROSS_PROMO` 计数同步；历史测试断言改为当前实测。
- 新增 `tests/test_dot_v157_real_benchmark.py` 2 例；版本 1.57.0；全套 1044 测试。

## v1.56（dot 01:04：库/绑定关键坏行保守阻断旧坐标）

- **绑定关键坏行计数**：`parse_record_line` 告警带 `rec_id`；新增 `_line_binding_hint` 识别 PAD/META/DOCHEAD/DOCTYPE/ATTR 坏行（含 literal 数组）；`parse_document`/`parse_epru_lines`/`parse_epru2_lines` 记录 `binding_parse_errors` 并传播到 native 段。
- **旧坐标阻断**：PCB/FOOTPRINT/DEVICE 引用路径的 `strict_json_errors` 检查并入 `binding_parse_errors`；高 ticket 坏语法/非对象 PAD、坏 META、坏 DOCHEAD 及“低 ticket 坏后合法高 ticket”均不再绑定低 ticket 旧坐标（unresolved、`native_pads=0`）。
- **负控**：无关 TEXT 坏行不触发绑定失败，合法 PAD 仍 extracted。
- 新增 `tests/test_dot_v156_binding_errors.py` 2 例；版本 1.56.0；全套 1042 测试。

## v1.55（dot 01:04：旧 array ARC 7/11 层先行归属、LINE11 链、literal 坏 JSON）

- **literal 坏 JSON 板框提示**：`_line_outline_hint` 新增旧 array 数组首元素 `["POLY"` 及 `["ARC"`/`["LINE"` 带层 7/11 的原始模式，无 dict type 的坏行也判板框失败；不误伤嵌套元数据。
- **旧 array ARC 归属先行**：`_extract_epru_bundle` 的 ARC 分支在 `_parse_arc_record`（只收铜层）之前用 f[4] 层码判断 7/11，命中即阻断板框，不再因先拒非铜层导致板框层 ARC 漏判。
- **旧 array LINE 层 11 纳入板框链**：LINE 板框判断从仅 7 改为 `EPRU_BOARD_OUTLINE_LAYERS`（7/11），开放/混排经 `_outline_chain_error` 保守灰。
- 新增 `tests/test_dot_v155_array_outline.py` 3 例；版本 1.55.0；全套 1040 测试。

## v1.54（dot 01:04：正交旋转精确边长、临界文案可往返、极端值不丢红）

- **正交旋转精确边长**：`_rect_path_points` 0/180° 直接返回原角点、90/270° 用精确边长互换；`_extract_outline` 对单 R 使用原始 w/h 解析尺寸（任意角用 `w|cos|+h|sin|`，90/270 精确互换），100×50 R 在 0/90/180/270° 下 BRD-SIZE 与 COUPON-OSP 全绿，不再因 sin/cos 尾巴 100.00000000000001 双误红。
- **临界文案可往返**：`_dim_text`（couponguard/coupons）改用 `repr(float)` 去 `.0` 尾，nextafter(100,+inf)/nextafter(10,-inf) 红且显示 `100.00000000000001`/`9.999999999999998`，不再舍入成假 100/10。
- **极端值不丢红**：`drc_bridge` 及 `advanced/dfm/mech/panel/silkscreen/trace` 的 `_num` 捕获 `OverflowError`（10**400 不抛）；`_dedupe_key` 新增 `_coord_quant`，1e308 坐标乘 100 不再溢出，不同巨大坐标不误合并，dedupe 保留两条红。
- 新增 `tests/test_dot_v154_rotation_overflow.py` 3 例；版本 1.54.0；全套 1037 测试。

## v1.53（dot 00:43：板框只读 PCB 段、正常 LAYER 不误灰、内嵌库段不污染、同文件多 PCB 段灰）

- **板框记录按 PCB 段过滤**：`_extract_outline` 只读取每个文档中 `_doc_segments` 判定为 PCB 段的记录（无 DOCHEAD 单段兼容）；同文件内嵌 FOOTPRINT/DEVICE 库段的局部 POLY layer11、LINE 不再污染板框或毒化灰灯。
- **正常 LAYER 不误灰**：`LAYER`/`LAYER_PHYS`/`DOCHEAD`/`ATTR`/`PAD`/`VIA`/`NET` 等非绘图记录跳过板框层匹配，`LAYER layerId=11` 仅作为层定义处理，不再误判“板框层非 POLY”。
- **同文件多显式 PCB 段**：按 PCB 段总数统计，>1 报“工程含 N 个 PCB 文档段，未明确选板”灰灯，不合并包围盒。
- 新增 `tests/test_dot_v153_segment_outline.py` 3 例；版本 1.53.0；全套 1034 测试。

## v1.52（dot 00:43 Q72 新边界：R 纳入统一拓扑、4 度顶点拒绝）

- **R 矩形纳入拓扑**：R 矩形四角点补首点成闭合路径后进入 `_outline_chain_error`，与 POLY/LINE 共用去重边、线段相交/重叠、退化面积与顶点度检查；R+R 重复、R+L 重复、R 与 POLY 相交/重叠均保守灰。
- **顶点度 >2 拒绝**：两三角形共顶点 4 条不同方向边（顶点度 4）不再被跨段共享端点规则放过，返回 4 度接触灰；合法多段闭合矩形/闭合 POLY/R 仍保留原包围盒。
- 新增 `tests/test_dot_v152_r_topology.py` 2 例；版本 1.52.0；全套 1031 测试。

## v1.51（dot 00:43：严格可靠尺寸/输入类型、库严格错误传播、临界展示保精度）

- **严格阈值无 EPS 假绿**：`BRD-SIZE-100`/`BRD-SIZE-MIN` 移除 `EPS` 容差，`100.0000000004`、`9.9999999996` 等临界值严格判红，与 `COUPON-OSP` 一致；文案 `_dim_text` 改 12 位小数，BRD-SIZE 与券评估两侧均显示 `100.0000000004`/`9.9999999996`，临界不再显示假 100/10。
- **严格输入类型**：新增 `_strict_dim`，板框尺寸只接受有限数值（int/float 非 bool），JSON 字符串 `"80"`/`"120"` 与券评估 `_num` 口径一致：`BRD-SIZE-ERR` 与 `COUPON-OSP` 均 unknown 灰、exit3，不再尺寸绿券灰分栏；历史字符串尺寸单测改为严格类型口径。
- **库严格错误传播**：`_extract_native_bundle` 为每个 FOOTPRINT/DEVICE 段记录所属文档 `strict_json_errors`；引用段含重复 JSON 键/重复 docType/高 ticket PAD 重复 centerX 等严格解析失败时阻断焊盘绑定（unresolved，不给出旧坐标）。
- 新增 `tests/test_dot_v151_strict_dims.py` 3 例；版本 1.51.0；全套 1029 测试。

## v1.50（dot 00:04：板框坏行解码归属/META 防误杀/旧数组板框坏行与 ARC 阻断/券评估同权威）

- **板框坏行归属**：`parse_record_line` 告警带解码后的 `rec_type`；`_line_outline_hint` 按解码 header/type 与去 `\\uXXXX` 转义原文判定板框相关坏行（`type` POLY/BOARD_OUTLINE、layerId 数字或字符串 11），不再用任意 `\"poly\"` 文本扫描。合法 JSON 转义外层 `P\\u004fLY`、layerId 字符串 11 的坏行均阻断板框；坏 META 标题含 POLY 不再误杀合法板框。
- **legacy `.epcb2` 与旧 array `.epru`**：`parse_document`/`parse_epru_lines` 记 `outline_parse_error`，坏 POLY/坏 JSON 板框行进入灰灯；旧 array 板框层 LINE/点列 POLY 统一经 `_outline_chain_error` 验闭合与拓扑（开放/坏 POLY 灰），板框层 ARC 一律灰；点列多边形按闭合约定补首点保留合法旧样本。
- **券评估一致**：BRD-SIZE 与 `COUPON-OSP` 等券评估共享 `board_to_check_input` 权威 `width_mm/height_mm`；100.0004/9.9996 临界两者一致判红，不再出现 BRD 红而 OSP 绿（v1.49 权威拆分的回归覆盖）。
- 新增 `tests/test_dot_v150_outline_authority.py` 3 例；版本 1.50.0；全套 1026 测试。

## v1.49（dot 00:01 P1：精确几何值与外部声明权威拆开）

- **规则权威**：`BRD-SIZE-100`/`BRD-SIZE-MIN` 只读权威 `width_mm`/`height_mm`；不再读取任意输入 `width_mm_exact`/`height_mm_exact`，外部 JSON 同名键不能覆盖声明或洗绿。
- **解析器内部精确值**：`board_to_check_input` 将可信解析器未圆整精确尺寸直接作为 `width_mm`/`height_mm` 透传（BoardIR 仍保留显示用 `width_mm_exact` 溯源），不向 check 输入暴露 exact 同名键。
- **声明覆盖**：`--width-mm 150` 覆盖 76.2×50.8 工程时输出 `ORDER-GEOMETRY-CONFLICT` 黄灯，并按 150 判 `BRD-SIZE-100` 红（exit1），不再被旧精确尺寸压过判绿；外部 JSON `width_mm=150,width_mm_exact=30` 判红；`100.0004`/`9.9996` 临界判红且告警文案保留精确数值（`_dim_text`，rules.toml 消息模板 `{w}/{h}`）。
- 新增 `tests/test_dot_v149_exact_authority.py` 3 例；版本 1.49.0；全套 1023 测试。

## v1.48（dot 23:34 旧 4 拓扑：往返重边、共线闭环、自交蝴蝶结、重复顶点退化）

- **拓扑保守灰灯**：`_outline_chain_error` 增加零长度/重复顶点边拒绝、非相邻边线段相交/共线重叠检测、非相邻端点接触（4 度）拒绝、点集最大三角形面积零面积检测；往返同一对角线、共线闭环、自交蝴蝶结、重复顶点/4 度接触全部 BRD-SIZE-ERR 灰灯、不采用包围盒。
- **合法控制**：闭合方形/二维点列/多段闭合矩形/R 矩形仍保留原包围盒与精确尺寸；修复仅 R 矩形时空边集不误判零面积。
- 新增 `tests/test_dot_v148_topology.py` 2 例；版本 1.48.0；全套 1020 测试。

## v1.47（dot 22:33 Q70：ATTR ID 冲突绑定、严格重复 JSON 键、跨格式 UUID、混合网表）

- **ATTR 引用冲突**：同实例同 key 多个不同活跃 ATTR ID 的 Footprint/Device 值不再后写胜；冲突值集合阻断焊盘绑定（正反序一致），同 ATTR ID 高 ticket 合法更新仍按 resolve_records 生效。
- **递归严格 JSON**：`_loads` 加 `object_pairs_hook` 拒绝任意层级重复键；重复 `docType`/`META.Footprint` 行记 `strict_json_errors` 并阻断该文档肯定焊盘坐标（malformed 数据不用于绑定），告警明示重复键。
- **跨格式 UUID 索引**：旧 array `.epru` DOCHEAD uuid 纳入全格式段索引（与新日志/native 同 UUID 标冲突阻断绑定）；array 解析补 uuid 输出。
- **混合工程**：native 独有逻辑网并入顶层 nets 不丢；含 native PCB 时 `geometry_complete=False` 显式保持。
- 新增 `tests/test_dot_v147_q70.py` 3 例；版本 1.47.0；全套 1018 测试。

## v1.46（dot 23:34 板框 authority/精度/有限性/选板失败门）

- **板框 authority**：明确 layer11/`BOARD_OUTLINE` 的 ARC、LINE 等非 POLY 记录不再被忽略，统一灰灯；板框相关坏行（POLY/BOARD_OUTLINE/layerId 11 的语法坏或非有限数）失败传播到板框灰灯，无关 META 坏行不一刀切阻断合法板框。
- **精度与临界尺寸**：R 大偏置相消（x=1e17,w=3937.1mil）精度不足转灰；板框输出 `width_mm_exact`/`height_mm_exact` 未圆整值，`BRD-SIZE-100`/`BRD-SIZE-MIN` 用精确尺寸判阈值——100.0004、9.9996 不再被 round(3) 误绿；JSON 输入无精确值时沿用原宽高。
- **闭合与有限性**：空尾随 `L`/重复空 `L` 拒绝；极端 ±1e308 顶点跨度 inf 转灰且不写入 BoardIR（`--dump-ir` 可严格 JSON，不出现 Infinity）。
- **全格式选板/失败门**：PCB 文档数跨 native/epru2/array 合计 >1 未明确选板统一灰，legacy 失败不再回退 array 局部绿。
- 新增 `tests/test_dot_v146_outline.py` 3 例；版本 1.46.0；全套 1015 测试。

## v1.45.5（板框点列只接受明确的二维坐标）

读取板框 `POLY` 点列表时，工具只接受每个点都恰好有两个有限数值的
`[x, y]` 数组，或只含 `x`、`y` 两个有限数值的对象。若某个点带有
第三个坐标、`arc` 标记或其他未核实的字段，工具会显示 `BRD-SIZE-ERR`
灰灯。即使同一板框里还有可读的线段，也不会用局部尺寸判定是否合规。

请在 EDA 中核对实际轮廓和圆弧极值。不要为了通过检查而删掉原始字段。
本次只校验点的格式，退化或自交的轮廓仍需单独核对。

## v1.45.4（矩形板框的参数与圆角检查）

读取 epro2 板框时，若 `R` 命令有多余参数、半径为负或大于短边的一半，
尺寸检查会显示 `BRD-SIZE-ERR` 灰灯。即使同一板框还有正常记录，
也不会只取可读部分计算长宽。

例如，3000 × 2000 mil 的矩形可接受 1000 mil 的圆角半径。
若圆角矩形的旋转角度并非 90° 的整数倍，尖角矩形的包围盒可能高估
实际尺寸。此时工具保留灰灯，请在 EDA 中核对板框极值。

## v1.45.3（电机复位禁能检查保留相互矛盾的证据）

用 `--checks motor` 检查时，若声明 SD 出现过高脉冲或最大电压超过
所填的低电平阈值，`MOTOR-EN-DEFAULT` 不再凭静态低电平或高阻状态判绿。
即使 `proven_disable_during_reset` 为 `false` 或省略，反证也会生效。
已有的静态风险黄灯仍会显示。

请把测量字段集中写在 `motor_driver.enable.disable_evidence` 中。
如果把 `measured`、复位时长等字段写到它旁边，或提供了测量声明却
未明确声明 `proven_disable_during_reset=true`，原本的绿灯会转灰。
没有测量声明时仍可检查静态配置。检查结果只反映用户提供的信息，
不能证明实际硬件安全。

## v1.45.2（离线官方 DRC 接受小数，拒绝溢出）

通过 `--official-drc-json` 或 MCP 的 `official_drc_json` 导入报告时，
带明确单位的小数坐标会保留在检查结果里。例如，未连接项的位置为
`(12.345, 6.789) mm` 时，MCP 现在能正确报告这条红灯。

如果数值溢出为无穷大，即使它只出现在附加字段或嵌套数组中，
也会拒绝整份输入。CLI 和离线包退出码为 `2`，MCP 返回 `isError=true`。
请检查导出的数字后重新导入。此项只校验离线报告，未调用桌面端实时 DRC。

## v1.45.1（嵌入库引用冲突时保留引脚，暂不输出焊盘坐标）

即使 `SYMBOL` 段里有同名焊盘，也不能拿它计算板上的焊盘位置。
解析器按工程内唯一的 UUID 查找 `FOOTPRINT` 段。若元件还声明了
`Device`，该引用必须唯一指向 `DEVICE` 段，其封装声明也要与实例一致。

引用找不到、类型不符或 UUID 重复时，保留引脚和网络，标记
`pad_geometry=unresolved`，并在 `pad_geometry_reason` 中说明原因。
可核对的实例仍可提取坐标。局部坐标不能证明整板几何完整。
`tests/test_dot_regression_v053.py` 新增 6 项合成回归，全套 991 项。

## v1.45（dot 18:38 完整独审遗留：motor 实际时长/DRC 单位冲突/多板未选板/畸形列表/包内 UUID epru2）

- **MOTOR-EN-DEFAULT 结构化证据严格化**：字段白名单（未定义/未定版字段如 `actual_reset_ms`、`power_up_only` 直接灰灯）；必须显式声明 `reset_or_power_up_ms`（实际复位/上电时长>0），窗口须 `start<=0` 且 `end>=reset_or_power_up_ms`，否则灰灯——实际复位 100ms 却仅 0–3ms、仅开机后、缺时长全部拒；`measured` 若提供必须为 true，`measured:false` 拒；绿灯仍标用户声明非独立实测。
- **官方 DRC 单位冲突**：真机裸 x/y 顶层 `coordinate_unit:mm` + `unit:mil` 两容器冲突不再静默写 mm，标 conflict 不换算；同单位仍可用。
- **epru2 多板/畸形/包内成员**：工程含多个 PCB 文档且 epru2 时未明确选板统一灰灯（顺序无关，不按先到先得/混合包围盒）；畸形点列表不跳过凑数直接拒；包内 UUID 无后缀成员按 epru2 日志内容嗅探解析（不再 0 提取）。RA6E2/full-objects/viewer_fulltest/ReuseBlock 因多板未选板转灰，findings 225（灰 217/225=0.964，绿 8），解析 20/20、worst 20/20、预登记 0。
- 新增 `tests/test_dot_v145_fixes.py` 3 例；版本 1.45.0；全套 985 测试。

## v1.44（dot 18:31/18:32 P1 修复：motor method 白名单、官方 DRC 严格 JSON、板框闭合/弧极值、单独 epru2）

- **MOTOR-EN-DEFAULT**：结构化 `disable_evidence.method` 只接受
  `oscilloscope`/`示波器`；`unknown`/`未测`/`simulation`/
  `not measured`/`multimeter`/万用表等全部转灰，不再仅非空就判绿；
  绿灯文案标明「用户声明、非独立实测」，0–3ms 是声明覆盖窗口不是
  已证实际复位/上电时长，仍非完整硬件安全认证。
- **官方 DRC 严格 JSON（CLI + MCP 文件/内联）**：
  - 重复键拒绝（`passed:false→true`、`result`、`status` 等同名覆盖
    曾静默吞红）；NaN/Infinity 拒绝；顶层只允许对象/数组，
    null/标量/字符串路径内容拒绝；MCP 显式 `official_drc_json: null`
    不再因 `args.get` 为 None 被跳过，存在即校验并 isError；
  - RPC 原始行解析也加 `parse_constant` 拒绝 NaN；内联对象树再做
    有限数校验；仍不冒称实时官方 EDA 执行。
- **epru2 板框闭合/弧极值**：开放单线 `[0,0,'L',3000,2000]` 或不闭合
  多段不再输出 76.2×50.8 假绿，改 `BRD-SIZE-ERR` 灰灯；含 ARC 段
  未完整展开极值也灰灯；epru2 layer 7 为 TOP_PASTE_MASK 不再当板框
  （只认 layer 11/polyType=BOARD_OUTLINE）；点列表多边形 ≥3 点按
  闭合约定、R 矩形解析闭合仍可用；旧 legacy layer 7 兼容保留。
  SimpleFOC 18 段含 ARC 板框改为 `BRD-SIZE-ERR` 灰灯（33 灰+1 绿），
  不再称 55.419×53.255 已证尺寸。
- **单独新版 `.epru`**：按首行识别 epru2 日志并直接解析（不再
  documents=0 却宣称支持），保留大小/截断/坏行告警；旧数组 .epru
  路径不变。
- **Benchmark**：20 块/12 上游仓库，findings 223 条（灰 211/223=0.946，
  绿 12），解析 20/20，worst 20/20，预登记 0，Recall/Precision 仍
  无样本；新增 `tests/test_dot_v144_fixes.py` 3 例，v1.42/v1.43
  断言同步；全套 982 测试；MCP 1.44.0。

## v1.43（新增第 19/20 块 epro2 样本：板框缺失如实灰灯）

- 新增 2 块 easyeda/easyeda-viewer 官方 Apache-2.0 样本：
  - 第 19 块 `viewer_fulltest.epro2` @`f7d44877`（882158B，
    SHA-256 `3dca9157…`，606/668=90.7%，1 绿+11 灰，exit3）；
  - 第 20 块 `ReuseBlock_A3967.epro2` @`f7d44877`（315582B，
    SHA-256 `c17291c2…`，108/128=84.4%，7 灰，exit3）；
  - 两者工程无板框，`BRD-SIZE-ERR` 如实灰灯不编造尺寸，无红/黄；
    覆盖「板框缺失」分支；字段/几何/单位仍待 dot 独立复验。
- **Benchmark**：20 块来自 12 个上游仓库（easyeda-viewer 4 块），
  findings 223 条（灰 209/223=0.937，绿 14），解析 20/20，
  worst 20/20，预登记缺陷 0，Recall/Precision 仍无样本。
- 新增 `tests/test_epro2_samples_v143.py` 2 例（两样本 CLI 重跑与
  缺失板框灰灯、20 块指标）；v1.42 断言泛化；全套 979 测试；
  MCP 1.43.0。

## v1.42（epro2 板框 R 矩形/分段并集修复；新增第 17/18 块样本）

- **修复板框提取两处真实字段错误**：
  - `_path_points` 支持 `["R", x, y, w, h, rotation, radius]`
    矩形路径：旧版把 x/y/w/h 当普通点，ESP32 4500→4720 mil、
    fullobjects 3910→4195 mil，fullobjects 板宽被算成 106.553mm
    触发假红；修复后 fullobjects 99.314×95.377mm 在免费范围；
  - `_path_points` 支持 epro2 `'ARC'` 段端点（不展开弧高）；
    `_extract_outline` 聚合首个含板框 PCB 文档内全部 layer 7/11
    POLY 的并集，任一段不可解析则返回 None 记灰灯（不返回部分
    包围盒）。SimpleFOC 18 段板框旧版 47.744×0.041mm 假红 →
    55.419×53.255mm 正常绿。
- **新增 2 块 epro2 样本**：
  - 第 17 块 easyeda/easyeda-viewer `full-objects.epro2`
    @`f7d44877`（Apache-2.0，1133264B，SHA-256 `b4436365…`，
    645/714=90.3%，3 绿+10 灰，exit3）；
  - 第 18 块 simplefoc/Arduino-SimpleFOCShield v4
    `SimpleFOCShield_v4.epro2` @`2a5743bc`（MIT，581259B，
    SHA-256 `41992c66…`，1023/1716=59.6%，3 绿+31 灰，exit3）。
- **Benchmark**：18 块来自 12 个上游仓库，findings 204 条（灰
  191/204=0.936，绿 13），解析 18/18，worst 18/18，Recall/Precision
  仍无样本；不冒称生产几何或安全放行。
- 新增 `tests/test_epro2_outline_v142.py` 3 例（R/ARC/分段并集/
  不可解析灰灯；两块真实样本 CLI 重跑；18 块指标）；v1.40 断言
  泛化；全套 977 测试；MCP 1.42.0。

## v1.41（MCP check_board 正式支持 official_drc_json：对象/数组或受白名单约束的 JSON 文件）

- `check_board` 入参与 inputSchema 新增 `official_drc_json`：
  - 可传官方 DRC 结果 JSON 对象/数组，或 JSON 文件路径字符串；
  - 文件路径解析符号链接后必须落在 `--allow-root` /
    `COUPONGUARD_MCP_ROOTS` / cwd / 模块目录白名单内，仅普通文件、
    ≤128MB、UTF-8、拒绝 NaN/Infinity 等非标准 JSON 常量；越界/
    不存在/畸形/类型错误均返回 isError；
  - 内部调用 `drc_bridge.check_official_drc(raw=...)` 并用
    `dedupe_findings` 与自有 findings 合并且与 CLI
    `--official-drc-json` 同口径；红/灰元数据规则同时生效
    （例如 `{ok:true,value:{board,result:[],errors:[真叶]}}` 返回红
    `OFFICIAL-UNCONNECTED` + 灰 `OFFICIAL-DRC-CONFLICT`、verdict red，
    官方 findings 与 CLI 完全一致）。
- 旧版 MCP schema 没有该字段、传入即未知参数拒绝，文档不再写
  “MCP 无 official_drc_json”；不改变 MCP 对官方 DRC 实时探测仍
  灰灯/未接通的边界（仍须用户提供离线结果 JSON）。
- 新增 `tests/test_mcp_official_drc_v141.py` 3 例（对象与 CLI 一致、
  路径白名单/越界/畸形/NaN/空数组、schema 暴露）；全套 974 测试；
  MCP 1.41.0。

## v1.40（.epro2/.epru 新格式初步支持；首个 epro2 官方 Apache-2.0 样本入 Benchmark 到 16 块）

- **`.epro2` / `.epru` 新格式**：`.epru` 为 `{meta}||{data}|` 日志行，
  旧版按单 JSON 解析失败（0/0 记录、万级坏行）。现在
  `parse_epro_archive` 检测首行 epru2 形态后走
  `parse_epru2_bytes_multi`：按 DOCHEAD 行头拆多文档段，复用旧
  eprj3 `parse_record_line`/`resolve_records` 与 native 防御提取
  （COMPONENT/FOOTPRINT/PAD/NET/outline 等），`format="epru2-log"`，
  `parse_project` 增加 `epru2_field_layout` 待复验灰灯与
  `stats.epru2_documents`；旧 `.epro` JSON Lines 路径不变。
- **首个 epro2 样本**：`easyeda/easyeda-viewer` 官方示例
  `samples/RA6E2-epro2/RA6E2.epro2` @`f7d44877`（Apache-2.0，
  1370446 B，SHA-256 `39a1686a…`），坏行 11756→0，文档 97，
  元件 220，提取 1650/3348=49.28%，findings 31 灰 + 3 绿
  （BRD-SIZE-100/MIN、PCB-LAYERS-6），无红/黄，exit 3；提取率
  仅记录识别口径，字段/几何/单位仍待 dot 独立复验，不作生产
  几何或安全放行证据。
- **Benchmark**：16 块来自 11 个上游仓库，findings 157 条（灰 150，
  绿 7，GRAY 0.955），解析 16/16，worst 16/16，Recall/Precision
  仍无样本；同步 `RESULTS_REAL.md`/`REAL_BENCHMARK.md` 与引用计数。
- 新增 `tests/test_epro2_v140.py` 2 例（检测/合成分段 + 真实样本
  CLI 重跑与 16 块指标）；v1.37 断言泛化；全套 971 测试；MCP 1.40.0。

## v1.39（dot 18:05：DRC wrapper value 兄弟元数据不再吞；单位冲突全量聚合）

- **DRC `value` 元数据**：`{ok:true,value:{board,result,...,passed/status/
  count/failedItems}}` 的 value 兄弟元数据现纳入检查，旧版只看外层
  `ok` 与内层 `result` 导致假绿：
  - 七类元数据：`passed:false`、`status:'failed'`、`status:'weird'`、
    `count:-1`、`count:'bad'`、`count:false`、`failedItems:2`；
  - 配合 `result:[]` 或 `{passed:true,details:[]}` 共 14 形态，全部
    转灰（`OFFICIAL-DRC-STATUS-ERROR`/`OFFICIAL-UNKNOWN`/
    `OFFICIAL-DRC-COUNT-MISMATCH`），不再绿；
  - 换成明确红明细时保留红并另列元数据灰（CLI 有红 exit1，不因灰
    吞红；空/无红 exit3）；`value.passed` 非布尔也灰。
- **DRC 单位别名**：同一坐标容器（`pos`/`position`）与记录级
  `unit/units/coord_unit/coordinate_unit/pos_unit` 全部聚合；5 类
  冲突形态均显式 `conflict`、不写 `x_mm/y_mm`（v1.38 已加入口，本轮
  补专项回归）。
- **文档局限**：`docs/REAL_BENCHMARK.md` 注明 `.epro2` 新格式
  （`.epru` 为 `{meta}||{data}|` 行）当前解析 0/0 记录并未登记入样；
  官方 easyeda-viewer Apache-2.0 的 5 个 epro2 与 SimpleFOC/EasyPill/
  HVCCPS 均未计入 15 块样本。
- 新增 `tests/test_drc_wrapper_meta_v139.py` 2 例（14 形态 + 红保留
  + CLI exit3/exit1 + 5 单位冲突）；全套 969 测试；MCP 1.39.0。

## v1.38（dot 18:01 P1/安全假绿：motor 实测证据改结构化声明；DRC 同对象多单位别名冲突）

- **Motor**：`proven_disable_during_reset=true` 时，自由文本
  `disable_evidence`（包括旧版示例「示波器 0-3ms SD<0.1V」）不再
  判绿，统一灰并说明文本无法核证整个窗口；改为结构化对象，全部
  字段必填：
  ```json
  {"method": "oscilloscope", "probe": "SD",
   "window_start_ms": 0, "window_end_ms": 3,
   "max_voltage_v": 0.05, "low_threshold_v": 0.8,
   "high_pulse": false}
  ```
  - `probe` 必须为 `SD`（VCC/motor 等其它测点拒绝）；
  - 窗口须 `start <= 0` 且 `end >= 3`（覆盖复位/上电 0–3ms 整个
    窗口）且 `start < end`；
  - `low_threshold_v > 0` 且不高于 IR2104 数据手册 VSD,TH- 0.8V；
    `max_voltage_v >= 0` 且不超过低阈值/0.8V；
  - `high_pulse` 必须为布尔且只能 false；true 为明确高脉冲/矛盾；
  - dot 六例文本（`示波器0-3ms SD=5.0V`、`示波器 0-3ms SD>2.5V`、
    `示波器0-3ms VCC=12V，SD未测`、`SD预计<0.1V，尚未实测`、
    `实测 SD=0.05V（仅复位后）`、`multimeter motor 12V`）全部灰
    且不声称实测；结构化正控绿并标明「非完整硬件安全认证」。
  - 静态 reset low+none / high_z+none 绿仍仅静态声明证据，不冒称
    实测；缺 pin、非法枚举、纯 unknown 等 v1.34 修复保留。
- **DRC 坐标单位**：聚合所选坐标容器全部单位别名
  （`unit/units/coord_unit/coordinate_unit`）与记录级别名，不再读
  第一个就 break；同对象 `unit:mm + units:mil`、`coord_unit`/
  `coordinate_unit` 冲突、记录级 `unit/units/pos_unit` 冲突均
  显式 `conflict` 灰、不写 `x_mm/y_mm`；同值多别名正常 mm，跨容器
  仍不借单位。
- 新增 `tests/test_motor_drc_v138.py` 3 例（含 CLI/MCP 三入口）；
  v1.25/v1.34 正控夹具改结构化；全套 967 测试；MCP 1.38.0。

## v1.37（真实公开样本再补 4 块到 15 块，达到 N≥15 门槛）

| 样本 ID | 来源 | 许可 | 大小 | SHA-256 前缀 | 提取 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| `third-party-micro-profilometer-2c57b3bb` | Dimsmary/Micro-Profilometer @`2c57b3bb` | MIT | 375118 B | `9c03a1f9` | 2297/2507=91.62% | 8 灰 + 2 绿，exit 3 |
| `third-party-origin-my-user04-dc35d5a8` | My-user04/Origin @`dc35d5a8` | GPL-3.0 | 678953 B | `74c10524` | 7357/7820=94.08% | 8 灰，exit 3 |
| `third-party-stm32-course-board-87f2af34` | physicsexpert 课程开源材料 @`87f2af34` | GPL-3.0 | 811448 B | `97d5605e` | 3469/3589=96.66% | 8 灰，exit 3 |
| `third-party-esp32-brewha-b57aeef0` | sjpilot/ESP32BrewHA @`b57aeef0` | GPL-3.0 | 396967 B | `4b2af962` | 1671/1935=86.36% | 8 灰，exit 3 |

- 真实登记 15 块，来自 10 个上游仓库（Kraken-Kit 4 块、ROS-Car 3 块、
  其余 8 个仓库各 1 块）；15/15 解析成功，findings 123 条（灰 119/123，
  GRAY 0.967，绿 4 条为 IOX-77 与 Micro-Profilometer 的板框规则），
  预登记缺陷 0，Recall/Precision 仍无样本；虽达到 N≥15 数量门槛，
  但覆盖问题类别仍以灰灯为主，不切换主指标、不报准确率。
- GPL-3.0 样本仅在各自目录附上游 LICENSE 原文，不改变 CouponGuard
  代码 MIT；`RESULTS_REAL.md`、`REAL_BENCHMARK.md` 与各引用计数同步。
- 新增 `tests/test_real_samples_v137.py` 2 例；v1.33/v1.35 断言泛化；
  全套 964 测试；MCP 1.37.0。

## v1.36（Claude Code 2.1.358 真客户端 MCP 连接与握手证据）

- 在隔离临时 `CLAUDE_CONFIG_DIR` 下安装/运行 Claude Code 2.1.358
  （未动用户真实配置），注册本地 stdio MCP `couponguard` 后
  `claude mcp get/list` 均显示 `√ Connected`。
- 通过临时透明日志代理捕获真实客户端 JSON-RPC：先发
  `server/discover`（2026-07-28 探测，本服务未实现返回 -32601），
  随后标准 `initialize`（clientInfo `claude-code` 2.1.358，请求
  2025-11-25，服务端回 2025-06-18 / serverInfo couponguard 1.35.0）
  → `notifications/initialized` → `tools/list` 返回 `check_board`、
  `explain_rule`、`list_rules` 3 工具。
- 边界：隔离配置未登录，`claude -p` 返回 `no_credential`（`Not
  logged in · Please run /login`），未完成模型自动 `tools/call`；
  不计端到端模型调用成功，不与 Inspector/Codex 证据互相冒充。
- 证据写入 `docs/MCP_EVIDENCE.md`（状态条目 + 文末专节）；README
  MCP 客户端说明与数量同步；新增 `tests/test_mcp_claude_evidence_v136.py`
  2 例；全套 962 测试；MCP 1.36.0。

## v1.35（真实公开样本再补 4 块到 11 块：Kraken-Kit 三个模块板 + ROS-Car 无线调试串口板）

| 样本 ID | 来源 | 许可 | 大小 | SHA-256 前缀 | 提取 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| `third-party-kraken-kit-ethernet-38f81bbf` | Kraken-Kit Ethernet 模块 @`38f81bbf` | MIT | 131214 B | `9cb72812` | 293/306=95.75% | 8 灰，exit 3 |
| `third-party-kraken-kit-nfc-38f81bbf` | Kraken-Kit NFC 模块 | MIT | 189523 B | `84db42a3` | 241/423=56.97% | 8 灰，exit 3 |
| `third-party-kraken-kit-subghz-38f81bbf` | Kraken-Kit SubGHz 模块 | MIT | 194129 B | `cdf24a89` | 288/296=97.30% | 8 灰，exit 3 |
| `third-party-ros-car-wireless-serial-fdb5646f` | ROS-Car 无线调试串口板 @`fdb5646f` | MIT | 359215 B | `4152120a` | 824/915=90.05% | 8 灰，exit 3 |

- 真实登记 11 块（来自 6 个上游仓库、11 块不同板卡；Kraken-Kit 4 块、
  ROS-Car 3 块、其余 4 个仓库各 1 块），全部解析成功（11/11）；
  findings 89 条（灰 87/89，GRAY 0.978，另 2 条为 IOX-77 板框绿），
  预登记缺陷 0，Recall/Precision 仍无样本；`RESULTS_REAL.md`、
  `REAL_BENCHMARK.md` 与各引用计数同步。
- NFC 模块提取率 241/423=56.97% 偏低仅反映记录识别口径，不是准确率；
  4 块均未声明废券缺陷，不代表完整验证；Kraken-Kit README 标注
  In development。
- 新增 `tests/test_real_samples_v135.py` 2 例，v0.65/v1.32/v1.33 断言
  改为按登记数量自洽；全套 960 测试；MCP 1.35.0。

## v1.34（dot 17:31–17:34 残余安全假绿：motor 引脚/枚举/实测证据严格化；DRC 嵌套容器/单位跨借/未知状态与畸形计数保红；样本来源链接 40 位 commit 更正）

- **Motor 残余安全假绿（P1）**：
  - `enable.pin` 必须精确为 `SD`；缺失或 `IN`/`HO`/`COM` 等其它引脚一律
    ⚪（旧版忽略 pin，拿 IN 低电平也判 SD 禁能绿）。
  - `mcu_reset_pin_state` 仅收 `high_z/low/high`（`unknown` 单列待确认）；
    `external_pull` 仅收 `none/pull_up/pull_down`（`open_drain`/未知
    单列灰）；`gibberish` 等非法枚举即使 `proven=true` 也 ⚪；复位
    low/high 配开漏/未知不再落入绿分支。
  - `proven_disable_during_reset=true` 的 `disable_evidence` 须是含
    测量手段与读数的实测描述（如「示波器 0-3ms SD<0.1V」「实测
    SD=0.05V」）；`declared`/`unknown`/`未测`/`gibberish`/纯数字/布尔
    → ⚪，不能用任意文字或数字冒充实测。
  - 正控保留：复位低+none 绿、low+pull_up 灰、合法实测证据绿。
  （v1.38 更正：文本形态证据不足以核证整个窗口，改为结构化
  `disable_evidence` 对象，见 v1.38 节。）
- **官方 DRC**：
  - `{ok:true,value:{board,result:[],errors:[真叶]}}`（含外层 value 字典
    内 result 与 errors 并列）现保留红明细 + `OFFICIAL-DRC-CONFLICT`
    灰，CLI 有红即 exit 1，不再吞成绿。
  - 未知状态或畸形计数（负/小数/字符串）并存明确红明细时，先展
    details 保留红，再列 `OFFICIAL-UNKNOWN`/`OFFICIAL-DRC-COUNT-MISMATCH`
    灰，不再提前 return 吞红。
  - 坐标单位不跨容器借用：`pos` 裸 xy 不再借 `position.x_mm` /
    `position.unit`；只读选中坐标对象自身单位 + 显式 `coord_unit`
    + 同记录顶层单位参与冲突判断；真机裸 xy 的顶层 `mil` 仍原样
    标注非 mm，顶层泛化 `mm` 仍不洗裸 xy。
- **样本来源链接**：v1.32 三样本 `source_url`/`LICENSE_AND_SOURCE.md`
  的提交从误用的 64 位文件 SHA-256 改为真实 40 位 Git commit；
  `SHA-256` 行仍保留文件哈希，原件字节不变。

新增 `tests/test_motor_drc_links_v134.py` 5 例（含 CLI/MCP 三入口）；
全套 958 测试；MCP 1.34.0。

## v1.33（真实公开样本再补 3 块到 7 块；首个可识别板框尺寸的真实样本）

| 样本 ID | 来源 | 许可 | 大小 | SHA-256 前缀 | 提取（记录识别口径） | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| `third-party-iox-77-devboard-f441a880` | silkscreen-studio/IOX-77-Devboard @`f441a880` | MIT | 2899742 B | `6d9c8764` | 3236/3551=91.13% | 54 灰（45 间距灰 13 组），exit 3 |
| `third-party-ros-car-stm32-main-fdb5646f` | goatwzz/ROS-Car-STM32-RDKX5 @`fdb5646f` | MIT | 1010596 B | `77b27be7` | 9759/10168=95.98% | 8 灰，exit 3 |
| `third-party-ros-car-rgb-board-fdb5646f` | 同仓库尾部 RGB 灯板（不同板卡） | MIT | 403654 B | `2487ecb3` | 1580/1626=97.17% | 8 灰，exit 3 |

- 注：v1.56 当前实测 IOX-77 与 Micro-Profilometer 因多 PCB 段未明确选板，板框转为 `BRD-SIZE-ERR` 灰；下表结果为其当版历史测量，当前基准见 `benchmark/RESULTS_REAL.md` / `docs/REAL_BENCHMARK.md`。
- **IOX-77** 是首个能在真实工程内识别出板框尺寸的公开样本：实际
  提取 69×42mm，`BRD-SIZE-100`/`BRD-SIZE-MIN` 绿；但层数/板厚/
  阻焊/表面处理仍缺、其余 7 灰，整体仍 exit 3，不因两项绿冒充可免费。
- 真实登记 7 块全部解析成功（7/7），findings 57 条（灰 55/57，
  GRAY 0.965；IOX 2 条绿），预登记缺陷 0，Recall/Precision 仍无样本；
  `benchmark/RESULTS_REAL.md`、`REAL_BENCHMARK.md` 与各引用计数同步。
- goatwzz 两样本同仓库不同板卡，固件目录另有 Apache-2.0 第三方许可，
  硬件工程按仓库根 MIT 登记并随目录保存 `LICENSE` 与
  `THIRD_PARTY_NOTICES.md`；均未声明废券缺陷，不代表完整验证。
- 新增 `tests/test_real_samples_v133.py` 2 例并更新 v0.65/v1.32 断言；
  全套 953 测试；MCP 1.33.0。

## v1.32（真实公开样本 Benchmark 从 1 块补量到 4 块：均为固定提交/固定 SHA-256/带上游 LICENSE）

在 v1.25/v1.31 真实样本登记与 MCP extraction 基础上，按公开开源许可
补入 3 块第三方 EasyEDA Pro 工程原件（原始字节未改写，均固定提交
与 SHA-256、目录附上游 LICENSE 原文与 `LICENSE_AND_SOURCE.md`）：

| 样本 ID | 来源 | 许可 | 大小 | SHA-256 前缀 | 提取（记录识别口径） | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| `third-party-n20-motorhall-16da13a2` | RealCorebb/N20-MotorHall @`16da13a2` | MIT | 111218 B | `47b77ed1` | 440/460=95.65% | 8 灰，exit 3 |
| `third-party-kraken-kit-bitpirate-main-38f81bbf` | Lab217MX/Kraken-Kit @`38f81bbf` | MIT | 415430 B | `038cdb46` | 630/676=93.20% | 8 灰，exit 3 |
| `third-party-ant-board-rev1-23bd5b40` | chilly23/ant-board-rev1 @`23bd5b40` | CERN-OHL-S-2.0 | 76071 B | `a420048d` | 857/895=95.75% | 8 灰，exit 3 |

- 真实登记 4 块全部解析成功（4/4），findings 32 条全灰（32/32，
  GRAY 占比 1.000），预登记缺陷 0，Recall/Precision 仍无样本，
  不报识别准确率；`benchmark/RESULTS_REAL.md` 与登记表同步重算。
- 4 块均为公开开源工程原件（无账号/订单/私信信息），预登记 0 仅
  依据作者仓库未声明应判废券缺陷，不代表完整验证；Kraken-Kit
  README 标注 In development；N20-MotorHall 的电机转向提示属装配
  说明，不计废券缺陷。
- 新增 `tests/test_real_samples_v132.py` 3 例（4 样本 hash/LICENSE/
  提取率/findings 核对、RESULTS_REAL.md 一致、MCP extraction 与登记
  表一致）；更新 v0.65 真实 benchmark 测试；全套 951 测试；MCP 1.32.0。

## v1.31（MCP check_board 工程输入补与 CLI 同结构 extraction 统计）

dot 14:46 指出真实工程经 CLI `--json` 有 `extraction`（rate /
extracted_records / total_records / by_type / denominator），MCP
`check_board` 响应缺同结构字段。v1.31 抽出 `couponguard.
extraction_summary(ir)` 供 CLI 与 MCP 共用：

- 工程输入（`.epro`/工程目录等）MCP 响应新增与 CLI `--json` **逐字段
  相同**的 `extraction`（真实 RP2350 公开样本 995/1089 = 0.913682，
  `by_type` 含 FOOTPRINT 0/14 等）；
- JSON 输入两入口均为 `null`，不冒充已提取；
- 明确该数字只是提取完整度/分母口径，不是识别准确率，不改变券与
  总体结论（真实 RP2350 仍灰 exit 3）；
- 路径失败仍 `isError`，不伪造 extraction。

新增 `tests/test_mcp_extraction_v131.py` 3 例；全套 948 测试；
MCP 1.31.0。

## v1.30（dot 17:04 残余：板厚 null 别名语义冲突灰、ENIG 超面积红先于畸形板厚、宽高覆盖证据冲突黄）

- **板厚别名「显式 null + 有效数值」**（如 `board_thickness_mm=null`
  与 `thickness_mm=1.6` 并存）：旧版忽略 null 取数值判绿、语义不明；
  现按 ⚪ `ORDER-PARAMS`「板厚别名语义冲突…无法确定哪项为准，拒绝
  猜测」不采用并清残留别名键，券同灰；两处都 null 仍按缺失灰；
  仅一个有效别名照常绿。
- **ENIG 沉金面积 >20% + 畸形板厚**：旧版板厚无法识别灰先返回，
  券灰而总体红；现已知超面积硬拒红移到板厚无法识别/越界/缺声明
  之前（10% + 畸形板厚仍按板厚无法识别灰）。
- **宽高外部声明覆盖输入旧值不一致**（如原板宽 150 被 `--width-mm
  29` 覆盖）：旧版仅来源字符串标注、无黄灯；现除 `ORDER-CLAIMS`
  溯源外单独输出 🟡 `ORDER-GEOMETRY-CONFLICT` 证据冲突（CLI/MCP
  均输出，说明已按外部声明判定但未静默丢弃旧值）；声明与输入一致
  或输入无宽高不误报；与几何候选比对仍由 `BRD-OUTLINE-CANDIDATE`
  负责。

新增 `tests/test_order_geometry_edges_v130.py` 4 例；全套 945 测试；
MCP 1.30.0。

## v1.29（P0 更正 IR2104 SD 真实极性为低电平关断/高电平使能；官方 DRC 状态 failed 保留真实违规红）

⚠️ **dot 17:01 P0**：v1.25 的 `motor.py` 把 IR2104 SD 误写成
「高电平关断 / 默认允许驱动」，与原厂数据手册相反。已按 Infineon
IR2104 数据手册第 4 页（SD 内部下拉）与第 5 页 Figure 1/3（SD 带
反相线，下降沿后 HO/LO 关闭）更正为 **低电平关断 / 高电平使能，
开路经内部下拉默认关断（disabled）**；`examples/motor_driver_
anonymous.json` 与旧测试一并更正。**本组绿灯仅为匿名声明静态检查，
未实机验证，不用于任何实际硬件安全决策**（`MOTOR-SCOPE` 保留）。

- **MOTOR-EN-DEFAULT**：极性只收 `active_low`（`active_high` 判灰
  并说明真实极性）；复位高阻 + 无上拉/下拉 → 内部下拉默认关断 🟢；
  高阻 + 外部上拉或复位输出高 → 🟡 未证明硬件禁能；复位低 → 🟢；
  独立证据说 SD 被拉低但复位高/上拉并存 → 自相矛盾灰；开漏/未知
  → 撤销灰；`proven_disable_during_reset` 非布尔拒收。
- **MOTOR-BOOTSTRAP**：`independent_high_side_supply` 与
  `high_side_supply` 矛盾（true+bootstrap、false+independent、非布尔
  标记）不判绿；未知/缺失供电、任意未知衰减字符串、缺/负
  `refresh_low_min_us` → 灰；零刷新或小于下限仍 🔴 优先。
- **证据字段严格类型/语义**：`actual_load`/`decoupling`/
  `braking_energy_evidence`/`return_path_evidence` 只收 `true` 或
  非空肯定描述；`false`/`[]`/数字/`no …`/`未测` 等否定未知文本 →
  灰；`layers` 须 1–32 整数（`2.5`/`true` 拒）。
- **官方 DRC（dot 17:02 P1）**：真实历史 `state=failed,totalCount=2,
  violations=2` 的 2 条明确违规在 v1.27 被状态灰丢弃；现状态
  failed/running 等先保留显式 details/violations 红明细，再另列
  `OFFICIAL-DRC-STATUS-ERROR` 灰（raw / wrapper.value.result /
  `{value,result}` 三形态一致，CLI 红存在时退出码 1 而非 3）。
- **DRC 其余边角**：`passed=true` 无 `details` 字段、`passed` 非
  布尔、`wrapper.value.result=[]` 与同层 `errors[leaf]` 不一致
  （保留红 + 冲突灰）、外层 `failed/failedItems=2` 与内层 passed 空
  矛盾、状态别名冲突（status/state 等）、畸形计数（负数/小数/字符
  串/布尔）均不判绿；坐标单位冲突（顶层 mm 与 pos.unit mil）不猜、
  标 `unit: "conflict"`；顶层泛化 `unit` 未绑定坐标对象不再把裸
  x/y 洗成 mm，仅坐标对象自身单位/显式 `coord_unit`/`x_mm` 才记 mm。

新增 `tests/test_motor_drc_v129.py` 6 例并重写 v1.25 电机测试；全套
941 测试；MCP 1.29.0。

## v1.28（普通 ZIP 伪 .epro 类型提示一致 + Cursor 配置发现证据）

- **普通 ZIP 改名 `.epro`**：旧版当工程包解析，只报笼统灰灯
  「解析有 0 行坏行、0 个截断文档、1 条警告，提取可能不完整」
  并附带 7 条无关灰灯，类型提示与实际不符；现新增
  `eprj3_parser.ProjectInputError`：包内无可解析工程文档且无索引时
  CLI 按输入类型错误 exit 2、MCP `isError`，文案给出 ZIP 成员扩展名
  与所需工程文档（`.epru/.eprj3/.epcb2/.esch2/.epan2` 或
  DOCHEAD/CANVAS UUID 成员），不再输出误导性报告；空 ZIP 同拒；
  真实 `.epro`（含 UUID 无扩展名成员嗅探）不受影响。
- **MCP 真客户端（Cursor）部分证据**：本机 Cursor 3.36.4 以隔离
  临时 profile 打开含 `.cursor/mcp.json` 的工作区，MCPService 日志
  记录发现 `project-0-cg_cursor_ws-couponguard`（serverName
  `couponguard`）并注册为 project 级 server，但状态 `disconnected`，
  未进入 `initialize`/`tools/list`/`tools/call`（临时 profile 未登录、
  未发起 Agent 请求）；已如实写入 `docs/MCP_EVIDENCE.md`「部分」
  条目，不计入端到端成功证据；Claude Code 本机未安装未测。

新增 `tests/test_fake_epro_v128.py` 3 例；全套 935 测试；MCP 1.28.0。

## v1.27（板框宽高人工声明层：真实工程缺宽高时合法补录并写入溯源）

- **独立声明入口**：新增 `--width-mm`/`--height-mm`（CLI）、
  `width_mm`/`height_mm`（`--order-config` TOML，别名 `width`/
  `board_width_mm`/`height`/`board_height_mm`）、MCP `check_board`
  顶层或 `order_params` 对象（schema 同步）。严格数值
  `0 < 值 ≤ 10000mm`：布尔、字符串、null、0、负数、NaN/inf 一律
  exit 2 / `isError`；CLI 重复不同值拒绝。
- **来源可见、不伪造解析**：值写入 `ORDER-CLAIMS` 绿灯（如
  「板宽（mm）=60mm（CLI --width-mm）」），不改变工程原件或提取
  数据；覆盖输入文件旧值（如 JSON 已有 `width_mm=100`）时溯源显式
  标「覆盖输入文件旧值 100」。与板框几何候选不一致仍由
  `BRD-OUTLINE-CANDIDATE` 报黄（不取较小者冒充声明值）。
- **真实工程实测**：公开样本 `RP2350.epro` 声明 60×40mm + 下单
  选项后 `ORDER-CLAIMS` 绿、`BRD-SIZE-100` 绿、`COUPON-OSP` 绿
  （IR/VIA/解析警告灰灯仍在，退出码仍 3，不冒充全绿）。

新增 `tests/test_geometry_declaration_v127.py` 5 例；全套 932 测试；
MCP 1.27.0。

## v1.26（dot 16:34/16:35 紧急 P1：--help 崩溃、官方 DRC 失败假绿、四制造参数重复/严格类型、别名冲突、ENIG 超面积红优先）

- **CLI `--help` 崩溃修复**：`--enig-area-ratio` 帮助文本裸 `≤20%`
  被 argparse 当 `%` 格式符（`unsupported format character
  0xff1b`，源码与 pyz `--help` 均 exit 1）；转义 `%%`，实测
  `--help` exit 0 且显示 `≤20%`。
- **官方 DRC 失败/边角假绿修复**（`drc_bridge.py`）：显式 `ok`
  任意层级先验（`ok=false` + value:null + errors/findings 空不再
  当完整成功；`ok=true` + value:null 灰）；`status/state` 为
  failed/running/pending/timeout 等 → ⚪ `OFFICIAL-DRC-STATUS-ERROR`，
  未知状态灰，passed 等成功态才继续；`failed=true` 等布尔失败旗标
  灰；`passed=true` + `failedItems=2`、`failed=N` 与明细条数不一致、
  `count` 与叶子数不一致 → ⚪ `OFFICIAL-DRC-COUNT-MISMATCH`；同时
  出现多个结果容器（errors/findings 等）内容不一致 → ⚪
  `OFFICIAL-DRC-CONFLICT` 拒绝择一；错误优先，`passed=true`+空
  details 仍绿，内容相同的多容器不冲突。
- **坐标与尺寸单位**：legacy 扁平显式 `unit: "mil"` 不再误标 mm；
  `pos` 内 `x_mm/y_mm` 或 `pos.unit=mm` 真正按来源记 mm；裸
  `measured/required` 标「原始单位未声明，未换算」，仅
  `measured_mm/required_mm` 或显式 `unit=mm` 写 mm。
- **四制造参数重复拒绝**：`--solder-mask`/`--surface-finish`/
  `--layers`/`--board-thickness` 改 append + 统一冲突检测；不同值
  重复（如 red→green、.8→1.6）exit 2「重复传入且取值不同」，同值
  可重复。
- **MCP 逐来源严格类型**：四制造参数顶层与 `order_params` 先各自
  严格校验再比较；`layers=1` + 嵌套 `layers=true`、板厚 `1.0`+
  `true`（旧版 Python `1==True` 吞成相等假绿）与显式 null 均
  `isError`；合法同值（2 与 2.0 归一后一致）通过。
- **同板板厚别名冲突**：`board_thickness_mm=1.6` 与
  `thickness_mm=0.8` 并存旧版静默取首个判绿；现逐别名校验后比较，
  冲突 → ⚪ `ORDER-PARAMS`「板厚别名冲突…未采用」且清掉残留别名
  键，券亦灰；同值别名可接受。
- **ENIG 超面积红优先**：21% + 缺 width/mask/thickness 旧版被缺尺寸
  灰遮成券灰（总体红）；现已知超 20% 硬拒红先于缺声明灰（合规
  10% + 缺 width 仍按缺尺寸灰）。

新增 `tests/test_cli_drc_and_order_v126.py` 6 例；全套 927 测试；
MCP 1.26.0。

## v1.25（CG026 匿名合成电机驱动诊断切片：`--checks motor`）

dot 15:02/15:13 匿名需求 B–E 的可复验小切片（A 图片/非工程 ZIP
拒绝已在 v1.20）。入口 `--checks motor` 或 MCP `checks: ["motor"]`，
只读调用方显式提供的匿名 `motor_driver` 声明（示例
`examples/motor_driver_anonymous.json`），不读第三方截图/私信/私有
工程，不作真实 benchmark。

- **MOTOR-EN-DEFAULT（使能/复位默认禁能）**（v1.29 已更正极性）：
  已核型号表 IR2104：SD **低电平关断 / 高电平使能**（数据手册第 4
  页 SD 内部下拉、第 5 页 Figure 1/3 SD 带反相线；阈值 3V/0.8V），
  开路经内部下拉默认关断（disabled）。
  - 缺型号/未核型号/`assembly_verified` 非 true/缺 `enable`/极性
    未知或与已核不一致（如 `active_high`）→ ⚪ 禁止据 SD 引脚名猜。
  - MCU 复位高阻 + 无上拉/下拉 → 内部下拉低 = 关断，默认禁能 🟢；
    复位高阻 + 外部上拉或复位输出高（高=使能）→ 🟡 该窗口未证明
    硬件禁能，且不能据此断定电机运动。
  - 独立证据证明整个上电/复位窗口 SD 被拉低（`proven_disable_
    during_reset=true` + `disable_evidence`）→ 🟢；开漏释放/未知
    → ⚪ 撤销；与复位高/上拉矛盾 → ⚪；缺证据字段 → ⚪。
  - 复位窗口 MCU 输出低 / 外部下拉 → 🟢；输出高 → 🟡；上下拉
    冲突或状态未知 → ⚪。
- **MOTOR-BOOTSTRAP（自举刷新）**：按每条桥臂最长连续高边导通与
  开关节点实际低电平刷新窗口判定；独立高侧电源为阴性对照 🟢（不因
  90% 占空比判红）；仅 90% 占空比或缺 PWM/衰减/窗口 → ⚪；刷新窗口
  为 0 或小于 `refresh_low_min_us` → 🔴 且优先于缺证灰灯。
- **MOTOR-LOAD / MOTOR-COPPER / MOTOR-BUS / MOTOR-STACKUP**：堵转/
  峰值/实际负荷、最窄铜段/铜厚/过孔载流、母线储能/去耦/制动能量、
  叠层/回流缺证 ⚪；功率口径非输入时不得把 200W/24V=8.33A 当输入
  电流，仅 `power_scope="input"` 时给条件估算并注明不代表启动/堵转
  峰值；证据齐全才 🟢。
- **MOTOR-SCOPE**：🟡 声明本组为静态 DRC/证据清单，不冒充实际功能、
  热或电气安全；外层铜色不作网名/断铜证据；券判定与电气判定分开
  （本组 finding `coupon_impact` 不为 `voucher_void`）。

新增 `tests/test_motor_anonymous_v125.py` 6 例；全套 921 测试；
MCP 1.25.0。

## v1.24（官方 DRC wrapper `{ok,value:{board,result}}` 自动解包；原厂坐标不再冒充 mm）

dot 14:46 真机证据：官方 CLI `reopen-drc` raw wrapper
`{ok, value:{board, result}}` 含 2 个 No Connection；旧版直接喂
wrapper 或只取 `value` 均报 `OFFICIAL-UNKNOWN` / exit 3，只有显式
取 `value.result` 才回放 2 红；原始位置 `(8338.58, 2557.09)` 被
旧 `_coords` 把顶层 `x/y` 当 mm 误标（与 72×92 板不符）。

- **自动解包**：`normalize_official_findings` 支持 wrapper、`value`、
  `value.result`（以及 `{board,result}`）三种喂法，结果等价回放
  2 红；`ok=false` → ⚪ `OFFICIAL-DRC-WRAPPER-ERROR`（带 error 摘要），
  `ok` 非布尔 → ⚪；`ok=true` 且无报错 → 🟢 `OFFICIAL-DRC`。
- **坐标单位**：真机形态（wrapper 上下文 / `pos{x,y}` / 带
  `errorType` 等真机叶子键）的原始 `x/y`、`pos{x,y}` 不再写
  `x_mm/y_mm`，detail 标「原始单位未声明，未换算，不按毫米处理；
  禁止猜换算比例」，原值保留于 `pos` 与 `coordinate_raw`；仅显式
  `x_mm/y_mm` 或坐标对象自身 `unit=mm` / 显式 `coord_unit=mm`
  记 mm（v1.29 起顶层未绑定坐标对象的泛化 `unit` 不再洗裸 x/y）；显式其它单位（如 mil）原样
  保留并标「原厂单位 mil（未换算）」。
- **兼容**：旧扁平演示形态（无真机叶子键）的 `x/y`、
  `position:[x,y]` 仍按 v0.8 约定视为 mm。
- CLI 实测：`--official-drc-json wrapper.json` → exit 1，
  `OFFICIAL-CONNECTION` ×2，无 `OFFICIAL-UNKNOWN`，坐标无 mm 误标。

新增 `tests/test_official_wrapper_v124.py` 5 例；全套 915 测试；
MCP 1.24.0。

## v1.23（板级适用性与实际资格区分：板厚并入券判定；缺 width/mask/thickness 判灰）

dot 16:03 残余：缺 `width`/`mask`/`thickness` 单项时旧版券绿而
总体灰；4 层 0.8mm 券绿而 `PCB-THICK-FREE` 红。v1.23 在
`_match_pcb_finish`（OSP/沉金/通用券共用）中把免费资格条件并入券
种判定：

- **板厚**：阈值读 `rules.toml` `PCB-THICK-FREE`（0.8–1.6mm；
  4/6 层仅 1.6mm）。4 层 0.8/1.2、6 层 1.2、2 层 2.0 → 券 🔴
  `voucher_void`（与规则同红）；2 层 0.8/1.6、4/6 层 1.6、1 层
  1.0 → 绿；缺/畸形/越界 → ⚪ 点名 `board_thickness_mm`。
- **阻焊颜色**：缺或未知颜色 → ⚪ 点名 `solder_mask`（2 层同判，
  与 `PCB-BLK-2L` 一致）；已知非绿油 1/4/6 层仍红。
- **板框**：缺 `width_mm`/`height_mm` → ⚪ 点名字段；≤100mm 与
  ≥10mm 红判不变。
- **硬拒优先**：4 层 0.8mm 即使缺 quantity/mask 仍红（不被缺声明
  灰遮）；通用券同。
- CLI：缺 width → exit 3 灰；4 层 0.8mm → exit 1 券红；完整板
  exit 0。新增 `tests/test_board_conditions_v123.py` 4 例；14 个
  既有夹具补 width/height/mask/thickness；全套 910 测试；MCP 1.23.0。

## v1.22（声明层补齐：enig_area_ratio / impedance / via_in_pad 可经 CLI、TOML、MCP 补录）

dot 16:03 残余：v1.15/v1.21 加入沉金面积必需条件后，真实工程无合法
`--enig-area-ratio`/TOML/MCP 入口（实 RP2350 ENIG 缺面积灰、CLI 该
flag exit 2）；阻抗与盘中孔也无声明层。v1.22 把三项加入订单补录
`CLAIM_FIELDS`（优先级 CLI > `--order-config` > 输入文件；缺失不新增
灰灯，幂等展示于 `ORDER-CLAIMS` 溯源）：

| 字段 | CLI | 校验 |
| --- | --- | --- |
| `enig_area_ratio` | `--enig-area-ratio 10`（CLI 另收 `15%`） | 0–100；TOML/MCP 只收数值 |
| `impedance` | `--impedance true\|false` | 布尔；TOML/MCP 严格布尔（`0`/字符串不收） |
| `via_in_pad` | `--via-in-pad true\|false` | 同上 |

- 真实工程目录（`--mode pcb_only --surface-finish ENIG --solder-mask
  green --layers 2 --board-thickness 1.6 --eda-native true --quantity 5
  --is-panel false --coupon enig`）：缺面积 `COUPON-ENIG` ⚪ 点名
  `enig_area_ratio`；补 `--enig-area-ratio 10` → 🟢；21 → 🔴；溯源
  显示 `CLI --enig-area-ratio`。
- JSON 输入：`--impedance true` → 🔴 阻抗；`--via-in-pad true` →
  2 层盘中孔红；`false` → 绿；`--enig-area-ratio abc` → exit 2；
  重复不同值 exit 2。
- TOML 严格类型：`enig_area_ratio="15%"`、`impedance=0`、
  `via_in_pad="false"`、`enig_area_ratio=120` → exit 2；MCP 同理
  `isError`。

新增 `tests/test_declaration_layers_v122.py` 5 例；全套 906 测试；
MCP 1.22.0。

## v1.21（dot 16:03 验收 P1：拼板 fallback、硬拒次序、重复参数、逐来源类型、补录溯源可见）

- **拼板解析失败不再本地 fallback**（Q33 40/46）：`_jlc_panel_state` /
  `_jiepei_panel_state` 共用 `panelization.parse_panelization`；
  `{enabled: false, rows: 0}`、`designs: 2`、`is_panel: true`、
  `separation: v-cut` 等矛盾/畸形 dict 一律未知灰灯（旧版 fallback
  仍猜单片绿）；`{enabled: false}` 与 `rows: "1"` 可解析仍绿。
- **通用券未发货硬拒先于实付非法灰**：`shipped: false` + `paid: -1`
  （或 `eda_native: false` 等组合）券 finding 直接 🔴 未发货，不再
  被负金额等无关畸形遮住。
- **CLI 同参数重复传不同值拒绝**：`--quantity 6 --quantity 5`、
  `--prior-shipped false --prior-shipped true`、`--is-panel true
  --is-panel false`、`--prior-paid`/`--eda-native` 同理 → exit 2
  「重复传入且取值不同」；同值重复可接受。
- **逐来源严格类型验证后再比较**：MCP 布尔只收真 bool（0/1/null/
  "true"/"false" 均 `isError`）、`quantity` 只收 int（5.0/true/"5"
  拒）；TOML 布尔必须真布尔，别名 `shipped = 0` 与
  `prior_month_shipped = false` 两种顺序都 exit 2（旧版 0 后 false
  被 Python 相等性吞成假绿、反序才报错）。
- **补录溯源对外可见**：CLI/MCP 报告与 `--json` 新增
  `ORDER-CLAIMS` 🟢 finding 与 `provenance`（来源标注 CLI 参数或
  MCP check_board 参数），不再只藏内部 `_claim_provenance`。
- 新增 `tests/test_claims_hardening_v121.py` 5 例；全套 901 测试；
  MCP 1.21.0。

## v1.20（CG026：图片/PDF/非工程 ZIP 等二进制输入友好拒绝）

dot CG026：把 JPG/PNG/非工程 ZIP 传给 CLI 时旧版按 UTF-8 读 JSON
直接抛 `'utf-8' codec can't decode byte ...`（exit 2），用户看不出
是文件类型不对。v1.20 在 CLI 与 MCP `path` 读取前按文件头
（PNG/JPEG/GIF/BMP/WebP/TIFF/PDF/ZIP/GZIP/7z/RAR/ELF/PE/ICO）
识别二进制类型并给中文说明：

- 图片：「输入是 PNG 图片，不是板子参数 JSON 或嘉立创 EDA 工程
  （.epro/.eprj3/.epru/.epcb2/.esch2）；截图/照片不能自动提取
  参数，请把参数写成 JSON 或直接传工程文件」exit 2 / `isError`；
- 非工程 ZIP：「输入是 ZIP 压缩包……若是嘉立创 EDA 工程包请保留
  .epro 扩展名（或传解压后的工程目录），本工具不会解压普通压缩包」；
- PDF/通用二进制同样给中文说明，不再暴露 codec 异常；
- 文本 JSON（`{`/`[` 开头含 BOM）即使扩展名是 `.png` 也按内容优先
  不误拒；真实 `.epro` 工程解析路径、重复键拒绝保持不变。

新增 `tests/test_non_json_input_v120.py` 4 例；全套 896 测试；MCP 1.20.0。

## v1.19（真实工程/JSON 输入的订单补录声明：quantity / is_panel / 上月实付 / 发货 / eda_native）

dot 15:33 Q28 未关闭项：真实 `.epro`/`.eprj3` 路径输入不含数量、拼板、
上月实付/发货、原生声明等订单字段，旧版 CLI 只有 4 个下单参数、
`--order-config` 与 MCP 也拒这些键，真实工程只能停在灰灯。v1.19 新增
订单补录字段（优先级 CLI > `--order-config` > 输入文件；未提供不改
board、不新增灰灯）：

| 字段 | CLI | MCP | 校验 |
| --- | --- | --- | --- |
| `quantity` | `--quantity N` | `quantity`（顶层或 order_params） | 1–10000 整数 |
| `is_panel` | `--is-panel true\|false` | `is_panel` | 布尔 |
| `prior_month_paid_cny` | `--prior-paid CNY` | `prior_month_paid_cny` | 0–1e9 |
| `prior_month_shipped` | `--prior-shipped true\|false` | `prior_month_shipped` | 布尔 |
| `eda_native` | `--eda-native true\|false` | `eda_native` | 布尔 |

- 非法取值/冲突（MCP 顶层 vs order_params）exit 2 / `isError`；配置未知键
  仍拒；`--order-config` TOML 同键可写。
- 实测（真实工程目录 fixture）：`--mode pcb_only --surface-finish OSP
  --solder-mask green --layers 2 --board-thickness 1.6 --coupon osp` 补录
  前 `COUPON-OSP` ⚪，补 `--quantity 5 --is-panel false --eda-native true`
  后 🟢；非原生 + `--prior-paid 25 --prior-shipped true` → `COUPON-GENERAL`
  🟢，`--prior-shipped false` → 🔴。
- 新增 `tests/test_claim_fields_v119.py` 4 例；全套 892 测试；MCP 1.19.0。

## v1.18（券到期日严格只认 YYYY-MM-DD，拒绝 20271231 / ISO 周日期）

dot P2：Python 3.11+ `date.fromisoformat` 还接受基本格式 `20271231`
与 ISO 周日期 `2027-W52-5`，旧版 `apply_expiry` 把它们当合法到期日
判绿，而文档只允许 `YYYY-MM-DD`。v1.18 先校验 10 位 `YYYY-MM-DD`
形态：

- `20271231`、`2027-W52-5`、`2027W525`、带时间、斜杠、首尾空格
  → ⚪ 灰灯并提示 `YYYY-MM-DD`；
- 合法日期行为不变（未来绿、过期红、7 天内黄、13 月灰）；
- CLI `--coupon-expiry 20271231` exit 3、`2027-12-31` exit 0；
  MCP `coupon_expiry` 同判。

新增 `tests/test_date_format_v118.py` 3 例；全套 888 测试；MCP 1.18.0。

## v1.17（阻焊颜色不在免费范围时券种判定自身红，消除「券绿/总体红」分栏）

dot 15:33 Q31 残余：4 层红油 + 沉金券旧版 `COUPON-ENIG` 绿而
`PCB-BLK-2L` 红，总体红但券栏绿。官网 65083（页面更新 2026-11-17）：
免费打样「双面板支持杂色；单、四、六层板仅支持绿油」。v1.17 在
`_match_pcb_finish` 层数判定后检查已声明且可识别的 `solder_mask`：

- 单 / 四 / 六层非绿油（黑/红/蓝/紫/白/哑光黑等，含「红油」归一）
  → 券红 `voucher_void`，detail 写明层数与绿油要求；
- 2 层杂色仍绿；绿油各层仍绿；缺省或未知颜色不新增灰灯（仍由
  `PCB-BLK-2L` 提示）；4 层红油 + 通用券（沉金）同样红。

CLI：4 层红油沉金（area 10）`--coupon enig` exit 1，`COUPON-ENIG` 🔴。
新增 `tests/test_solder_mask_coupon_v117.py` 4 例；全套 885 测试；
MCP 1.17.0。

## v1.16（JSON 同名重复键拒绝：prior_month_shipped false→true 不再被后值吞）

dot 15:33：同一 JSON 文本里 `"prior_month_shipped": false` 后跟
`true` 时默认解析取后值导致假绿（与前日期重复键同类，P2）。
v1.16 在三入口统一加 `object_pairs_hook` 拒绝重复键（递归所有对象）：

- CLI 输入 JSON → exit 2，stderr 点名重复键；
- MCP stdio 请求行 → `-32700 Parse error` 点名重复键；
- MCP `path` 工具 → `isError` 点名重复键；
- 唯一键行为不变（`false` 仍红、`true` 绿）。

新增 `tests/test_dup_keys_v116.py` 4 例（含嵌套重复键与唯一键
对照）；全套 881 测试；MCP 1.16.0。

## v1.15（沉金券缺/空沉金面积声明判灰，不再与 10% 同样判券绿）

dot 15:30 残余：完全缺 `enig_area_ratio` 时旧版仍与 10% 同样判
「券适用」绿（CLI exit 0），不能证明官网 65083 的「沉金面积 ≤ 整板
20%」必需条件；不能只靠 `PCB-ENIG-FEE` 黄灯降格。v1.15：

- 缺 / `null` / 空串 `enig_area_ratio` → `COUPON-ENIG`（及通用券
  沉金）⚪ 灰灯，detail 点名 `enig_area_ratio`（0–100）与 20%；
- 0–20 → 券绿；>20 → 🔴；非法/越界/布尔 → ⚪（点名 `enig_area_ratio`）；
- 板级硬拒（尺寸/数量/层数/未发货设计门等）仍优先于面积灰。

CLI 实测：2 层沉金缺面积 `--coupon enig` exit 3，加
`"enig_area_ratio": 10` exit 0，21 exit 1。新增
`tests/test_enig_area_required_v115.py` 3 例，13 个既有测试夹具补
`enig_area_ratio: 10`；全套 877 测试；MCP 1.15.0。

## v1.14（dot 15:30/15:33 验收残余：硬拒优先级、拼板冲突、OSP 复检命令）

- 非原生 + 明确未发货（`prior_month_shipped: false`）即红，不再要求
  同时给实付金额；实付缺失/为负都不遮此红（未发货排除通用券，只剩
  须原生的 EDA 专用券）。
- 通用券（`general`）板级硬拒优先于实付非法灰：负付款 + 200mm/8 层
  时券 finding 直接红（旧版先报「实付为负参数非法」灰、靠总体红兜底）；
  板级合规时负付款仍灰。
- `PCB-ENIG-FEE` 的 `fix_detail` 改 OSP 复检命令补
  `--coupon osp`（只改工艺仍沿用 ENIG 券必红）。
- 拼板声明 `{enabled: false, rows: "2"}` 等 enabled 与行列矛盾/行列
  不可解析 → 灰（旧版字符串 "2" 未识别仍判单片绿）；`{enabled:false}`
  与 `rows:"1"` 仍绿。
- 新增 `tests/test_acceptance_v114.py` 4 例；全套 874 测试；MCP 1.14.0。

## v1.13（捷配券不再借用嘉立创盘中孔规则判红）

dot 14:46 反例：捷配 240 被嘉立创 `PCB-VIA-IN-PAD` 判红（2 层
`via_in_pad: true`）。该规则（含 `PCB-VIA-IN-PAD-CANDIDATE` /
`PCB-VIA-IN-PAD-FILL`）来自嘉立创 2026-12-16 / 2026-12-22 公告，
只适用于嘉立创板；捷配券没有对应规则。v1.13 把三个盘中孔规则 id
加入 `JLC_ONLY_RULE_IDS`，`filter_for_coupon` 对 `jiepei*` 券
一并丢弃；不带券的嘉立创检查与 `--coupon osp/enig/general` 仍照旧
保留盘中孔红灯。

实测：2 层 `via_in_pad: true` + 捷配 240 合规字段，`--coupon
jiepei240` 由 🔴 exit 1 变为 🟢 `COUPON-JIEPEI240` exit 0，
finding 里无 VIA-IN-PAD；MCP `free_possible=true`、`voucher_void_count=0`；
同一板不带券仍见 `PCB-VIA-IN-PAD` 红。新增
`tests/test_jiepei_via_rule_v113.py` 3 例；全套 870 测试；MCP 1.13.0。

## v1.12（沉金费用拆分：政策允许抵 0 → 券绿；实收待核单列，不再双计 surcharge）

dot 14:46 / 15:03 反例：沉金券 2/4/6 层样例同一沉金费出现两项
`surcharge`、`free_possible=false`，`fix_detail` 还把喷锡（HASL）
当券内工艺推荐（实际 HASL 拿 OSP 券 exit 1，Q6 喷锡付费）。

- 券种匹配 `COUPON-ENIG` / 通用券（沉金）按官网 65083 政策给
  🟢 适用（符合限定沉金券范围 2–4/6 层、面积 ≤20%、5 片等应
  抵扣至 0 元），`coupon_impact=none`；
- 沉金费只在 `PCB-ENIG-FEE` 单列：level 仍 🟡 黄灯，
  `voucher_impact`/`coupon_impact` 改 `unknown`（实收待结算页
  核实；记录口径 2 层 ¥30/4 层 ¥40/6 层 ¥50 未找到官网出处）→
  `cost_breakdown` 归 `unknown_items`、`surcharge_count=0`、
  `free_possible=null`（不判已确定收费，也不冒充 0 元）；
- `fix_detail` 只建议 OSP（免费券支持；喷锡按 Q6 不在免费券
  范围，明确写「不要选」），复检命令 `--surface-finish OSP`。

新增 `tests/test_enig_split_v112.py` 3 例；既有测试按新语义更新；
全套 867 测试；MCP 1.12.0。

## v1.11（通用券门槛补「订单已发货」证据：缺证灰、明确未发货红）

dot 14:46 反例：通用券上月实付 ≥¥20 但无发货证据仍判绿。官网
[《PCB免费打样规则及领券使用教程》](https://www.jlc.com/portal/server_guide_65083.html)
（页面更新 2026-11-17）：上月 PCB 实付订单金额 ≥20 元，**且订单
已发货** → 本月可领通用券或 EDA 专用券；未达 20 元 → 只能领 EDA
专用券。v1.11 新增板子 JSON/MCP 字段 `prior_month_shipped`
（`true`/`false`）：

- 通用券（`general`）与 OSP/沉金券的通用券分支都要求
  `prior_month_paid_cny ≥ 20` 且 `prior_month_shipped: true`；
- 缺 `prior_month_shipped` → 灰灯（`prior_month_shipped` 字段名
  入 detail）；明确 `false` → 红「上月 PCB 实付订单未发货，本月还
  不能领通用券」；非布尔值 → 灰「参数非法」；
- `eda_native: true` 仍可走 EDA 专用券，不受发货状态影响；非原生
  + 未发货 → 红（只能领 EDA 专用券，须原生）；
- 板级红（尺寸/数量/层数/沉金面积）仍优先于发货灰灯。

新增 `tests/test_shipped_gate_v111.py` 6 例；更新既有夹具补
`prior_month_shipped: true`；全套 864 测试；MCP 1.11.0。

## v1.10（数量已不符合免费券要求时，其他缺项不再遮住红灯）

例如，板子 JSON 声明了 `"quantity": 6`，但没填层数。旧版只提示补齐层数。
现在选 `osp`、`enig` 或 `general` 时，券种匹配会直接指出数量不符，
CLI 退出码为 1，MCP 返回 `red`，`free_possible` 为 `false`。

[嘉立创免费打样范围和 Q5](https://www.jlc.com/portal/server_guide_65083.html)
及[六层券规则](https://www.jlc.com/portal/server_guide_37576.html)要求 5 片。
只有明确的正整数数量才能据此判红。`quantity` 与 `pieces` 冲突、数量缺失
或格式非法时，数量仍待确认。填了 5 片也要继续检查其余条件。
普通样板限量仅作提示，现行上限待核对，不影响免费券的判定。

新增 `tests/test_quantity_priority_v110.py` 6 例，全套 858 测试，MCP 1.10.0。

## v1.09（缺数量或出货方式时，免费券适用性待确认）

检查 `osp`、`enig` 或 `general` 时，请在板子 JSON 或 MCP 的 `board`
里写明实际数量和是否拼板。例如，计划做 5 片、单片出货时，填写
`"quantity": 5, "is_panel": false`。数量也认 `pieces`，拼板也认
`panelization` 或 `panel`。工程里提取的候选值不能代替下单声明。

按[嘉立创免费打样范围和 Q5](https://www.jlc.com/portal/server_guide_65083.html)，
数量和出货方式都影响用券。缺任一声明时，券种匹配显示 ⚪ 待确认。
其余条件均通过的 OSP 订单会返回退出码 3，`free_possible` 为 `null`。
已明确是 6 片或选择拼板时，即使另一项缺失，仍判 🔴 券不可用。

新增 `tests/test_order_declarations_v109.py` 6 例，全套 852 测试，MCP 1.09.0。

## v1.08（CG022 券到期日冲突判灰）

当 JSON 的 `expiry_date` 和 `coupon_expiry_date` 都写着同一天时，
旧版会漏掉 CLI `--coupon-expiry` 或 MCP `coupon_expiry` 传入的不同日期。
现在只要日期有冲突，券就标为 ⚪ 待核对。请按券面统一日期后复检。
若其余条件均通过，CLI 返回 3，`free_possible` 为 `null`。
已知废券原因仍保留 🔴，日期一致且已过期也仍是 🔴。

重复传入的 CLI 到期日会逐个核对。外部显式空值或非法值也会触发核对。
新增 `tests/test_expiry_sources_v108.py` 6 例，全套 846 测试，MCP 1.08.0。

## v1.04（MCP 真客户端端到端闭环：Codex CLI 模型自动调 check_board）

此前 v0.90 记录「Codex CLI 0.166 `codex mcp add` 后模型侧未拿到
MCP 工具」的根因已定位并复现：无头 `codex exec` 的 `approval: never`
会以「MCP tool call requires approval, but approval policy is
never」自动拒绝 MCP 调用。在 `~/.codex/config.toml` 的
`[mcp_servers.couponguard]` 下加一行
`default_tools_approval_mode = "approve"` 后，2026-12-31 实测
Codex CLI 0.166.0（gpt-6.3-astra）`codex exec` 自行发起
`mcp: couponguard/check_board started → completed`，返回「🔴 免费券
大概率失效 / 必须改版或付费；SMT-BGA-04 level=red；
bill.admission=standard」，rc=0、19.9 s、26,693 tokens，未用 shell
读文件。同轮用官方 MCP Inspector 2.21.0 复验 `tools/list`（3 工具）
与 `tools/call check_board`（`path=examples/bga-trap.json`、
`coupon=enig`、`bill=true`，返回 coupon_type/bill/cost_breakdown）。
证据、命令与失败原文写入 `docs/MCP_EVIDENCE.md`，FAQ「MCP 接入」
过时表述（「尚未与真实 MCP 客户端完成联调」）同步更正。真实
`.epro` 经 MCP 调用仍待 dot；本轮 MCP 代码无改动，新增 `tests/test_mcp_evidence_v104.py` 3 例，全套 822 测试，MCP 1.04.0。

## v1.07.1（沉金工艺费文案收尾：账单行与指南同步「待结算页核实」）

v1.07 后仍有余留断言式表述：账单行「沉金工艺费（券不覆盖）」、
README 图例「已知自付项（如沉金工艺费）」与案例表「🟡 沉金费自付」、
PROJECT_PAGE「沉金券不覆盖沉金工艺费」、AGENT_GUIDE 黄灯行、
TUTORIAL「加钱项：券还在但要自付」、FINAL_CHECKLIST 预算两行。
v1.07.1 统一为「记录口径：券不覆盖，待结算页核实（官网称免费
沉金，以结算页是否 0 元为准）」；账单行 item 改「沉金工艺费
（记录口径：券不覆盖，待结算页核实）」。新增
`test_enig_fee_provenance_v107.py::test_billing_and_guides_consistent_v1071`，
全套 840 测试；MCP 1.07.1。

## v1.07（沉金工艺费出处诚实化：记录金额保留黄灯提示，文案改为「待结算页核实」）

自主复核：官网《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17）免费范围表列沉金（沉金券，沉金面积 ≤20%）、领券三步
「选中后订单金额应被抵扣至 0 元」、Q7 沉金免费额外条件只列面积/
单面板/每月 1 次/交期；领券页（2026-11-28）「沉金工艺限制」只列
面积 20%；2024-03-05 通知「2-6 层全面支持免费沉金打样」；2026-12-16
通知「6 层板沉金+盘中孔免费打样」——页面均未出现 2 层 ¥30/4 层 ¥40/
6 层 ¥50 工艺费（`jlc.com/coupons` 现页无「工艺费/沉金费/元/加收」
字样，2026-05-16 页 30 元是 2u" 沉金每平方米批量价）。旧版把该
记录写成「官网核对」，属出处夸大。v1.07 保留黄灯与记录金额
（不冒进改绿，待真机结算页确认是否 0 元），但 `rules.toml`
`PCB-ENIG-FEE` source/message、`coupons` 沉金 yellow 文案与
catalog、`cost_breakdown` 建议、README/FAQ/GLOSSARY/
COUPON_CALENDAR/PROJECT_PAGE/HANDBOOK/THRESHOLD 全部改为「2026-12-29
下单页记录口径，未找到官网页面出处；官网称免费沉金，以结算页
是否 0 元为准」。新增 `tests/test_enig_fee_provenance_v107.py` 3 例，
全套 839 测试；MCP 1.07.0。

## v1.06（OSP/沉金券设计来源判定：通用券不限软件 / EDA 专用券须原生，任一满足即通过）

官方《PCB免费打样规则及领券使用教程》（2026-11-17）：「上月 PCB 实付
≥20 元且订单已发货 → 可领通用券或 EDA 专用券；未达 20 元 → 只能领
EDA 专用券」「EDA 专用券须 PCB 完全使用嘉立创 EDA 原生设计（通用券
不限制设计软件）」。旧版 `_match_pcb_finish` 对 osp/enig 一律要求
`eda_native=true`，产生两类错误：① 假红——非原生工程（KiCad/Altium）
+ 上月实付 ≥¥20 本可用通用券，却被判「此券不适用」；② 假灰——上月
实付 ≥¥20 时原生与否无关，却仍因缺 `eda_native` 报灰。v1.06 改为
设计来源网关（置于尺寸/层数/数量/沉金面积等板级红灯之后，灰灯不遮蔽
红灯）：`eda_native=true` 通过；`prior_month_paid_cny≥20` 通过（通用券，
文案标「不限设计软件（通用券：上月实付 ≥¥20）」）；非原生且上月
<¥20 红「未达通用券门槛 ¥20，只能领 EDA 专用券（须原生）」；缺
`eda_native`/上月实付按情形灰灯。catalog osp/enig 条件、README/FAQ
券种表同步；新增 `tests/test_eda_general_v106.py` 7 例，全套 836
测试；MCP 1.06.0。

## v1.05（通用券官网口径修正：不限软件的 OSP/沉金免费券，不再只查上月消费判绿）

复核发现：官方 2026-11-17《PCB免费打样规则及领券使用教程》与
2026-11-28 领券页写「通用券 = 不限设计软件的免费打样券：OSP 通用券
1–6 层、沉金通用券 2–4 层与 6 层，与 EDA 专用券相对；上月 PCB 实付
≥¥20 且订单已发货可领通用券，未达 ¥20 只能领 EDA 专用券」，并无
「满 ¥20/¥50 档抵扣券」口径。旧版 `coupons` general 分支沿用
v0.28 记录，只查 `prior_month_paid_cny` 即判绿，不查板级免费条件：
200mm 大板、8 层、20 片、非 5 片、阻抗/拼板/盘中孔声明都判绿（假绿）。
v1.05 起 `_match_general` 按表面处理分派到 OSP/沉金券同一判定
（`native_required=False`，通用券不限设计软件；eda_native=false 不
阻挡，而 OSP/沉金券仍要求原生），沉金通用券同样查沉金面积 ≤20%
与工艺费黄灯；上月实付 <¥20 红「只能领 EDA 专用券」，缺上月实付
时板级已红仍红、否则灰。catalog 条目、README/FAQ/GLOSSARY 表格同步。
新增 `tests/test_general_v105.py` 6 例（含 200mm/8 层/非 5 片假绿
回归、沉金通用券 2/4/6 层黄灯、缺实付分级），全套 829 测试；
MCP 1.05.0。

## v1.04.1（install.ps1 在 Windows PowerShell 5.1 实测与修复）

本机 Windows 11 + Windows PowerShell 5.1.22621 实测 install.ps1：
`powershell -ExecutionPolicy Bypass -File install.ps1` 因脚本为无 BOM
UTF-8，5.1 按 ANSI 解析中文，报 `Missing closing '}' in statement
block`（行 82/67/65/93/105，UTF-8 中文字符串被拆坏），这是
「install.ps1 未在 Windows 实测」遗留的真实缺陷。修复：install.ps1
加 UTF-8 BOM（内容不改），5.1 解析正常；随后 `-File install.ps1`
实测走通下载 → sha256 校验 → `--demo` 四色灯自检 → 生成
`couponguard.cmd` → 用户 PATH 写入 → 启动脚本 `--version`
（1.04.0），`irm ... | iex` 路径同日实测通过。测试用临时
`COUPONGUARD_HOME` 并在结束后精确还原用户 PATH、删除临时目录。
新增 `tests/test_install_v063.py::test_install_ps1_has_utf8_bom`
（823 测试，防无 BOM 回退）；FAQ 安装节补一键安装命令与实测说明；
版本 1.04.1。

## v1.03（免费券数量须恰为 5 片：非 5 片判红废券级）

官方页面两处交叉（2026-12-31 核对）：《PCB免费打样规则及领券使用
教程》免费范围表「数量 / 出货：5 片，单片出货（不拼板）」与
Q5「按以下顺序排查：尺寸是否超 10×10cm；**数量是否为 5**；是否
选择拼板；…任一项超出，**券即不可用**」，以及 6 层板免费规则
「板厚 1.6mm、数量 5 片」；《6层板优惠券使用规则》
（server_guide_37576）「1.6 板厚、数量 5 片、绿油、单片出货」。
旧版 `coupons._match_pcb_finish` 对 6–10 片只判 🟡「超出部分大概率
自付」，与 Q5「券即不可用」不符。现 `quantity != 5`（多于或少于
5 片）一律 🔴 `voucher_void`「N 片 ≠ 官网免费数量 5 片，券不可用
（官网 Q5…）」；样板限量（2 层 ≤20 片、4-6 层 ≤10 片）仍先判红。
FAQ「待核对」段同步更正（嘉立创 OSP/沉金/通用/SMT 与捷配三档已
核对）。新增 tests/test_qty_5_v103.py 5 例，全套 819 测试；MCP 1.03.0。

## v1.02（盘中孔按层数分档：6 层及以上标配免费、双面/四层收费）

官方通知两处（2026-12-31 全文核对）：
[《PCB免费打样规则变更通知 | 相关限制取消》](https://www.jlc.com/portal/factoryVisitDetails/65741)
（2026-12-16）「行业内仅有嘉立创提供免费沉金打样，同时也是唯一
提供 6 层板沉金+盘中孔免费打样服务的平台」「嘉立创在 6 层及
以上的所有板子中全部采用盘中孔制作」，同时**取消 1-4 层沉金券
题库考试与 6 层板强制晒图**；
[《关于暂停“双面/四层板树脂塞孔+电镀盖帽盘中孔”接单服务的通知》](https://www.jlc.com/portal/factoryVisitDetails/62081)
（2026-12-22）称双面、四层板树脂塞孔+电镀盖帽盘中孔为**收费
服务项**并暂停接单。旧 `PCB-VIA-IN-PAD` 逢盘中孔一律红——6 层
免费券（沉金+盘中孔标配）真机必假红。现按层数分档：

- 6 层及以上：绿，盘中孔（树脂塞孔+电镀盖帽）为出厂标配且免费
  （2026-05-16 页亦载 6 层板「含沉金+盘中孔工艺」「盘中孔免费」），
  不附填孔灰/黄灯；
- 双面/四层：红 `voucher_void`「盘中孔属收费服务项（2026-12-22
  通知暂停接单）」，填孔状态灰/黄灯照旧；
- 单层、3/5 层、>32、层数缺失/非法：灰灯待确认，不判红不假绿。

声明路径（`via_in_pad: true`）、几何判定（`pads`/`vias`，
调用方传板子层数）与 `osp`/`enig` 券匹配三处同口径；券匹配新增
`parse_via_in_pad` 声明门（双面/四层红、6 层不阻挡、其它灰）。
规则 12 条中 11 条已核对，剩余 `PCB-ENIG-FEE` 工艺费金额。新增
7 测试，全套 814 测试；MCP 1.02.0。

## v1.01（经济型 SMT 三条规则官网核对：BGA 阈值 0.4→0.5）

嘉立创《SMT贴片：可贴工艺/数量/交期/收费介绍》
（<https://www.jlc.com/portal/t6i4025.html>，2026-12-31 全文核对）
原文「局限:不支持潮敏、中低温、沉板与夹板式结构，片式元件＜0402、
IC pin间距＜0.4mm、BGA球径间距＜0.5mm等精密器件。」旧
`SMT-BGA-04` 用 ≤0.4（0.4 红、0.41 放行），与官网「＜0.5mm」不符：
0.45mm 球距曾假绿；现改 `< 0.5`（恰 0.5 支持，浮点 EPS 同
口径）；`SMT-PIN-04`（<0.4）与 `SMT-PKG-MICRO`（<0402）阈值
一致，三条均回填 verified/verified_date/source_url/source_quote。
券种 `smt` 独立自查阈值改为从 rules.toml 现读同源（此前另写
死 0.4，与规则分叉）。账单准入、改板建议、FAQ/GLOSSARY/
HANDBOOK/THRESHOLD_TRACEABILITY/PROJECT_PAGE 同步；规则 12 条
（10 条已核对，剩余 PCB-ENIG-FEE 工艺费金额与 PCB-VIA-IN-PAD），
新增 6 测试，全套 807 测试，MCP 1.01.0。

## v1.00（沉金面积 ≤20% 与单面板沉金：PCB-ENIG-AREA）

官网核对（页面更新 2026-11-17，2026-12-31 在线）：「表面处理
沉金（沉金券，沉金面积 ≤ 整板 20%）」；Q7「沉金面积不得超过
整板面积的 20%，超出则不享受免费；单面板不支持沉金免费；
每月限免 1 次」。新增规则 `PCB-ENIG-AREA`（verified，阈值
20.0%）：沉金板声明 `enig_area_ratio`（0–100 或 `"15%"`）——
≤20% 绿、>20% 废券级红、非法越界灰；单面板沉金（含 ENIG/
沉金/化金）直接红；非沉金板与未声明面积不新增发现（沉金
工艺费 `PCB-ENIG-FEE` 仍黄灯）。沉金券匹配同步（面积超 20%
红、非法灰、未声明仍走工艺费黄灯）；`parse_enig_area_ratio`
共用；账单/改板建议/known_conditions 同步；捷配券不套用。
规则 12 条（7 条已核对），新增 7 测试，全套 801 测试，MCP 1.00.0。

## v0.99（阻抗不支持：PCB-IMPEDANCE + 券匹配）

官网核对（页面更新 2026-11-17，2026-12-31 在线）：「阻抗：
不支持」；Q5 排查顺序「6 层是否勾了阻抗」——任一项超出券即
不可用；6 层工艺条件「不需要阻抗」。阻抗是下单选项不在工程
文件里，只认 JSON/MCP 显式声明 `impedance`：true（含 yes/1/
需要/是）→ 废券级红、false（含 no/0/不需要/否）→ 绿、无法
识别 → 灰；未声明不新增灰灯（声明式口径同 `via_in_pad`，不
破坏既有基座与退出码）。券种匹配（OSP/沉金）同步：声明需要
阻抗红、非法灰；`parse_impedance` 共用。账单红灯并入「PCB
打样（免费券失效）」，改板建议新增映射，捷配券不套用。规则
11 条（6 条已核对），新增 7 测试，全套 794 测试，MCP 0.99.0。

## v0.98（券种匹配补「单片出货（不拼板）」与「长宽 ≥1cm」）

官网核对（页面更新 2026-11-17，2026-12-31 在线）：「数量 /
出货 5 片，单片出货（不拼板）」、Q5 排查顺序含「数量是否为
5；是否选择拼板」，任一项超出券即不可用；「长或宽小于 1cm
的板不在免费范围」。旧版 OSP/沉金券匹配只查尺寸上限与层数/
表面处理/片数，声明拼板（如 `"panelization": true` 或
`"2x3"`）与 5×5mm 小板在券匹配层仍判绿，与 check() 规则
红灯矛盾。现：声明拼板废券级红（复用 panelization.py 口径，
`{enabled:false}` 为单片）、声明非法/多处冲突灰、未声明
不要求；长或宽 <10mm 废券级红；券种目录 known_conditions
同步；数量 >5 仍为黄灯「超出部分自付」（官网 Q5「数量是否
为 5」与样板限量 2 层 ≤20 片/4-6 层 ≤10 片并存，语义待 dot
结合下单页确认后再定，不擅改）。新增 6 测试，全套 787 测试，
MCP 0.98.0。

## v0.97（免费打样适用范围补齐：尺寸下限与层数上限）

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：「尺寸：长宽均 ≤10cm
（长或宽小于 1cm 的板不在免费范围）」「层数：1–6 层（FR-4）」。
旧版只查板框上限，长或宽 <10mm 的小板判绿；7 层以上无规则
（仅 `--coupon osp` 券匹配判红）。新增 `BRD-SIZE-MIN`
（<10mm 废券级红、恰 10mm 绿、宽高缺失/非法交由
BRD-SIZE-ERR 灰灯）与 `PCB-LAYERS-6`（1–6 层绿、>6 层红、
层数缺失/非法不重复报）；`BRD-SIZE-100` 与两条新规则均回填
verified/source_url/source_quote。账单把红灯并入「PCB 打样
（免费券失效）」，改板建议新增映射；捷配券不套用。规则 10 条
（5 条已核对），benchmark 重算（TP=34/FN=2、Recall 0.944 不变），
新增 6 测试，全套 779 测试，MCP 0.97.0。
v0.97.1：README.en/FAQ（旧测试数 195→781、已核对/待核对口径）/
VIDEO_ASSETS/COMPETITOR_DIFF/RULE_VERIFICATION_HANDBOOK 措辞同步；
补 2 条回归测试（新规则重复条目冲突降灰、非整数/容器型层数
不判绿），全套 781 测试。

## v0.96（阻焊颜色规则按官网核对重写：单/四/六层仅绿油）

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：「阻焊颜色：双面板支持
杂色；单、四、六层板仅支持绿油」，Q5 明确阻焊不是绿油券即
不可用。旧 PCB-BLK-2L 只挡「黑色阻焊 >2 层」黄灯且提示
「要付费」，4/6 层红/蓝/白/紫等与单层非绿曾判绿（假绿）。
现：2 层任意已知颜色绿；绿油 1–6 层绿；1/4/6 层非绿废券级
红（voucher_void）；层数 3/5 或 >6、颜色未知/缺失/非法灰；
规则回填 verified/verified_date/source_url/source_quote
（version 2、effective_from 2026-12-31）。账单同步：
PCB-BLK-2L / PCB-THICK-FREE 红灯进「PCB 打样（免费券失效）」，
参数级改板建议更新；benchmark 变异算子与合成结果重算
（TP=34/FN=2/Recall 0.944 不变，正样本 Finding 15→16/板，
含 v0.95 新增板厚绿项）。新增 8 测试，全套 773 测试，
MCP 0.96.0。

## v0.95（板厚统一校验 + 免费打样板厚范围：CG023 残留）

dot v0.85 CG023 遗留：原始 JSON/MCP board 的
`board_thickness_mm` 为 −1、0、False、banana、[]、20.1 或
0.0001 时 ORDER-PARAMS 照判绿、免费判定 true、CLI 退出码 0。
现输入文件字段与 CLI/TOML/MCP 同口径校验（合理界
0.05–10.0mm，与 `board_thickness` 候选同一口径），非法值
ORDER-PARAMS 灰灯（退出码 3、`free_possible` 待确认），
不采用也不猜默认。按嘉立创《PCB免费打样规则及领券使用教程》
（页面更新 2026-11-17，2026-12-31 在线核对）新增规则
`PCB-THICK-FREE`：免费打样板厚 0.8–1.6mm，4 层和 6 层只能
是 1.6mm——2 层 0.8–1.6mm 绿、界外红；4/6 层 1.6mm 绿、
1.2mm 等红（废券级）；层数不在 1–6 或未知灰；捷配券不套用
（嘉立创专属规则）。规则 8 条，新增规则已回填
`verified/verified_date/source_url/source_quote`，新增 10 测试，
全套 765 测试，MCP 0.95.0。

## v0.94（MCP 协议规范逐项核对修复）

对照 MCP 官方规范 2025-06-18（基础协议/生命周期/stdio/Tools）
与 JSON-RPC 2.0 逐项核对 23 项，修复两处违规：无 `id` 的
消息（`ping` / `tools/list` / `initialize` / `tools/call`）
曾被当请求回 `{"id": null, ...}`——规范要求通知不得回包，
现一律按通知处理、不回包；`id` 为 null / bool / 小数 / 容器
时曾被照常执行并回显，现回 `-32600` 且响应 `id` 为 null
（合法字符串/整数 id 不变）。核对表与说明见
[docs/MCP_PROTOCOL_CHECK.md](docs/MCP_PROTOCOL_CHECK.md)，
新增 3 测试，全套 755 测试，MCP 0.94.0。

## v0.93（对抗硬化第十五轮：候选模块文本字符总量预算）

字段预算只计个数时，10000 条 × 10000 字符值（每个值都在
`_MAX_TEXT` 内）仍被允许：规范化/正则实测 panelization
18.68 s、surface_finish 7.42 s、solder_mask 7.37 s、quantity
5.88 s、board_thickness 5.82 s。现五候选模块把字符串字符
总数（含嵌套与 dict 键）计入预算 `_MAX_TOTAL_TEXT=2000000`，
超限快速灰灯（沿用 `too_many_*_fields` 原因）；正常万级
小 ATTR 记录候选不变。新增 5 测试，全套 752 测试，
MCP 0.93.0。

## v0.92（对抗硬化第十四轮：候选模块 ATTR 超长数组预算）

阻焊颜色 / 表面处理 / 板厚候选的字段总预算曾只计 dict
记录：list/tuple 记录不计入，且对 ATTR 数组整数组复制、
无长度上限——10000 条 × 100 万元素 ATTR 数组实测各约
30 秒并仍给候选。现超长 ATTR（>1000）直接判畸形灰灯，
list/tuple 记录计入总预算，超限快速灰灯不给残缺候选；
正常小 ATTR 记录候选不变。新增 3 测试（合成样本），
全套 747 测试，MCP 0.92.0。

## v0.91（MCP 服务端 Windows 非 UTF-8 控制台崩溃修复）

真实客户端联调（Antigravity CLI 经 stdio 接入）发现：
默认 cp936 控制台下 `check_board` 响应含 emoji（🔴）时
`stdout.write` 抛 `UnicodeEncodeError`，MCP 服务端崩溃，
客户端等 3 分钟超时；中文入参也按 cp936 解码错位。
现 stdout 直接写 UTF-8 字节（`stdout.buffer`），启动时把
stdio 统一切到 UTF-8；中文券种入参、emoji 报告在
`PYTHONIOENCODING=gbk` 下均正常。新增 2 测试，全套 744
测试，MCP 0.91.0。

## v0.90（对抗硬化第十三轮：拼板候选嵌套字段预算）

专打 v0.89 新增拼板候选 `panelization.py` 的字段预算
与性能大输入，只修真实复现：记录字段总预算曾只计
`len(entry)` 顶层键，record 的嵌套 dict 值（如
`panelization: {990 键}`）与嵌套 list 值不计入预算，
10000 条 × 千键记录可绕过 200000 总预算逐键扫描
十余秒，带合法行列的嵌套 dict 甚至仍给候选；现嵌套
字段一并计入总预算（迭代计数、数到超限即停），
超限快速灰灯 `too_many_panelization_fields` 不给残缺
候选。万级正常记录候选与小块嵌套 dict
（rows/cols/designs）不变。新增 3 测试（合成样本），
全套 742 测试，MCP 0.90.0。

## v0.89（拼板候选防御）

属性/订单记录新增拼板**候选**层
（`panelization.py` `candidate_from_geometry`）：只有显式
声明 `source_complete=True`、至少一条记录明确自认
拼板（属性键 `panelization`/`is_panel`/拼板/是否拼板、
`panel_rows`/拼板行数、款数、记录名含
panelization/拼板、ATTR 数组 key/value）并给出可
识别状态、且全部来源一致才给候选（是否拼板/行列/
款数）；`2x3`/`2行3列`/`3款` 全角归一，单维为 1、
另一维未知时是否拼板不明恒灰灯不冒充单板。完整性
不明、无明确拼板来源（通用 `rows`/`cols`/`designs`
不冒充）、未知/否定式/荒谬行列（0/负数/小数/区间/
约数/超大整数）、多来源冲突、模板/禁用/隐藏等矛盾
标记一律 `unknown` 灰灯不给状态、不挑子集。候选恒
`candidate_only=True`、`feeds_coupon=False`，**永不直接
喂券判定**（不产生红灯/废券结论，捷配不支持拼版等
券判定只按声明 `panelization`）：与声明冲突报黄灯
提示核对、一致不另报、无声明报灰灯；伪造候选自洽
复核不过灰灯，双来源（预计算+来源现算）不一致灰灯，
`panelization`/`panel`/`is_panel` 多处声明冲突不藏。
JSON 板参可带 `panelization_geometry` 或预计算
`panelization_candidate`；解析器 IR 附候选旁证但不进
判定输入。拼板属性键未逐字段定版，**待 dot 真机
样本**，不宣称真实拼板检出率。新增 12 测试
（合成样本），全套 739 测试，MCP 0.89.0。

## v0.88（对抗硬化第十二轮：下单数量 + 别名冲突）

换一批边界专打 v0.87 下单数量候选、组合检查组+券
与性能大输入，只修真实复现：explicit
`order_quantity` 键旁身份自带 removed/deleted/
cancelled/template/已取消等状态矛盾，或自认元件/
BOM/库存/丝印/阻焊，曾照常给候选冒充下单数量，
现身份矛盾一律灰灯（正常身份不误伤，顶层 name/type
同纪律）；`quantity=5` 与 `pieces=100` 并存曾静默取
先到者判 OSP 券绿（100 片本超样板限量），
`quantity="abc"/None` 与 `pieces=5` 并存曾把畸形
声明藏住照样绿，现 quantity/pieces 别名只要在场就
须一致合法、冲突/畸形灰灯，捷配金额/已用张数与
元器件券金额别名同纪律，候选比对的双声明同口径；
超长 ATTR 数组曾整表拷贝且不计字段预算，现超上限
灰灯不扫描、数组记录计入总预算，万级正常记录候选
不变。组合检查组+券合法组合仍可用、形态畸形明确
isError。README 测试数同步实际总数 727。新增 8
测试（合成样本），全套 727 测试，MCP 0.88.0。

## v0.87（下单数量候选防御）

属性/订单记录新增下单数量**候选**层
（`quantity.py` `candidate_from_geometry`）：只有显式
声明 `source_complete=True`、至少一条记录明确自认
下单数量（属性键 `order_quantity`/下单数量/片数、
记录名含 order quantity/下单数量、ATTR 数组
key/value）并给出可识别正整数、且全部来源一致才给
候选；`5`/`5片`/`5 pcs` 全角归一。完整性不明、无
明确下单数量来源（元件/库存等通用 `quantity`/`count`
不冒充）、数值未知/否定式/荒谬（0/负数/小数/区间/
约数/超大整数）、多来源冲突、模板/禁用/隐藏等矛盾
标记一律 `unknown` 灰灯不给数值、不挑子集。候选恒
`candidate_only=True`、`feeds_coupon=False`，**永不直接
喂券判定**（不产生红灯/废券结论，券只按声明
`quantity`）：与声明冲突报黄灯提示核对、一致不另报、
无声明报灰灯；伪造候选自洽复核不过灰灯，双来源
（预计算+来源现算）不一致灰灯。JSON 板参可带
`quantity_geometry` 或预计算 `quantity_candidate`；
解析器 IR 附候选旁证但不进判定输入。下单数量属性键
未逐字段定版，**待 dot 真机样本**，不宣称真实下单
数量检出率。新增 12 测试（合成样本），全套 719
测试，MCP 0.87.0。

## v0.86（对抗硬化第十一轮：板厚候选 + 组合入口）

换一批边界专打 v0.85 板厚候选、组合检查组+券与
性能大输入，只修真实复现：待定/未知类否定身份
（板厚待定/未知/未确认/缺失、BoardThicknessUnknown/
Pending/TBD/Missing 等含板厚子串）曾冒充板厚给候选，
现身份否定一律灰灯（正常板厚身份不误伤）；矛盾语义
键变体（has_board_thickness/board_thickness_exists
=False、board_thickness_removed/no_board_thickness/
thickness_unknown=True，顶层同类标记）曾照常给候选，
现灰灯，非矛盾方向不误伤；否定式板厚记录/ATTR 否定
键与有效记录并存曾被静默忽略只报有效一侧藏冲突，
现灰灯（无关单层铜厚记录不误伤）；层叠中已删除/
模板层参与求和曾冒充成品板厚，现灰灯（介质芯层
`is_copper=False` 是正常层叠不误伤）。组合检查组+券
合法组合仍可用、形态畸形（checks 嵌套条目、coupon
非字符串/未知券）明确 isError 不静默忽略；嵌套层叠
字段计入总预算（200 条×1600 层曾绕过预算逐层扫描
约 3.5s 给候选，现超预算灰灯返回）、万级正常记录
候选不变。README 测试数同步实际总数 707。新增 8
测试（合成样本），全套 707 测试，MCP 0.86.0。

## v0.85（板厚候选防御）

层叠/属性记录新增板厚**候选**层
（`board_thickness.py` `candidate_from_geometry`）：只有
显式声明 `source_complete=True`、至少一条记录明确
自认板厚（属性键 `board_thickness`/板厚、记录名含
board thickness/板厚/层叠、ATTR 数组 key/value，或层叠
`layers` 逐层厚度求和）并给出可识别数值、且全部来源
归一后一致才给候选；单位只认 mm/毫米与 mil/密耳
（1 mil = 0.0254mm，全角归一），无单位裸数值只在键名
自带 `_mm`/`_mil` 或同记录 `unit` 明确时才认，单位
冲突不猜。完整性不明、无明确板厚来源（铜层等单层
`thickness` 不冒充成品板厚）、数值未知/否定式/荒谬
（界外、超大整数、NaN/inf、区间写法）、多来源冲突、
模板/禁用/隐藏等矛盾标记一律 `unknown` 灰灯不给数值、
不挑子集（层叠任一层缺厚度整叠灰灯）。候选恒
`candidate_only=True`、`feeds_coupon=False`，**永不直接
喂券判定**（不产生红灯/废券结论，券只按声明
`board_thickness_mm`）：与声明冲突报黄灯提示核对、
一致（含 62mil 与标称 1.6mm 名义差容差）不另报、
无声明报灰灯；伪造候选自洽复核不过灰灯，双来源
（预计算+来源现算）不一致灰灯。JSON 板参可带
`board_thickness_geometry` 或预计算
`board_thickness_candidate`；解析器 IR 附候选旁证但
不进判定输入。板厚/层叠属性键未逐字段定版，**待 dot
真机样本**，不宣称真实板厚检出率。新增 12 测试
（合成样本），全套 699 测试，MCP 0.85.0。

## v0.84（对抗硬化第十轮：表面处理候选 + 组合入口）

换一批边界专打 v0.83 表面处理候选、组合检查组+券与
性能大输入，只修真实复现：否定式身份变体（没有表面
处理/表面处理不存在/SurfaceFinishNone/Free/Off、
AntiSurfaceFinish 等含表面处理子串）曾冒充表面处理
给候选，现身份否定一律灰灯（无铅是处理选项不误伤）；
矛盾语义键变体（has_surface_finish/finish_exists=False、
finish_disabled/no_surface_finish/deprecated/inactive
=True，顶层 deprecated/cancelled/void 等）曾照常给
候选，现灰灯，非矛盾方向不误伤；身份同时自认丝印/
阻焊与表面处理、带明确 `surface_finish` 键曾绕过
矛盾检查，现灰灯（仅丝印名挂表面处理属性不误伤）；
明确处理旁无 key 归属的 `value` 已知异值曾被静默
忽略藏冲突，现冲突灰灯（value 带 key=color 归属
不算表面处理证据）。组合检查组+券合法组合仍可用、
形态畸形（checks 非数组、coupon 非字符串/未知券）
明确 isError 不静默忽略；字段总预算超限灰灯快速
返回、万级正常记录候选不变。新增 8 测试（合成
样本），全套 687 测试，MCP 0.84.0。

## v0.83（表面处理候选防御 + README 自查修正）

属性/层记录新增表面处理**候选**层
（`surface_finish.py` `candidate_from_geometry`）：只有
显式声明 `source_complete=True`、至少一条记录明确
自认表面处理（属性键 `surface_finish`/表面处理、记录名
含 surface finish/表面处理、ATTR 数组 key/value）并给出
可识别处理、且全部来源归一后一致才给候选；沉金/ENIG/
化金归一为 `enig`、OSP/抗氧化归一为 `osp`，有铅喷锡、
无铅喷锡与泛称喷锡/HASL 归一为不同规范处理（不同下单
选项，不合并，来源不一致即冲突），镀金（电金）与沉金
也不合并。完整性不明、无明确表面处理来源（通用
`finish` 挂在非表面处理记录上不冒充）、处理未知/否定式
（not ENIG/非沉金）/复合写法、多来源冲突、模板/禁用/
隐藏等矛盾标记一律 `unknown` 灰灯不给处理、不挑子集。
候选恒 `candidate_only=True`、`feeds_coupon=False`，
**永不直接喂券判定**（不产生红灯/废券结论，沉金费与
OSP/沉金券只按声明 `surface_finish`）：与声明冲突报
黄灯提示核对、一致不另报、无声明报灰灯；伪造候选
自洽复核不过灰灯，双来源（预计算+来源现算）不一致
灰灯。JSON 板参可带 `surface_finish_geometry` 或预计算
`surface_finish_candidate`；解析器 IR 附候选旁证但不进
判定输入。表面处理属性键未逐字段定版，**待 dot 真机
样本**，不宣称真实表面处理检出率。另按赛事自查提醒
修正 README 全套测试数旧值（339 → 679，以实际跑完
总数为准）并同步覆盖范围说明。新增 12 测试（合成
样本），全套 679 测试，MCP 0.83.0。

## v0.82（对抗硬化第九轮：阻焊候选 + 组合入口）

换一批边界专打 v0.81 阻焊候选、组合检查组+券与性能
大输入，只修真实复现：否定式层名（NotSolderMask/
非阻焊层/SolderMaskRemoved 等含阻焊子串）曾冒充阻焊层
给候选，现身份否定一律灰灯，名字否定却带阻焊颜色键
证据矛盾同样灰灯；明确阻焊色旁通用 `color` 已知异色
曾被静默忽略藏冲突，现冲突灰灯（未知展示色如十六进制
不误报）；key 别名互相矛盾（key=solder_mask 而
attr_key=color）曾静默取阻焊侧，现灰灯；矛盾语义键
（is_solder_mask/is_mask/mask_present=False、顶层
disabled/removed/hidden/deleted）曾照常给候选，现灰灯；
身份同时自认丝印与阻焊靠通用色给色曾冒充，现灰灯；
伪造候选 color 为 list/dict 曾在自洽复核处崩溃，现
灰灯；万级记录×千字段曾逐键扫描数秒，现字段总预算
超限灰灯不给残缺候选。组合检查组+券入口形态畸形
（checks 非数组/嵌套、coupon 非字符串/未知券）明确
isError 不静默忽略，合法组合（券+全角检查组+重复
去重）仍可用。新增 8 测试（合成样本），全套 667 测试，
MCP 0.82.0。

## v0.81（阻焊颜色候选防御：旁证不喂券）

层记录/属性新增阻焊颜色**候选**层
（`solder_mask.py` `candidate_from_geometry`）：只有
显式声明 `source_complete=True`、至少一条记录明确
自认阻焊（属性键 `solder_mask`/阻焊颜色、层名含
solder mask/阻焊、ATTR 数组 key/value）并给出可识别
颜色、且全部阻焊来源归一后一致才给候选；哑黑/哑黑色/
哑光黑与黑/黑色归一为不同规范色（`matte_black` 与
`black` 是不同下单选项，不合并，来源一哑一亮即冲突），
绿/红/蓝/黄/白/紫及全角别名同口径。完整性不明、无
明确阻焊来源（通用 `color` 挂在铜层/丝印记录上不
冒充）、颜色未知/否定式（not black/无阻焊）/复合色、
多来源冲突、模板/禁用/隐藏等矛盾标记一律 `unknown`
灰灯不给颜色、不挑子集。候选恒 `candidate_only=True`、
`feeds_coupon=False`，**永不直接喂券判定**（不产生
红灯/废券结论，黑板/券颜色只按声明 `solder_mask`）：
与声明冲突报黄灯提示核对、一致不另报、无声明报灰灯；
伪造候选自洽复核不过灰灯，双来源（预计算+来源现算）
不一致灰灯。JSON 板参可带 `solder_mask_geometry` 或
预计算 `solder_mask_candidate`；解析器 IR 附候选旁证
但不进判定输入。阻焊层代码/颜色属性键未逐字段定版，
**待 dot 真机样本**，不宣称真实阻焊颜色检出率。
新增 12 测试（合成样本），全套 659 测试，MCP 0.81.0。

## v0.80（对抗硬化第八轮：铜层候选 + 到期日不洗绿）

换一批边界专打 v0.79 铜层候选、组合检查组+券与性能
大输入，只修真实复现：荒谬厚度（1e14、亚微米下溢
1e-320）曾照常给铜层候选，现设宽界灰灯（单位未定版
不猜，只挡荒谬值），超大整数厚度/状态不再只剩模块
异常原因；否定式材料（not copper / copper-free /
无铜）曾因含 copper/铜 子串被放行，现恒 `unknown`；
矛盾语义键（条目 `disabled=True` / `visible=False` /
`is_copper=False`、顶层 `template/incomplete=True`）
曾被静默忽略照常给候选，现恒灰灯，`Inner0` 不再
映射成非铜层静默忽略，逻辑层自带零厚度灰灯；
单条层记录塞 20 万键设界灰灯不逐键扫描。组合入口：
CLI/MCP `--coupon-expiry` 曾覆盖板内已过期
`coupon_expiry_date` 把券洗成绿灯，现合并保留双字段
冲突灰灯（一致/无板内值正常生效），超大整数到期日
直调不再崩溃、超长字符串不撑爆 detail；MCP
`mode=""/0/False`、`checks=""/0/False`、`path=123`、
`bill="garbage"` 等假值/畸形组合参数曾被静默忽略或
当 True，现明确 `isError`，合法全角组合不误伤。
新增 7 测试（合成样本），全套 647 测试，MCP 0.80.0。

## v0.79（铜层计数几何候选防御：旁证不喂券）

LAYER/LAYER_PHYS 记录新增铜层数**候选**层
（`layer_count.py` `candidate_from_geometry`）：只有
显式声明 `stack_complete=True` 且每层启用状态明确才
计数，每个计入的铜层代码须同时有 LAYER 启用确认与
LAYER_PHYS 正厚度记录；完整性/状态不明、模板层、
禁用层、零厚度占位（数组形态 LAYER_PHYS 厚度未
确认）、双来源冲突、内层代码缺口/未知代码一律
`unknown` 灰灯不给层数、不挑子集，不把逻辑启用
层数冒充物理叠层。候选恒 `candidate_only=True`、
`feeds_coupon=False`，**永不直接喂券判定**（不产生
红灯/废券结论，黑板/沉金/券层数只按声明 `layers`）：
与声明 `layers` 冲突报黄灯提示核对、一致不另报、
无声明报灰灯；伪造候选自洽复核不过灰灯，双来源
（预计算+层叠现算）不一致灰灯。JSON 板参可带
`layer_count_geometry` 或预计算
`layer_count_candidate`；解析器 IR 附候选旁证但
不进判定输入。LAYER_PHYS 厚度单位/材料与模板层
语义未逐字段定版，**待 dot 真机样本**，不宣称真实
层数检出率。新增 11 测试（合成样本），全套 640 测试，
MCP 0.79.0。

## v0.78（对抗硬化第七轮：板框候选 + 组合参数不静默忽略）

换一批边界专打 v0.77 板框候选、组合检查组+券与性能
大输入，只修真实复现：坐标带大偏移（1e12/1e14）时
鞋带公式灾难性抵消，100x50 矩形面积曾算成 2.2e12
或误判退化，现平移到包围盒原点再算面积/自交；
全角键（点 `ｘ`、顶层 `ｕｎｉｔ`/`ｐｏｉｎｔｓ`）曾被
静默忽略、与半角键冲突时绕过冲突判定，现键名归一
同口径；`has_arc="true"` 曾被吞照常给候选，现真值
标记恒灰；亚微米板面积四舍五入 0.0 不再报候选；
伪造候选周长 0.001mm、三角形面积=包围盒曾复核
通过静默放行，现周长下界与三角形面积上界设界。
性能：细分直边万级点自交审查曾超预算降灰且慢，
共线压缩后 2 万点细分矩形正常候选；点数超 100 万
灰灯不逐点解析。组合参数不静默忽略：CLI
`--coupon-expiry` 无 `--coupon`、`--coupons` 与输入
并传曾吞参数/退出 0，MCP 未知顶层键、`coupon_expiry`
无 `coupon`、`board`+`path` 同传曾静默忽略，现明确
报错；MCP 新增 `coupon_expiry` 且真正生效，与板内
到期日冲突走双字段灰灯不覆盖。新增 9 测试（合成
样本），全套 629 测试，MCP 0.78.0。

## v0.77（板框尺寸几何候选防御：旁证不喂券）

板框多边形点列新增宽高**候选**层（`board_outline.py`
`candidate_from_geometry`）：只有显式声明
`geometry_complete=True` 且坐标单位明确（mm/mil，
全角 `㎜` 归一）才计算包围盒宽高/面积/周长候选；
完整性/单位不明、弧线段标记（bulge/半径/扫角/路径串
弧线命令）、自交/自触、重复顶点、共线退化、坐标
畸形/别名冲突一律 `unknown` 灰灯不给宽高、不挑子集，
不把弧线弦包围盒冒充板框。候选恒
`candidate_only=True`、`feeds_coupon=False`，**永不
直接喂券判定**（不产生红灯/废券结论，`BRD-SIZE-100`
只按声明宽高）：与声明 `width_mm`/`height_mm` 冲突
报黄灯提示核对（宽高互换视为一致）、一致不另报、
无声明报灰灯；伪造候选自洽复核不过灰灯，双来源
（预计算+几何现算）不一致灰灯。JSON 板参可带
`board_outline_geometry` 或预计算
`board_outline_candidate`；解析器 IR 附候选旁证但
不进判定输入。板框 POLY 弧线段编码/线宽口径未
逐字段定版，**待 dot 真机样本**，不宣称真实板框
检出率。新增 12 测试（合成样本），全套 620 测试，
MCP 0.77.0。

## v0.76（对抗硬化第六轮：盘中孔候选 + 密集几何性能）

换一批边界专打 v0.75 盘中孔候选、组合检查组+券与
性能大输入，只修真实复现：1e-320mm 孔径曾让几何
网格除法溢出崩溃、1e308mm 焊盘曾判红、超大整数
坐标/标签曾崩溃，现荒谬几何一律灰灯；半径合法但
直径写成垃圾曾把畸形别名当缺失照常给候选计数，
`coordinate_unit=mm` 与 `unit=mil` 并存曾静默取
先到者按错单位换算，层代码与层名冲突曾静默取
代码假装不配对，现一律 `unknown`。伪造候选计数
超过焊盘×过孔总对数（1×1 几何报 full=100）曾
复核通过静默放行，现设界灰灯；预计算候选与几何
现算双来源并存曾藏掉冲突黄灯，现双来源不一致
灰灯。密集几何配对改同几何分组乘计数 + 审查
预算：5000×5000 同点焊盘/过孔曾两两枚举 31 秒，
现精确计数约 0.2 秒；异坐标密集超预算候选降灰
不给残缺计数、显式判定报「至少」+灰灯不假绿。
MCP 畸形 `checks`（嵌套 list/dict、超大整数）与
畸形 coupon/mode 曾在去重/报错格式化时崩溃，现
明确 isError；全角声明 `via_in_pad="ｔｒｕｅ"`
归一识别。新增 12 测试（合成样本），全套 608
测试，MCP 0.76.0。

## v0.75（盘中孔几何候选防御：旁证不喂券）

焊盘/过孔坐标新增盘中孔**候选**层（`via_in_pad.py`
`candidate_from_geometry`，与既有显式几何判定分开）：
只有显式声明 `geometry_complete=True` 且坐标单位明确
（mm/mil，全角 `㎜`/`ＭＩＬ` 归一）才计算完全落入/
部分重叠候选；完整性/单位不明、条目畸形、别名冲突、
标识规范形重复一律 `unknown` 灰灯不给计数、不挑子集。
候选恒 `candidate_only=True`、`feeds_coupon=False`，
**永不直接喂券判定**（不产生红灯/废券结论）：与声明
`via_in_pad` 冲突报黄灯提示核对、一致不另报、无声明
报灰灯；伪造候选自洽复核不过灰灯。JSON 板参可带
`via_in_pad_geometry` 或预计算 `via_in_pad_candidate`；
解析器 IR 附候选旁证但不进判定输入。焊盘形状/层跨度/
字段布局未逐字段定版，**待 dot 真机样本**，不宣称真实
盘中孔检出率。

## v0.74（对抗硬化第五轮：全角/01 标识 + 组合券假绿）

换一批边界专打 v0.73 `package_pitch`、组合券+检查组与
Unicode 写法，只修真实复现：焊盘号 `01`/`１`/`A01` 与
`1`/`A1` 曾不判重复（候选/封装照常 extracted）、位号
`Ｕ１`/`U01` 与 `U1` 双双 extracted，现 NFKC+零宽清理+
数字段去前导零的规范形查重，碰撞灰灯；全角封装
`ＢＧＡ`/`ＷＬＣＳＰ`/`０２０１` 曾绕过经济型 SMT
识别全绿，候选 kind 全角判 pin 选错声明字段，现归一
判定。`--mode pcb_only --coupon smt` 时 SMT 检查被
模式跳过、0.35mm BGA 仍报 SMT 券绿，现 SMT 券独立
自查元件红线（无封装/间距证据灰灯），CLI/MCP/直接
API 同口径。券种/检查组/模式/阻焊/表面处理全角写法
（`ＯＳＰ`、`ｅｒｃ，ｐｏｕｒ`、`ＥＮＩＧ`）归一解析；
亚微米间距四舍五入 0.0 不再报 candidate，伪造候选
（pad_count=1/带 unknown_reasons 等）复核不过灰灯。
新增 10 测试（合成样本），全套 585 测试，MCP 0.74.0。

## v0.73（封装几何间距防御提取：候选旁证，不喂 SMT）

新增 `package_pitch.py`：从 FOOTPRINT 焊盘中心坐标防御性
计算最小中心距，作为球距/引脚间距**候选**。只有来源显式
声明几何完整（`geometryComplete`）且坐标单位明确
（mm/mil）时才给出数值；单位/完整性不明、焊盘号重复、
坐标缺失/冲突/重合一律 `unknown` 灰灯不给数、不挑子集。
候选恒 `candidate_only`、永不喂经济型 SMT 判定（SMT 只认
显式声明的 `bga_pitch_mm`/`pin_pitch_mm`，热焊盘/机械
焊盘/交错排布都可能让最小中心距不等于 pitch）；与声明
pitch 冲突报 🟡 黄灯提示核对，不取较小者冒充声明值，
无声明 pitch 报 ⚪ 灰灯不能据候选放行。解析器从 native
FOOTPRINT 段局部 PAD（centerX/centerY）、.epru 封装文档
PAD 数组坐标与显式 FOOTPRINT 记录焊盘表收集几何，候选
挂 `footprints[].package_pitch_candidate` 并单列统计，
唯一 join 的组件以旁证透传进检查输入。**字段形态未逐
字段定版，待 dot 真机样本**，不宣称真实 pitch 提取率。
新增 13 测试（合成样本），全套 575 测试，MCP 0.73.0。

## v0.72（对抗硬化第四轮：新边界假绿/崩溃 + 万级性能）

换一批边界专打 v0.71 COMPONENT/FOOTPRINT、组合检查组
与大输入性能，只修真实复现：焊盘号 `"1"` 与 `" 1 "`
曾不判重复、封装名大小写重名双双 extracted、组件 id
`1.0` 与 `1` 漏查重、封装 id 带空白 join 不上，现归一
查重/灰灯；超大整数焊盘号/位号 `str()` 触发 4300 位
转换上限崩溃、5000 位数字字符串层值 `int()` 崩溃、
坐标/角度 `1e308` 判 extracted，现灰灯不崩；
`power` 在 `nets[].pins` 为整数计数时曾 TypeError
崩溃；`trace` 全垃圾条目曾三子规则假绿，现降灰说明；
CLI/MCP 重复检查组曾整组 findings 重复，MCP 大小写
与 CLI 口径不一致，现保序去重同口径。性能（合成探针
实测）：ERC 差分命名 20000 网络 3.5s→0.26s（词干
索引）；铺铜 1000 块同形×10000 锚点曾 >300s 超时，
同网同几何分组代表块判定+点定位网格+扫描线栅格后
0.10s，20 块不同形×10000 不同坐标锚点 0.62s；
解析器组件/封装字段改单趟收集（万级组件全解析仍
以 JSON 解析为主，合成样本约 5s/10000 组件）。
判定标准不降、灰灯口径
不变。新增 15 测试（合成样本），全套 562 测试，
MCP 0.72.0。

## v0.71（COMPONENT/FOOTPRINT 防御提取骨架：字段冲突恒灰）

`eprj3_parser.py` 新增 native COMPONENT/FOOTPRINT 防御性
提取：位号/封装引用与名称/符号引用与名称/坐标/角度/层
多形态兼容（ATTR 关联保留每条来源、记录内层/dict 尾巴、
.epru 位置布局、RefDes/Package/SymbolName/positionX/
rotation/BottomLayer 等别名），多来源冲突、形态畸形
（bool/容器/字符串坐标/超大整数/非铜层）、同文档重位号/
重 id 一律 `component_fields_status=unknown` 灰灯不猜，
冲突字段置空不喂下游。COMPONENT 提取率仍只计记录识别、
字段完整性单列统计，两者不互相冒充。FOOTPRINT 段/文档/
显式记录新进提取率分母：段须 id+名称+焊盘齐全、记录须
id+名称且无冲突才算已提取，缺名称/无焊盘/重复焊盘号/
重 id/重名 unknown；组件封装引用唯一对上只标
`candidate_unverified`，对不上/多义 unknown。**字段形态
未逐字段定版，待 dot 真机样本**；本版提取不升级
`geometry_complete`，组件/封装 unknown 时反而降为
false。新增 10 测试（合成样本），全套 547 测试，
MCP 0.71.0。

## v0.70（对抗硬化第三轮：新模块畸形输入猎杀假绿/崩溃）

换一批边界专打 v0.64–v0.69 新模块，只修真实复现：
铺铜非铜层（丝印层/层 99）曾被锚定判绿、过孔 span
小数曾截断假锚定、垃圾锚点/走线条目静默丢弃照样
全绿，现一律灰灯；超大整数坐标/板框/价格曾
OverflowError 崩溃，现灰灯/待确认；官方 CLI 桥接
畸形入参曾崩溃，违「永不抛异常」承诺，现结构化
失败；真实 Benchmark 重复样本/重复标注曾刷大指标
分母、垃圾 findings 静默忽略照常计分、样本名可拆
Markdown 表注入，现拒绝计入/转义；HTML 账单畸形
曾崩溃、`free_possible=1` 曾洗成可纯白嫖，现只认
True/False 本体；组合券板框畸形、到期日双字段遮蔽、
SMT/3D/捷配垃圾参数曾判绿，现灰灯/红灯如实；
SYMBOL 隐藏判定冲突、PIN id 重复、join 引用冲突
曾先到先得，现 unknown 不猜。新增 11 测试，全套
537 测试，MCP 0.70.0。

## v0.69（地回流骨架：分割/切断/参考缺失黄灯，密度只报实测）

`pour.py` 新增 ERC-POUR-003 地回流瓶颈（`--checks
pour` / MCP `checks=["pour"]` 同口径）：几何不完整
恒 ⚪ 灰灯；仅显式声明完整几何（`pours_complete=
true`）的合成输入才判定——同名地网（GND/AGND/
DGND/PGND/0V）铺铜被分割成多个带锚点的互不
连通分量（同层分离、跨层无缝合过孔）、挖空/
REGION 切断地铜使两侧地锚点在铜内不连通（栅格
连通判定，分辨率随 measured 报出）、有信号走线
却无地铺铜（参考平面缺失）或地铺铜无落点悬浮，
判 🟡 黄灯。AGND 与 DGND 等不同地网名互不连通
不判黄（可能是有意分地）。缝合过孔数、密度
（个/cm²）、平均间距与挖空窄颈宽度只报实测
`measured`——**密度/颈宽阈值未经核对，不判定
是否足够，不内置阈值**；绿灯仅表示未检出上述
分割/切断/缺失，不宣称回流路径良好。**POUR 字段
布局未逐字段定版，待 dot 真机样本**，不宣称真实
地回流检出。新增 10 测试（合成样本），全套 526
测试，MCP 0.69.0。

## v0.68（POUR 提取+孤岛灰灯骨架：防御提取、恒灰不假绿）

`eprj3_parser.py` 新增 POUR/FILL/REGION 防御性提取：
网络/层/多边形点列多形态兼容（dict 显式键、ATTR
关联、类 LINE/POLY 数组候选布局、命令式 M/L 点列，
弧线命令不猜轮廓），冲突/缺失/畸形一律 unknown；
三类纳入提取率分母（只计 PCB 文档/段）。新增
`pour.py` 孤岛检查（`--checks pour` / MCP
`checks=["pour"]`）：几何不完整恒 ⚪ 灰灯
ERC-POUR-001，如实说明孤岛判定尚未对真实工程
实现；仅显式声明完整几何（`pours_complete=true`）
的合成输入才做连通图孤岛判定 ERC-POUR-002
（同网焊盘/过孔锚点、走线桥接、同网同层搭接；
孤岛黄灯、锚点层跨度未知灰灯）。**POUR 字段布局
未逐字段定版，待 dot 真机样本**，提取几何恒
candidate、`pours_complete` 恒 false。新增 9 测试
（合成样本），全套 516 测试，MCP 0.68.0。

## v0.67（SYMBOL 引脚 join 骨架：防御提取、灰灯不猜）

`eprj3_parser.py` 新增 SYMBOL 文档/段 PIN 记录防御性
提取：关联属性 Pin Name/Pin Number、NAME/NUMBER、
Pin Type 多形态兼容（ATTR 关联 + 记录内层显式键，
两路冲突即 unknown）；缺名/缺号/重名/重号/多单元/
隐藏脚（含隐藏电源脚）一律 unknown 灰灯，不凭数字
脚猜功能。join 到实例 pins 只认组件 Symbol 引用唯一
对上者、只标 `candidate_unverified`，对不上计数
unknown，`pins_complete` 恒 false。PIN 纳入提取率
分母（只计 SYMBOL 文档/段，name+number 齐全无冲突
才算已提取），口径随 stats 输出。**PIN 记录布局与
符号→实例引用字段未逐字段定版，待 dot 真机定版**，
本版为骨架不宣称真实 join 率。新增 9 测试（合成
样本），全套 507 测试，MCP 0.67.0。

## v0.66（对抗硬化第二轮：组合/顺序/重复/注入）

自构造边界输入猎杀假绿，修 5 处真实复现：表面处理
写中文「沉金/化金」曾漏报沉金工艺费假绿（只认英文
ENIG）；元件型号只写在 `type` 字段时 LDO/I2C 识别
不到报「未检出」绿；嘉立创 OSP/沉金券负片数/0 片/
非整数片数、负板框曾绿灯适用；`check(mode=写错)`
曾静默跳过经济型 SMT 检查全绿（现灰灯 INPUT-ERR）；
同一 I2C 元件重复行曾与自己报同址冲突。另加 HTML
注入转义、退出码聚合、MCP 畸形参数、大输入性能
回归断言。新增 9 测试，全套 498 测试，MCP 0.66.0。

## v0.65（真实样本 Benchmark 骨架：登记/校验/指标）

新增 `benchmark/real_samples.py`：真实样本登记表结构
（样本名/来源/来源类别/脱敏状态/预登记标注问题清单/
预期最严重灯色）、登记校验（缺标注、标注条目缺
rule_id/预期灯色、未脱敏一律拒绝计入指标，不静默当
干净样本）、真实指标计算（Recall/Precision/GRAY 占比/
解析成功率/最严重灯色一致率，附分母与 Wilson 95%CI，
严格口径 GRAY 不算检出），与合成变异指标严格隔离、
分开呈现，禁止合并。脚本入口
`python3 -m benchmark.real_samples`（可 `--registry`
读登记表 JSON、`--out-md` 写 Markdown 登记表+指标、
`--json` 输出指标）。**真实样本尚未接入**（待 dot
复跑与副屏底板工程），登记表为空，当前如实输出
「真实样本 0，指标未建立」，不预填、不编造真实
检出率。新增 10 测试，全套 489 测试，MCP 0.65.0。

## v0.64（官方 CLI 只读桥接骨架：--official-cli）

新增 `cli_bridge.py` 与 `--official-cli`：探测
lceda-pro（环境变量 `COUPONGUARD_LCEDA_PRO` > PATH >
常见安装路径候选，候选路径未经实机核对、命中如实
标注 UNVERIFIED），跑 `--version` 带超时记录版本
（纯标准库 subprocess、不用 shell）。不存在/超时/
非零退出/输出解析不了全报 ⚪ 灰灯
`OFFICIAL-CLI-001`；探测成功也只灰灯——官方 DRC/
工程数据命令细节待 dot 实机核对，模板 UNVERIFIED
占位、本版不执行，未联调、绝不假绿。新增 9 测试，
全套 479 测试，MCP 0.64.0。

## v0.63（一键上手：--version + 安装脚本 + 维护承诺）

CLI 新增 `--version`（工具版本+规则版本）；新增
`install.sh` / `install.ps1` 一键安装单文件 pyz 到用户
目录（无管理员、sha256 可得时校验、--demo 自检通过才
替换旧版、失败中文报错保留旧版）；构建同步产出
`couponguard.pyz.sha256`；README 新增「一键安装」与
「维护承诺」节。实测抓修一处：安装临时文件名不带 .pyz
时内嵌 rules.toml 认不出、--demo 全灰——归档识别改认
内容不认后缀。install.sh 本地 file:// 全流程实测通过，
install.ps1 未在真实 Windows 实测（如实标注）。新增
4 测试，全套 470 测试，MCP 0.63.0。

## v0.62（对抗硬化：畸形输入猎杀假绿）

自构造畸形/边界输入逐项猎杀、只修真实复现：BGA/WLCSP
只声明封装无球距曾静默全绿→灰；捷配类别「开源复刻」/
open-source 复合词绕过禁用→红；差分显式字段空字符串
被吞成未检出绿→问题；等长类负压轨漏检、voltage_v
畸形假绿→黄/灰；ULN COM 与线圈轨实证不同网曾绿→黄；
垃圾 components/nets 条目丢弃后未检出全绿→降灰；
cost_breakdown 畸形 findings 假免费→待确认；解析器
1e999 溢出 inf→严格拒绝。新增 9 测试，全套 466 测试，
MCP 0.62.0。

## v0.61（dot 独立回归：X86 显式差分字段 + 12 假绿修复）

按 dot 2026-12-30 独立回归：真实 X86 native NET body 的
netType/differentialName/isPositiveNet/equalLengthGroupName
真提取（234 成员=117 显式差分组），差分优先按
differentialName+极性配对、命名 _P/_N 只作兜底，缺负端/
同极性重复不假绿，差分类成员禁止相邻误配；
RULE_SELECTOR/DIFFER_ENTAIL 的 differPairLenTolerMax
防御提取（mil 换算 mm 标注，关联不上不套用，记录形态
未逐字段定版如实灰灯）。合成 12 问题修复：ESP32 重复
GPIO 不崩、ULN OUT 无关联不绿、4017 缺 RESET 灰、EN
接 VBUS 黄、CC 短同网不双绿/缺 CC2 灰、非命名供电网
等长误入靠 netType/电压证据检出、CANH/CANH 不判终端、
I2C 跨轨上拉不并联、malformed 等长成员灰。新增 16
测试，全套 457 测试，MCP 0.61.0。

## v0.60（dot v0.55 回归 P0/P1 修复）

按 dot 2026-12-30 09:30 独立云端回归（380 测试全过、
真实旧板 201 焊盘/pins 与官方飞针对照通过）新增边界
缺陷修复：SMD 哨兵须 plated=0 才认无孔，plated
缺失/非法与 plated=true+null 孔保灰；NPTH 声明孔
（npth_declared_holes）与确认有效孔（npth_holes）
分列，无效孔不混 CAM 对等计数；CAM 钻孔累计已知
span、飞针同网坐标必查与漏脚检出，complete 之外
新增 coverage_complete/geometry_complete 双门，
未提供预期/未全覆盖不假绿；哑黑/哑黑色别名恢复。
新增 6 测试，全套 441 测试，MCP 0.60.0。当前私有
72×92 原件未在云端复验，不称实物/DRC 通过。

## v0.59（小红书队列 P1-7 LDO 功耗 + P1-9 器件耐压）

并入 `--checks power`：PWR-LDO-001 关键词识别
LDO/AMS1117 等线性稳压器（弱候选灰），功耗
P=(Vin-Vout)×Iout 估算（Vin/Vout 声明值或网络名
推断、推断封顶黄；Iout 声明/`power.loads` 求和，
无来源灰不猜；超声明上限红、≥1W 通用提示黄并
建议换 DC-DC；dropout 声明值可红、未核对只黄
提示）；PWR-LDO-002 输入/输出电容存在性（缺失
黄、无引脚数据灰）；PWR-LDO-003 散热铜皮
（POUR 未提取灰、面积声明只记存在性、结温未
校核）。PWR-VOLT-001 电容/二极管/TVS/MOS管
`voltage_rating` 等额定属性 vs 所在网络电压
（额定<网络红、余量不足黄、任一缺失灰、一端
电压未知不假绿；降额比例默认 1.25× 为配置提示
非器件事实）；PWR-VOLT-002 反激环路稳定性静态
查不了灰灯明说。新增 14 测试，全套 435 测试，
MCP 0.59.0。

## v0.58（小红书队列 P0-6 差分对补强 + P1-8 I2C/晶振核覆盖）

并入 `--checks erc`：ERC-DIFF-001 显式差分类/命名
配对（_P/_N、+/-）识别，对内等长实测（显式类超公差
红、命名推断只黄、无公差只报实测）、过孔不对称黄、
参考平面不一致黄，长度/过孔/平面数据缺失灰；
ERC-DIFF-002 CAN 终端 120Ω 存在性（位置静态无法
确认黄、未检出黄不假红、提取不完整灰）。I2C 上拉
多颗并联按等效阻值判定并提示、拉错电源轨黄，
ERC-I2C-003 地址脚（SDO/ADDR/A0-A2）悬空黄
（地址表待数据手册核对）。`--checks advanced` 新增
ADV-002-CAP：晶振负载电容对存在性/对称性、就近
接地（坐标缺失灰）、CL 反推估算标待核对。新增
14 测试，全套 421 测试，MCP 0.58.0。

## v0.57（小红书队列 P0-1 ESP32 绑带 + P0-4 电源网等长类）

并入 `--checks erc`：ESP32 系列绑带脚候选
（GPIO0/2/8/9/12/15）被外设驱动/上下拉/悬空黄灯
提示核对启动电平（各变体 profile 未经数据手册核对，
不假红不假绿）、EN 无上拉黄/直连地红、BOOT 悬空黄、
Type-C CC1/CC2 无 5.1k 下拉红（阻值未知/提取不完整
灰、偏离标称黄）、3V3 去耦缺失黄（只查存在性，
距离见 power 规则）；电源/地网误入等长/长度公差类
多路证据红、仅命名黄，网络类字段未提取灰灯待 dot
定版。新增 14 测试，全套 407 测试，MCP 0.57.0。

## v0.56（小红书真实求助第一梯队：继电器续流+控制脚）

16 条真实求助帖转规则队列第一批，并入 `--checks erc`
（CLI/MCP 同口径）：继电器/线圈两端无续流二极管红灯
（极性可确认判方向、方向不明黄灯、引脚不完整灰灯）、
ULN2003/2803 COM 悬空/接地致内部续流无效红灯、
4017 INH/RESET 与计数译码使能清零、SWD NRST/VDDA
悬空黄灯。器件 profile 未经数据手册逐项核对，依赖
profile 的判定只黄/灰不假红；识别不到/数据不全灰灯
不假绿。新增 13 测试，全套 393 测试，MCP 0.56.0。

## v0.55（dot P0：layer12≠NPTH，plated 位定版）

按 dot 2026-12-30 03:00（9f15e80）真机反例修复：
layer12 是 MULTI 多层，空网镀孔曾被误判 NPTH
（6 独立 PAD 真值 NPTH=1，v0.49 报 5）。现 PAD
镀孔/非镀孔读下标 15 plated 位；旧数组
SLOT=[总长,槽宽]（CAM 刀径=槽宽）；孔中心按
铜中心+R(padAngle)·offset 计算并输出槽 G85 端点；
SMD 无孔哨兵 ROUND 0.03937mil 仅外层+非镀认无孔。
plated 缺失/非法、非镀带网、未知孔型、几何无效
一律分类未知灰灯，`geometry_complete=false`，
不按 layer 猜 NPTH。新增 v055 回归 4 个（含 S123
CAM 端点对照），全套 380 测试，MCP 0.55.0。

## v0.54（dot CAM 钻孔/飞针导出语义）

按 dot 2026-12-30 02:30（b52d297，realboard 分支）
官方 CAM 实测修复计数陷阱：

- **钻孔子集语义**：`Drill_PTH_Through_Via.DRL` 的
  18 条 via 完整是 `Drill_PTH_Through.DRL` 219 孔的
  子集，独立钻孔 225（219+6 NPTH）不是 243。新增
  `cam_semantics.summarize_drill_files`：只在同位置+
  同孔径（容差 0.002mm）+种类兼容+层跨度不冲突时
  合并；同 XY 不同孔径、镀孔/非镀孔同位置、未知
  种类文件、无效行一律不粗暴去重，标
  `complete=false` 灰灯，不替用户裁决。
- **飞针重复与空网别名**：`FlyingProbeTesting.json`
  402 行=201 脚×2（仅 PIN_NO 不同），归并为唯一脚，
  不冒充 402 个物理焊盘或双面接触；27 个空网脚的
  `NET_1..27` 只在「未在声明 NET 中+原生空网+坐标
  吻合」三条件全成立时判导出器别名，用户真命名
  `NET_n` 或坐标不吻合按真实差异报。
- 本模块是 CAM 辅助语义，不是通用 Gerber/Excellon
  解析器，不改变真实设计网表。
- MCP serverInfo 版本同步 0.54.0。

新增 tests/test_dot_regression_v054.py（7 个），全套
376 个测试通过。盲/埋孔 CAM 钻表与槽孔样本仍待
dot 实据，不预先宣称。

## v0.53（dot native 封装实例焊盘几何定版）

按 dot 2026-12-30 02:00（b190714，realboard 分支）
真实工程证据修复：

- **封装实例 join**：ATTR `Footprint`/`Device` 值
  指向 FOOTPRINT/DEVICE 的 DOCHEAD.uuid，局部 PAD
  只在指定封装段内按 id 查并核对 body.num 与引脚号
  （72×92 真板 184/184；21 种封装 110 个（封装,id）
  只有 59 个裸 id、26 个跨封装复用，裸 id 去重会
  串封装）。记录归约改为按 DOCHEAD 段隔离；
  DEVICE META 的 Footprint 声明与实例引用不一致
  时不提取并计数。封装母版 PAD 不是板上物理焊盘，
  不进提取率 PAD 分母。
- **变换定版**：底层先镜像 Y 再逆时针旋转，
  pad 角=(元件角−padAngle) mod 360，184/184 中心
  误差 ≤0.1mil（不镜像仅 124/184、最大 700mil，
  约 17.8mm）；顶层无镜像、pad 角=(元件角+
  padAngle) mod 360，旧 400×100 顶层 40/40（全
  0°）、底层 161/161 验证。宽高/ROUND 孔径/plated
  一并提取（mil→mm）。
- **灰灯边界**：顶层非零角、底层非 0/90/270°、
  specialPad、非 ROUND 孔、padOffset 超实测
  0.01mil 标 `geometry_unverified`；找不到封装段/
  局部 PAD、num 不一致、COMPONENT 几何字段缺失
  计 `native_pad_geometry_unresolved` + unknowns
  灰项，不猜坐标。`geometry_complete` 仍 false
  （native LINE/VIA/ARC 未提取）。
- MCP serverInfo 版本同步 0.53.0。

新增 tests/test_dot_regression_v053.py（6 个），全套
369 个测试通过。COMPONENT 几何字段名与 FOOTPRINT
段容器形态待 dot 复跑确认，不预先宣称真实提取率。

## v0.52（dot native keyed 记录定版：PAD_NET/NET/LAYER_PHYS）

按 dot 2026-12-30 01:30（9cc46ee，realboard 分支）
真实 .epcb2 证据修复：

- **native PAD_NET 真提取**：四段 header id
  `["PAD_NET",元件id,引脚号,局部padId]` 与三段 id +
  body.padId 混格式都支持，网络在 body.padNet，
  位号同文档 ATTR 关联（72×92 真板独立 join
  184/184 与官方网表零差，产品此前 0/184）。
  同物理键同网合并保留行计数；同键不同网为迁移
  冲突（X86 428 键），不按 ticket/行序认定权威，
  pin net 置空 + conflict 标记；父组件找不到
  （4832 行）与 net 未声明（45 行）计数进
  stats/unknowns，pins_complete 恒 false 灰灯。
- **native NET**：网络名在 header id[1]
  `["NET",网络名]`，数字开头/空名/含 +$ 均按
  实际键提取，不靠字母正则猜；非 keyed 形态仍
  0/n 进分母。
- **LAYER_PHYS material 不作判据**：层号在
  header id[1]，铜层代码 + 正厚度计物理铜层
  候选（X86 内层 material 为空字符串、外层为
  描述文本，旧 material=COPPER 判据漏计）；
  FR4 介质与零厚度占位不计。native 逻辑启用
  （LAYER use=true）与物理铜层候选分开报告，
  physical_stack_confirmed=false、layers 仍
  null/灰，厚度原始值单位待校准不换算。
- MCP serverInfo 版本同步 0.52.0。

新增 tests/test_dot_regression_v052.py（5 个），全套
363 个测试通过。native LINE/PAD/VIA/ARC 几何仍
0/n，X86 冲突键权威行待官方网表对照，不预先宣称。

## v0.51（dot 独立试件定版：ARC/VIA 跨度/LAYER 启用）

按 dot 2026-12-30 01:00（8ad8d42，realboard 分支）
独立试件证据修复（嘉立创 EDA 4.1.140，非生产板）：

- **ARC 真提取**：数组下标 3=net（可空）/4=铜层/
  5–8 起终坐标/9=有符号角（正逆时针）/10=线宽 mil/
  11=锁定，坐标线宽 1 mil=0.0254mm；四样本
  （+90/-90/空网内层 45/锁定 120）进 traces
  （kind=arc），traces_complete 随 LINE+ARC 联动；
  退化/非铜层 ARC 仍未提取灰灯。trace 检查对弧段
  几何报灰，不把端点弦长当弧长。
- **VIA 跨度**：下标 4=ruleName（普通通孔空串），
  跨度靠同文档 RULE blindVia 按 name 关联
  staLayerId/endLayerId（1→15 盲、15→16 埋）；
  下标 9 普通/盲/埋均为 0 不作判据。缺规则/同名
  冲突/起止层禁用或无 LAYER 记录时 span unknown、
  geometry_complete=false + unknowns 灰项，
  修此前 ruleName 丢失却假完整。
- **LAYER 逻辑启用 vs 物理叠层**：旧数组下标
  4=启用状态（3=启用、0=禁用、其它非零未确认
  不计），逻辑启用铜层 [1,2,15,16] 单列；
  LAYER_PHYS 零厚度占位不定版物理层，
  physical_stack_confirmed=false、layers 仍
  null/灰，不宣称物理 4 层生产验证。
- MCP serverInfo 版本同步 0.51.0。

新增 tests/test_dot_regression_v051.py（7 个），全套
358 个测试通过。native ARC/VIA 仍 0/n、真实四层
物理栈与 CAM 盲埋钻表待 dot 实据，不预先宣称。

## v0.50（dot v0.49 复验修复：NPTH 几何有效性）

按 dot 2026-12-30 00:00（74dccfd）回报修复：v0.49
四项实测通过（201/201 位号与官方网表零差、6 NPTH 与
CAM 一致、unextracted 与 by_type 一致、ARC 灰灯），
新反例为 MH 圆孔缺/负尺寸及槽零宽仍标安装孔。

- **用途与几何分开**：MH* 编号只证明用途声明；
  ROUND 两尺寸均为正有限数且相等才
  geometry_valid=true，SLOT 参数含义未经真实 CAM
  验证一律未验证，不猜宽/长。
- 几何无效/未验证孔标 geometry_valid=false +
  geometry_issue，用途 unknown，不进 mounting_holes；
  stats 计 npth_invalid_geometry，unknowns 加
  npth_geometry 灰项，PNL-004 对其报灰。
- MCP serverInfo 版本同步 0.50.0。

新增 tests/test_dot_regression_v050.py（4 个），全套
351 个测试通过。真实 SLOT 孔 CAM 对照待 dot 复跑。

## v0.49（dot v0.47/v0.48 复验修复：ATTR/NPTH/ARC 灰灯）

按 dot 2026-12-29 23:00（2efd46a）与 23:30（bf9d276）
两批回报修复：

- **真实 ATTR 布局**：PCB `.epru` ATTR 下标 3=parent、
  7=key、8=value（dot 独立关联 201/201 端点与官方网表
  零差异），同文档关联位号，PAD_NET pins 位号不再全
  null；pins_complete 仍 false，不假绿。
- **NPTH 用途区分**：layer12 只认非镀铜孔候选，单列
  `npth_holes`；安装孔须编号明确 MH*，普通 CUTOUT/
  槽型/带 net 矛盾行用途 unknown，不冒充定位孔。
- **PAD_NET 物理焊盘**：去重键含局部 pad id，同 pin
  不同 pad id 不再压成一条，pins 带 `pad_id`。
- **ARC 灰灯**：ARC 未提取时 traces_complete=false，
  trace 检查报灰不报「无走线」三绿；已有红黄保留。
- **未提取摘要同步**：unextracted_records 与
  extraction_by_type 同口径（全部格式 total-extracted），
  native 大量 0/n 时不再显示 {}。
- MCP serverInfo 版本同步 0.49.0。

新增 tests/test_dot_regression_v049.py（5 个），全套
347 个测试通过。真实工程位号覆盖/NPTH 用途/ARC 灰灯
待 dot 复跑回填，不预先宣称数值。

## v0.48（dot v0.46 提取率复验修复：分母漏计）

按 dot 2026-12-29 22:30 回报修复提取率分母口径：
native 旧日志格式（.epcb2 等）的 NET/LINE/PAD/VIA
本版未提取进 IR，此前未进分母，官方 X86 显示
3430/3447=99.5% 但几何实际未提取；合成对照追加四类
目标记录仍报 1/1=100%。

- **未提取按 0/n 计**：native NET/LINE/PAD/VIA/ARC/
  PAD_NET 与 .epru ARC（布局未定版）一律计入分母、
  extracted=0，合成对照现为 1/5=20%。
- **口径标注**：分母说明补 PAD_NET（只计 PCB 文档，
  避免原理图重复计数）与「记录计数口径，不等于字段
  完整性/DRC/ERC/免费资格」；CLI 摘要同步。
- MCP serverInfo 版本同步 0.48.0。

新增 tests/test_dot_regression_v048.py（3 个），全套
342 个测试通过。真实工程新口径提取率（X86/72×92
native、.epro PAD_NET 覆盖）待 dot 复跑回填，
不预先宣称数值。

## v0.47（dot v0.45 实板复跑修复：数字网络名 + NPTH + PAD_NET pins）

按 dot 2026-12-29 22:00 HANDOFF v0.45 实板复跑证据修复
三项真实工程提取缺口：

- **数字开头电源网络名**：`5V`、`3V3`、`5V_CORE` 等
  数字开头但含字母的网络名不再被网络名校验拒绝；
  纯数字（如引脚号 `123`）仍不认作网络名，避免把
  引脚号误当网络。
- **NPTH 机械孔**：真实 PAD 记录中 layer 12、空 net、
  `ROUND` 孔型的机械孔（dot MH1 原文：坐标
  236.2205 mil=6mm、孔径 125.9843 mil=3.2mm）提取为
  `mounting_holes`（`npth`/`mounting_hole` 标记、非镀通孔），
  空 net 是合法状态，不再计为未提取记录。
- **PAD_NET pins 提取**：按定版布局
  `["PAD_NET", 元件 id, 引脚号, 网络名, ...]` 从 PCB
  文档提取引脚—网络映射进 BoardIR `pins`，位号经
  COMPONENT/ATTR 映射（如 C1 pin1=LUX、pin2=GND）；
  去重键含引脚号，同元件多引脚不被 type+id 去重压掉；
  网络 `pin_count` 同步计数。index4/5 含义未验证，不猜。
- **ERC 灰灯不假绿**：pins 已提取但完整性未确认
  （`pins_complete=false`）时，悬空引脚检查即使已提取
  引脚全连接也报 ⚪ 灰灯待确认，不给绿灯；待 dot 复跑
  确认 PAD_NET 覆盖范围后再定版完整性。

新增 tests/test_dot_regression_v047.py（4 个：数字开头
网络名、NPTH 记录、PAD_NET pins + NPTH 组合包、
pins 不完整时悬空检查灰灯），全套 339 个测试通过。
真实工程 NPTH/pins 提取与提取率数值待 dot 复跑真实
.epro 后回填，不预先宣称已全通。

## v0.46（提取率统计：IR stats + CLI/JSON 呈现）

BoardIR `stats` 新增提取率：`extraction_rate` =
已提取/目标记录总数，附 `extraction_extracted_records`、
`extraction_total_records`、按类型拆分的
`extraction_by_type`（各类型 extracted/total/rate）与
分母口径说明 `extraction_denominator`。分母只含目标
记录（COMPONENT/NET/LINE/PAD/VIA/板框 POLY/LAYER/
LAYER_PHYS），DOCHEAD/CANVAS/ATTR/TEXT 等辅助记录
不进分母，避免稀释或虚高；已识别的非板框 POLY
（铺铜等）非本版目标不计，图层识别不了的 POLY 计入
分母未提取。**分母为 0 时 `extraction_rate=None`**，
不报 0% 也不报 100%。CLI 工程输入的 BoardIR 摘要
新增「提取率：xx.x%（已提取 a/目标记录 b）」一行
（无目标记录报 ⚪ 待确认）；`--json` 输出新增
`extraction` 字段（rate/extracted_records/
total_records/by_type/denominator），JSON 板参输入
无工程提取过程，该字段为 `null` 不冒充。新增
tests/test_extraction_rate_v046.py（5 个：全提取、
部分提取、零分母 None、CLI/JSON 呈现、JSON 输入
null），全套 335 个测试通过。真实工程提取率数值
待 dot 复跑真实 .epro 后回填，不预先宣称。

## v0.45（dot v0.42 复跑 P0 修复：真实 .epro 布局定版 + 捷配拼版语义）

dot 21:16 复跑（分支 dot/realboard-panel-evidence-20261229
fbe694a）确认 v0.42 层候选/SILK-003/MECH-002 已修，并报
两个 P0，本版逐项修复：

- 真实 .epro 数组布局定版提取：PAD（net index3/layer4/
  坐标6-7/ELLIPSE 尺寸10）、LINE（net3/layer4/坐标5-8/
  线宽9）、VIA（net3/坐标5-6/孔径7/外径8，层跨度未定版
  如实 None）、POLY（layer index4、path index6 命令式
  直线序列全点提取；含弧线等未定版命令不猜、灰灯）。
  此前真实记录 _parse_* 返回 None、POLY 只剩首点、板框
  提取不到；现 40×30mm 真实板框与 VIA 坐标/孔径与
  Gerber 严格吻合（1 mil=0.0254mm）。ARC/pins 仍未定版，
  完整性灰灯保留，不假绿。
- 捷配拼版语义统一：panelization/panel/is_panel 三处
  声明统一判定，`{"enabled": false}` 是显式单板（此前
  误判拼版红）；拼版声明缺失/非法/冲突、板材/已用张数/
  会员状态缺失、已用张数非整数，一律灰灯（此前缺失
  仍判绿、free_possible=true）。捷配判定绿/黄现须声明
  齐全：panelization、material（如 FR4/铝基）、
  coupons_used_this_month、enterprise。
- 新增 tests/test_dot_regression_v045.py（6 个，含 dot
  真实数组原文与拼版探针对照）；MCP SERVER_INFO 同步
  0.45.0。全套 330 个测试通过。真实 .epro 完整提取率
  待 dot 复跑确认，不宣称已全通。

## v0.44（MCP 客户端配置示例 examples/mcp.json）

新增 [`examples/mcp.json`](examples/mcp.json)：Cursor /
Claude Code 通用的 `mcpServers` 配置示例，
`command: python3`，`args` 为 `mcp_server.py` 绝对路径
（占位 `/path/to/CouponGuard/mcp_server.py`）+
`--allow-root` 工程根目录（占位
`/path/to/your-eda-projects`，可重复追加多个）。
把占位换成本机实际路径后复制到 Cursor 的
`.cursor/mcp.json` 或 Claude Code 的 `.mcp.json`；
README MCP 段已加引用与白名单说明。示例 JSON 已校验
可解析，启动参数形状（`python3 mcp_server.py
--allow-root <dir>`）已本地冒烟跑通 `initialize`
（serverInfo couponguard 0.43.0）；**如实标注：
尚未在 Cursor / Claude Code 真机联调**，真实客户端
调用证据待补（见 `docs/MCP_EVIDENCE.md` 待补清单）。
纯示例+文档无代码变更，全套 324 个测试通过。

## v0.43（MCP stdio 真客户端冒烟证据）

本地 stdio 真客户端冒烟实测跑通（2026-12-29）：管道逐行
发送 JSON-RPC，`initialize`（回退协议版本 2025-06-18）→
`tools/list`（check_board/explain_rule/list_rules）→
`tools/call check_board` 查合成样本
`examples/bga-trap.json`，`isError=false`，结论 🔴
命中 SMT-BGA-04 废券级与 PCB-ENIG-FEE 黄灯、带
不能白嫖清单，退出码 0、日志走 stderr。方法与结果
记录在 `docs/MCP_EVIDENCE.md`（含可复现命令）；
**如实标注：这是 stdio 冒烟，不是 Cursor / Claude
Code 等第三方客户端联调**，真实客户端与真实 `.epro`
经 MCP 调用证据待补。`SERVER_INFO` 版本同步
0.39.0 → 0.43.0（`tests/test_mcp_coupon.py` 版本号
断言随之更新），全套 324 个测试通过。

## v0.42（dot 复跑剩余 5 项修复 + 单位定版）

按 dot 20:46 真机复跑回报修复 v0.39 后剩余五项：

- SILK-003：`marker_present=false` 且 `require_marker=true`
  时即使缺角度容差也报红，已知红灯不被缺阈值吞成灰
  （角度红灯同理不被缺标记要求吞）
- MECH-002：只有开孔偏差、缺内壳高度/高度余量时单项
  灰灯，不再凭开孔一项判绿；已知开孔红灯不吞
- 层数下界：禁用 `LAYER` 模板 `use:false` 不计入
  `used_codes`（v0.39 只过滤 `LAYER_PHYS`）；隐藏但启用
  的内层（`visible:false`）仍算
- `.epro` 板框与对象归属：板框 POLY `layer=11` 提取
  （兼容旧候选 7）；文档按 DOCHEAD/DOCTYPE 拆分分类，
  PAD/LINE/VIA 只归实际 PCB 文档，BLOB 同名对象不冒充，
  未提取警告按所属文档报；板框逐 PCB 文档计算不跨板合并
- 捷配文案：官方 DRC 红灯明确为可制造性问题、不等于
  废券或必须付费（CLI/HTML 总结论与费用摘要一致）；
  摘要/下一步/价格来源的平台名随所选券（捷配券说捷配）
- 坐标单位定版：PCB 数组记录 1 单位=1 mil=0.0254mm
  （dot 实测），BoardIR 不再报单位待确认；DRC marker
  pos 单位独立不套用

新增 `tests/test_dot_regression_v042.py`（8 个），
全套 324 个测试通过（原 316 个全过，
`test_dot_evidence.py` 单位断言随定版更新）。

## v0.41（捷配券种官网核对回填）

2026-12-29 在捷配官网
（https://jiepei.com/Activity/newfree.html）核对三档并回填
`coupons.py`，`verified=True` 带 `source_url`/`verified_date`：

| 券种 id | 官网核对条件（2026-12-29） |
|---|---|
| `jiepei240` | 单双面/铝基 5 片、样板费 ≤¥240 |
| `jiepei400` | 四层 3 片、样板费 ≤¥400，企业专享 |
| `jiepei600` | 六层 3 片、样板费 ≤¥600，企业专享 |

共同规则：每月领 2 张、企业每月可用 2 张/非企业 1 张、
当月有效、**不支持拼版**、禁用开源复刻/键盘/工艺品/
洞洞板/无电气连接板、板材不含铜基/高频/HDI/FPC/无卤。
判定同步：400/600 层数不符红、超片数（5/3/3）黄、
拼版（`panelization: true`）红、排除板材
（`material`）红、本月已用达上限
（`coupons_used_this_month`）红；超额计费/叠加仍待核对。
新增 `tests/test_coupons_jiepei_verified.py`（8 个），
旧测试预期随核对更新（verified、600 档 3 片、目录
v0.41）；全套 316 个测试通过。

## v0.40（README 首屏重构 + 证据链索引，纯文档）

首屏改为真实事故开场（0.4mm BGA 废券 + 沉金工艺费自付，
官网核对价 2 层 ¥30 / 4 层 ¥40 / 6 层 ¥50）+ 一句话定位 +
一分钟上手命令（正常板退出码 0、BGA 事故样本退出码 1，
均实测）+ 灯色/退出码速读表；原有内容全部下移保留，
话题 `#嘉立创EDA AI生态热身赛` 保留在标题下。
新增根目录 `EVIDENCE.md` 证据链索引：官网逐券核对
（2026-12-29，已验证）、dot 真机证据（部分验证，字段
定版待复跑）、v0.39 假绿灯修复、MCP（未与真实客户端
联调如实标注）、Benchmark（合成口径不宣称真实检出率），
待确认项逐项列明。无代码变更，全套 308 个测试通过。

## v0.39（dot 真机回归 P0 假绿修复）

按 dot 真实板回归证据（分支
`dot/realboard-panel-evidence-20261229` 三批回报）修复十项假绿：
层数下界禁用模板层 `use:false` 不计、BOTTOM=2 计入；
`.epro` 成员无 `.epru` 后缀时按内容嗅探解析（不再 0 文档）；
PNL-002 分板方式缺失/非法/none 灰灯；SILK/ADV/MECH 任一条
记录核心字段不全灰灯、已知红灯不被未核阈值/不完整条目吞掉、
晶振 cap-only 不崩；选捷配券不套嘉立创 100mm/黑板/沉金费/
经济型 SMT 红线；捷配缺 quantity/board_category/expiry 或
负金额/负片数灰灯（`free_possible` 非 true）；键盘红灯不被
非法到期日覆盖；临期黄灯不再误标加钱项；MCP `checks` 接受
panel/silkscreen/advanced/mech。新增
`tests/test_dot_regression_v039.py`（10 个），全套 308 个测试
通过。预期更新注明：捷配旧用例补齐 quantity/board_category/
expiry 字段、MCP 版本号 0.39.0。

## v0.38（嘉立创券种官网核对回填）

2026-12-29 在嘉立创官网（https://jlc.com/coupons 等页面）
逐条核对券种条件并回填 `coupons.py`：核对到的
`verified=True` 并带 `source_url`/`verified_date`；
彩色丝印券、CNC 券官网查不到现行券种，如实标注、
`verified` 保持 False（活动彩印档另见活动券）；
捷配/活动券仍为记录口径待核对。`--coupons` 目录同步
显示已核对/待核对与来源链接。

| 券种 id | 券 | 官网核对条件（2026-12-29） |
|---|---|---|
| `osp` | OSP 免费打样券 | 1-6 层、尺寸 ≤10x10cm、免费 5 片、样板限量 2 层 ≤20 片/4-6 层 ≤10 片 |
| `enig` | 沉金免费打样券 | 2-4 层及 6 层、**沉金工艺费记录口径为不抵**（2 层 ¥30/4 层 ¥40/6 层 ¥50，未找到官网页面出处；官网称免费沉金，待结算页核实）、尺寸/数量/样板限量同 OSP |
| `general` | 通用券（不限设计软件） | OSP 通用券 1–6 层 / 沉金通用券 2–4 层与 6 层；上月 PCB 实付 ≥¥20 且已发货可领（未达只能领 EDA 专用券）；板级条件同 OSP/沉金券（官网核对 2026-11-17） |
| `color_silkscreen` | 彩色丝印券 | **官网查不到现行**，以券包实际显示为准 |
| `lcsc` | 元器件券（LCSC） | ¥15 券满 ¥16 可用等档位，其余以券面为准 |
| `smt` | SMT 贴片券 | 官网现行盲盒形式，面额以券面为准；经济型红线另查 SMT-* |
| `3d_print` | 3D 打印券 | X 树脂、每月 1 张、模型 ≤100x100x50mm |
| `cnc` | CNC 券 | **官网查不到现行**，以券包实际显示为准 |
| `event` | 活动券（桌面有灵） | PCB ¥20/¥50、元器件 ¥30/¥50、彩印 ¥50，须报名审核（记录口径） |
| `jiepei240/400/600` | 捷配样板券三档 | 官网核对见 v0.41 节（240 单双面铝基 5 片≤¥240、400 四层 3 片≤¥400 企业、600 六层 3 片≤¥600 企业） |

- 判定同步：沉金 6 层由红改黄（工艺费 ¥50 入
  不能白嫖清单）；板框超 100x100mm 红、超免费
  5 片黄、超样板限量红；3D 模型尺寸超上限红
  （JSON `print_size_mm: [长,宽,高]`）；未核对项
  （叠加规则、部分档位金额等）仍标待官网核对
- 新增 `tests/test_coupons_verified.py`（7 个），
  旧测试两处预期随核对结果更新（verified 按券种、
  沉金 6 层适用）；全套 298 个测试通过

## v0.37（FAQ 全券种问答 + 长期维护计划，纯文档）

- `docs/FAQ.md` 新增「全券种问答」节：嘉立创
  9 种 + 捷配 3 档一表说清适用对象与已知要点
  （OSP/沉金不抵工艺费/通用门槛/彩印/元器件/
  SMT 红线/3D 打印/CNC/活动券/捷配三档），
  `--coupons`/`--coupon`/别名/到期日用法、红黄灰
  判定读法、多券叠加未核对不假设能叠、拿错券
  的换券提示；条件为 2026-12 记录整理、
  `verified` 一律为假、待官网核对如实标注
- 新增 `docs/MAINTENANCE.md` 长期维护计划：
  维护优先级（券种规则保鲜 > 解析器真实格式 >
  灰灯纪律 > 接入契约 > 文档）、月/季/年与
  EDA 升级/真实下单触发的维护节奏、规则降级
  回填流程、零依赖与安全边界不回退、真实验证
  积累、降级归档条件、比赛期与比赛后分工；
  个人单人维护无 SLA、没有真实增量不刷版
- README 文档索引同步一条；无代码变更，
  全套 291 个测试通过

## v0.36（贡献指南 + 术语表，纯文档）

- 新增 `CONTRIBUTING.md` 贡献指南：欢迎的贡献
  类型（误报漏报须附 rule_id 与对照证据、规则
  官网核对、真实工程验证、代码、文档）、开发
  环境（Python 3.11+ 零依赖）、提交前自查
  （全套测试/三验收案例退出码/灰灯纪律/阈值
  价格不编造/文档同步/隐私脱敏）、Issue 与 PR
  约定、AI 参与如实披露；许可证以根目录实际
  文件为准，无文件先开 Issue 确认
- 新增 `docs/GLOSSARY.md` 术语表：灯色与退出码、
  券与费用（废券级/加钱项/不能白嫖清单/
  free_possible）、板子与工艺、ERC/DRC/DFM 与
  strict/verified 纪律、工程格式（.epru/.epro/
  BoardIR/完整性标记/单位矛盾）、MCP/zipapp/
  规则引擎；未核对条件如实标注，不替代官方定义
- README 文档索引同步两条；无代码变更，
  全套 291 个测试通过

## v0.35（新手教程 + 错误恢复，纯文档）

- 新增 `docs/TUTORIAL.md` 新手教程：准备（Python
  3.11+ 零依赖/zipapp 离线包）、三验收案例与四色灯/
  退出码口径、工程文件与 JSON 两种输入、下单参数
  补齐、按券判定（`--coupons`/`--coupon`/
  `--coupon-expiry`）、「不能白嫖的部分」读法、
  可选电路检查组、改版复检与智能体接入；命令
  均为仓库真实命令并实测预期，样本标注合成
- 新增 `docs/ERROR_RECOVERY.md` 错误恢复：先冒烟
  区分工具/输入问题，退出码 2（路径/JSON/规则
  文件/券种名）、退出码 3 灰灯来源与补法、红灯
  处理、MCP 白名单与 isError、数据安全边界与
  提 issue 所需信息；出错如实灰灯绝不假绿
- README 文档索引同步两条；无代码变更，
  全套 291 个测试通过

## v0.34（用户访谈 + 插件生态设想，纯文档）

- 新增 `docs/USER_INTERVIEW.md` 用户访谈提纲：
  新手/学生/硬件工程师分层与筛选题、核心问题
  （下单前最怕什么/电路通不通/报告看不看得懂）、
  `demo/` 合成样本试用任务、记录模板与隐私
  授权；访谈听到的价格/阈值只作线索，核对后
  才回填规则
- 新增 `docs/PLUGIN_ECOSYSTEM.md` 插件生态
  设想：规则插件（纯数据）与检查插件（函数）
  两类接口草案、输出契约（灰灯阻断纯白嫖结论、
  价格 unknown 不估算）、沙箱安全硬约束、
  社区贡献流程与落地顺序；页首标注**规划
  未实现**，当前无插件加载代码
- README 文档索引同步两条；无代码变更，
  全套 291 个测试通过

## v0.33（量产/合规/年度复盘，纯文档）

- 新增 `docs/PRODUCTION.md` 量产与小批量：打样
  口径到小批量口径过渡（废券级红灯读作加钱项）、
  BOM 锁定与替代料、一致性清单、成本构成核价
  模板；价格一律去官网计价器实测，不估算
- 新增 `docs/COMPLIANCE.md` 认证与合规提示：
  无线/市电/销售/电池/特殊场景触发清单、设计
  预留（EMC/安规/标签）、自查记录模板；只提示
  不下认证结论，不写未核对的限值与标准编号
- 新增 `docs/RETROSPECTIVE_2026.md` 年度复盘：
  v0.2–v0.32 演进、89 commit/291 测试、dot
  真机证据修正三假设、合成 Benchmark 如实标注、
  X 宣传与审核状态、未完成项与 2027 里程碑
- README 文档索引同步三条；无代码变更，
  全套 291 个测试通过

## v0.32（外壳配合 + 烧录接口检查）

- 新增 `mech.py` 可选检查（`--checks mech`）：
  MECH-001 外壳配合（板框与内腔单边间隙，负间隙
  如实报）、MECH-002 元件高度余量与开孔对位偏差、
  MECH-003 烧录接口（间距/距板边/装壳可达性）
- JSON 字段 `enclosure`/`programming`；显式 `[]`
  表示无外壳/无烧录接口绿灯不适用，缺失/非法
  ⚪ 灰灯不假绿；阈值未与外壳/治具核对 strict
  只报实测，`mech_thresholds` 带 `verified: true`
  才判定；`coupon_impact` 一律 unknown
- 新增 9 个测试，全套 291 个通过（原 282 无一改动）

## v0.31（下单清单 + 领券日历，纯文档）

- 新增 `docs/FINAL_CHECKLIST.md` 下单前最终清单：
  券（券种/到期/捷配禁用类目与企业权益）、板子
  参数、电路通不通、费用核价、灰灯清零或认领
  （退出码 0 放行 / 1 不下单 / 3 逐项认领）、
  下单后记录
- 新增 `docs/COUPON_CALENDAR.md` 月度领券日历：
  嘉立创与捷配各券种每月领券/设计中判定/临期
  检查/月底清点节奏与记录模板；刷新日与有效期
  以官网和券包实际显示为准，不照表猜日期
- FAQ 新增「捷配券」节：三档判定、与嘉立创券
  区别、禁用类目、企业权益未激活、临期处理
- README 文档索引同步两条；无代码变更，
  全套 282 个测试通过

## v0.30（捷配券种 + 券到期判定）

券不止嘉立创一家：`coupons.py` 目录新增捷配三档，
`--coupon jiepei240/jiepei400/jiepei600`（别名 `捷配240`
等）按层数/金额上限/企业权益判定，超上限黄灯自付、
超层数或非企业用企业档红灯不适用；已知条件标注来源
（2026-12-28 捷配账号注册/领券记录整理，待官网核对，
400 档层数对应关系未核实如实标注）。

- **禁用类目红灯**：开源/复刻、键盘、工艺品、洞洞板、
  无电气连接板属捷配禁用类目，JSON 标记
  `is_keyboard`/`craft_board`/`perfboard`/
  `open_source_replica`/`no_electrical_connection` 或
  `board_category` 命中即红灯并提示撤券风险，引导换
  嘉立创券种；未标记不猜类目
- **券到期判定**：目录每券带 `expiry_date` 字段（默认
  `null` 不编造日期），实际券面到期日经 JSON
  `expiry_date` 或 CLI `--coupon-expiry YYYY-MM-DD`
  传入——已过期红灯「此券用不了」、7 天内临期黄灯
  催下单、日期格式非法灰灯；对全部券种生效
- 新增 `tests/test_coupons_jiepei.py`（11 个）；全套
  282 个测试通过（原 271 无一改动）

## v0.29（MCP 接券种参数 + AI 智能体接入指南）

- MCP `check_board` 新增 `coupon` 参数，与 CLI `--coupon`
  同口径：券种 id / 中文名 / 别名（如 `沉金券`）可解析，
  不认识的券种 isError 明确报错（对应 CLI 退出码 2），
  不静默忽略；按所选券判定适用 / 不适用 / 待确认，
  `COUPON-*` finding 并入报告与费用清单（SMT 券借
  SMT-* 红线判定），`cost_breakdown.coupon_type` 与结果
  顶层 `coupon_type` 同步带所选券种，未传为 `null` 且
  不做券种匹配。`SERVER_INFO` 版本升 0.29.0
- 新增 `docs/AGENT_GUIDE.md` AI 智能体接入指南：MCP/CLI
  两种接入、灯色与退出码 0/1/2/3 口径、不能白嫖清单
  读法与决策顺序、用户/智能体两份提示词模板、典型
  工作流；硬性纪律写明禁止编造价格/额度/阈值/官方
  链接，灰灯不等于通过，下单参数与券种不替用户猜
- 新增 `tests/test_mcp_coupon.py`（8 个，含 MCP 与 CLI
  同输入同券种对照）；全套 271 个测试通过
  （原 263 无一改动）

## v0.28（嘉立创券种目录与匹配）

嘉立创的券有很多种，拿错券判定就会误报。新增
`coupons.py` 券种目录 + 匹配，`--coupons` 列目录、
`--coupon <type>` 按所选券判定适用 / 不适用 / 待确认，
finding 并入报告与费用清单，`cost_breakdown` 带
`coupon_type` 供 AI 判断换券还是改版：

| 券种 id | 券 | 已知条件（2026-12-29～31 官网核对 + 记录口径） |
|---|---|---|
| `osp` | OSP 免费打样券 | 1-6 层；通用券（不限设计软件，上月 PCB 实付 ≥¥20）或 EDA 专用券（须嘉立创 EDA 原生设计）任一可用（v1.06 网关） |
| `enig` | 沉金免费打样券 | 2-4 层及 6 层；通用券/EDA 专用券同上；**沉金工艺费待结算页核实**（记录口径不抵：2 层 ¥30/4 层 ¥40/6 层 ¥50；官网称免费沉金） |
| `general` | 通用券 | 不限软件 OSP 1–6 层 / 沉金 2–4 层与 6 层免费券；上月 PCB 实付 ≥¥20（官网核对） |
| `color_silkscreen` | 彩色丝印券 | 仅彩色丝印板 |
| `lcsc` | 元器件券（LCSC） | 曾见 ¥15 券满 ¥16 可用 |
| `smt` | SMT 贴片券 | 经济型准入红线另查 SMT-* |
| `3d_print` | 3D 打印券 | 外壳/结构件，不抵 PCB |
| `cnc` | CNC 券 | 机加工，不抵 PCB |
| `event` | 活动券（桌面有灵） | PCB ¥20/¥50、元器件 ¥30/¥50、彩印 ¥50，须报名审核 |
| `jiepei240` | 捷配样板券 240 档 | 1-2 层/铝基 5 片上限 ¥240，非企业每月可用 1 张，禁用键盘/复刻/工艺品/洞洞板（v0.30） |
| `jiepei400` | 捷配样板券 400 档 | 上限 ¥400，企业权益/层数对应待核对，禁用类目同上（v0.30） |
| `jiepei600` | 捷配样板券 600 档 | 6 层上限 ¥600，企业专享，禁用类目同上（v0.30） |

- 已知条件标注来源与日期；osp/enig/general/lcsc/smt/
  3d_print 与捷配三档已于 2026-12-29～31 官网核对
  （`verified=True`），其余券种与额度/叠加规则仍为记录
  口径待核对，不编造
- 缺数据灰灯待确认（如 OSP/沉金券既缺 `eda_native` 又
  缺上月 PCB 实付金额/订单是否已发货（`prior_month_shipped`），
  无法判断是通用券还是 EDA 专用券），
  已知条件不满足红灯「此券不适用」并给换券建议；
  JSON 可选字段：`eda_native` / `prior_month_paid_cny` /
  `prior_month_shipped` / `order_amount_cny` / `color_silkscreen` /
  `event_registered` / `print_model` / `cnc_model`
- 新增 `tests/test_coupons.py`（11 个）；全套 263 个
  测试通过（原 252 无一改动）

## v0.27（社区运营计划 + 完整性检查设计，纯文档）

- 新增 `docs/COMMUNITY_PLAN.md`：社区运营月计划——
  四周节奏（冷启动/真实化证据/案例教程/提交冲刺）、
  GitHub/X/立创社区渠道分工、评论与 issue 反馈闭环、
  指标只记真实值不预填，红线含不刷 star、合成
  口径不冒充真实、审核通过前不发社区帖
- 新增 `docs/INTEGRITY_CHECKS.md`：电源/信号完整性
  检查设计稿（PI-001~007 / SI-001~006 规划清单、
  数据来源与灰灯降级、实现顺序），明确标注
  **待实现**——未落地代码、阈值待核对，不宣称
  已具备完整性检查能力
- README 文档索引同步两条；无代码变更，
  全套 252 个测试通过

## v0.26（差分对/晶振/热管理/ESD/测试点检查、券种目录与匹配）

- 新增 `advanced.py`，CLI `--checks advanced` 五条规则：
  ADV-001 差分对（P/N 长度偏差 skew——可直接给或由
  两线长度推算——与对内间距实测）、ADV-002 晶振
  （距主控距离/负载电容/保护环有无实测）、ADV-003
  热管理（单器件功耗/散热过孔数/铜皮面积/温升实测）、
  ADV-004 ESD（外接接口 TVS 有无与距连接器距离实测）、
  ADV-005 测试点（数量/直径/间距实测，列表或汇总对象
  均可）；显式 `[]` 表示无差分对/无晶振/无发热器件/
  无外接接口/无测试点不适用
- JSON 输入字段 `diff_pairs` / `crystal` / `thermal` /
  `esd` / `test_points`；字段缺失/非法一律 ⚪ 灰灯，
  阈值未与官网/数据手册核对 strict 只报实测
  （`advanced_thresholds` 带 `verified: true` 才判定
  红黄绿：最大值类超限红、最小值类不足红、临界黄、
  缺保护环/TVS 红），对免费券影响未核对不下结论——
  这组主要查电路能不能稳定点亮
- 新增 `tests/test_advanced.py`（11 个）；全套 252 个
  测试通过（原 241 无一改动）

## v0.25（丝印/阻焊开窗/极性朝向检查）

- 新增 `silkscreen.py`，CLI `--checks silkscreen` 三条规则：
  SILK-001 丝印（线宽/字高/距焊盘/距板边实测最小值，
  列表或汇总对象均可）、SILK-002 阻焊开窗（开窗单边
  余量——可直接给或由开窗/焊盘宽度推算——与阻焊桥宽
  实测）、SILK-003 极性朝向（极性标记有无、朝向角与
  期望角偏差实测，角度环绕处理）；显式 `[]` 表示无
  丝印/无开窗/无极性器件不适用
- JSON 输入字段 `silkscreen` / `solder_mask_openings` /
  `polarity`；字段缺失/非法一律 ⚪ 灰灯，阈值未与官网
  核对 strict 只报实测（`silkscreen_thresholds` 带
  `verified: true` 才判定红黄绿：最小值类临界黄、
  缺极性标记/朝向偏差超容差红），对免费券影响未核对
  不下结论
- 新增 `tests/test_silkscreen.py`（9 个）；全套 241 个
  测试通过（原 232 无一改动）

## v0.24（评论回复话术 + 发布流程，纯文档）

- 新增 `docs/COMMENT_REPLIES.md`：X/GitHub/社区评论
  高频问题（保证免费/省多少钱/官方关系/隐私/MCP
  接入/灰灯/误报漏报/检出率/AI 参与）回复话术，
  与 WORDING.md 口径一致，不刷量不互赞
- 新增 `docs/RELEASE_PROCESS.md`：版本发布流程
  （发布前全套测试/三验收/demo/zipapp 冒烟/文档同步，
  网页分批上传注意事项，发布后 CI 核对，热修复/回滚）
- FAQ 新增「X 反馈预答」节：免费板成品示例、纯白嫖
  不保证、发给 AI 智能体的方式、与官方 DRC 关系、
  反馈入口
- 无代码变更；全套 232 个测试通过

## v0.23（拼板/邮票孔/板边/定位孔检查）

- 新增 `panel.py`，CLI `--checks panel` 四条规则：
  PNL-001 拼板结构（行列/分板方式识别，单板显式声明
  `panelization: false` 不适用）、PNL-002 邮票孔
  （孔径/孔距/数量实测）、PNL-003 板边/工艺边
  （工艺边宽/铜皮距板边实测）、PNL-004 定位孔
  （`mounting_holes` 孔径与孔边距实测，无定位孔写 `[]`）
- JSON 输入字段 `panelization` / `mounting_holes` /
  `copper_edge_clearance_mm`；字段缺失/非法一律 ⚪ 灰灯，
  阈值未与官网核对 strict 只报实测（`panel_thresholds`
  带 `verified: true` 才判定红黄绿），拼板对免费券影响
  未核对不下结论
- 新增 `tests/test_panel.py`（9 个）；全套 232 个
  测试通过（原 223 无一改动）

## v0.22（参数级改板建议 + 核价 SOP + M1 检查表）

- `cost_breakdown` 每项新增 `fix_detail`：`target_param`
  （改哪个参数）/`suggested`（改到什么范围）/
  `side_effects`（副作用）/`recheck_command`（复检命令）；
  已知规则参数级映射，未知规则如实回退 fix_hint，
  不保证改完必免费（以复检与下单页为准）；CLI 报告
  「不能白嫖的部分」同步显示参数级一行
- 新增 `docs/PRICE_CHECK_SOP.md`：AI 拿 non_free_items
  去嘉立创官网计价器核差价/整单价的 SOP（填参/截图/
  回填/异常处置/提示词模板），价格核不到写未核到、
  禁止估算；计价器字段【待核对】
- 新增 `docs/M1_CHECKLIST.md`：2027-01-11 里程碑验收
  检查表，证据留空、三档判定、未达标处置
- 新增 `tests/test_fix_detail.py`（3 个）；全套 223 个
  测试通过

## v0.21（zipapp 离线打包 + 评审现场预案）

- 新增 `tools/build_zipapp.py`：生成 `dist/couponguard.pyz`
  单文件（内嵌全部顶层模块 + `rules.toml` + demo 四色灯
  样本/manifest，`__main__` 入口 `--demo` 断言退出码
  0/0/1/3 与最严重灯色，其余参数透传 CLI）；构建后自动
  冒烟（四色灯 + 异目录绿样本验内嵌规则），失败不产出
  假绿包；时间戳固定，同源码重复构建字节一致
- `load_rules` 默认路径在归档内时读内嵌 `rules.toml`；
  显式 `--rules` 指向不存在文件仍退出码 2，不偷换内嵌版
- 新增 `docs/DEMO_FALLBACK.md` 评审现场预案（出发前检查、
  3 分钟主线、断网/无 Python/设备全挂三级保底、翻车应对）；
  FAQ 补单文件包、演示包合成标注与隐私条目
- 新增 `tests/test_zipapp.py`（3 个）；全套 220 个测试通过
  （原 217 中 1 条 zipfile 白名单断言随内嵌规则更新）

## v0.20（不能白嫖的部分结构化）

项目就两部分，互不洗白：

1. **纯白嫖判定**（打样费用）：免费券会不会失效、经济型
   SMT 接不接、哪些项要自付。不能纯白嫖时把「不能白嫖
   的部分」逐项列准，交给 AI 判断改版消除还是接受付费、
   去嘉立创官网计价器核要加多少钱。
2. **电路通**（电气正确性）：ERC（I2C 地址/上拉/电源短路/
   悬空）、电源静态校核（线宽/压降/去耦）、走线质量与
   官方 DRC 聚合。电路红灯不算不能白嫖，费用全绿也不
   等于电路通，两边结论分别看。

- 新增 `cost_breakdown.py`：`build_cost_breakdown(findings,
  bill=None)` 输出 `free_possible`（`True` 可纯白嫖 /
  `False` 不能 / `None` 待确认，灰灯绝不假绿）、
  `non_free_items`（废券级 `voucher_void` + 加钱项
  `surcharge`，逐项 `rule_id/item/reason/category/price/
  price_source/fix_hint/ai_decision_hint`）、
  `unknown_items`（可能影响免费的待确认项）、
  `summary_for_ai`（中文一句话）与计数/`next_step_for_ai`
- **价格纪律**：未与嘉立创官网当期下单页核对的价格一律
  `price={"kind": "unknown", ...}`，不编造金额、不拿 0
  冒充免费；只有 `--bill` 价格快照 `verified` 且未过期
  时才透传账单行金额/区间。加多少钱由 AI/用户拿
  `non_free_items` 去官网计价器按当期选项核
- CLI 报告新增「不能白嫖的部分」节；`--json` 改为对象
  `{findings, cost_breakdown}`（旧版裸 findings 列表，
  `demo/run_demo.py` 已适配两种）；MCP `check_board` 结果
  同步带 `cost_breakdown`；HTML 报告同步该节
- 新增 `tests/test_cost_breakdown.py`（9 个）；全套
  217 个测试通过（原 208 无一改动）

## v0.19（隐私说明 + 立项跟进 + 副屏联动）

- **隐私一句话：工程文件只在本机解析，不上传、无遥测、
  无账号**（[PRIVACY.md](PRIVACY.md) 逐项对照代码核实，
  未实现的在线更新/统计标规划）
- 新增 `docs/APPROVAL_FOLLOWUP.md`（立项审核跟进：状态/
  电话确认话术/红线自查，审核通过前不发社区帖）与
  `docs/CROSS_PROMO.md`（与 ESP32-P4 副屏联动叙事：
  真实案例来源、双活动分工、表述边界）
- 无代码变更；全套 208 个测试通过

## v0.18（演示数据包 + 安全二轮复审）

- 新增 `demo/` 演示数据包：绿/黄/红/灰四样本 JSON
  （全合成标注 `synthetic: true`，预期灯色与退出码
  0/0/1/3）、`demo/manifest.json`（来源/sha256/预期）、
  `demo/run_demo.py` 一键复现（先验 hash，再子进程跑
  四样本断言退出码/灯色/rule_id，报告写 `demo/output/`）
- 安全二轮复审（`docs/SECURITY_REVIEW.md`）：逐入口对照
  代码 + 实测复现，4 项必修全修——终端转义/换行伪造
  报告行（`safe_text` 统一清洗）、孤代理崩溃、FIFO
  输入永久阻塞（只认普通文件）、TOML 配置无大小上限
  （16MB）；ZIP/MCP 白名单/HTML 转义等一轮防护复核成立
- 新增 `tests/test_security_review2.py`（9 个）与
  `tests/test_demo.py`（2 个）；全套 208 个测试通过
  （原 197 无一改动）

## v0.17（Issue 模板 + 英文摘要 + 性能回归）

- 新增 `.github/ISSUE_TEMPLATE/` 四模板：`bug.yml`（版本/
  环境/输入类型/复现命令/实际与期望，脱敏提醒）、
  `false-report.yml`（误报/漏报/灯色不对，必填 rule_id +
  报告原文 + 下单页/官方 DRC 对照证据，灰灯不算误报）、
  `rule-question.yml`（阈值疑问，官方出处可选填、核对后
  回填 verified）、`feature.yml`（真实场景先行，不复刻
  官方 DRC 定位），及 `config.yml`（保留空白 Issue，
  FAQ/README 入口链接）
- 新增 `README.en.md` 一页英文摘要：定位/功能/快速开始/
  退出码/已知局限，页首标注**中文 README 为权威版本**，
  保留 `#嘉立创EDA AI生态热身赛` 话题
- 新增 `tests/test_perf.py`（2 个）：合成 2000 元件 `.epru`
  解析与 2000 焊盘×2000 过孔盘中孔几何计时回归，阈值
  刻意宽松（30s/15s，本机亚秒级）只抓数量级退化，
  不作基准宣称；几何用例同时断言 20 处盘中孔判定正确
- 无检查逻辑变更；全套 197 个测试通过（原 195 + 新增 2）

## v0.16（CI + 更新日志 + 文案规范 + 底板实测预案）

- 新增 GitHub Actions CI（`.github/workflows/test.yml`）：
  push/PR 触发、Python 3.11/3.12 矩阵、零第三方依赖，
  标准库 unittest 跑全套 + 三验收案例退出码断言（0/1/1），
  并断言收集测试数 ≥195
- 新增 `tests/test_unittest_adapter.py`：本仓测试是裸
  `test_` 函数，`unittest discover` 默认只收集 TestCase
  会跑 0 个假绿；适配层用 `load_tests` 协议逐个包装，
  `tmp_path` 注入临时目录，unittest 实跑 195 个
- 新增 `CHANGELOG.md`（v0.2–v0.16 逐版条目）、
  `docs/WORDING.md`（对外文案规范：必备要素/禁用表述/
  指标口径）、`docs/BASEBOARD_TEST_PLAN.md`（副屏扩展
  底板真实工程实测预案，对照表留空待填不预设结果）
- 无检查逻辑变更；全套 195 个测试通过（unittest 实跑）

## v0.15（MCP 接下单参数与盘中孔几何 + 路线图/项目页文案）

- MCP `check_board` 接下单参数：`solder_mask`/
  `surface_finish`/`layers`/`board_thickness_mm` 顶层传
  或放 `order_params` 对象（schema 带枚举）；与 CLI v0.13
  同口径——MCP 参数 > 输入文件字段/工程推断（仅层数），
  缺失 ⚪ `ORDER-PARAMS` 灰灯不猜默认值，溯源进结果
  `order_params`、finding 与报告「下单参数溯源」
- 显式参数非法走 isError：枚举外阻焊色/表面处理、层数/
  板厚越界、顶层与 `order_params` 同字段冲突、
  `order_params` 未知键/非对象；board dict 内未知值仍
  灰灯待确认（向后兼容）；大小写规范化（Black→black、
  osp→OSP）
- MCP 盘中孔几何判定：IR/board 带 `pads`/`vias` 时自动
  圆心距判定（完全落入 🔴/部分重叠 🟡/填孔未知 ⚪），
  几何异常降灰灯；无几何输入保持原语义
- 新增 `docs/ROADMAP.md`（v1.0 定义 7 条门禁、里程碑、
  不做清单）与 `docs/PROJECT_PAGE.md`（立创开源项目页
  文案定稿，含 `#嘉立创EDA AI生态热身赛` 与已知局限，
  不暗示官方背书）；FAQ 补 v0.13 下单参数/盘中孔条目
  与 MCP 下单参数说明
- 新增 `tests/test_mcp_order_via.py`（12 个）；全套 195 个
  测试通过（原 183 无一改动）

## v0.14（文档：规则核对手册 + 真实 Benchmark 规范 + 视频素材）

- 新增 `docs/RULE_VERIFICATION_HANDBOOK.md`：7 条券/SMT
  规则、DFM 几何阈值、ERC/电源、价格快照逐条列核对
  页面【待确认页面】/核对字段（含边界方向）/截图命名/
  回填流程；未实地核实不附拼凑链接，数字不编造
- 新增 `docs/REAL_BENCHMARK.md`：真实样本来源准入、
  预登记防预设结果、脱敏、SHA-256 冻结、严格口径
  与合成指标并列呈现，真实指标为空表待填
- 新增 `docs/VIDEO_ASSETS.md`：现在能录与等 dot 复跑
  的素材分界、14 张截图清单、约 3 分钟分镜，
  合成样本须标注不冒充真实工程
- README 文档索引补齐三份新文档；无代码变更，
  全套 183 个测试通过

## v0.13（下单参数输入 + 盘中孔几何判定）

- 新增 `order_params.py`：`--solder-mask`/`--surface-finish`/
  `--layers`/`--board-thickness` 与 `--order-config` TOML
  （顶层键或 `[order]` 表，示例 `examples/order-config.toml`）；
  优先级 CLI > 配置 > 输入文件字段/工程推断（层数只认
  LAYER_PHYS 铜层计数，铜层代码数只是下界不冒充确切层数）
- **禁止静默默认**：四项任一缺失报 ⚪ `ORDER-PARAMS` 灰灯
  （无红灯退出码 3），其余检查照常；配置未知键/错类型/
  非法值退出码 2 不静默忽略；参数溯源（值+来源）进报告
  与 `--json`；层数与工程不一致报 `ORDER-LAYERS-CONFLICT`
  （🟡，小于铜层下界 ⚪），判定仍按下单值；层数为工程
  推断时 🟡 提示核对
- 新增 `via_in_pad.py`：IR/JSON 带 `pads`/`vias` 坐标+半径
  时圆心距判定盘中孔——完全落入（d+r≤R）🔴 废券级、
  部分重叠 🟡、相切不报、图层不一致不配对（MultiLayer
  贯穿）；填孔状态未知附加 ⚪ `PCB-VIA-IN-PAD-FILL`，
  已填孔仍报盘中孔（填孔本身是特殊工艺）；数据不全/
  `geometry_complete=false` ⚪ 灰灯，已检出重叠照常报；
  均匀空间网格配对避 O(n²)，与暴力两两结果一致有测试
- 几何判定替代「盘中孔状态无法确认」占位灰灯；用户自报
  `via_in_pad=true` 红灯保留不被几何洗白；无几何输入
  保持原语义。示例 JSON 补显式 `board_thickness_mm`
- 新增 `tests/test_order_via.py`（17 个）；全套 183 个
  测试通过（原 166 无一改动）

## v0.12（文档落地：FAQ + 阈值溯源 + 提交倒计时）

- 新增 `docs/FAQ.md`：用户上手（安装、四色灯、退出码
  0/1/2/3、`.epro`/`.epru` 输入、灰灯含义、与官方 DRC
  关系、MCP `--allow-root` 接入、报错排查、信/不信边界）；
  券规则官方数字未核对处标【待核对】不编造
- 新增 `docs/THRESHOLD_TRACEABILITY.md`：rules.toml 来源
  字段 schema（含 verified/verified_date/source_url/
  source_quote 回填字段）、官网核对记录模板、verified
  回填流程、未 verified 灰灯纪律；核对记录暂为空，
  7 条规则与 DFM 阈值、价格均待官网核对
- 新增 `docs/SUBMISSION_COUNTDOWN.md`：2026-12-29 至
  2027-02-12 逐周清单、关键路径、三里程碑 go/no-go、
  2027-02-04 内部冻结建议；春节假期与提交窗口标待核对
- README 文档索引补齐三份新文档；无代码变更，
  全套 166 个测试通过

## v0.11（dot 真机证据修复：DRC 嵌套树 + .epru/.epro 解析）

依据 dot 在嘉立创 EDA 专业版 V4.1.140 的真机证据修复
（样本为按证据结构构造的合成数据，非真实导出）：

- 官方 DRC 归一化支持真机形态 `{passed, details}` 嵌套
  分类树递归展开（2 分类 4 叶子得 4 条），叶子保留
  pos/globalIndex/errorObjType/errorInfo/objs，rule_id 为
  `OFFICIAL-<分类>`（Clearance=间距、Physical=物理）；
  count 与实际叶子数不一致、passed 与 details 矛盾时
  附加 ⚪ 灰灯；旧扁平形态保持兼容；去重用 globalIndex/
  原始 pos 区分叶子，不误合并
- 解析器新增 `.epru` 数组记录（DOCHEAD/CANVAS + 数组行）：
  COMPONENT/ATTR 关联位号/Value/Footprint/Supplier Part/
  Manufacturer Part，NET/PAD 网络，LINE 走线（候选布局
  尽量提取），PAD/VIA 坐标，BoardOutline（layer 7）板框
  包围盒（3937.01 单位→100mm），实际用到的铜层候选；
  布局不识别的记录计数告警灰灯，`nets/traces/pads/vias`
  带完整性标记，pins 未提取如实标注
- `.epro`/`.epro2` ZIP 工程包安全只读：拒绝路径穿越
  成员名，成员数/单成员/总解压大小上限，只解析 `.epru`
  与 `project2.json`，`.epsb` 二进制只计数，绝不落盘；
  `.eprj2`（SQLite）明确不解析并灰灯说明
- CLI/MCP 自动识别 `.epru`/`.epro`/`.epro2`/`.eprj2` 输入；
  ERC/trace/DFM 消费完整性标记，提取不完整不假绿/假红
- 单位当时如实标注矛盾（0.1 mil 表述 vs 板框反推
  0.0254mm/单位）；v0.42 dot 实测定版 1 单位=1 mil，
  旧表述撤回
- 新增 `tests/test_dot_evidence.py`（15 个）；全套 166 个
  测试通过。完整真实工程仍待 dot 复跑验证

## v0.10（合成变异 benchmark + 安全与局限）

- 新增 `benchmark/`（纯标准库）：`mutators.py` 18 个变异
  算子（板框超限/黑板 4 层/阻焊改黑/沉金/盘中孔/BGA 0.4/
  引脚间距/微型封装/删上拉/I2C 地址冲突/电源短路/悬空
  电源脚/线宽改窄/压降/去耦过远/锐角/stub/缩颈），
  SEED=20270212 确定性，每个返回变异副本 + 期望
  rule_id/灯色，不修改输入
- `metrics.py`：Precision/Recall/F1/漏检率/FPR/GRAY 占比，
  严格口径 GRAY 不算 TP，比例附 Wilson score 95% CI
  （含 0/n、n/n 边界，分母 0 报 None 不编造）
- `runner.py`：`examples/normal.json` 合成富集正样本 +
  4 层绿板变体，逐算子变异后调用现有检查判定，输出
  JSON + Markdown；`python3 -m benchmark.runner` 复现
- 合成实测（`benchmark/RESULTS_SYNTHETIC.md`）：正样本基线
  全绿，36 个变异样本 TP=34、FN=2（均为 stub 阈值未核对
  strict 灰灯，如实计漏检）、FP=0，Recall 0.944
  [0.819, 0.985]、GRAY 占比 0.003；合成口径，
  不宣称真实检出率，真实工程空表待 dot 验证后填
- README 新增「安全与局限」节（非官方、不替代官方 DRC
  与下单审核、阈值价格待核对、真实工程待 dot、灰灯含义、
  MCP 路径白名单）
- 新增 `tests/test_benchmark.py`（16 个）；全套 151 个测试通过

## v0.9（硬化：假绿灯传播链逐项核实）

对抗审查推演 24 条逐项对照真实代码：真问题修复，推演不成立的
写证明性测试（`tests/test_hardening.py`，37 个；全套 135 个）。

- 聚合假绿：空 `components`/未检元件/非法元件记录 ⚪；
  空报告/非法 level 不得全绿（文本与 HTML 同步）；非法层数
  （2.9/-1/99）、未知阻焊色/表面处理 ⚪，哑光黑纳入黑板规则；
  球距/引脚间距 NaN/负数/异常大值 ⚪；退出码新增 `3`
  （无红有灰），输入错误优雅退出码 2 不抛 traceback
- 规则文件：字段错类型（阈值/priority/severity/rule_id/meta）、
  过期规则整体 ⚪ 退出码 2，不部分生效；同 rule_id 未决冲突
  ⚪（既有设计，测试证明）
- 解析器：流式读 + 文件/行数/单行上限截断警告、深嵌套 JSON 与
  NaN 字面量降坏行、坏编码警告、BOM 容忍；工程目录内符号链接
  指向外部的文档跳过（防路径穿越）；坏行/截断/警告经
  `IR-PARSE-WARNINGS` 进 findings 灰灯，不只躺在 warnings 里
- ERC/电源/DFM/trace：`4k7` 解析修正（曾截成 4000）、
  `0x144` 不截成 `0x14`、地址表外带地址器件参与冲突检查、
  在场但非法的温升/铜厚不再静默套默认值、DFM 非法条目不吞、
  负阈值 strict ⚪、走线 segments 段数不符 ⚪、零长度段 ⚪、
  stub 锚点网格索引防平方爆炸
- 账单：负价/NaN 价一律未知、快照 `verified` 须严格布尔、
  未生效快照降级、NaN 球距不再判可经济型、SMT 灰灯不被吞
- HTML/DRC 桥：XSS 全转义证明性测试（含属性上下文）、非法价格
  不渲染、官方结果文本截断、去重保留更严重者（官方黄灯不得
  覆盖自有红灯/灰灯）
- MCP：`path` 白名单根目录 + 符号链接解析判定、单行请求
  1M 字符上限、深嵌套请求不崩、结果带 `verdict`/`has_unknown`
- 推演不成立：Zip Slip（全仓无解压代码）、mil→mm 换算
  （0.0254 精确）、阈值恰等于边界（板框 100 🟢/BGA 0.4 🔴/
  引脚 0.4 不红）均有证明性测试

## v0.8（走线质量 + 官方 DRC 聚合桥骨架）

- 新增 `trace.py`：DFM-TRC-001 锐角/酸液陷阱（内夹角
  <90° 🟡、<45° 🔴，135° 不报，角度为几何事实直接判定）、
  DFM-TRC-002 stub 残桩（端点度数 1、snap 1e-3mm、不在
  焊盘/过孔附近；长度阈值未核对 strict ⚪ 只报实测端段长）、
  DFM-TRC-003 线宽突变/缩颈（相邻段宽度比 <0.5 🟡，只有
  整线宽度时 ⚪）；CLI `--checks trace`，缺 `traces` 灰灯、
  空列表绿
- 新增 `drc_bridge.py`：`probe_lceda()` 探测 `lceda-pro`
  候选名并跑 `--help`（超时/非零退出结构化降级不抛异常）；
  `normalize_official_findings()` 容忍 list / 含
  findings|errors|results 键的 dict / 单条 dict，归一化为
  `OFFICIAL-` 前缀 Finding 并中文归因（间距/短路/未连接/
  锐角等，未知类别保留原文）；`dedupe_findings()` 按
  类别+层+坐标量化去重、官方优先
- CLI 新增 `--official-drc` 与 `--official-drc-json <path>`，
  默认关、行为不变；DRC 命令接口未实机确认前如实 ⚪ 灰灯
  「未运行官方 DRC」，不编造命令名，待 dot 实机验证接通
- 新增 `tests/test_drc_trace.py`（19 个）；全套 98 个测试通过

## v0.7（DFM 几何模块 + 文档）

- 新增 `dfm.py`：DFM-VIP-01 盘中孔孔边距、DFM-AR-01 环宽、
  DFM-SMB-01 阻焊桥、DFM-FID-01 MARK 点四子项，EPS=1e-6mm
  临界判定（<T 🔴、=T 🟡、>T 🟢）；CLI `--checks dfm`
- 阈值全符号 T 待官方核对：strict 默认未核对阈值输出 ⚪
  `GRAY(UNVERIFIED_RULE)` 阻断绿灯，调用方显式传入 verified
  阈值（JSON 的 `dfm_thresholds`）才判定；缺几何字段灰灯
  带 reason 枚举，绝不假绿
- 新增 `docs/COMPETITOR_DIFF.md` 与 `docs/VIDEO_SCRIPT.md`
- 新增 `tests/test_dfm.py`（13 个）；全套 79 个测试通过

## v0.6（HTML 报告 + MCP + SMT 账单）

- 新增 `html_report.py`：`render_html(findings, bill, meta)` 单文件
  离线报告，内嵌 CSS、无外链、`html.escape` 防注入，计数卡/明细表/
  账单表/灰灯清单/打印样式；CLI `--html <path>` 输出，默认行为不变
- 新增 `mcp_server.py`：纯标准库 JSON-RPC over stdio，
  initialize/tools/list/tools/call 分发，工具 check_board（board dict
  或 .eprj3/JSON 路径，可选 checks/bill）/explain_rule/list_rules；
  协议错误 -32601/-32602、工具错误 isError、日志走 stderr；
  协议版本待官方核对，握手兼容降级
- 新增 `billing.py`：SMT 三态准入（理由关联 rule_id）+ 账单行
  （关联 Finding/rule_id）；Money/PriceRange/UnknownPrice，
  未知价不冒充 0、区间传播；价格快照字段齐全但为占位
  （verified=False，无价格数字），过期快照降级 ⚪；CLI `--bill`
- 新增 `tests/test_html_mcp_billing.py`（18 个）；全套 66 个测试通过

## v0.5（ERC + 电源静态校核原型）

- 新增 `erc.py`：ERC-I2C-001 地址冲突（器件库含 SHT40 0x44、
  BMP280 0x76/0x77、BH1750 0x23/0x5C、MAX17048 0x36、DS3231 0x68
  +EEPROM 0x57，待数据手册核对）、ERC-I2C-002 上拉缺失（无上拉 🔴、
  阻值不在 1k-10k 🟡）、ERC-PWR-001 电源短路、ERC-PIN-001 悬空引脚
  （power_in/input 🔴、NC/被动 🟡）
- 新增 `power.py`：PWR-WIDTH-001 IPC-2221 线宽反解
  （I=k·ΔT^0.44·A^0.725，外层 k=0.048/内层 0.024）、
  PWR-DROP-001 压降 R=ρL/(W·t)（ρ=1.68e-8，>5% 🔴、>3% 🟡）、
  PWR-DECOUPLE-001 去耦距离（>5mm 🟡、缺失 🔴、缺坐标 ⚪）、
  PWR-BQ25640-001 充电路径与外围存在性（待数据手册核对）
- CLI 新增 `--checks erc,power`，默认不启用，v0.4 行为不变；
  启用后结果并入报告与退出码（🔴 退出码 1）
- BoardIR 暂无 nets/pins/走线字段：工程输入启用检查时报 ⚪ 灰灯
  说明待真实工程字段，不假绿；零/负/非法输入同样灰灯
- 新增 `tests/test_erc.py`（14 个）与 `tests/test_power.py`（11 个）；
  全套 48 个测试通过

## v0.4（第 2 周：规则引擎 TOML 化）

- 新增 `rules.toml`：7 条规则（板框、黑板层数、沉金费、盘中孔、
  BGA 球距、引脚间距、微型封装）的阈值/文案/券影响全部外置，
  每条带 `source` 与 `effective_from`；`--rules` 可指定规则文件
- 冲突消解：priority 高优先 → effective_from 新优先 →
  voucher_void > surcharge > unknown；未决冲突降 ⚪ 灰灯
- 规则文件缺失/损坏/缺字段时整体降 ⚪ 灰灯、stderr 明确报错、
  退出码 2，不崩溃、不假绿
- 0.4mm 浮点边界用 1e-9mm 容差：BGA 球距恰 0.4 判红、
  引脚间距恰 0.4 不判红、板框恰 100mm 判绿
- 新增 `tests/test_rules_engine.py`（11 个用例）；全套 23 个测试通过

## v0.3（第 1 周：.eprj3 离线解析器原型）

- 新增 `eprj3_parser.py`：读工程目录 / `.eprj3` 索引 / 单个 `.epcb2`/`.esch2`，
  容错解析记录行（标准 `head||body|`、空内层删除、纯 JSON 行、坏行计数）
- 最终一致性归约：同 id 按 ticket 大者胜，删除行移除图元
- BoardIR 提取：文档清单、元件与 ATTR 属性、板框估算、层数候选、
  unknowns/warnings 如实标注，`--dump-ir` 输出机器可读 JSON
- CLI 自动识别输入类型；工程里无封装/间距属性的元件汇总报 ⚪ 待确认
- `check()` 对缺失的阻焊色/表面处理也报 ⚪ 待确认（此前不报），
  黑板层数未知同样降级灰灯

## v0.2（Gemini 审查后修改）

- 沉金费不再写死金额，改为"券不覆盖、随面积/层数浮动、以当期下单页为准"
- 每条规则带 rule_id 和券影响分级（废券级 / 加钱项 / 待确认）
- `--mode pcb_only`：只打 PCB 不走 SMT 时不误报 BGA 红线
- 脏数据（缺失/字符串/非法尺寸）降级为 ⚪ 待确认，不给假绿灯
- `--json` 输出机器可读报告，可接 CI / Agent 工作流
