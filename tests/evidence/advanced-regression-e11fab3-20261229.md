# Dot 云端独立测试：v0.26 丝印、可靠性检查（2026-12-29 19:30 UTC+8）

- 被测 main: `e11fab3dadd7dd73c5351bcc135c620409b2bb93`；独立 Linux git archive，Python 3.12。
- `python -m pytest tests -q`: **252 passed, 1 AnyIO deprecation warning**。
- 历史实际 EDA DRC 注入归一化：`python tests/manual_live_drc_tree_probe.py --require-flat`，4/4 叶节点匹配。没有重新运行 EDA。
- 如需复现：在该版本仓库根目录执行 `mkdir -p /tmp/cg-partial; python tests/evidence/manual_advanced_partial_probe.py /tmp/cg-partial`（从本独立反馈分支取得脚本）。输出五个完整 JSON 输入及结果。所用阈值数字全部是**合成逻辑测试阈值，不是官网/器件规范**。

## P0 真实 CLI：部分记录、明确非法字段被忽略，8 项全绿退出 0

每项包含一条完整正常记录以及第二条不完整记录；第二组测试把缺失字段换成明确非法的数据。三个输入均跑 `python couponguard.py <fixture.json> --checks silkscreen,advanced --json`：

| 输入 | SILK-001/002/003 | ADV-001/002/003/004/005 | Exit |
|---|---|---|---|
| 完整对照 | 3 green | 5 green | 0 |
| 第二条记录不完整 | 3 green | 5 green | 0 |
| 第二条记录包含非法字段 | 3 green | 5 green | 0 |

例如第二个接口只给出距连接器2mm、没有 TVS 状态，ADV-004 仍把两个接口判绿；第二个极性器件只有 marker=true、rotation=180，期望角缺失，SILK-003 仍判绿；第二个热器件只给3W，无散热面积、过孔数或温升，亦判绿。非法对照的 TVS="invalid"、间距=-1 等同样被忽略。其余五项同理，见附带脚本和结果。
原因：逐条记录只要有任一可解析字段就非 invalid；全局按已出现的观测指标聚合，expected 不含未测字段/未完整覆盖记录。因此第一条正常记录替第二条缺失指标背书。
建议：按每个对象和适用性分别跟踪 measured / invalid / missing / N/A；没有证据的指标不能默认为合格，至少将该规则整体置灰，并标出具体 refdes、指标。合法汇总对象须注明已覆盖范围；不把无标记与尚未测量混为一谈。

## P1 已证实红灯被另一未核阈值吞掉（同一 CLI）

- 差分对偏差2mm，已核合成上限0.5mm；另一间距阈值省略：ADV-001 unknown，不保留已知红灯。
- D1 marker=false、require_marker=true，朝向容差省略：SILK-003 unknown。
- 整体退出3而不是已知违规退出1。未知不应掩盖已可判的红灯；至少分项输出已知 red 和 unknown，整体不通过。

## P1 晶振仅有实测负载电容、无边界时吞掉整个 ADV 检查

晶振 `[{"refdes":"Y1","load_cap_pf":12}]`，未给电容上下限；同时 ESD 接口明示无 TVS 且 require_tvs=true。模块 _check_crystal 的 expected=0、judged=[] 进入 _finish/_worst，触发 max() arg is empty；CLI 捕获成为 `ADVANCED-CHECK-ERR` unknown 并退出3，原本应显示的 ADV-004 red 以及其他4条规则都未输出。
建议 expected==0 时单规则灰灯；各检查函数独立隔离，失效不吞其他规则。保留电容-only和 ESD red 联合用例。

## 真实公开 PCB 回归（仅阅读此前候选，不视为最终方案）

使用用户已公开授权的 NewYearFireworksPCB `dot/240-board-20261229` e18e4fc 中 PCB1.epcb2。v0.26 `--checks silkscreen,advanced,panel --json`：
- SILK-001..003 和 ADV-001..005 全灰：原生 IR 没有相关字段，**尚不是自动读取实际丝印/极性/可靠性数据的证明**。
- 显式加 `--layers 2`，依旧得到 ORDER-LAYERS-CONFLICT 灰，错误的用层下界33；真实2层 Gerber/DSN 与之前记录一致。PNL-002 缺失/非法/none 分板方式仍假绿（之前已报，不新增）。
- 建议未来解析改动按单板层启用状态及实际铜 Gerber 验证；禁用层、隐藏但启用内层、多板工程不可误判。没有新增绘板、制造导出、下单或额度消耗。

附件：`manual_advanced_partial_probe.py` 和 `advanced-partial-probe-e11fab3.json`。供 miku 修复与回归；未修改主分支产品代码。
