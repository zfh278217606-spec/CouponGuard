# 阈值与规则溯源规范

#嘉立创EDA AI生态热身赛

CouponGuard 的每条规则、每个阈值、每个价格都必须能回答三个问题：
**数字从哪来、哪天核对的、现在还有效吗**。答不上来的，
一律标【待核对】并按灰灯纪律处理（见文末），不写成事实、
不编造出处链接。

## 现状（如实标注）

- `rules.toml` 现有 12 条规则（BRD-SIZE-100、BRD-SIZE-MIN、
  PCB-BLK-2L、PCB-ENIG-FEE、PCB-ENIG-AREA、PCB-VIA-IN-PAD、
  PCB-THICK-FREE、PCB-LAYERS-6、PCB-IMPEDANCE、SMT-BGA-04、
  SMT-PIN-04、SMT-PKG-MICRO）。其中 **BRD-SIZE-100、BRD-SIZE-MIN、
  PCB-BLK-2L、PCB-THICK-FREE、PCB-LAYERS-6、PCB-IMPEDANCE、
  PCB-ENIG-AREA** 已于 2026-12-31 按嘉立创《PCB免费打样规则及
  领券使用教程》（页面更新 2026-11-17，
  <https://www.jlc.com/portal/server_guide_65083.html>）在线
  核对并回填 verified/verified_date/source_url/source_quote；
  **SMT-BGA-04、SMT-PIN-04、SMT-PKG-MICRO** 已于 2026-12-31
  按嘉立创《SMT贴片：可贴工艺/数量/交期/收费介绍》
  （<https://www.jlc.com/portal/t6i4025.html>）全文核对并回填
  （BGA 阈值由 ≤0.4 改为 <0.5，pin <0.4、片式元件 <0402 不变）；
  **PCB-VIA-IN-PAD** 已于 2026-12-31 按嘉立创《PCB免费打样规则
  变更通知 | 相关限制取消》（2026-12-16，
  <https://www.jlc.com/portal/factoryVisitDetails/65741>：6 层及
  以上全部采用盘中孔、6 层板沉金+盘中孔免费打样）与《关于暂停
  “双面/四层板树脂塞孔+电镀盖帽盘中孔”接单服务的通知》
  （2026-12-22，<https://www.jlc.com/portal/factoryVisitDetails/62081>：
  该工艺为收费服务项并暂停接单）核对并回填，规则改为按层数分档
  （≥6 层绿、双面/四层红、其余灰）；其余 1 条（PCB-ENIG-FEE
  工艺费金额）来自 2026-12-29 下单页记录口径（2 层 ¥30/4 层 ¥40/
  6 层 ¥50），尚未核对【待核对】。v1.07 复核：官网《免费打样
  规则》（2026-11-17）免费范围表列沉金（沉金券，面积 ≤20%）且
  指引「选中后订单金额应被抵扣至 0 元」、领券页（2026-11-28）
  只列沉金面积限制，2024-03-05 通知「2-6 层全面支持免费沉金
  打样」、2026-12-16 通知「6 层板沉金+盘中孔免费打样」——未
  找到 ¥30/40/50 的官方页面出处；规则保持黄灯提示，文案改
  「待结算页核实」，金额与灯色待 dot 真机结算页落定。
- DFM 几何阈值（盘中孔孔边距、环宽、阻焊桥、MARK 点）模块内
  不内置任何数字，未核对时 strict 灰灯只报实测值。
- SMT/沉金价格无经核对的数字，账单一律待确认，不冒充 0。
- I2C 地址表、BQ25640 外围要求待逐器件数据手册核对【待核对】。

## rules.toml 来源字段 schema

每条 `[[rules]]` 现有字段：

| 字段 | 含义 |
| --- | --- |
| `rule_id` | 稳定标识，报告与账单按它关联 |
| `title` | 中文标题 |
| `version` | 规则版本（字符串） |
| `effective_from` / `effective_to` | 生效/失效日期（`effective_to` 空=长期） |
| `source` | 来源说明：核对前写整理来源+待核对，核对后写官方页面+核对日期 |
| `severity` | `red`/`yellow` 等判定灯色 |
| `voucher_impact` | `voucher_void`（废券级）/`surcharge`（加钱项）/`unknown`/`none` |
| `condition` | `{field, operator, threshold, unit}` 字段路径+运算符+阈值+单位 |
| `message_zh` / `message_zh_ok` | 命中/未命中中文文案（支持阈值占位符） |
| `fix_hint` | 修复建议 |
| `priority` | 冲突消解优先级（高优先） |
| `applies_to` | 适用范围，如 `["pcb", "smt_econ"]` |

核对回填时在每条规则上补齐（新增字段，旧引擎忽略未知字段前
须先确认兼容性，必要时同步升级校验）：

| 字段 | 含义 |
| --- | --- |
| `verified` | 布尔，必须严格 `true`/`false`，字符串 `"false"` 不算 |
| `verified_date` | 核对日期 `YYYY-MM-DD` |
| `source_url` | 官方页面链接（只填真实打开过的页面，不拼凑 URL） |
| `source_quote` | 官方原文摘录（短引，注明页面位置） |

冲突消解（既有引擎行为）：同 `rule_id` 多条时按 priority 高优先、
effective_from 新优先、voucher_void > surcharge > unknown > none
消解；三者分不出高下时该规则降灰灯。规则文件字段错类型、
规则过期时整体灰灯退出码 2，不部分生效。

价格快照（`billing.py`）已有同类字段：`source`/`verified`/
`verified_date`/`currency`/`unit`/`effective_from`/`effective_to`/
`snapshot_id`；过期或未生效快照自动降级未知价+灰灯。

DFM 阈值经 JSON 输入 `dfm_thresholds` 传入时，每条须带
`verified: true` 与来源才判定红黄绿，裸数字或未 verified
一律 `GRAY(UNVERIFIED_RULE)`。

## 官网核对记录模板

每核对一条规则，在本文件末尾「核对记录」追加一行（追加式，
不改历史；结论变化时新增一行并注明取代哪行）：

```markdown
| 日期 | rule_id/阈值 | 官方页面（名称+链接） | 官方原文摘录 | 结论 | 核对人 |
| --- | --- | --- | --- | --- | --- |
| YYYY-MM-DD | SMT-BGA-04 | 页面名 <链接> | 「……」 | 与现阈值一致/改为 X/页面未提及 | 名字 |
```

核对要点：

- 页面必须是官网当期页面（下单页、免费打样活动页、经济型 SMT
  说明页等），打开确认后再填链接，不凭记忆拼 URL。
- 摘录保留关键限定词（「≤」「<」「仅限」「不含」），
  运算符方向（恰等于阈值算不算命中）必须核对清楚，
  这直接决定边界判定（2026-12-31 官网核对后现行：板框恰 100 绿、
  BGA 恰 0.5 绿（<0.5 红）、引脚恰 0.4 绿（<0.4 红））。
- 页面未提及的写「页面未提及」，保持待核对，不推测。
- 截图存档时文件名带日期与 rule_id，存仓库外或证据目录，
  不提交含账号信息的截图。

## verified 回填流程

1. 按上表完成官网核对并追加核对记录。
2. 结论与现阈值一致：给规则补 `verified = true`、
   `verified_date`、`source_url`、`source_quote`，
   `source` 改为「官网核对（日期）」；阈值不变。
3. 结论不一致：新增同 `rule_id` 条目，改 `threshold`、
   `effective_from` 为新规则生效日期、提高 `priority`，
   旧条目保留并填 `effective_to`；同步更新文案占位符与测试
   边界用例（恰等于新阈值的灯色必须有测试）。
4. 跑全套测试，确认边界用例与退出码不变或按预期变化；
   README 验收表/安全局限节同步更新核对状态。
5. 小步 commit 推送，commit message 写明核对的 rule_id 与日期。

价格回填同理：填价格快照字段（source/verified/verified_date/
effective 区间/snapshot_id），过期自动降级，不手工改金额绕过。

## 未 verified 灰灯纪律

- 未核对阈值（DFM 几何、stub 长度等）：strict 默认输出 ⚪
  `GRAY(UNVERIFIED_RULE)`，只报实测值，阻断绿灯与退出码 0。
- 未核对价格：一律未知价/待确认，禁止用 0 或估算值冒充，
  账单合计随任一未知行变未知。
- 未核对规则数值（rules.toml 12 条中 1 条：PCB-ENIG-FEE 工艺费
  金额；其余 11 条已核对：BRD-SIZE-100/BRD-SIZE-MIN/PCB-BLK-2L/
  PCB-THICK-FREE/PCB-LAYERS-6/PCB-IMPEDANCE/PCB-ENIG-AREA/
  PCB-VIA-IN-PAD/SMT-BGA-04/SMT-PIN-04/SMT-PKG-MICRO）：
  判定照常运行（来自真实下单踩坑），但 `source` 必须保留
  待核对标注，对外材料（README/FAQ/视频/发布帖）引用数值时
  同步标【待核对】，不宣称「官方规定」。
- 任何人（包括 AI 分包）给出的阈值、价格、竞品功能、协议版本，
  未经官网/数据手册/官方规范核对的，一律按未 verified 处理，
  不因「看起来合理」升级为事实。

## 核对记录

| 规则 | 阈值 | 官方来源 | 核对日期 |
| --- | --- | --- | --- |
| BRD-SIZE-100 | 长宽均 ≤10cm 免费（>100mm 券不可用） | 嘉立创《PCB免费打样规则及领券使用教程》（页面更新 2026-11-17）<https://www.jlc.com/portal/server_guide_65083.html> | 2026-12-31 |
| BRD-SIZE-MIN | 长或宽 <1cm 不在免费范围（10mm 下限） | 同上（原文「长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）」） | 2026-12-31 |
| PCB-BLK-2L | 双面板支持杂色；单、四、六层板仅支持绿油（其它颜色券不可用） | 同上（原文「阻焊颜色：双面板支持杂色；单、四、六层板仅支持绿油」） | 2026-12-31 |
| PCB-THICK-FREE | 免费打样板厚 0.8–1.6mm；4 层和 6 层只能 1.6mm | 同上（原文「板厚：0.8-1.6mm（4层和6层只能是1.6mm板厚）」） | 2026-12-31 |
| PCB-LAYERS-6 | 免费打样层数 1–6 层（FR-4） | 同上（原文「层数：1–6 层（FR-4）、1–4 层（铝基板）、1–4 层（FPC）」） | 2026-12-31 |
| PCB-IMPEDANCE | 免费打样不支持阻抗（声明需要的阻抗控制即废券级红） | 同上（原文「阻抗：不支持」；Q5「6 层是否勾了阻抗」；6 层条件「不需要阻抗」） | 2026-12-31 |
| PCB-ENIG-AREA | 沉金券沉金面积 ≤ 整板 20%，超出不享受免费；单面板不支持沉金免费（声明式字段 enig_area_ratio） | 同上（原文「沉金（沉金券，沉金面积 ≤ 整板 20%）」；Q7） | 2026-12-31 |
| SMT-BGA-04 | 经济型 SMT：BGA 球径间距 <0.5mm 不支持（恰 0.5 支持；v1.01 由 ≤0.4 改 <0.5） | 嘉立创《SMT贴片：可贴工艺/数量/交期/收费介绍》<https://www.jlc.com/portal/t6i4025.html> | 2026-12-31 |
| SMT-PIN-04 | 经济型 SMT：IC pin 间距 <0.4mm 不支持（恰 0.4 支持） | 同上 | 2026-12-31 |
| SMT-PKG-MICRO | 经济型 SMT：片式元件 <0402（0201/01005）不支持 | 同上 | 2026-12-31 |
| PCB-VIA-IN-PAD | 盘中孔按层数分档：6 层及以上为出厂标配且免费（绿）；双面/四层属收费服务项且 2026-12-22 起暂停接单（红废券级）；单层/3/5 层/缺失灰 | 嘉立创《PCB免费打样规则变更通知 \| 相关限制取消》（2026-12-16）<https://www.jlc.com/portal/factoryVisitDetails/65741>；《关于暂停“双面/四层板树脂塞孔+电镀盖帽盘中孔”接单服务的通知》（2026-12-22）<https://www.jlc.com/portal/factoryVisitDetails/62081>；旁证 2026-05-16 页 server_guide_40532「6 层板含沉金+盘中孔工艺」「盘中孔免费」 | 2026-12-31 |

（其余 1 条规则 PCB-ENIG-FEE 工艺费金额、DFM 阈值与价格均待核对。）
