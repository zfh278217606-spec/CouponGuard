# CouponGuard 用户上手与 FAQ

#嘉立创EDA AI生态热身赛

CouponGuard 是下单前的免费打样工艺风险检查器：读嘉立创 EDA
工程文件或板子参数 JSON，输出红/黄/绿/灰分级的中文报告，
告诉你免费券会不会失效、哪些项要多付钱、哪些项查不了待确认。
它是非官方个人工具，不替代官方 DRC 与下单审核。

## 安装

环境要求：Python 3.11+（用到标准库 `tomllib`），零第三方依赖，
无需 pip 安装任何包。

```bash
git clone https://github.com/zfh278217606-spec/CouponGuard.git
cd CouponGuard
python3 couponguard.py examples/normal.json   # 冒烟测试，应全绿、退出码 0
```

没有 git 时也可以直接下载仓库压缩包解压后运行，命令相同。

一键安装（v0.63 脚本，2026-12-31 在 Windows 11 + Windows PowerShell
5.1.22621 实测通过：下载单文件 `.pyz` → sha256 校验 → `--demo`
四色灯自检 → 生成 `couponguard.cmd` → 加入当前用户 PATH）：

```powershell
# Windows（PowerShell 5.1 与 7 均可；也可下载后 .\install.ps1，脚本带 UTF-8 BOM）
irm https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.ps1 | iex
```

```bash
# macOS / Linux（2026-12-31 在 Windows Git Bash 的 POSIX sh 实测跑通
# v1.06.0：下载→sha256→--demo→生成 couponguard 启动器→--version；
# Linux/macOS 原生系统未实测）
curl -fsSL https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.sh | sh
```

不想克隆仓库时用单文件离线包（v0.21 zipapp，内嵌模块、
`rules.toml` 与 demo 样本，仍需 Python 3.11+）：

```bash
python3 tools/build_zipapp.py            # 在仓库里构建 dist/couponguard.pyz（自带冒烟）
python3 dist/couponguard.pyz --demo     # 绿/黄/红/灰四合成样本一条命令复现
python3 dist/couponguard.pyz project.epro --checks erc,power
```

`.pyz` 拷到任何机器断网可跑；显式 `--rules` 指向不存在的
文件仍如实报错退出码 2，不会偷换内嵌规则假绿。

## 第一次运行

```bash
# 板子参数 JSON（手动填参数，见 examples/ 三个案例）
python3 couponguard.py examples/bga-trap.json

# 嘉立创 EDA 工程
python3 couponguard.py project.epro        # .epro 工程包（推荐）
python3 couponguard.py board.epru          # 单个 .epru 文档
python3 couponguard.py <工程目录>           # 旧 .eprj3 文件夹工程
python3 couponguard.py <工程目录> --dump-ir # 附带输出 BoardIR JSON 排查提取结果

# 附加检查（默认不启用，显式开启）
python3 couponguard.py project.epro --checks erc,power,dfm,trace
python3 couponguard.py examples/bga-trap.json --bill              # 附 SMT 账单
python3 couponguard.py examples/bga-trap.json --html report.html  # 单文件离线 HTML 报告
python3 couponguard.py board.json --official-drc-json drc.json    # 聚合官方 DRC 结果 JSON
```

## 四色灯是什么意思

| 灯 | 含义 | 你该做什么 |
| --- | --- | --- |
| 🔴 红 | 废券级/硬伤：免费券失效或经济型 SMT 不接 | 改设计（换封装、缩板框等），或接受付费渠道 |
| 🟡 黄 | 费用/临界待确认：按明细核实实际券面、结算金额与工艺，不预判券可用 | 看金额与券面是否可接受，或按 fix_hint 改省钱 |
| 🟢 绿 | 该项在免费范围内 | 无需处理 |
| ⚪ 灰 | 查不了/待确认：数据缺失、字段提取不到、阈值未核对 | **不等于通过**。看报告里写明的缺什么，补数据或人工核对 |

每条 Finding 带 `rule_id`（如 `SMT-BGA-04`）、券影响分级
（废券级/加钱项/待确认）和中文修复建议。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全绿或仅黄灯（已知自付项） |
| `1` | 有红灯 |
| `2` | 输入/规则文件错误，整体灰灯，未执行检查 |
| `3` | 无红灯但有灰灯待确认 |

CI/脚本集成时注意：退出码 `3` 不得当通过放行——灰灯意味着
有项目没查成，不是查过了没问题。

## 输入格式说明

- **`.epro` / `.epro2`**：嘉立创 EDA 专业版工程包（ZIP）。
  工具只读成员不落盘，拒绝路径穿越成员名，成员数/大小有上限，
  只解析 `.epru` 与 `project2.json`，二进制符号库只计数。
- **`.epru`**：单个文档的数组记录（JSON Lines，首字段为类型字符串）。
- **`.eprj3` 文件夹工程**：旧格式，含 `sch/`、`pcb/`、`panel/` 子目录。
- **`.eprj2`**：SQLite 工程库，当前明确不解析，报灰灯说明；
  请在 EDA 里导出 `.epro` 再检查。
- **板子参数 JSON**：手动填板框、层数、阻焊色、表面处理、
  元件封装/球距等字段，格式见 `examples/` 三个案例；也可含
  `components`/`nets`/`pins`/`power`/`traces` 等字段供
  ERC/电源/DFM/trace 检查消费。

提取纪律：元件球距/引脚间距只认工程属性里显式写明的 pitch 值，
不从封装名猜；阻焊色、表面处理是下单选项、不在工程文件里，
工程输入时这两项报灰灯，需在下单页自行确认（或用 JSON 输入补齐）。

## 下单参数与盘中孔（v0.13）

**为什么工程都画完了，还报阻焊色/表面处理灰灯？**
这两项（以及层数、板厚）是下单选项，不在工程文件里，
工具不猜默认值（不默认绿板/OSP/1.6mm）。显式传入后
相关规则才判定，缺失报 ⚪ `ORDER-PARAMS` 灰灯
（无红灯时退出码 3），其余检查照常：

```bash
python3 couponguard.py project.epro --solder-mask black \
    --surface-finish OSP --layers 2 --board-thickness 1.6
python3 couponguard.py project.epro --order-config examples/order-config.toml
```

按 CLI 参数 > `--order-config` TOML > JSON 输入字段的优先级读取。
在报告的「下单参数溯源」或 JSON 的 `ORDER-PARAMS.provenance` 中可查看来源。
工程的 `LAYER_PHYS` 计数可能合并多个 PCB 的记录。只有候选计数时，
层数值仍为空，层数检查为灰灯。核对目标板后可用 `--layers` 声明层数，
也可以在 MCP 的 `order_params.layers` 中填写。声明与候选不符时
`ORDER-LAYERS-CONFLICT` 提示 🟡，低于工程中观察到的铜层代码数时
提示 ⚪，判定仍按声明值。配置键名或类型错误时退出码为 2。

**盘中孔是怎么判的？**
输入（工程 IR 或 JSON）带 `pads`/`vias` 坐标+半径时做
圆心距几何判定，默认启用：过孔完全落入焊盘按层数分档（v1.02
官网核对 2026-12-16/2026-12-22）：**6 层及以上盘中孔为出厂标配
且免费 → 绿**；**双面/四层盘中孔属收费服务项（2026-12-22 起
暂停接单）→ 红废券级**；单层、3/5 层或层数缺失/非法 → 灰灯
待确认。部分重叠（孔咬到焊盘边缘）🟡、相切不报；图层不一致
不配对（MultiLayer 贯穿）。双面/四层的填孔状态只有数据里显式
标注 `filled` 才认：检出盘中孔但填孔未知附加 ⚪ 灰灯，已填孔
仍报红（收费项）。几何数据不全或提取不完整
（`geometry_complete=false`）报 ⚪ 灰灯，已检出的重叠照常报。
无几何输入时保持原语义：JSON 省略 `via_in_pad` 键=无盘中孔，
显式 `null`=无法确认灰灯，自报 `true` 按层数分档（6 层绿、
双面/四层红），不被几何结果洗白。

## 灰灯为什么这么多

灰灯是如实标注，不是故障。常见来源：

1. **下单选项不在工程里**：阻焊色、表面处理、盘中孔工艺选择。
2. **字段提取不完整**：PAD/LINE/VIA/NET 字段布局与坐标单位
   仍在真实工程复跑定版中，提取不完整时相关规则灰灯并写明缺什么。
3. **阈值未对官网核对**：DFM 几何阈值、SMT/沉金价格等未经
   官方逐项核对的，strict 默认只报实测值、阻断绿灯，
   核对流程见 [THRESHOLD_TRACEABILITY.md](THRESHOLD_TRACEABILITY.md)。
4. **规则冲突/规则文件损坏**：同 rule_id 未决冲突、规则过期或
   字段错类型时整体或单条降灰灯，绝不部分生效假绿。

## 与官方 DRC 的关系

两者互补，不互相替代：

- 官方 DRC 查电气/几何规则（间距、未连接、短路等），
  不查「免费券还有效吗、经济型 SMT 接不接、要多付多少钱」。
- CouponGuard 查工艺与费用风险，并可聚合官方 DRC 结果做中文
  归因（`--official-drc-json` 喂官方结果 JSON，嵌套分类树
  递归展开逐叶子成 Finding）。从本工具直接调用官方 DRC 的
  通道尚未接通，`--official-drc` 如实报灰灯「未运行官方 DRC」。
- 下单前仍须跑官方 DRC，并以下单页审核结果为准。
  报告全绿不等于官方一定接单或免费券一定可用。

## MCP 接入（给 AI Agent 用）

```bash
python3 mcp_server.py                       # stdio JSON-RPC
python3 mcp_server.py --allow-root <工程目录>  # 追加允许读取的根目录
```

- 工具：`check_board`（board dict 或工程路径，可选
  `checks=[erc,power,dfm,trace]`、`bill=true`）、
  `explain_rule`、`list_rules`。
- **下单参数（v0.15）**：`check_board` 可顶层传
  `solder_mask`/`surface_finish`/`layers`/
  `board_thickness_mm`，或放 `order_params` 对象
  （同字段两处冲突、未知键、枚举非法返回 isError，
  不静默忽略）；缺失报灰灯不猜默认值，溯源进结果
  `order_params` 与报告。board/IR 带 `pads`/`vias`
  几何时自动判定盘中孔，与 CLI 同口径。
- **路径白名单**：`check_board` 的 `path` 只允许白名单根目录内
  （默认当前工作目录 + 仓库目录）。工程在别处时用
  `--allow-root <dir>`（可多次）或环境变量
  `COUPONGUARD_MCP_ROOTS` 追加；符号链接解析后判定，
  `../` 与绝对路径穿越一律拒绝。
- 结果含 `verdict`/`has_unknown`：`has_unknown=true` 表示有灰灯，
  Agent 不得把灰灯总结成「检查通过」。
- 协议版本与 2025-06-18 MCP 官方规范已逐项核对（23 项，见
  `docs/MCP_PROTOCOL_CHECK.md`），握手版本不一致时回退共同版本。
  真客户端联调：官方 MCP Inspector CLI（`--cli`，tools/list 与
  tools/call 均 rc=0）与 Codex CLI 0.166 端到端（模型自动调
  `couponguard/check_board` 并正确报 SMT-BGA-04 红灯，Python
  3.13/Windows，详见 `docs/MCP_EVIDENCE.md`）；Codex 无头需在
  `[mcp_servers.couponguard]` 下加 `default_tools_approval_mode =
  "approve"`。真实 `.epro` 经 MCP 调用仍待 dot 证据。

## 报错排查

| 现象 | 原因与处理 |
| --- | --- |
| 退出码 2，提示规则文件错误 | `rules.toml` 缺失/损坏/字段错类型/规则过期。恢复仓库原版，或用 `--rules <path>` 指定正确文件；工具此时整体灰灯，不会假绿 |
| 退出码 2，输入文件不存在/坏 JSON | 检查路径；JSON 里的 NaN/Infinity 字面量会被拒绝，改成正常数字或 null |
| 退出码 3，一堆灰灯 | 见上「灰灯为什么这么多」；先看每条灰灯写明的缺失原因 |
| `.eprj2` 报灰灯 | SQLite 工程库不解析，在 EDA 里导出 `.epro` |
| 元件封装/间距 unknown | 工程属性里没有显式 pitch 或可识别封装；工具不从封装名猜球距，这是防假绿设计 |
| MCP 报路径被拒绝 | 工程不在白名单根目录内，加 `--allow-root <工程目录>` 重启 server |
| `--checks` 报不认识的检查 | 可选值只有 `erc,power,dfm,trace`，逗号分隔无空格 |
| 下单参数报灰灯/退出码 3 | 阻焊色/表面处理/层数/板厚未传全，见上「下单参数与盘中孔」；不传不猜默认值 |
| 账单金额全是待确认 | 当前无经官网核对的价格数字，未知价不冒充 0；以当期下单页为准【待核对】 |

## 信什么、不信什么

**可以信的**：

- 红灯的废券级判定逻辑（规则在 `rules.toml` 可逐条审查，
  每条带 rule_id 与修复建议）；1360 个自动化测试覆盖
  规则引擎、解析器、ERC/电源/DFM/trace、HTML/MCP/账单、
  硬化与真实格式证据修复。
- 灰灯的诚实性：查不了就说查不了，退出码 3 阻断假通过。
- `.epro` 解析的安全边界：只读、不落盘、拒绝路径穿越与超限。

**不要盲信的**：

- 券规则的具体数值：`rules.toml` 12 条中 11 条已于 2026-12-31
  按嘉立创官网在线核对（《PCB免费打样规则及领券使用教程》：
  板框上限/下限、层数、板厚、阻焊颜色、阻抗不支持、沉金面积
  ≤20% 与单面板；《SMT贴片：可贴工艺/数量/交期/收费介绍》：
  经济型 BGA <0.5mm、IC pin 间距 <0.4mm、<0402 封装；官方通知
  2026-12-16 / 2026-12-22：盘中孔 6 层及以上标配免费、双面/四层
  收费且暂停接单），其余（沉金工艺费金额）来自 2026-12 下单
  踩坑与公开规则整理，**尚未逐条与官网当期下单页核对【待核对】**，
  官方政策变化时以官网为准；核对进度见
  [THRESHOLD_TRACEABILITY.md](THRESHOLD_TRACEABILITY.md)。
- 任何金额：沉金费、SMT 差价当前一律待确认，不写死数字。
- benchmark 检出率：合成变异样本口径，只验证逻辑自洽，
  不代表真实工程检出率。
- 真实工程解析完整性：格式与 DRC 树已部分验证，字段布局与
  坐标单位仍在复跑定版，提取不完整处灰灯。

## 演示包与隐私

**演示包样本是真的吗？** `demo/` 与 `.pyz --demo` 的
绿/黄/红/灰四样本全部合成构造、非真实工程导出，样本内
带 `synthetic: true`，`manifest.json` 登记来源与 sha256；
用途是评审/新用户一条命令复现四种结论与退出码
（0/0/1/3），不代表真实工程检出率。评审现场断网/翻车
保底见 [DEMO_FALLBACK.md](DEMO_FALLBACK.md)。

**我的工程文件会被上传吗？** 不会。工程只在本机解析，
无遥测、无账号、HTML 报告无外链，MCP 只走 stdio +
路径白名单；逐项对照代码核实见 [PRIVACY.md](../PRIVACY.md)。
反馈问题时也别贴完整工程，附脱敏的命令、退出码与
报告原文即可（去掉账号、token、工程 UUID）。

## X 反馈预答（宣传帖常见问题）

**免费板能做成什么成品？** 100×100mm 内的免费板加
几十块模块就能做桌面数据副屏（ESP32-P4 触摸屏 +
自研扩展底板）、新年烟花板（灯珠动画 + 整点报时）、
充电坞母板、带屏键盘底座等能点亮、能摆桌面的小成品；
CouponGuard 查的是这块板下单前会不会废券/加钱、
以及有限静态电气提示，不负责画板本身，也不确认电气导通或制造放行。

**用了就保证纯白嫖吗？** 不保证。绿灯只表示本次已检查范围内未报告红、灰或黄灯；不能纯白嫖时报告列「不能白嫖的部分」
（废券级/加钱项、参数级改法），价格未官网核对标
unknown，拿清单去计价器核差价，最终以下单页为准。
有灰灯（退出码 3）就是还有待确认项，别当通过；任何灯色都不表示可下单或制造通过。

**怎么发给我的 AI 智能体？** MCP 接入（见上「MCP
接入」节，注意 `--allow-root`）或 CLI `--json`：
结果含 findings 与 cost_breakdown，AI 据此判断改板
还是认加钱。工程文件只在本机解析，不上传。

**和官方 DRC 什么关系？** 互补不替代：官方查电气/
几何违规，本工具补免费券条件、工艺加钱项、ERC/电源
静态检查，并聚合官方 DRC 结果。下单前仍须跑官方 DRC。

**是官方工具吗？** 不是，个人参赛作品，规则整理自
公开信息与真实踩坑，阈值/价格待官网逐条核对
【待核对】，见 THRESHOLD_TRACEABILITY.md。

**试用出问题去哪反馈？** GitHub Issues（见下「反馈」），
附输入类型、命令、退出码、报告原文（脱敏）；
误报漏报附 rule_id 与对照证据。评论区高频问题的话术
与口径见 [COMMENT_REPLIES.md](COMMENT_REPLIES.md)。

## 全券种问答（v0.28 嘉立创 + v0.30 捷配）

**到底覆盖哪些券？** 嘉立创 9 种 + 捷配 3 档，
一条命令列全目录（适用对象/已知与未知条件/来源）：

```bash
python3 couponguard.py --coupons
python3 couponguard.py board.json --coupon osp        # 按所选券判定
python3 couponguard.py board.json --coupon 沉金券      # 中文别名也行
python3 couponguard.py board.json --coupon jiepei240 \
    --coupon-expiry 2026-12-31                        # 带券面到期日
```

| 券种 id | 适用对象 | 已知要点（2026-12 记录，待官网核对） |
| --- | --- | --- |
| `osp` | PCB 打样（OSP） | 1-6 层；通用券（不限设计软件，上月 PCB 实付 ≥¥20 且已发货可领）或 EDA 专用券（须嘉立创 EDA 原生设计）任一可用即可：原生工程皆可，非原生仅通用券（官网核对 2026-11-17） |
| `enig` | PCB 打样（沉金） | 2-4 层及 6 层；通用券/EDA 专用券同上；**沉金券按政策适用 🟢**（官网 65083：符合限定沉金券范围应抵扣至 0 元）；沉金工艺费实际结算未证，单列 `PCB-ENIG-FEE` 🟡 待核（`impact=unknown`，记录口径 2 层 ¥30/4 层 ¥40/6 层 ¥50 未找到官网页面出处），`free_possible=null`，请结算页核对是否 0 元 |
| `general` | PCB 免费打样（不限设计软件） | OSP 通用券 1–6 层 / 沉金通用券 2–4 层与 6 层；上月 PCB 实付 ≥¥20 且已发货可领；板级条件同 OSP/沉金券（官网核对 2026-11-17） |
| `color_silkscreen` | 彩色丝印工艺 | 仅选了彩印的板子；额度等未知 |
| `lcsc` | 立创商城元器件 | 曾见 ¥15 满 ¥16，以券面为准 |
| `smt` | SMT 贴片 | 经济型红线（官网核对 2026-12-31）：BGA 球径间距 <0.5mm、IC pin 间距 <0.4mm、<0402 不接 |
| `3d_print` / `cnc` | 3D 打印 / CNC 订单 | 不抵 PCB；拿 PCB 参数查会报灰灯待确认 |
| `event` | 活动参赛项目 | 桌面有灵记录 PCB ¥20/¥50、器件 ¥30/¥50、彩印 ¥50，须报名审核 |
| `jiepei240/400/600` | 捷配样板 | 见下「捷配券」节 |

**条件写这么细，是官网核对过的吗？** 嘉立创 OSP/沉金/通用/SMT
券与捷配三档的核心条件已于 2026-12-29～31 按官网页面核对
（`verified=True`，条件里标「官网核对」+ 日期）；3D 打印/CNC/
立创商城/活动参赛等券种与额度、有效期、叠加规则仍来自
2026-12 账号领券/活动页记录，标「待官网核对」，不编造金额/日期。
下单前以各平台当期页面与你券包里的券面为准，核对流程见
[THRESHOLD_TRACEABILITY.md](THRESHOLD_TRACEABILITY.md)。另据官方
2026-12-16 通知（《PCB免费打样规则变更通知 | 相关限制取消》，
<https://www.jlc.com/portal/factoryVisitDetails/65741>）：已取消
「1-4 层板领取沉金券需完成嘉立创题库考试」与「6 层板（沉金+
盘中孔工艺）强制晒图」两项要求；65083 页面与券面文案仍写
晒图/考试，按较新的通知执行，账号额度维度本工具不判。

**为什么 5 片仍提示出货方式待确认？** 数量和拼板是两个独立选项。
检查嘉立创 OSP、沉金或通用券时，板子 JSON 中的 `quantity`（或
`pieces`）只表示片数。请按实际选择填写 `is_panel`，单片出货填
`false`，拼板填 `true`。缺一项时，工具不会推定符合免费条件。

**数量不是 5 片会怎样？** 官网 Q5 排查顺序写明「数量是否为 5…
任一项超出，券即不可用」，免费范围表与 6 层券规则也都是「数量
5 片」。v1.03 起嘉立创 OSP/沉金券 `quantity != 5`（多于或少于
5 片）判 🔴 废券级不适用；超出样板限量（2 层 ≤20 片、4-6 层
≤10 片）仍先按「不属样板订单」判红。旧版 6–10 片判黄灯
「超出部分大概率自付」与官网 Q5 不符，已更正。

**判定结果怎么读？** 已知条件明确不满足 🔴
「此券不适用」并给换券建议（进「不能白嫖的
部分」废券级清单）；缺数据 ⚪ 灰灯待确认，绝不假绿
（如 OSP/沉金券既没标 `eda_native` 也不知道上月
PCB 实付是否 ≥¥20 或订单是否已发货——上月实付达
¥20 且订单已发货（`prior_month_shipped: true`）可领
通用券，原生与否无所谓；非原生 + 上月未达 ¥20
或未发货才判红走 EDA 专用券）；
沉金券按政策 🟢 适用（官网 65083：符合限定范围应
抵 0 元）；沉金费实际结算未证，只在 `PCB-ENIG-FEE`
单列 🟡 待核（不计加钱项、`free_possible=null`），
去结算页核是否 0 元；喷锡按 Q6 不在免费券范围。不认识的券种名直接
退出码 2 并列可选值，不静默忽略。MCP
`check_board` 的 `coupon` 参数同口径（v0.29）。

**多张券能叠加吗？** 叠加/互斥规则未官网核对，
工具不替你假设能叠：一次按一张券判定
（`--coupon` 单选），`cost_breakdown.coupon_type`
记录所选券种；想比两张券就各跑一遍对比
「不能白嫖的部分」，最终以各平台下单页
实际抵扣为准。

**券过期/临期怎么查？** 目录不预置到期日。把券面日期按
`YYYY-MM-DD` 填入 CLI `--coupon-expiry`、MCP `coupon_expiry`
或 JSON 的 `expiry_date` / `coupon_expiry_date`。
已过期 🔴、7 天内临期 🟡、格式非法或多个日期冲突 ⚪。
即使两处日期相同，也要核对第三处。若已有其他废券原因，仍保留红灯。
每月领券/清点节奏见
[月度领券日历](COUPON_CALENDAR.md)；没有现成
工程不要为烧券赶工。

**拿错券查会怎样？** 这正是按券判定的意义：
比如沉金板拿 OSP 券、非原生工程且上月实付 <¥20
（只能领须原生的 EDA 专用券）、键盘板拿捷配券，
都会红灯并提示换哪种券或
改什么参数（参数级改法见报告 `fix_detail`），
而不是笼统报一个「不能免费」。

## 捷配券（v0.30）

**捷配券也能查吗？** 能，`--coupon jiepei240` /
`jiepei400` / `jiepei600`（别名 `捷配240` 等），
按层数/金额上限/企业权益判定适用与否。已知条件
来自 2026-12-28 账号注册/领券记录整理，待官网
核对；400 档层数对应关系未核实，报告会如实标注。

**捷配和嘉立创券有什么不同？** 捷配样板券按金额
上限抵扣（240 档 1-2 层/铝基 5 片上限 ¥240，
非企业每月可用 1 张，已知记录），大板更划算；
但禁用类目多：开源/复刻、键盘、工艺品、洞洞板、
无电气连接板命中即红灯并提示撤券风险，这类板
请换嘉立创券种。JSON 里用 `is_keyboard` /
`craft_board` / `perfboard` / `open_source_replica` /
`no_electrical_connection` 或 `board_category` 标记，
未标记工具不猜类目。

**企业档券领了就能用吗？** 不一定。企业权益
未激活时用企业档下单可能不适用，工具对非企业
用企业档报红灯；先在捷配会员中心确认激活状态
再排期，不要先画完板再发现用不了。

**券快过期了怎么办？** 把券面到期日传进来：
`--coupon-expiry YYYY-MM-DD`（或 JSON `expiry_date`），
已过期红灯「此券用不了」、7 天内临期黄灯催下单。
每月领券/用券节奏见
[月度领券日历](COUPON_CALENDAR.md)，下单前逐项
核对见 [下单前最终清单](FINAL_CHECKLIST.md)。
没有现成工程时不要为烧券赶工，过期作废记一笔
原因即可。

## 反馈

问题与建议请走 GitHub 仓库 Issues
（https://github.com/zfh278217606-spec/CouponGuard ）；
反馈时附上输入类型（.epro/.epru/JSON）、命令、退出码与
报告原文（注意脱敏：不要贴账号、token、工程 UUID）。
