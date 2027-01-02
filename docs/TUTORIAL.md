# CouponGuard 新手教程

#嘉立创EDA AI生态热身赛

CouponGuard 是投板前的可追溯工艺风险检查工具：读嘉立创 EDA
工程文件或板子参数 JSON，输出红/黄/绿/灰分级的中文报告，
分列制板券与工艺限制、费用待确认项和有限电气静态提示；任何灯色都不确认实际下单、制造放行或电气导通。
本教程所有命令均为仓库真实命令，可直接复制运行；示例样本
（`examples/`、`demo/`）均为合成数据，不是真实工程。它是非官方
个人工具，不替代官方 DRC 与下单审核。

## 第 0 步：准备

环境要求：Python 3.11+（用到标准库 `tomllib`），零第三方依赖，
无需 pip 安装任何包。

```bash
git clone https://github.com/zfh278217606-spec/CouponGuard.git
cd CouponGuard
python3 --version        # 确认 3.11 或更高
```

没有 git 时也可以直接下载仓库压缩包解压后运行，命令相同。
不想克隆时可用单文件离线包（v0.21 zipapp，仍需 Python 3.11+）：

```bash
python3 tools/build_zipapp.py            # 构建 dist/couponguard.pyz（自带冒烟）
python3 dist/couponguard.pyz --demo     # 绿/黄/红/灰四合成样本一条命令复现
```

## 第 1 步：跑通三个验收案例

先用自带案例确认工具在你机器上正常，并认识四色灯：

```bash
python3 couponguard.py examples/normal.json
# 预期：结论 🟢 本次已检查范围内未报告红、灰或黄灯，退出码 0（实际券资格、费用、服务、下单、制造与电气须分别核实）

python3 couponguard.py examples/bga-trap.json
# 预期：结论 🔴，SMT-BGA-04 经济型 SMT 不支持红灯 + PCB-ENIG-FEE
# 沉金工艺费黄灯，退出码 1

python3 couponguard.py examples/oversize-black.json
# 预期：结论 🔴，BRD-SIZE-100 超尺寸红灯 + PCB-BLK-2L
# 四层非绿油废券级红灯（官网核对：单/四/六层仅绿油），退出码 1

python3 demo/run_demo.py
# 预期：绿 0 / 黄 0 / 红 1 / 灰 3 四样本全部符合预期，
# 报告写入 demo/output/
```

灯色口径：🟢 本次已检规则未报告该项红、灰或黄灯；🟡 已知费用或需留意事项，按明细复核，不等于确认加钱或券适用；
🔴 本次已检范围内的风险或服务限制，须区分具体规则范围；⚪ 查不了/待确认，
**灰灯不等于通过**；任何灯色都不是实际下单、制造、电气导通或安全认证。

退出码口径：`0` 本次 findings 无红/灰（可含黄）；`1` 有红灯；`2` 输入/规则错误；
`3` 无红但有灰灯。脚本里用退出码判断时别把 `3` 当成功。

## 第 2 步：检查你自己的板子

两种输入任选其一：

```bash
# 方式一：嘉立创 EDA 工程文件（离线解析，不联网、不上传）
python3 couponguard.py project.epro
python3 couponguard.py project.epru
python3 couponguard.py project.epro --dump-ir   # 看解析出的 BoardIR

# 方式二：手动填的板子参数 JSON（字段照 examples/ 三个案例抄）
python3 couponguard.py my-board.json
```

下单选项（阻焊颜色/表面处理/层数/板厚）不在工程文件里，缺失
会报 ⚪ `ORDER-PARAMS` 灰灯、不猜默认值。补齐方式：

```bash
python3 couponguard.py project.epro \
  --solder-mask black --surface-finish OSP \
  --layers 2 --board-thickness 1.6

# 或写进配置文件（示例见 examples/order-config.toml）
python3 couponguard.py project.epro --order-config examples/order-config.toml
```

参数按 CLI > 配置文件 > JSON 输入字段的优先级读取。报告会
打印每项的来源。工程铜层计数仅用于核对，缺少层数声明时仍为灰灯。

## 第 3 步：按你手里的券判定

嘉立创与捷配的券有很多种，先看目录，再按券判定：

```bash
python3 couponguard.py --coupons        # 列全部券种后退出，退出码 0
python3 couponguard.py my-board.json --coupon osp
python3 couponguard.py my-board.json --coupon 沉金券
python3 couponguard.py my-board.json --coupon jiepei240 \
  --coupon-expiry 2026-12-31            # 到期日按券面填
```

注意：嘉立创 OSP/沉金/通用/SMT 券与捷配三档核心条件已于
2026-12-29～31 按官网核对，其余券种仍为 2026-12 记录口径，
下单前以各平台当期页面与券面为准。已知条件不满足报 🔴
「此券不适用」并给换券建议；缺数据报 ⚪ 灰灯。例如
`examples/normal.json --coupon osp` 既没标 `eda_native`、
也没有上月 PCB 实付金额（上月 ≥¥20 可领不限软件的通用券，
原生与否就无关），无法判断设计来源，如实报灰灯、退出码 3
——这不是工具坏了，是它不假绿。
券已过期报红灯；已确认方向适用且7天内临期报黄灯。
SMT 盲盒实际券面未提供时保持灰灯，选 SMT 券即使 PCB-only 也单独查元件服务红线。

## 第 4 步：读「不能白嫖的部分」

报告末尾的「不能白嫖的部分」是核心产出，分三类：

- **废券级**：不改版免费券就用不了（如板框超 100×100mm），排在最前；
- **费用待确认项**：按明细核实券面、金额与结算，不预判券适用或已确认自付；四层非绿油自 v0.96 官网核对起属废券级；
- **待确认项**：缺数据、沉金实收（以结算页是否 0 元为准）、未证的券面或虽有经济型 SMT 服务红但费用影响未知；补齐或核对前不要当免费。

每项带参数级修复建议（改哪个参数、改到什么、副作用、复检
命令）。价格未官方核对时一律写「待确认」，工具不编造金额——
拿着清单去嘉立创/捷配官网计价器按当期选项核整单价，再决定
改版还是接受付费。核价流程见 `docs/PRICE_CHECK_SOP.md`。

## 第 5 步：加开电路检查（可选）

默认只查券/工艺。有限电气静态提示要显式加开：

```bash
python3 couponguard.py project.epro --checks erc,power
python3 couponguard.py project.epro --checks dfm,trace
python3 couponguard.py project.epro \
  --checks panel,silkscreen,advanced,mech
python3 couponguard.py project.epro --bill      # SMT 准入与费用账单
python3 couponguard.py project.epro --html report.html   # 离线 HTML 报告
python3 couponguard.py project.epro --json      # 机器可读 {findings, cost_breakdown}
```

各组含义：`erc` I2C 地址/上拉/电源短路/悬空引脚；`power`
线宽/压降/去耦；`dfm` 盘中孔/环宽/阻焊桥/MARK；`trace`
锐角/stub/缩颈；`panel` 拼板/邮票孔/板边/定位孔；
`silkscreen` 丝印/阻焊开窗/极性；`advanced` 差分对/晶振/
热管理/ESD/测试点；`mech` 外壳配合/高度开孔/烧录接口。
其中多组阈值未与官网核对，strict 模式只报实测值并灰灯，
不冒充判定结论——看到灰灯先补数据/核阈值，别直接忽略。

官方 DRC 聚合（可选）：`--official-drc` 探测 `lceda-pro`，
命令接口未实机确认前报灰灯不假绿；已有官方结果 JSON 时用
`--official-drc-json <文件>` 归一化并入报告。

## 第 6 步：改版后复检

按修复建议改完板子，重新跑同一条命令，确认对应 `rule_id`
消失或按明细解释。下单前再对照 `docs/FINAL_CHECKLIST.md`
逐项打勾：退出码 `0` 仅说明本次 findings 无红/灰，不表示可下单、制造或电气导通放行；`1` 不下单、`3` 逐项认领灰灯。

## 给 AI 智能体用

把仓库发给你的智能体，让它先读 `docs/AGENT_GUIDE.md`（含
提示词模板与禁止编造价格纪律），再用 MCP 或 CLI 检查：

```bash
python3 mcp_server.py --allow-root <工程目录>   # MCP server（stdio）
```

MCP 只允许读白名单根目录内的文件（默认当前目录 + 仓库目录），
工程在别处时用 `--allow-root` 追加，详见 `docs/FAQ.md`。

## 常见卡点

- 退出码 2：输入文件不存在/JSON 写坏/规则文件损坏/券种名
  不认识，报错信息会写明哪一项，修好重跑；
- 一堆灰灯：多半是下单参数没补齐或工程字段提取不全，
  按报告「补齐」提示逐项补，不要把灰灯当绿灯下单；
- 价格全是「待确认」：正常，工具不编造价格，去官网计价器核。

更多问答见 `docs/FAQ.md`，报错恢复见 `docs/ERROR_RECOVERY.md`。
