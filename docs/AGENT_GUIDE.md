# CouponGuard AI 智能体接入指南

#嘉立创EDA AI生态热身赛

本文给**调用 CouponGuard 的其他 AI 智能体**（以及把工程交给
智能体检查的用户）看：怎么接入、怎么读结果、哪些话绝对不能
说。CouponGuard 查两件事：**能不能纯白嫖**（嘉立创免费打样
券会不会失效、不能白嫖的部分有哪些）+ **电路通不通**
（ERC / 电源 / 官方 DRC 聚合等）。它是非官方工具，不替代
嘉立创官方 DRC 与下单审核，报告全绿不等于官方一定接单或
免费券一定可用。

## 两种接入方式

### 方式一：MCP（推荐，智能体原生调用）

```bash
python3 mcp_server.py            # stdio JSON-RPC，纯标准库
python3 mcp_server.py --allow-root <工程目录>   # path 在仓库外时追加白名单
```

工具三个：

| 工具 | 用途 |
|---|---|
| `check_board` | 查一块板：`board`（参数 dict）或 `path`（JSON / `.epro` / `.epru` / `.eprj3` 工程路径）二选一 |
| `explain_rule` | 按 `rule_id` 查规则条目（阈值/文案/券影响/来源） |
| `list_rules` | 列全部规则摘要 |

`check_board` 可选参数：

- `mode`：`smt_econ`（默认，含经济型 SMT 红线）/ `pcb_only`
  （只查 PCB 免费范围）
- `checks`：`["erc", "power", "dfm", "trace"]` 子集，默认不启用
- `bill`：`true` 附 SMT 三态准入与费用账单
- 下单参数 `solder_mask` / `surface_finish` / `layers` /
  `board_thickness_mm`：顶层传或放 `order_params` 对象。
  **下单选项不在工程文件里，必须由用户确认后传入**；缺失报
  灰灯，不许替用户猜默认值。枚举/取值非法直接报错（isError）
- `coupon`：所选嘉立创券种，id / 中文名 / 别名均可
  （`osp` / `enig` / `general` / `color_silkscreen` / `lcsc` /
  `smt` / `3d_print` / `cnc` / `event`，如 `"沉金券"`）。
  按所选券判定适用 / 不适用 / 待确认；不认识的券种报错，
  不许换个券种蒙混。不传则不做券种匹配

结果字段：`report`（中文报告文本）、`findings`（逐条
`level` / `rule_id` / `item` / `detail` / `advice` /
`coupon_impact`）、`cost_breakdown`（不能白嫖清单，见下）、
`coupon_type`（所选券种标准 id，未传为 `null`）、
`order_params`（下单参数值+来源溯源）、`verdict` /
`has_red` / `has_unknown`。

`path` 只允许白名单根目录内（默认当前目录 + 仓库目录，
`--allow-root` 或环境变量 `COUPONGUARD_MCP_ROOTS` 追加），
路径穿越会被拒绝——这是安全设计，不要试图绕过，让用户把
工程放进允许目录或追加白名单。

### 方式二：CLI（脚本 / CI / 无 MCP 环境）

```bash
python3 couponguard.py project.epro --json          # 机器可读输出
python3 couponguard.py project.epro --coupon enig --json
python3 couponguard.py --coupons                   # 券种目录
python3 couponguard.py board.json --checks erc,power,dfm,trace,panel,silkscreen,advanced
python3 couponguard.py project.epro --solder-mask black --surface-finish ENIG --layers 4 --board-thickness 1.6
```

`--json` 输出对象 `{findings, cost_breakdown}`（不是裸列表）。
CLI 的 `--checks` 比 MCP 多 `panel` / `silkscreen` /
`advanced` 三组（拼板、丝印/极性、差分对/晶振/热管理/ESD/
测试点），需要这三组时走 CLI。

## 怎么读结果

### 灯色

| 灯 | 含义 | 智能体该怎么做 |
|---|---|---|
| 🟢 green | 该项在免费范围内 / 适用 | 可继续，但不等于整板免费，看其余项 |
| 🟡 yellow | 注意或费用待确认项（不预判券适用或已自付；沉金工艺费记录口径与官网称免费沉金冲突，待结算页核是否 0 元） | 明确告诉用户按实际券面与结算页核实，金额待核（见价格纪律） |
| 🔴 red | 废券级 / 电路硬伤 / 此券不适用 | 必须改版或换券，不许建议直接下单 |
| ⚪ unknown | 查不了 / 待确认（缺数据、阈值未核对、提取不全） | **绝不等于通过**；向用户索取缺失数据或标注待确认 |

### CLI 退出码

| 退出码 | 含义 |
|---|---|
| `0` | 全绿或仅黄灯（已知自付项） |
| `1` | 有红灯 |
| `2` | 输入 / 规则文件 / 参数错误（整体灰灯，未执行检查） |
| `3` | 无红灯但有灰灯待确认——**不得把灰灯当通过放行** |

MCP 没有退出码，看 `verdict`（red > unknown > yellow >
green）与 `has_red` / `has_unknown`；工具报错走
`isError=true`，先修参数再重试，不要把报错当检查结论。

### 不能白嫖清单 cost_breakdown

- `free_possible`：`true` 可纯白嫖 / `false` 不能 /
  `null` 待确认（有灰灯时不给假绿）
- `non_free_items`：不能白嫖的逐项清单（废券级
  `voucher_void` 在前、加钱项 `surcharge` 在后），每项含
  `rule_id` / 原因 / `fix_hint` / 参数级 `fix_detail`
  （改哪个参数、改到多少、副作用、复检命令）
- `unknown_items`：待确认项，补数据后复检
- `summary_for_ai` / `next_step_for_ai`：一句话结论与下一步
- `coupon_type`：本次按哪张券判定

决策顺序：先看能不能按 `fix_detail` 改版消除（改完必须
复检，`rule_id` 消失才算消除，不保证改完必免费）；改不了
或不值得改的，拿清单去嘉立创官网计价器核加多少钱，再让
用户决定认加钱还是换券（流程见
[计价器核价 SOP](PRICE_CHECK_SOP.md)）。电路通问题
（ERC/电源/DRC）与费用问题互不洗白：免费但电路不通、
电路通但废券，都不能下单。

## 价格纪律（硬性，禁止编造）

- **禁止编造任何价格、额度、有效期、阈值数字。** 清单里
  `price.kind == "unknown"` 就是不知道，加多少钱只能去
  嘉立创官网计价器 / 下单页实测，或让用户看券面确认
- 沉金工艺费、SMT 费用、券面额/门槛等未官方核对的数字，
  一律说「待官网核对」，不许用「大概 ¥xx」冒充结论；
  历史记录值（如元器件券曾见 ¥15 满 ¥16）必须标注
  「曾见记录，当期以券面为准」
- 核到价格后回填时注明来源与时间；核不到就如实说核不到，
  不许估算、不许拿 0 元当免费
- 同理禁止编造：官方规则出处链接、竞品功能、检出率、
  「保证免费 / 保证点亮」之类承诺。CouponGuard 的
  benchmark 是合成样本口径，不许宣称真实工程检出率

## 提示词模板

用户把工程交给智能体时，可直接发这段：

```text
用 CouponGuard 检查我的嘉立创 EDA 工程 <路径>：
1. 先问我下单参数（阻焊颜色/表面处理/层数/板厚）和打算用哪张券，
   不要替我猜；我没定的就留空，让它报灰灯。
2. 调用 MCP check_board（或 CLI --json），带上 coupon 和 checks。
3. 按红/黄/灰逐项汇报：能不能纯白嫖、不能白嫖的每一项是什么、
   怎么改能免掉、电路有没有硬伤。
4. 价格不知道就说不知道，去官网计价器核，不许编造金额。
5. 灰灯不等于通过；改完版必须复检，rule_id 消失才算解决。
```

智能体自身的系统提示可加这段：

```text
你调用 CouponGuard 做投板前审查。纪律：
- 灰灯（unknown）= 待确认，绝不当通过；退出码 3 / verdict=unknown
  时先补数据复检，不许建议下单。
- 红灯（废券/电路硬伤/此券不适用）必须改版或换券。
- 禁止编造价格、额度、阈值、官方链接；price unknown 就去
  官网计价器核或如实标注待核对。
- 下单参数与券种由用户确认，不替用户猜默认值。
- 改版后复检验证，不口头宣布已解决。
```

## 典型工作流

1. 用户给工程路径 + 下单参数 + 券种（缺的先问，问不到留空）
2. `check_board`（或 CLI `--json`）跑一遍，读
   `verdict` / `cost_breakdown`
3. 有红灯：按 `fix_detail` 给改版方案，用户改完复检，
   直到红灯消失
4. 有灰灯：列出缺什么数据（下单参数、`eda_native` 标记、
   元件清单等），补齐复检；补不齐的明确标注待确认风险
5. 只有黄灯/加钱项：拿 `non_free_items` 去官网计价器核
   差价，汇报「改版省多少 vs 认加钱多少」，用户拍板
6. 全绿：汇报「在已查范围内未发现废券/硬伤」，同时提醒
   仍须跑官方 DRC、以下单页审核与券面条件为准

## 隐私与边界

- 工程文件只在本机解析，不上传、无遥测（见
  [隐私说明](../PRIVACY.md)）；智能体不要把工程内容发往
  第三方服务，汇报时注意脱敏（账号、路径、UUID 不外发）
- 券种条件为 2026-12 账号/活动记录整理，未逐条官网核对
  （`verified` 一律 False），下单前以嘉立创当期页面与
  券面为准；发现条件变化请提 issue 附对照证据
- 真实工程字段提取仍有待确认项（灰灯），属如实标注，
  不是故障；不要为了凑绿灯改规则或阈值
