# 真实样本 Benchmark 接入规范

#嘉立创EDA AI生态热身赛

CouponGuard 现有 benchmark 是**合成变异样本**实测
（`benchmark/RESULTS_SYNTHETIC.md`，SEED=20270212，
36 个变异样本、严格口径 GRAY 不算检出），只验证检查逻辑
对已知缺陷形态的自洽性，**不宣称真实工程检出率**。
本文件规定真实工程样本如何接入、脱敏、冻结与计分，
使真实指标与合成指标**并列呈现、互不冒充**。
当前已登记 20 块第三方公开工程样本（v1.44）：RP2350-test（GitHub
`DaveKnell/RP2350-test` @`4df05174`，CC BY 4.0，81345B，995/1089）、
N20-MotorHall（RealCorebb/N20-MotorHall @`16da13a2`，MIT，111218B，
440/460）、Kraken-Kit BitPirate 主控板（Lab217MX/Kraken-Kit
@`38f81bbf`，MIT，415430B，630/676）、Ant Board Rev1
（chilly23/ant-board-rev1 @`23bd5b40`，CERN-OHL-S-2.0，76071B，857/895）、
IOX-77 Devboard（silkscreen-studio/IOX-77-Devboard @`f441a880`，MIT，
2899742B，3236/3551；工程内识别 69×42mm 板框，2 绿 7 灰）、
ROS-Car STM32F405 控制板、尾部 RGB 灯板与无线调试串口板
（goatwzz/ROS-Car-STM32-RDKX5 @`fdb5646f`，MIT，1010596B 9759/10168、
403654B 1580/1626、359215B 824/915，各 8 灰）、以及 Kraken-Kit 的
Ethernet/NFC/SubGHz 三个模块板（Lab217MX/Kraken-Kit @`38f81bbf`，
MIT，131214B 293/306、189523B 241/423、194129B 288/296，各 8 灰），
以及 Micro-Profilometer（Dimsmary/Micro-Profilometer @`2c57b3bb`，MIT，
375118B，2297/2507，8 灰+2 绿）、Origin（My-user04/Origin @`dc35d5a8`，
GPL-3.0，678953B，7357/7820，8 灰）、STM32 电赛开发板
（physicsexpert/Master-chapter-EasyEDA-Professional-Edition-course-open-
source-materials @`87f2af34`，GPL-3.0，811448B，3469/3589，8 灰）与
ESP32-S3 Brewpiless（sjpilot/ESP32BrewHA @`b57aeef0`，GPL-3.0，
396967B，1671/1935，8 灰），以及首个 epro2 新格式样本
EasyEDA Viewer 官方示例 RA6E2（easyeda/easyeda-viewer @`f7d44877`，
Apache-2.0，1370446B，1650/3348，33 灰+1 绿，v1.45 多板未选板 BRD-SIZE-ERR 灰）、同仓库全类型测试工程
full-objects（Apache-2.0，1133264B，645/714，v1.45 多板未选板转灰 1 绿+12 灰）与
SimpleFOCShield v4（simplefoc/Arduino-SimpleFOCShield @`2a5743bc`，
MIT，581259B，1023/1716，v1.44 板框含 ARC/分段按闭合要求转
BRD-SIZE-ERR 灰灯，1 绿+33 灰）、viewer_fulltest（882158B，
606/668，1 绿+12 灰，板框缺失/多板 BRD-SIZE-ERR 灰）与 ReuseBlock_A3967
（315582B，108/128，8 灰，板框缺失/多板灰）；后三块同属
 easyeda/easyeda-viewer @`f7d44877`（Apache-2.0）；均为 epro2 新格式初步解析，
字段/几何/单位待 dot 独立复验。
20 块解析成功 20/20；历史 v1.56 登记 findings 223 条（灰 219/223=0.982，绿 4：RA6E2、
full-objects、SimpleFOC、viewer_fulltest 各 1 条；v1.56 当前实测 IOX 与
Micro-Profilometer 多 PCB 段板框 BRD-SIZE-ERR 灰，旧登记 2 绿仅为历史测量），无预登记废券缺陷
（Recall/Precision 无样本，不报 0 或 1），提取率为记录识别率非准确率。
其余真实工程（dot 测试工程、作者副屏底板）待接入。

## 样本来源与准入

按优先级接入，每块样本登记来源类别：

1. **自有真实工程**：副屏扩展底板等作者本人工程，
   作者对公开脱敏结构有完全处置权。
2. **dot 真机工程**：dot 在嘉立创 EDA 桌面端建立/打开的
   测试工程与官方示例工程对照（证据见
   [真实工程回归状态](REGRESSION_STATUS.md) 与证据分支 `tests/evidence/`）。
   官方示例工程只登记脱敏结构摘要与运行输出，
   不整包再分发官方工程文件。
3. **第三方开源工程**：立创开源社区等公开工程，
   仅在原许可允许且已记录许可与出处时接入；
   先定筛选规则再选板（盲选），禁止看过结果再挑样本。

准入条件：工程能被当前解析器读入（`.epro`/`.epru`/
工程目录/JSON 之一）；预期缺陷清单在运行 CouponGuard
**之前**登记（见「预登记」）；来源与许可可追溯。
读不进的工程不丢弃——登记为解析失败样本，
计入解析成功率分母，如实暴露覆盖短板。

## 预登记（防预设结果）

每块真实样本运行前，先在样本登记表写下：

- 样本 ID、来源类别、工程脱敏标识（不用真实工程名/
  账号/UUID 对外）、接入日期、许可/出处。
- **pre_existing_defects**：已知既有问题清单（来自设计
  记录、官方 DRC、dot 回报或作者自查），逐条写明
  缺陷形态与预期命中的 rule_id；没有已知问题写「无」。
- 注入缺陷（如有）：变异算子、注入位置、预期 rule_id，
  沿用 `benchmark/mutators.py` 算子命名；真实工程注入
  只作用于副本，原工程不动。
- 冻结 hash（见下节）。

运行后不得修改预登记内容；发现登记错误时追加更正行
并注明日期，指标按更正前后各算一版并说明。

## 脱敏

真实工程进仓库/报告前逐项处理：

- 删除或替换：账号、团队/工程/文档 UUID、真实工程名
  （换脱敏标识）、文件系统路径、供应商订单信息。
- 元件位号、封装、网络名、板框尺寸等结构信息保留——
  这是检查对象，删掉就无法复现；但若结构本身能反推
  未公开产品细节，作者确认后再公开，确认前只登记
  摘要指标不入仓原文件。
- 截图脱敏同 [RULE_VERIFICATION_HANDBOOK.md](RULE_VERIFICATION_HANDBOOK.md)
  截图规范：遮挡账号/订单/联系方式。
- 脱敏后文件与原文件分别算 hash，登记表只存脱敏版
  hash 与「已脱敏」标记，不存原文件 hash 对外。

## Hash 冻结

- 样本文件（脱敏版）以 SHA-256 冻结，登记表记录
  `sha256`、文件大小、冻结日期、CouponGuard 版本
  （commit 或版本号）与运行命令全文。
- 冻结后样本内容变更（包括解析器升级导致的 IR 变化
  不算样本变更，但须记录新旧版本各跑一遍）：
  新内容新 ID 或版本号递增，旧结果保留不覆盖。
- 复现校验：任何人按登记命令对冻结样本重跑，
  Finding 集合应与登记结果一致；不一致先查版本与
  规则文件 hash，再谈指标。

## 计分口径（与合成并列）

真实与合成**分开计分、分开呈现**，禁止合并成一个
「总检出率」：

| 指标 | 合成口径（已有） | 真实口径（待填） |
| --- | --- | --- |
| 样本构成 | 2 正样本×18 算子=36 变异体 | 20 块第三方公开工程（12 个上游仓库；RP2350-test、N20-MotorHall、Ant Board Rev1、IOX-77、Kraken-Kit 4 块、ROS-Car 3 块、Micro-Profilometer、Origin、STM32 电赛板、ESP32 BrewHA、easyeda-viewer 4 块 epro2、SimpleFOCShield v4 epro2）已登记；其余待接入 |
| Precision / Recall / F1 | 1.000 / 0.944 / 0.971（合成） | Recall 无样本（0/0，无预登记缺陷）；Precision 无样本（0/0，无红黄 finding）；F1 无样本 |
| 漏检率 / FPR | 0.056 / 0.000（合成） | 无样本（无预登记缺陷）；红黄 FP 0/0 无样本 |
| GRAY 占比 | 0.003（2/578，合成） | 历史 0.982（219/223）；当前 v1.99.95 实测 696/696 全 unknown |
| 解析成功率 | 不适用（构造输入） | 1.000（20/20，Wilson95% [0.839, 1.000]） |
| 最严重灯色与预期一致率 | 不适用（合成） | 1.000（20/20，预期 unknown：无红黄、灰灯主导） |
| 区间估计 | Wilson 95% CI | 同法 Wilson 95% CI（n=20 区间仍宽，不足以外推） |

计分规则与合成一致（`benchmark/metrics.py`）：

- 严格口径：期望规则只报灰灯不算检出（GRAY 不算 TP），
  stub 阈值未核对等已知灰灯漏检如实计 FN，不剔除。
- TP/FP/FN/TN 逐 Finding 计数；预登记缺陷未被任何
  Finding 覆盖计 FN；无预登记依据的红/黄 Finding
  计 FP 前先人工复核——确属真实问题则追加更正行
  改判并留痕，不静默改分。
- 分母为 0 的指标报「无样本」不报 0 或 1。
- 对外表述必须四要素绑定：样本构成+分母+指标定义+
  局限。禁用「准确率 X%」裸表述；替代表述如
  「N 块真实工程、预登记缺陷 M 条中检出 K 条
  （严格口径，灰灯不算检出）」。

## 切换主指标的门槛（建议口径，待作者确认）

真实样本量小的时候合成指标仍是回归基线，真实指标
只作并列参考。建议满足以下条件后再把真实指标升为
对外主指标、合成降级为回归集（此为建议门槛，
非已达成的事实）：真实工程 N≥15、覆盖≥3 类真实问题
形态、预登记与 hash 冻结完整、至少一轮盲测
（运行者事先不知道预登记缺陷清单）。
切换时在 README 与结果文件注明切换日期与口径变更，
旧合成结果保留可查。

## 样本登记表

机器可读登记表：`benchmark/real_samples.json`；渲染报告：
`benchmark/RESULTS_REAL.md`（`python -m benchmark.real_samples --registry
benchmark/real_samples.json` 生成）。

| 样本 ID | 来源类别 | 脱敏标识 | 预登记缺陷数 | 注入缺陷 | sha256（原件/脱敏版） | 冻结日期 | 运行版本 | 结果 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| third-party-rp2350-test-4df05174 | 第三方开源（CC BY 4.0） | RP2350-test 公开测试板（Dave Knell） | 0 | 无 | `7222b33f153a68373f02c2cd9cedd0afefb49770cc607fb050c527b924ec71b7` | 2026-12-31 | 1.25.0（eabd16e） | 解析成功；8 条 finding 全灰；TP=0/FN=0/FP=0，Recall/Precision 无样本 |
| third-party-n20-motorhall-16da13a2 | 第三方开源（MIT） | N20-MotorHall 电机霍尔板（RealCorebb） | 0 | 无 | `47b77ed12d312841583590168b3c64ad7390d939eb70af4098e2b6ce23ed918a` | 2026-12-31 | 1.31.0（5577888） | 解析成功；8 条 finding 全灰；提取 440/460；TP=0/FN=0/FP=0 |
| third-party-kraken-kit-bitpirate-main-38f81bbf | 第三方开源（MIT） | Kraken-Kit BitPirate 主控板（Lab217MX） | 0 | 无 | `038cdb46013f9c916b1246bb1850a058ad2c270fe1a811dbdacfb5fafddbfcfa` | 2026-12-31 | 1.31.0（5577888） | 解析成功；8 条 finding 全灰；提取 630/676；TP=0/FN=0/FP=0 |
| third-party-ant-board-rev1-23bd5b40 | 第三方开源（CERN-OHL-S-2.0） | Ant Board Rev1 ATSAMD11 开发板（chilly23） | 0 | 无 | `a420048da6793c435e83fa81fdecca42b2719ef0b94f70d239a38991a4ae8d4d` | 2026-12-31 | 1.31.0（5577888） | 解析成功；8 条 finding 全灰；提取 857/895；TP=0/FN=0/FP=0 |
| third-party-iox-77-devboard-f441a880 | 第三方开源（MIT） | IOX-77 ESP32-C3+5×CH32V003 开发板（silkscreen-studio） | 0 | 无 | `6d9c8764b7743c4e633e85dab0e82e7ccc3d08d1aec9879e8df859afbc92a01d` | 2026-12-31 | 1.56.0（141cb7a） | 解析成功；当前 8 灰（BRD-SIZE-ERR unknown，多 PCB 段未明确选板；旧 2 绿为历史测量）；提取 3236/3551；TP=0/FN=0/FP=0 |
| third-party-ros-car-stm32-main-fdb5646f | 第三方开源（MIT） | ROS-Car STM32F405 控制板（goatwzz） | 0 | 无 | `77b27be7b7e4a0a1f36d8ac82c3959f452df8df0a702fae083b0263dfa9b6218` | 2026-12-31 | 1.32.0（2c45de4） | 解析成功；8 灰；提取 9759/10168；TP=0/FN=0/FP=0 |
| third-party-ros-car-rgb-board-fdb5646f | 第三方开源（MIT） | ROS-Car 尾部 RGB 灯板（goatwzz） | 0 | 无 | `2487ecb376935c1a5e1325201699e27968fa24cfb5d5121088a0d9ac1fcea803` | 2026-12-31 | 1.32.0（2c45de4） | 解析成功；8 灰；提取 1580/1626；TP=0/FN=0/FP=0 |
| third-party-kraken-kit-ethernet-38f81bbf | 第三方开源（MIT） | Kraken-Kit Ethernet 模块（Lab217MX） | 0 | 无 | `9cb7281264665099b7fac84a0441409b5ebe3c23de895e55fd7fae5e24d9fb2f` | 2026-12-31 | 1.34.0（e4711ba） | 解析成功；8 灰；提取 293/306；TP=0/FN=0/FP=0 |
| third-party-kraken-kit-nfc-38f81bbf | 第三方开源（MIT） | Kraken-Kit NFC 模块（Lab217MX） | 0 | 无 | `84db42a35fc1c0e2f150efca7e28d612a33fc6761fb18e4c887eda5639cf1735` | 2026-12-31 | 1.34.0（e4711ba） | 解析成功；8 灰；提取 241/423；TP=0/FN=0/FP=0 |
| third-party-kraken-kit-subghz-38f81bbf | 第三方开源（MIT） | Kraken-Kit SubGHz 模块（Lab217MX） | 0 | 无 | `cdf24a898903e4f0e9a94aa505bb58884b02fb188cab1438b72bad0896ee11b5` | 2026-12-31 | 1.34.0（e4711ba） | 解析成功；8 灰；提取 288/296；TP=0/FN=0/FP=0 |
| third-party-ros-car-wireless-serial-fdb5646f | 第三方开源（MIT） | ROS-Car 无线调试串口板（goatwzz） | 0 | 无 | `4152120ae025de3a5dada25e32167495f12c207c1e456ea472c28acd9f3485b6` | 2026-12-31 | 1.34.0（e4711ba） | 解析成功；8 灰；提取 824/915；TP=0/FN=0/FP=0 |
| third-party-micro-profilometer-2c57b3bb | 第三方开源（MIT） | Micro-Profilometer 微轮廓仪主板（Dimsmary） | 0 | 无 | `9c03a1f96d7ed731b9e7b64bd35e7a5d502514eab9f6d95b161175667103575e` | 2026-12-31 | 1.56.0（141cb7a） | 解析成功；当前 9 灰（BRD-SIZE-ERR unknown，2 个 PCB 段未明确选板；旧 2 绿为历史测量）；提取 2297/2507；TP=0/FN=0/FP=0 |
| third-party-origin-my-user04-dc35d5a8 | 第三方开源（GPL-3.0） | 原点 Origin 主板（My-user04） | 0 | 无 | `74c10524541cc2a24728b5d4127629f433a344ac48e8ce2f5309788952d148dc` | 2026-12-31 | 1.36.0（97762ac） | 解析成功；8 灰；提取 7357/7820；TP=0/FN=0/FP=0 |
| third-party-stm32-course-board-87f2af34 | 第三方开源（GPL-3.0） | STM32 电赛开发板（physicsexpert 课程材料） | 0 | 无 | `97d5605edb12055476a354a4312c329a89f9bb1115aa0b1863e5a22f37ca4565` | 2026-12-31 | 1.36.0（97762ac） | 解析成功；8 灰；提取 3469/3589；TP=0/FN=0/FP=0 |
| third-party-esp32-brewha-b57aeef0 | 第三方开源（GPL-3.0） | ESP32-S3 Brewpiless 主板（sjpilot） | 0 | 无 | `4b2af96259a174a4bb70e13a89fa8709106f9cae2cb6b998eaabb8f1e163314a` | 2026-12-31 | 1.36.0（97762ac） | 解析成功；8 灰；提取 1671/1935；TP=0/FN=0/FP=0 |
| third-party-easyeda-ra6e2-epro2-f7d44877 | 第三方开源（Apache-2.0） | EasyEDA Viewer 官方示例 RA6E2 开发板（epro2） | 0 | 无 | `39a1686a90edd94721611e83df0093a6602e044b36200cbd5a6432c14d9734b5` | 2026-12-31 | 1.39.0（d824f21） | 解析成功；33 灰+1 绿；提取 1650/3348；TP=0/FN=0/FP=0 |
| third-party-easyeda-full-objects-epro2-f7d44877 | 第三方开源（Apache-2.0） | EasyEDA Viewer 全类型测试工程（epro2） | 0 | 无 | `b4436365f23a8cace6bd234b1582004766b69759daeeb746d456698b0cdde1b2` | 2026-12-31 | 1.41.0（63c4661） | 解析成功；12 灰+1 绿；提取 645/714；TP=0/FN=0/FP=0 |
| third-party-simplefoc-shield-v4-epro2-2a5743bc | 第三方开源（MIT） | SimpleFOCShield v4 电机驱动板（epro2） | 0 | 无 | `41992c66e85a8c9cbfba2a75412eff8baac606cf55697e1851e1ba77ac98c9b1` | 2026-12-31 | 1.41.0（63c4661） | 解析成功；33 灰+1 绿；提取 1023/1716；TP=0/FN=0/FP=0 |
| third-party-easyeda-viewer-fulltest-epro2-f7d44877 | 第三方开源（Apache-2.0） | EasyEDA Viewer viewer_fulltest（epro2，板框缺失） | 0 | 无 | `3dca9157a9cefefe30f4177a07c9e85ab83104eaf7dfb5d6626c64d8bcd6b68e` | 2026-12-31 | 1.42.0（39ce190） | 解析成功；12 灰+1 绿；提取 606/668；TP=0/FN=0/FP=0 |
| third-party-easyeda-reuseblock-a3967-epro2-f7d44877 | 第三方开源（Apache-2.0） | EasyEDA Viewer ReuseBlock_A3967（epro2，板框缺失） | 0 | 无 | `c17291c2339b76c68653508a104dee4cc3390d3f54e9e43d57467e22272110c0` | 2026-12-31 | 1.42.0（39ce190） | 解析成功；8 灰；提取 108/128；TP=0/FN=0/FP=0 |

### 已接入样本备注

- 来源与许可：GitHub `DaveKnell/RP2350-test` 提交
  `4df05174ee49736884b0b2d1680eb653b8379d81`（2025-02-28），
  作者 Dave Knell，README 声明 CC BY 4.0；原件未改写、未脱敏
  （公开工程，无账号/订单/私信信息），见样本目录
  `LICENSE_AND_SOURCE.md`。
- 预登记：运行前确认无应判废券的已知制造/连接缺陷；作者自述
  USB 差分线未做阻抗匹配属信号完整性，不在 CouponGuard 券/
  制造资格规则集（`PCB-IMPEDANCE` 仅对显式下单声明
  `impedance=true` 判），作范围备注不计入 Recall 分母。
- 运行命令：`PYTHONUTF8=1 python couponguard.py
  benchmark/samples/rp2350-test-4df05174/RP2350.epro --json`
  （v1.25.0 eabd16e，rules.toml sha256 `e42d0b6b…`）；退出码 3
  （灰灯待确认），`free_possible=null`，`voucher_void_count=0`。
- 提取：995/1089=91.3682%（记录识别率，非准确率；COMPONENT
  94/94、LINE 410/410、VIA 56/56、PAD_NET 194/194、PINS
  129/150、NET 14/37、FOOTPRINT 0/14、POUR 0/3、LAYER 89/120）。
- 新增 3 块（v1.32）来源与许可：RealCorebb/N20-MotorHall @`16da13a2`
  （MIT）、Lab217MX/Kraken-Kit @`38f81bbf`（MIT，README 标注
  In development）、chilly23/ant-board-rev1 @`23bd5b40`
  （CERN-OHL-S-2.0，副本仅该样本目录适用）；每块目录附上游
  LICENSE 原文与 `LICENSE_AND_SOURCE.md`（提交/SHA-256/局限）。
- 新增 3 块（v1.33）来源与许可：silkscreen-studio/IOX-77-Devboard
  @`f441a880`（MIT，2.9MB，工程内识别 69×42mm 板框，2 绿 7 灰）、
  goatwzz/ROS-Car-STM32-RDKX5 @`fdb5646f`（MIT，控制板与尾部 RGB
  灯板两块不同板卡，各 8 灰；随目录附根 LICENSE 与
  THIRD_PARTY_NOTICES.md）。
- 新增 4 块（v1.35）：Kraken-Kit Ethernet/NFC/SubGHz 模块板
  （@`38f81bbf`，MIT，各 8 灰；NFC 提取 241/423 偏低仅记录识别
  口径）与 ROS-Car 无线调试串口板（@`fdb5646f`，MIT，8 灰）。
- 新增 4 块（v1.37，达到 N≥15）：Micro-Profilometer（MIT，8 灰+2 绿）、
  Origin（GPL-3.0，8 灰）、STM32 电赛开发板（GPL-3.0，8 灰）、
  ESP32-S3 Brewpiless（GPL-3.0，8 灰），均来自新的独立仓库；
  GPL-3.0 样本目录内附上游 LICENSE，不改变 CouponGuard MIT。
- 新增 1 块（v1.40，首个 epro2）：easyeda/easyeda-viewer 官方示例
  RA6E2（Apache-2.0，1650/3348，v1.45 多板未选板转 33 灰+1 绿），
  坏行 11756→0、文档 97、
  元件 220；epro2 `.epru` 的 `{meta}||{data}|` 行已初步解析，字段/
  几何/单位仍待 dot 独立复验。其余 epro2（ESP32S31/full-objects/
  viewer_fulltest/ReuseBlock/SimpleFOC 等）虽不再 0/0，但存在可疑
  板框红/异常尺寸或字段待定，暂不入 Benchmark，不以初版解析冒充
  生产几何。
- 新增 2 块（v1.42，均 epro2）：easyeda-viewer full-objects
  （Apache-2.0，645/714，v1.45 多板转 12 灰+1 绿）与 SimpleFOCShield v4（MIT，
  1023/1716）。修复板框 R 矩形 x/y/w/h 误当点（fullobjects
  106.553→99.314mm 假红消除）；ESP32S31 119.888→114.3mm 仍
  >100mm 真红，未纳样。v1.44 按 dot 要求闭合轮廓与弧极值后，
  SimpleFOC 18 段含 ARC 板框改 BRD-SIZE-ERR 灰灯（1 绿+33 灰），
  不将未闭合/未展开弧的包围盒当已证尺寸。
- 新增 2 块（v1.43，easyeda-viewer @f7d44877 Apache-2.0）：
  viewer_fulltest（606/668，v1.45 转 1 绿+12 灰）与 ReuseBlock_A3967
  （108/128，v1.45 转 8 灰）；多板未选板/无板框，BRD-SIZE-ERR 如实灰灯不编造尺寸，
  覆盖板框缺失分支。
- 局限：样本共 20 块（12 个上游仓库，其中 Kraken-Kit 4 块、ROS-Car
  3 块、easyeda-viewer 4 块，同仓库板卡不独立）、均无预登记缺陷，
  Recall/Precision 仍无样本；225 条 finding 中 217 灰、8 绿（IOX/
  Micro-Profilometer/RA6E2/full-objects/viewer_fulltest/SimpleFOC
  部分层规则或闭合板框）说明工程输入缺下单选项/封装/几何时工具如实灰灯
  而非假绿，同时也表明真实工程可用性依赖用户补录订单参数与完整
  几何；虽达到 N≥15 数量门槛，覆盖问题类别仍单一，真实指标不作
  对外主指标，只作稳健性/灰灯证据。

## 接入顺序

1. 已接入：第三方公开工程 RP2350-test（CC BY 4.0）、N20-MotorHall
   （MIT）、Kraken-Kit BitPirate 主控板（MIT）、Ant Board Rev1
   （CERN-OHL-S-2.0）、IOX-77 Devboard（MIT）、ROS-Car 控制板与
   尾部 RGB 灯板（MIT），均固定提交与原件 SHA-256、附许可原文——
   公开许可可追溯、任何人可复现，先于自有工程登记；结果见上。
2. 待接入：dot 测试工程与官方示例对照（复跑确认字段布局与
   坐标单位后，只登记脱敏结构摘要与运行输出）。
3. 待接入：副屏底板工程定版后接自有真实工程，含 0.4mm BGA
   选型踩坑的复盘样本。
4. 筛选规则定稿后盲选第三方开源工程补量（当前 20 块，达到 N≥15
   数量门槛但问题类别覆盖仍单一；新样本声明不预登记为“正确设计”，
   仅作灰灯/解析稳健性与许可可追溯证据）。
5. 每接一块跑一遍登记命令、填登记表、更新并列指标表；
   小步提交，不攒批。
