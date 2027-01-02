# CouponGuard 更新日志

#嘉立创EDA AI生态热身赛

版本号与 README 各版本节一致；日期为实际落地日。测试数为
该版全套自动化测试数（裸 `test_` 函数，pytest 或标准库
unittest 均可跑，见 v0.16）。

## v1.104.0（2027-01-02）

- 接棒 dot 20:39 正式 7134bf0 上 H4 旧格式来源旁证重基（09439168…，9文件）：H4 1792 LINE/225 主 VIA+97 SUTURE 旁证=322 源 ID、76 闭框、27 局部实例 PAD 来源；仅名义旁证，主 225/884 与旧风险/费用保持；H4 A 306→307 独立灰、B 309 不变；5 语义负控全拒；旧 23 板/旧 22 默认不变；标准库 1415（dot 1415）；版本 1.104.0。

## v1.103.0（2027-01-02）

- 接棒 dot 20:08 正式 7822622 线宽 opt-in 重基（139cd35c…）：默认不启用、旧输出不变；`--line-width-screen`/profile 仅普通国内 FR4 四层 1oz 名义参考，按源 ID/层/坐标/宽度报告局部低于/临界/未知；真实四板 2691 段 0 低于/0 临界，不判实际券/费/制造/电气；原真红 exit1 保持；标准库 1406（dot pytest 1407+37）；版本 1.103.0。

## v1.102.0（2027-01-02）

- 接棒 dot 19:29 正式 fdf6d24 全验的独立源名义尺寸 consumer（patch 21198862…）：严格单一 4 直 4 弧闭合板框源几何，默认独立名义灰（H2 9→10）；显式普通 FR4/4层/OSP 或 ENIG/单片且规则完整时局部 yellow violated（H2 至少超 59.74468mm），不判实际券/费/制造/电气；原风险/BRD-SIZE-ERR 保持；标准库 1399（dot pytest 1447+37）；版本 1.102.0。

## v1.101.0（2027-01-02）

- 接棒 dot 19:03 正式 206ecb0 重基四项来源证据补丁（f9645055…）：旧格式 SUTURE/LINE/PAD/板框来源旁证，保旧 21 真板与 H2 原风险/费用/exit；8 负控；全套 1391（标准库；dot pytest 参数化展开 1446）；版本 1.101.0。

## v1.100.1（2027-01-02）

- 接棒 dot 最终独立通过官方 DRC 合并丢证 P0 patch（4b606747…）：`merge_official_findings` 保自有原序原值、同源严格身份才去重、多报告/未知/冲突保留；FOC 35→36 保 25 间距，IOX 54→55 保 45；无旗标/费用/exit 不变；新增 8 项测试；全套 1368；版本 1.100.1。

## v1.100.0（2027-01-02）

- 加钱项（surcharge）主动文案不再承诺“券能用/券仍可用但此项自付”：CLI/HTML 改“有额外自付项待确认；券资格与实际结算以下单页为准”，AI hint 改“不预判券可用或金额”；同步相关 docs；不改费用/exit；全套 1360；版本 1.100.0。

## v1.99.99（2027-01-02）

- 接棒 dot 560da 最终表面处理 scope 适配：HASL 黄/scope=hasl 独立喷锡报价未知、ENEPIG 灰/scope=enepig；ENIG 新账单 scope='enig' 仅同 scope 同金额传递，旧无 scope/冲突/异价保 unknown；未知/否定不伪错券；新增 6 项回归；全套 1360；采纳已验证绿灯/黄灯范围措辞；版本 1.99.99。

## v1.99.98（2027-01-02）

- 表面处理别名与账单/fix_detail 分域适配：HASL/ENEPIG 不虚列沉金费，HASL 灰待核；抗氧化=OSP、沉镍金=ENIG；未知/否定不伪错券红，共享尺寸硬拒仍红；全套 1354；版本 1.99.98。

## v1.99.97（2027-01-02）

- 表面处理分域纠正：HASL/喷锡标黄（不属免费打样、按付费订单，费用与券资格待核，不假知金额）；ENEPIG（镍钯金）标灰未知；OSP/抗氧化保持绿，ENIG 原条件不变，显式 OSP 错配仍红；同步规则文案与测试；全套 1354；版本 1.99.97。

## v1.99.96（2027-01-02）

- 自然语言风险口径纠正：绿灯/费用摘要不再写“可放心下单/可按免费券下单/费用上可纯白嫖”，限定为已检项未见风险、实际券资格与结算以下单页为准；findings/exit/price/IR/结构化字段不变；同步当前 IOX 54 灰口径；全套 1354；版本 1.99.96。

## v1.99.95（2027-01-02）

- 接棒 dot 16:25 SMT/券分域纠正：服务红保留但 coupon_impact unknown；独立账单/券匹配复用正式三项规则；旧 <=0.4 BGA 阈值纠正；ENIG 费率逻辑不改；全套 1354；版本 1.99.95；仍待 dot 独立复验。

## v1.99.94（2027-01-02）

- 接棒 dot 15:30 七候选整合：IOX 256 source-only PAD 身份新增 114；Origin Device 默认 vs 显式 PCB footprint 诊断 5 工程 +1 聚合灰（4 实例）；BrewHA R/FILL 旁证；FOC/IOX 源层/源孔旁证；524 间距 170 审查组 HTML；独立 contact_revision.py v1.0 默认不接入；全套 1344；版本 1.99.94；未带私证/真实板文件；仍待 dot 独立复验。

## v1.99.93（2027-01-02）

- 多条 PCB DOCTYPE 或非 FOOTPRINT/PCB DOCTYPE 冲突拒绝组件位置 unknown conflicting_doctype；公开 FOOTPRINT+PCB 模板合法；新增 test_dot_v1192_multiple_doctype_conflict.py；全套 1312；版本 1.99.93；仍待 dot 独立复验。

## v1.99.92（2027-01-02）

- 重复 HEAD 即使 title/uuid 完全相同也拒绝 unknown；新增 test_dot_v1191_duplicate_identical_heads.py；全套 1311；版本 1.99.92；仍待 dot 独立复验。

## v1.99.91（2027-01-02）

- 多条 HEAD 全缺 uuid/title 也拒绝 unknown；新增 test_dot_v1190_multiple_incomplete_heads.py；全套 1310；版本 1.99.91；仍待 dot 独立复验。

## v1.99.90（2027-01-02）

- 多条 HEAD 缺失 title/uuid 保守冲突拒绝；新增 test_dot_v1189_multiple_head_missing_field.py；全套 1309；版本 1.99.90；仍待 dot 独立复验。

## v1.99.89（2027-01-02）

- 原生 KiCad drc.v1 实际 schema 不支持边界测试（combined unconnected error + dangling warning 仍只 OFFICIAL-DRC-UNSUPPORTED unknown）；全套 1308；版本 1.99.89；仍待 dot 独立复验。

## v1.99.88（2027-01-02）

- 新增公开仓库私有 Drive 链接/私钥/令牌只读扫描回归；当前 0 命中；全套 1307；版本 1.99.88；仍待 dot 独立复验。

## v1.99.87（2027-01-02）

- 数组 PCB 重复 COMPONENT id 整批拒绝测试（正控保留 generic binding）；全套 1306；版本 1.99.87；仍待 dot 独立复验。

## v1.99.86（2027-01-02）

- 原始数组记录检出重复 COMPONENT id -> duplicate_component_id unknown；公开 940 条不变；新增 test_dot_v1185_duplicate_component_id.py；全套 1305；版本 1.99.86；仍待 dot 独立复验。

## v1.99.85（2027-01-02）

- DOCTYPE 1.8 少于 9 字段截断 COMPONENT 行保守 unknown（malformed_component_truncated）；公开 940 条不变；新增 test_dot_v1184_doctype18_truncated_component.py；全套 1304；版本 1.99.85；仍待 dot 独立复验。

## v1.99.84（2027-01-02）

- COMPONENT len>10 多余字段保守 unknown（malformed_component_extra_fields）；公开 940 条不变；新增 test_dot_v1183_component_extra_fields.py；全套 1303；版本 1.99.84；仍待 dot 独立复验。

## v1.99.83（2027-01-02）

- 公开 940 条状态分布断言 811 extracted + 129 unknown；全套 1302；版本 1.99.83；仍待 dot 独立复验。

## v1.99.82（2027-01-02）

- COMPONENT 第 10 字段显式非 None 保守 unknown（malformed_component_tail10）；公开 940 条不变；新增 test_dot_v1182_component_tail10_validation.py；全套 1302；版本 1.99.82；仍待 dot 独立复验。

## v1.99.81（2027-01-02）

- COMPONENT partition bool/非数字串/其他整数保守 unknown（malformed_component_partition）；公开 940 条不变；新增 test_dot_v1181_component_partition_validation.py；全套 1301；版本 1.99.81；仍待 dot 独立复验。

## v1.99.80（2027-01-02）

- COMPONENT 第 9 字段非整型 0/1 保守 unknown（malformed_component_tail）；公开 940 条不变；新增 test_dot_v1180_component_tail_validation.py；全套 1300；版本 1.99.80；仍待 dot 独立复验。

## v1.99.79（2027-01-02）

- DOCTYPE 1.8 COMPONENT 第 8 字段非 dict 保守 unknown（malformed_component_meta）；公开 940 条不变；新增 test_dot_v1179_malformed_component_meta.py；全套 1299；版本 1.99.79；仍待 dot 独立复验。

## v1.99.78（2027-01-02）

- 新增公开 15 .epro 层数候选 strict unknown/不喂券/无物理堆叠测试；全套 1298；版本 1.99.78；仍待 dot 独立复验。

## v1.99.77（2027-01-02）

- 新增数组 PAD_NET 重复/冲突保守拒绝测试；全套 1297；版本 1.99.77；仍待 dot 独立复验。

## v1.99.76（2027-01-02）

- 新增数组 HEAD 仅 uuid 冲突测试；单 HEAD 正常；全套 1295；版本 1.99.76；仍待 dot 独立复验。

## v1.99.75（2027-01-02）

- 测试锁定 Origin 原始 27 不同封装 ID/13 局部中心距差异（含 U8/U6），产品仍 0 数值/不喂 SMT；全套 1294；版本 1.99.75；仍待 dot 独立复验。

## v1.99.74（2027-01-02）

- 测试锁定 Origin 85 库 pitch 候选 0 数值/不喂 SMT/几何 false；全套 1294；版本 1.99.74；仍待 dot 独立复验。

## v1.99.73（2027-01-02）

- 新增 generic pad 8 变体矩阵测试（层/孔/坐标不冒充 PTH、不写 layer_code）；全套 1294；版本 1.99.73；仍待 dot 独立复验。

## v1.99.72（2027-01-02）

- 测试锁定 generic epro-footprint-pad-binding/无 kind/无 PTH 字符串/无 layer_code；全套 1293；版本 1.99.72；仍待 dot 独立复验。

## v1.99.71（2027-01-02）

- project.json footprints 条目内 uuid 与键不一致保守 unknown；公开 Origin 不变；新增 test_dot_v1171_project_footprint_uuid_mismatch.py；全套 1293；版本 1.99.71；仍待 dot 独立复验。

## v1.99.70（2027-01-02）

- dict 形态 HEAD 冲突同样拒绝并告警，库条目 unknown 不 join；新增 test_dot_v1170_dict_head_conflict.py；全套 1292；版本 1.99.70；仍待 dot 独立复验。

## v1.99.69（2027-01-02）

- 测试锁定 Origin PCB-only 投影 27 显式封装歧义/110 候选、不依赖原理图、0 数值/不喂 SMT；全套 1291；版本 1.99.69；仍待 dot 独立复验。

## v1.99.68（2027-01-02）

- DOCTYPE PCB 1.7/1.8 固定 COMPONENT 字段语义，畸形行直接 unknown 不再回退旧布局猜 x/y；公开 940 条字段不变；新增 test_dot_v1168_doctype18_malformed_no_fallback.py；全套 1291；版本 1.99.68；仍待 dot 独立复验。

## v1.99.67（2027-01-02）

- 新增 940 条公开遗留 PCB COMPONENT 字段/身份回归：字段 940/940 一致、0 假 extracted；explicit Device 940/Footprint 812；全套 1290；版本 1.99.67；仍待 dot 独立复验。

## v1.99.66（2027-01-02）

- 数组库多条 HEAD title/uuid 冲突拒绝并告警，库条目 unknown 不 join；新增 test_dot_v1166_conflicting_array_head.py；全套 1289；版本 1.99.66；仍待 dot 独立复验。

## v1.99.65（2027-01-02）

- project.json footprints title 与库 HEAD title 冲突保守 unknown；公开 Origin 不变；新增 test_dot_v1165_project_footprint_title_mismatch.py；全套 1288；版本 1.99.65；仍待 dot 独立复验。

## v1.99.64（2027-01-02）

- HEAD.uuid 与 .efoo 文件名显式不一致时保守 unknown（head_uuid_filename_mismatch）；公开 Origin 结果不变；新增 test_dot_v1164_library_head_uuid_mismatch.py；全套 1287；版本 1.99.64；仍待 dot 独立复验。

## v1.99.63（2027-01-02）

- 数组 HEAD 记录读取 uuid/title：Origin 85 库名+uuid 解析、join 166/171 candidate_unverified（5 unknown 对应重复焊盘号），27 显式不同封装仍 ambiguous，83 新局部候选均 feeds_smt=false/无最小间距值；全套 1286；版本 1.99.63；仍待 dot 独立复验。

## v1.99.62（2027-01-02）

- 重复 project.json 成员拒绝后写覆盖并告警，保持无绑定/灰灯；新增 test_dot_v1162_duplicate_project_json.py；全套 1285；版本 1.99.62；仍待 dot 独立复验。

## v1.99.61（2027-01-02）

- 固化畸形 PAD 局部坐标不写 local_x/y 的保守回归；代码无行为变化；全套 1284；版本 1.99.61；仍待 dot 独立复验。

## v1.99.60（2027-01-02）

- 修复 legacy 模板缓存被先前显式组件库头拒绝污染的顺序问题；新增 test_dot_v1160_legacy_header_cache_order.py；全套 1283；版本 1.99.60；仍待 dot 独立复验。

## v1.99.59（2027-01-02）

- 固化 SMB 等义 alias 重排/正负零两条回归（负间隙红保留、几何不完整局部灰不夹带别名冲突灰）；代码无行为变化；全套 1282；版本 1.99.59；仍待 dot 独立复验。

## v1.99.58（2027-01-02）

- STM legacy 7 目标身份精确断言；代码无行为变化；全套 1280；版本 1.99.58；仍待 dot 独立复验。

## v1.99.57（2027-01-02）

- Origin 16-hex footprint 库键兼容，公开 Origin 输出 132 source-only 绑定（不升几何）；跨板绑定签名移除板级网络名，C25 仅网络不同不再误判 ambiguous，27 例显式不同封装仍灰；新增 test_dot_v1157_origin_16hex_bindings.py；v1127 同步 name-only 语义；全套 1280；仍待 dot 独立复验。

## v1.99.56（2027-01-02）

- 增补 legacy Device→Footprint 回退正向与 5 类保守负控测试；代码无行为变化；全套 1279；版本 1.99.56；仍待 dot 独立复验。

## v1.99.55（2027-01-02）

- STM public legacy Device→Footprint 7 目标焊盘输出 source-only 绑定（121 total），不升几何；新增 test_dot_v1155_stm_legacy_device_bindings.py；全套 1277；版本 1.99.55；仍待 dot 独立复验。

## v1.99.54（2027-01-02）

- 固化公开实板 Kraken 9/9、STM 105 件 100 extracted/5 missing_footprint、Origin 27 ambiguous/0 数值间距回归；新增 test_dot_v1154_public_real_metadata.py；全套 1276；版本 1.99.54；仍待 dot 独立复验。

## v1.99.53（2027-01-02）

- DRC 私有 218 例本地回放 218/218（v1.99.51 210/218），修剩余 affected 元数据 false red 与 1 回归；新增 test_dot_v1153_drc_affected_role.py；全套 1273；版本 1.99.53；仍待 dot 独立复验。

## v1.99.52（2027-01-02）

- 1.8 COMPONENT 9/10 字段结构定类，修 partition 字符串/signed angle/非法 layer 回退旧索引读错；私证 6 变体核对；新增 test_dot_v1152_component_18_schema.py；全套 1269；版本 1.99.52；仍待 dot 独立复验。

## v1.99.51（2027-01-02）

- DRC 角色/身份/独立证据边界修复（见 README v1.99.51）；本地回放 dot 218 例 210/218；新增 test_dot_v1151_drc_role_boundaries.py；全套 1268；版本 1.99.51；仍待 dot 独立复验。

## v1.99.50（2027-01-02）

- 多板同 designator 不同显式 ref 端到端 ambiguous 集成测试；代码无变化；全套 1259；版本 1.99.50。

## v1.99.49（2027-01-02）

- 固化 DRC 252 组合矩阵回归测试；代码无变化；全套 1258；版本 1.99.49。

## v1.99.48（2027-01-02）

- DRC status ok details 空时 checks/items 独立红保留红+CONFLICT；新增 1 测试；全套 1257；版本 1.99.48。

## v1.99.47（2027-01-02）

- DRC failed 状态 details 空时遍历其他容器保留显式红 child；新增 1 测试；全套 1256；版本 1.99.47。

## v1.99.46（2027-01-02）

- DRC passed=false 空 details 但其他容器显式红 child 保留红+passed mismatch；新增 1 测试；全套 1255；版本 1.99.46。

## v1.99.45（2027-01-02）

- DRC ok 根畸形/空映射不假绿；passed=true 但其他容器显式红 child 保留红+passed mismatch；新增 2 测试；全套 1254；版本 1.99.45。

## v1.99.44（2027-01-02）

- DRC 纯映射字典（checks/findings 等 {id:leaf}）递归保留红 child；最小 ok 根不再丢红；新增 1 测试；全套 1252；版本 1.99.44。

## v1.99.43（2027-01-02）

- DRC checks/list/items 字典嵌套映射内显式红 child 递归保留；ok 根不假绿、warning 根不吞红；新增 2 测试；全套 1251；版本 1.99.43。

## v1.99.42（2027-01-02）

- 多板 array instance geometry 坏第二板整批丢弃负控；代码无变化；全套 1249；版本 1.99.42。

## v1.99.41（2027-01-02）

- array instance geometry 支持同 archive 多 PCB（独立索引、唯一 id、签名分歧 ambiguous）；新增 1 测试；全套 1248；版本 1.99.41。

## v1.99.40（2027-01-02）

- generic pad binding local_x_units/local_y_units 正向断言；代码无变化；全套 1247；版本 1.99.40。

## v1.99.39（2027-01-02）

- ok=true 直接空 findings/errors/details/checks 容器归 unknown；全套 1247；版本 1.99.39。

## v1.99.38（2027-01-02）

- status ok errors=[] 空结果容器归 unknown（保留裸 errors=[] 旧契约）；全套 1247；版本 1.99.38。

## v1.99.37（2027-01-02）

- ok 根带红 child 不整板绿；裸空容器（findings/items/details/list/checks）不假绿；新增 2 测试；全套 1247；版本 1.99.37。

## v1.99.36（2027-01-02）

- warning checks/list/items 无 errorType 显式红+定位 child 保留；新增 2 测试；全套 1245；版本 1.99.36。

## v1.99.35（2027-01-02）

- SMB 等义 alias 逆序/表达不同规范化全等消冲突灰；新增 2 测试；全套 1243；版本 1.99.35。

## v1.99.34（2027-01-02）

- 同 hex 引用跨板局部 PAD 绑定签名分歧归 ambiguous；新增 2 测试；全套 1241；版本 1.99.34。

## v1.99.33（2027-01-02）

- 重复 ATTR ID 跨 parent 冲突广播；新增 1 测试；全套 1239；版本 1.99.33。

## v1.99.32（2027-01-02）

- warning checks/list errorType 强身份单独即保留红 child；新增 1 测试；全套 1238；版本 1.99.32。

## v1.99.31（2027-01-02）

- native PAD 大写字段别名容错；新增 1 测试；全套 1237；版本 1.99.31。

## v1.99.30（2027-01-02）

- 增补混合库缺 VIA 绑定负控；代码无变化；全套 1236；版本 1.99.30。

## v1.99.29（2027-01-02）

- warning checks/list 显式红 severity+errorType 无 type 也保留；新增 1 测试；全套 1235；版本 1.99.29。

## v1.99.28（2027-01-02）

- warning checks/list 带 errorType 身份红 child 保留不吞；新增 2 测试；全套 1234；版本 1.99.28。

## v1.99.27（2027-01-02）

- 混合 VIA+PAD 库输出 generic source-only pad binding；新增 1 测试；全套 1232；版本 1.99.27。

## v1.99.26（2027-01-02）

- DRC warning items 无 severity 但显式类型+身份红 child 保留；新增 2 测试；全套 1231；版本 1.99.26。

## v1.99.25（2027-01-02）

- 增补严格占位过滤负控测试；全套 1229；版本 1.99.25。

## v1.99.24（2027-01-02）

- DRC ok=true 仅空结果容器不绿；扩展测试；全套 1228；版本 1.99.24。

## v1.99.23（2027-01-02）

- SMB 同记录等义 alias 首尾空白规范化全等；新增 1 测试；全套 1228；版本 1.99.23。

## v1.99.22（2027-01-02）

- ok=true value={}/[] 空容器不绿；新增 1 测试；全套 1227；版本 1.99.22。

## v1.99.21（2027-01-02）

- ERP 1.8 COMPONENT partition=1/'1' 位置/层/角度正确；新增 1 测试；全套 1226；版本 1.99.21。

## v1.99.20（2027-01-02）

- efoo 重复 PAD ID 冲突先于 resolved 检测，封装 unknown；新增 1 测试；全套 1225；版本 1.99.20。

## v1.99.19（2027-01-02）

- PCB-only 显式 hex Footprint 冲突归 ambiguous_pcb_footprint；新增 2 测试；全套 1224；版本 1.99.19。

## v1.99.18（2027-01-02）

- ERPU 重复 ATTR ID 多来源冲突不再后写胜；新增 1 测试；全套 1222；版本 1.99.18。

## v1.99.17（2027-01-02）

- Kraken 候选更正为 generic footprint_instance_pad_bindings、无硬写层；严格三条件过滤空占位；全套 1221；版本 1.99.17。

## v1.99.16（2027-01-02）

- efoo 库 bare UUID + HEAD title/uuid 读取修复 join；新增 1 测试；全套 1221；版本 1.99.16。

## v1.99.15（2027-01-02）

- Kraken 纯 PTH 阵列 source-only 候选字段 footprint_instance_pths；新增 1 测试；全套 1220；版本 1.99.15。

## v1.99.14（2027-01-02）

- DRC passed+globalIndex 的 list/result/value 容器 child31 不再被 COUNT-MISMATCH 吞；新增 1 测试；全套 1219；版本 1.99.14。

## v1.99.13（2027-01-02）

- DRC warning 根 items 显式红 child31 不被整根吞，affected ID9 保持不红；新增 2 测试；全套 1218；版本 1.99.13。

## v1.99.12（2027-01-02）

- DRC 泛 severity 根保 child31、空状态不虚绿、长 objs 尾哈希、unsupported 红计数真实；新增 3 测试；全套 1216；版本 1.99.12。

## v1.99.11（2027-01-02）

- ERP 1.8 COMPONENT 7 字段/len22 ATTR null XY/PAD_NET 6 字段尾 0 定向修复；新增 1 测试；全套 1213；版本 1.99.11。

## v1.99.10（2027-01-02）

- SMB verified + 不完整区分几何完整性灰，保局部测量；新增 1 测试；全套 1212；版本 1.99.10。

## v1.99.9（2027-01-02）

- DRC 长 detail 尾哈希不吞、camel+snake globalIndex 冲突降灰；新增 2 测试；全套 1211；版本 1.99.9。

## v1.99.8（2027-01-02）

- DRC typed+index 真 leaf（带 checks/items）保 31、warning 34 不冒 9 红；新增 3 测试；全套 1209；版本 1.99.8。

## v1.99.7（2027-01-02）

- DRC 修 value/result 嵌套 child31 虚绿、pass true 空 details 旁真实 findings/errors 保留、objs canonical；新增 3 测试；全套 1206；版本 1.99.7。

## v1.99.6（2027-01-02）

- SMB 空白差异坏 ID 归歧义降灰，独立对保红；新增 2 测试；全套 1203；版本 1.99.6。

## v1.99.5（2027-01-02）

- DRC provider 无 type 报告头 error 不误红、value 根递归保 child；同 ID/detail 不同 objs 不误并；新增 2 测试；全套 1201；版本 1.99.5。

## v1.99.4（2027-01-02）

- 修 DRC indexed wrapper：globalIndex 空/false passed 不虚绿不误红，保 child31；unsupported indexed report 不误红；新增 2 测试；全套 1199；版本 1.99.4。

## v1.99.3（2027-01-02）

- SMB 不完整/阈值冲突保局部测量灰、有符号零同物理对只计 1；DRC snake global_index 与官方同位置不同详情不误并；新增 3 测试；全套 1197；版本 1.99.3。

## v1.99.2（2027-01-02）

- 修 dot 01:04 两项 P0：DRC status ok + globalIndex wrapper 不再吞 child31 虚绿；VIP 原生 TopLayer/BottomLayer 层名哨兵复用统一归一（矛盾层码/MultiLayer/Inner1 仍灰）；新增 2 测试；全套 1194；版本 1.99.2。

## v1.99.1（2027-01-02）

- FOC 相关 4 层 via span 18 组合成回归测试；全套 1192；版本 1.99.1。

## v1.99.0（2027-01-02）

- assembly/mpn 离线审查接入 CLI `--assembly-review`/`--mpn-review` 与 MCP `review_assembly`/`review_mpn`；非绿 exit3/红 exit1、release_allowed 恒 false；新增 2 测试；全套 1191；版本 1.99.0。

## v1.98.0（2027-01-02）

- SMB 冲突别名候选 ID 歧义剔除、同物理 pair 来源/唯一计数；VIP 混合独立红+灰；新增 3 测试；全套 1189；版本 1.98.0。

## v1.97.0（2027-01-02）

- DRC 根/子容器/别名/REPORT_* 角色完善；SMB 阈值别名冲突灰保几何；VIP lookup_failed/source/layer 畸形灰；新增 4 测试；全套 1186；版本 1.97.0。

## v1.96.0（2027-01-02）

- DRC：leaf 含 checks 保真正 leaf ID、report_status 根不误红、dedupe 同 ID 不同 detail/无 ID 不同 net 不误吞；新增 3 测试；全套 1182；版本 1.96.0。

## v1.95.0（2027-01-02）

- 装配 excluded 与 fitted 重叠在缺/空 approved 时专项灰；bom_items ref/reference alias 冲突专报；新增 2 测试；全套 1179；版本 1.95.0。

## v1.94.0（2027-01-02）

- P0 批次：MPN 非文本元数据不崩保独立红、重复 conflict 顺序无关；assembly 大 int/非字符串 key；DRC 根报告角色不误红且保 child；VIP typed 声明严格灰、矛盾不清钻；SMB 不完整/重复/别名保局部红、SQUARE 不等灰；新增 4 测试；全套 1177；版本 1.94.0。

## v1.93.0（2027-01-02）

- span lookup_failed/span_issue 与声明矛盾降灰；layer_count 接受 integral float 4.0 与层数口径一致；新增 2 测试；全套 1173；版本 1.93.0。

## v1.92.0（2027-01-01）

- DRC 叶元数据 red 不降灰、warning items 不虚红、深度 8→32 保深包装红、>32 标截断、dedupe 保 globalIndex；新增 3 测试；全套 1171；版本 1.92.0。

## v1.91.0（2027-01-01）

- DFM-SMB-01：非空 geometry_complete 非布尔 true 不绿；别名/畸形保留可证红+冲突灰；重复同 ID 分组消歧逆序一致；跨别名同 ID 矛盾不当红；side/layer 冲突灰；新增 4 测试；全套 1168；版本 1.91.0。

## v1.90.0（2027-01-01）

- 收紧 SMD 无孔哨兵：仅合法一致哨兵不误灰；非法/物理矛盾哨兵保持 HOLE-UNKNOWN 不误红；新增 2 测试；全套 1164；版本 1.90.0。

## v1.89.0（2027-01-01）

- 装配 bad_source 不吞独立红；alias 冲突专报；缺 approved excluded 仍专报；畸形 MPN map/bom_items/额外 map ref 专报；空 passive MPN 明报；MPN API 安全 repr/重复矛盾顺序无关/跨 ref 同 MPN 元数据冲突；新增 6 测试；全套 1162；版本 1.89.0。

## v1.88.0（2027-01-01）

- via_span.declared/kind 非字符串不崩降灰；native SMD no_hole_sentinel/hole_present=false 视为无孔不误红灰；新增 2 测试；全套 1156；版本 1.88.0。

## v1.87.0（2027-01-01）

- DFM-SMB-01：别名冲突/旋转非法/数值超限 unknown；畸形条目保留其他合法独立红；空alias/两alias冲突/geometry_complete=false 空开窗不再绿；新增 4 测试；全套 1154；版本 1.87.0。

## v1.86.0（2027-01-01）

- via_in_pad_candidate 遇未知 span/盲埋缺层序/带孔 pad 保持 unknown 不冒充 full1；新增 2 测试；全套 1150；版本 1.86.0；DRC 重复计数下轮。

## v1.85.0（2027-01-01）

- DFM-SMB-01：同面配对、唯一 id、明示 side、真实 shape（圆/矩形/圆矩形）与完整性校验；跨面/重复id/矩形与radius矛盾/单畸形 unknown；矩形-圆真实重叠红不再假绿；新增 4 测试；全套 1148；版本 1.85.0。

## v1.84.0（2027-01-01）

- span 非布尔/非法盲埋组合/四层46层拒绝；PTH 偏心孔心与槽孔 capsule 几何、孔边相交/几何缺失灰灯；真实铜环仍红；新增 3 回归；全套 1144；版本 1.84.0。DFM-SMB-01 与 DRC 重复计数下轮。

## v1.83.0（2027-01-01）

- 修 dot 22:33：DRC 红/警告叶 provenance 元数据；assembly 缺源不吞独立红、条件 scope/excluded、严格 SHA/数值、双源冲突与占位补全且不误伤 TBD1234；span 兼容真实 parser blind_via_rule；新增 5 回归；全套 1141；版本 1.83.0。

## v1.82.0（2027-01-01）

- 新增 mpn_review.review_mpn_identity：批准 MPN/实际料号身份+厂商/功能/封装三类审查（采购差异 unknown、明确功能/封装冲突 red、缺权威灰、精确匹配仅身份一致不放行）；不做后缀规范化；新增 3 例匿名合成测试；全套 1136；版本 1.82.0。仅审查 API，未接 CLI/MCP。

## v1.81.0（2027-01-01）

- assembly_review：TBD/unknown/待定/N/A 等 MPN 占位值→ASSY-MPN-PLACEHOLDER unknown；summary 增 mpn_placeholder_count；匿名 150-ref 合成回归（29 placeholder + 27 model）；全套 1133；版本 1.81.0。未实现批准 MPN 功能/封装匹配，不称已修。

## v1.80.0（2027-01-01）

- 锁定 dot 22:05 span 精确场景：4 层 bottom blind 2↔16 仅覆盖 2/16（Inner15 不假红）；畸形布尔端点/越界层数/非法 through 端点 unknown；模块文档同步；新增 2 测试；全套 1131；版本 1.80.0。

## v1.79.0（2027-01-01）

- 修 dot 22:02/22:03：DRC status:error wrapper/warning affected items 假红；assembly_review approved 缺失不吞局部/DNP 具体冲突/重复 bom_items/数字 MPN/非法条件/空白 ref/无源值误识/超大 int；via span 真实层序（bottom blind 2→15 含 16）与异常端点/非铜 pad/声明矛盾降灰；新增 test_dot_v179_regressions.py 4 例；全套 1129；版本 1.79.0。

## v1.78.0（2027-01-01）

- via_in_pad：PTH 原孔内重复钻（via fully in pad.hole_r）→ PCB-VIA-IN-PAD-DUPLICATE-DRILL unknown，不判 VIP；孔环内真实过孔仍按层数判红；新增 2 测试；全套 1125；版本 1.78.0。

## v1.77.0（2027-01-01）

- 新增 assembly_review.py：DNP/BOM/CPL/批准拟装/MPN 离线审查 A–E（A 意图冲突 unknown 阻断、B 局部一致非全板通过、C 漏件/多装 red、D 空 MPN 型号样 Value unknown、E 来源 SHA/条件/朝向范围 unknown；重复 ref insufficient）；仅 API，未接 CLI/MCP；新增 test_assembly_review_v177.py；全套 1123；版本 1.77.0。

## v1.76.0（2027-01-01）

- 过孔 span/层边界：through span 优先于通过对象携带的 code1；blind/buried 按 span 限层；span_unknown/code99/非法层/未知自定义层/层名矛盾降灰不假绿假红；旧无 via_span 兼容；新增 test_dot_v176_via_span_boundary.py；全套 1118；版本 1.76.0。

## v1.75.0（2027-01-01）

- 修 v1.73 回归：DRC 恢复报告层 items 扫描，违例叶 details/items 不作 wrapper，顶层/嵌套显式红保留；PTH/SMD local layerId1 随元件面镜像（45 底层 SMD→Bottom2、126 顶层→Top1、37 PTH→MULTI12），local2/缺失层打 unverified；新增 2 例；全套 1117；版本 1.75.0。

## v1.74.0（2027-01-01）

- dot 21:07 Origin 多 PCB 来源冲突：board_to_check_input 收集原理图显式 footprint 引用，双 PCB 同位号 PCB 侧无引用但原理图显式不同引用时返回 ambiguous_pcb_footprint unknown（不再 name-only）；真实 Origin 27 例；新增 1 测试；全套 1115；版本 1.74.0。

## v1.73.0（2027-01-01）

- dot 21:07 PTH layer scope：_native_pad_geometry 分开 component_layer_code 与有效 pad layer_code（本地 layerId=12 MULTI），via_in_pad 将 12 视为贯穿；FOC 37 ROUND PTH layer_code=12、171 SMD=1；旧 v053 测试更新；新增 tests/test_dot_v173_pth_layer_scope.py 2 例；全套 1114；版本 1.73.0。

## v1.72.0（2027-01-01）

- P0 嵌套已知红保留：drc_bridge._preserve_explicit_red 递归扫描未支持 wrapper/details/list/violations 内显式红叶子，仍返回 OFFICIAL-DRC-UNSUPPORTED；warning 不误红；test_drc_provider 增 1 例；全套 1112；版本 1.72.0。

## v1.71.0（2027-01-01）

- docs/REGRESSION_STATUS.md 当前段同步到 v1.71/1111/CI #312，补充 P0 拒收与 Q98–Q108 待复验状态；test_dot_v164 锚点更新；版本 1.71.0；全套 1111。

## v1.70.0（2027-01-01）

- 锁定 severity 权威口径（dot 20:54 starved_thermal=error）：test_drc_provider 增 1 例，同类型 error 保留红、warning 仅 unsupported；全套 1111；版本 1.70.0。

## v1.69.0（2027-01-01）

- drc_bridge 对未支持报告保留顶层结果容器显式已知红并另列 OFFICIAL-DRC-UNSUPPORTED；warning-only 仍单条灰；test_drc_provider 增 1 例；全套 1110；版本 1.69.0。

## v1.68.0（2027-01-01）

- Q109 P0：drc_bridge 拒绝 KiCad 原生 drc.v1 报告与未支持 provider/schema/版本，返回 OFFICIAL-DRC-UNSUPPORTED；独立已知红保留；tests/test_drc_provider.py 6 例。
- Q98–Q108：多 PCB pitch 隔离、层数候选灰灯、第 7/11 层坏 LINE 阻断、epru2 NORMAL 通孔/Device 元数据实例焊盘/板级 PAD 补提、旧 .epro 嵌套封装通孔与实例矩形焊盘补提；新增对应 8 个测试文件；全套 1109。
- 文档同步；版本 1.68.0。

## v1.67.0（2027-01-01）

- 新增 tools/mcp_stdio_probe.py 真管道 MCP 探针（initialize/tools/list/tools/call check_board，校验 3 工具/协议/isError/SMT-BGA-04 红灯，rc0/1）；docs/MCP_EVIDENCE.md 补可复现命令；新增 tests/test_dot_v167_mcp_stdio_probe.py 1 例；版本 1.67.0；全套 1060。

## v1.66.0（2027-01-01）

- 修正 MCP 证据分级：EVIDENCE 记录 Inspector CLI 与 Codex CLI 模型自动 tools/call 端到端成功、Antigravity/gemini 部分、Claude Code 握手、Cursor 配置发现；REGRESSION_STATUS 同步；明确 Cursor/Claude Code 端到端与真实 .epro MCP 未测。
- 新增 tests/test_dot_v166_mcp_evidence_tiers.py 1 例；版本 1.66.0；全套 1059。

## v1.65.0（2027-01-01）

- EVIDENCE.md 更新 MCP（Claude Code 2.1.358 握手/Cursor 部分配置、端到端未测）与真实 Benchmark（20 块 219/223 灰、IOX/Micro 当前灰/历史绿标注、不计算准确率）。
- 新增 tests/test_dot_v165_evidence_docs.py 1 例；版本 1.65.0；全套 1058。

## v1.64.0（2027-01-01）

- docs/REGRESSION_STATUS.md 更新为 v1.64 当前状态（1057/1057、CI #305、219/223 灰、20/20、IOX/Micro 当前 BRD-SIZE-ERR、未关闭项）；v0.58 降为历史基线。
- 新增 tests/test_dot_v164_regression_status.py 1 例；版本 1.64.0；全套 1057。

## v1.63.0（2027-01-01）

- dot 01:04 相邻矩形 L/T union：
  - _outline_chain_error 边切分/内部边对消/stitch/共线合并，支持异高异宽相邻轴对齐矩形；
  - 相同叠放、面积重叠、角点接触仍灰；新增 tests/test_dot_v163_adjacent_l_shape.py 2 例；版本 1.63.0；全套 1056。

## v1.62.0（2027-01-01）

- dot 23:03 Q68 父层7：
  - motor._check_enable 检测 motor_driver 父层错放的已知禁能测量/反证字段并 unknown 撤销局部绿；
  - 静态绿对照保留；新增 tests/test_dot_v162_motor_parent_layer.py 2 例；版本 1.62.0；全套 1054。

## v1.61.0（2027-01-01）

- dot 01:04 嵌套元数据误灰：
  - _line_outline_hint 顶层扫描 _top_level_scan，忽略嵌套 type/layerId；
  - 顶层 POLY 坏行仍阻断、literal 坏 POLY 不回归；
  - 新增 tests/test_dot_v161_nested_outline_hint.py 2 例；版本 1.61.0；全套 1052。

## v1.60.0（2027-01-01）

- dot 01:04 拆段/Q67 对照：
  - epro2 同成员双 PCB 段 vs ZIP 双成员解析一致性测试；
  - dedupe 混合正常红 + 1e308/10**400 坐标红四条全保留；
  - 新增 tests/test_dot_v160_epro2_split_and_red.py 2 例；版本 1.60.0；全套 1050。

## v1.59.0（2027-01-01）

- dot 01:04 非正交旋转 R 误差界：
  - outline 携带 width_error_mm/height_error_mm（1e-6×max(1,dim)），board/board_to_check_input 透传；
  - BRD-SIZE-100/MIN 与 coupons 在 100/10mm 误差界内转 unknown；
  - 新增 tests/test_dot_v159_rotated_error_bound.py 2 例；版本 1.59.0；全套 1048。

## v1.58.0（2027-01-01）

- dot 01:04 相邻共线矩形 union：
  - _outline_chain_error 对两块同高/同宽轴对齐矩形共享完整边的合法并集归一为单矩形，共享边不作重复边；
  - 相同叠放/半偏移重叠仍灰；新增 tests/test_dot_v158_adjacent_rects.py 2 例；版本 1.58.0；全套 1046。

## v1.57.0（2027-01-01）

- dot 01:04 真实基准更新：
  - IOX-77/Micro-Profilometer 当前实测改为 BRD-SIZE-ERR unknown（8/9 灰），提取 3236/3551、2297/2507 不变；旧 2 绿标为历史测量；
  - real_samples.json findings/run_version/notes 更新；RESULTS_REAL 重生成 219/223 灰（0.982），绿4；REAL_BENCHMARK/README/其他文档计数同步；
  - 历史测试 v133/v137/v143 断言更新为当前值；新增 tests/test_dot_v157_real_benchmark.py 2 例；版本 1.57.0；全套 1044。

## v1.56.0（2027-01-01）

- dot 01:04 库/绑定坏行传播：
  - parse_record_line 告警 rec_id；_line_binding_hint 识别 PAD/META/DOCHEAD/DOCTYPE/ATTR 坏行；
  - parse_document/parse_epru_lines/parse_epru2_lines 记 binding_parse_errors 并写入段；
  - 引用绑定检查合并 binding_parse_errors，高 ticket 坏 PAD/META/DOCHEAD 与低 ticket 坏后合法高 ticket 均阻断旧坐标，无关 TEXT 负控保留；
  - 新增 tests/test_dot_v156_binding_errors.py 2 例；版本 1.56.0；全套 1042。

## v1.55.0（2027-01-01）

- dot 01:04 旧 array 板框归属：
  - _line_outline_hint 捕获 literal 数组坏 POLY / ARC / LINE 层7/11；
  - ARC 分支先按 f[4] 层码判 7/11 再阻断，不依赖 _parse_arc_record 铜层门；
  - LINE 板框层改为 EPRU_BOARD_OUTLINE_LAYERS(7/11)；
  - 新增 tests/test_dot_v155_array_outline.py 3 例；版本 1.55.0；全套 1040。

## v1.54.0（2027-01-01）

- dot 01:04 v1.52 验收：
  - R 0/180 原角点、90/270 精确边长互换；单 R 用原始 w/h 解析尺寸，100×50 正交四向 BRD/OSP 全绿；
  - _dim_text 用 repr 可往返；nextafter 临界红且文案显示原值；
  - drc_bridge 等 _num 捕 OverflowError，_coord_quant 防 1e308*100 溢出丢 finding；
  - 新增 tests/test_dot_v154_rotation_overflow.py 3 例；版本 1.54.0；全套 1037。

## v1.53.0（2027-01-01）

- dot 00:43 板框段隔离/LAYER 误灰：
  - _extract_outline 按 _doc_segments 的 PCB 段过滤记录，内嵌 FOOTPRINT 库局部 POLY layer11/LINE 不污染；
  - 跳过 LAYER/ATTR/PAD/VIA/NET 等非绘图记录，LAYER layerId11 不误灰；
  - 同文件显式多 PCB 段按段数灰；
  - 新增 tests/test_dot_v153_segment_outline.py 3 例；版本 1.53.0；全套 1034。

## v1.52.0（2027-01-01）

- dot 00:43 Q72 新边界：
  - _extract_outline 将 R 矩形闭合路径纳入统一拓扑，R+R/R+L 重复与 R 相交 POLY 均灰；
  - _outline_chain_error 增加顶点度 >2 拒绝（两三角形共顶点 4 边灰）；
  - 新增 tests/test_dot_v152_r_topology.py 2 例；版本 1.52.0；全套 1031。

## v1.51.0（2027-01-01）

- dot 00:43 v1.49 验收 P1：
  - BRD-SIZE-100/MIN 去 EPS 严格 `>`/`<`，临界 100.0000000004/9.9999999996 与 OSP 一致红；_dim_text 12 位小数，coupons._dim_text 同步；
  - _strict_dim 拒绝字符串/布尔/溢出；JSON 字符串宽 80/120 与券一致灰 exit3；
  - 引用 FOOTPRINT/DEVICE 段 strict_json_errors 传播阻断绑定；
  - 新增 tests/test_dot_v151_strict_dims.py 3 例；版本 1.51.0；全套 1029。

## v1.50.0（2027-01-01）

- dot 00:04 板框权威/坏行归属：
  - parse_record_line 告警 rec_type + _line_outline_hint 解码/去转义判定，parse_document/parse_epru_lines 记 outline_parse_error；
  - parse_epru2_lines 不再任意 POLY 文本误杀 META；坏 META 标题 POLY 保持绿；
  - 旧 array 板框 LINE/POLY 经 _outline_chain_error 验闭合拓扑，ARC 阻断；点列隐式闭合兼容；
  - 新增 tests/test_dot_v150_outline_authority.py 3 例；版本 1.50.0；全套 1026。

## v1.49.0（2027-01-01）

- dot 00:01 P1 精确几何值与外部声明权威拆开：
  - couponguard BRD-SIZE-100/MIN 只读 width_mm/height_mm，不读 width_mm_exact；新增 _dim_text 文案保精度；rules.toml 消息模板改 {w}/{h}/{min_dim}；
  - eprj3_parser.board_to_check_input 将可信内部精确尺寸以 width_mm/height_mm 透传，不暴露 exact 键；BoardIR 保留 exact 溯源；
  - --width-mm 覆盖冲突黄灯+按声明真实红；外部 JSON exact 键无法洗绿；
  - 新增 tests/test_dot_v149_exact_authority.py 3 例；版本 1.49.0；全套 1023。

## v1.48.0（2027-01-01）

- dot 23:34 旧 4 拓扑：
  - eprj3_parser._outline_segment_relation/_outline_chain_error：拒绝零长度/重复顶点边、自交/共线重叠、非相邻端点 4 度接触、点集共线零面积；
  - 往返重边、共线闭环、自交蝴蝶结、重复顶点退化均灰；合法闭合方形/多段矩形/R 矩形保留；
  - 新增 tests/test_dot_v148_topology.py 2 例；版本 1.48.0；全套 1020。

## v1.47.0（2027-01-01）

- dot 22:33 Q70 三项：
  - eprj3_parser._loads 递归 object_pairs_hook 拒绝重复 JSON 键；parse_document/parse_epru_lines/parse_epru2_lines 记 strict_json_errors 并阻断焊盘几何；
  - 同实例不同活跃 ATTR ID Footprint/Device 冲突集合阻断绑定，同 ID 高 ticket 更新保留；
  - 旧 array .epru DOCHEAD uuid 参与全格式 UUID 冲突索引；混合工程 native 独有逻辑网合并保留、geometry_complete=False；
  - 新增 tests/test_dot_v147_q70.py 3 例；版本 1.47.0；全套 1018。

## v1.46.0（2026-12-31）

- dot 23:34 板框 authority/精度/有限性/全格式门：
  - eprj3_parser：非 POLY 的明确板框记录灰；板框相关坏行 outline_parse_error 传播；空 L 拒；R 偏置精度损失转灰；±1e308 跨度非有限拒且不外泄；输出 width_mm_exact/height_mm_exact；
  - couponguard：BRD-SIZE-100/MIN 用未圆整精确尺寸，100.0004/9.9996 不再误绿；board_to_check_input 透传精确值；
  - 全格式多 PCB 统一灰（不再 legacy 失败 fallback array）；
  - 新增 tests/test_dot_v146_outline.py 3 例，fixture 3937.007874015748 精确 100mm；版本 1.46.0，全套 1015。

## v1.45.5（2026-12-31）

- 修复板框点列忽略第三个坐标或 `arc` 等附加字段后仍给出两项尺寸绿灯的问题。任一点格式不明，整段板框尺寸返回灰灯，该条 `POLY` 不计入提取成功数。
- 保留纯二维数组和对象的原有尺寸判定。未改动矩形命令、券规则或尺寸阈值，退化与自交轮廓仍待核对。
- 在 `tests/test_epro2_outline_v142.py` 新增 4 项回归，全套 1008 项。

## v1.45.4（2026-12-31）

- 修复矩形板框 `R` 命令忽略多余参数、负半径或超过短边一半的半径时仍给出尺寸绿灯的问题。异常记录不计入成功提取数，整段板框尺寸待核对。
- 无法表示的坐标或半径、斜转后未展开极值的圆角矩形均返回灰灯。保留未填旋转角或半径的简写，未改变券规则和尺寸阈值。
- 在 `tests/test_epro2_outline_v142.py` 新增 4 项回归，全套 1004 项。

## v1.45.3（2026-12-31）

- 修复电机禁能检查在复位引脚声明为低电平或高阻时忽略 SD 超阈值、高脉冲反证的问题。即使禁能标志为假或缺失，也不能回退到静态绿灯。保留已有的静态风险黄灯。
- 测量字段只从 `enable.disable_evidence` 读取。同级未定义字段、未配对的测量声明、显式空标志及超出浮点范围的测量整数均不能判绿。
- 在 `tests/test_motor_drc_v138.py` 新增 4 项离线回归，全套 1000 项。未更改电气阈值，未验证实机波形。

## v1.45.2（2026-12-31）

- 修复 MCP 导入带小数的官方 DRC 文件或内联对象时因缺少 `math` 而报错的问题。CLI、离线包和 MCP 共用 DRC 桥的数值校验。
- 修复 `1e999` 等溢出值藏在附加字段时仍显示通过的问题。输入错误会中止导入，直接调用 Python 归一化接口默认返回灰灯。原有重复键和非标准 JSON 常量检查继续生效。
- 在 `tests/test_mcp_official_drc_v141.py` 新增 5 项回归，全套 996 项。

## v1.45.1（2026-12-31）

- 修复嵌入库中 `FOOTPRINT` 或 `DEVICE` 错标为 `SYMBOL`、多个段共用同一器件 UUID 时仍输出焊盘坐标的问题。按全部文档中的 UUID 唯一性和 `DOCHEAD.docType` 校验引用。
- 显式器件引用无法解析或任一 `META` 封装声明矛盾时，将相关焊盘计入 `native_pad_geometry_unresolved`。混合格式工程的几何完整性标记同步置为假。
- 新增 6 项合成回归，全套 991 项。未变更券规则或尺寸阈值。

## v1.45（2026-12-31）

- dot 18:38 完整独审遗留：
  - motor.py：disable_evidence 字段白名单；必填 reset_or_power_up_ms 且窗口覆盖实际复位/上电时长；measured 非 true 拒；窗口 start<=0；实际 100ms/仅开机后/未知字段全灰；
  - drc_bridge._coords：真机裸 x/y 顶层 coordinate_unit 与 unit 两容器冲突标 conflict 不写 mm；
  - eprj3_parser：epru2 多 PCB 未明确选板统一灰；畸形点列表直接 None；包内 UUID 无后缀成员按 _looks_like_epru2 嗅探解析；
  - 样本 RA6E2/full/viewerfull/reuse 更新为多板灰：20 块 findings 225（灰 217/225=0.964，绿 8）；docs/tests 同步；新增 tests/test_dot_v145_fixes.py 3 例；版本 1.45.0；全套 985。

## v1.44（2026-12-31）

- 修复 dot 18:31/18:32 两真实 P1：
  - motor.py _enable_evidence_check：method 白名单
    oscilloscope/示波器，unknown/未测/simulation/not measured/
    multimeter 等灰；绿灯文案改为用户声明非独立实测、0–3ms 为声明
    覆盖窗口非已证实际复位/上电时长；
  - couponguard.py CLI --official-drc-json 加 object_pairs_hook
    重复键拒绝 + 顶层对象/数组校验；mcp_server.py _load_official_drc_arg
    加唯一键/非有限/顶层 shape 校验与 _check_finite_json_tree；
    args 存在即校验（null 不再跳过）；serve RPC 加 parse_constant
    拒 NaN/Infinity；
  - eprj3_parser._extract_outline：R 矩形/点列表>=3 点闭合约定；
    开放单线/不闭合链/含 ARC 未展开极值返回 None 灰灯；epru2 layer 7
    不再当板框（TOP_PASTE_MASK），只认 layer 11/BOARD_OUTLINE；
  - 新增 _parse_epru_file_any：单文件新版 .epru 日志直接解析；
  - SimpleFOC 样本改 33 灰+1 绿（BRD-SIZE-ERR 灰），20 块 findings
    223（灰 211/223=0.946，绿 12）；REAL_BENCHMARK/RESULTS_REAL/
    README/CHANGELOG/FAQ/CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK
    同步；新增 tests/test_dot_v144_fixes.py 3 例；版本 1.44.0；
    全套 982。

## v1.43（2026-12-31）

- 新增第 19/20 块 easyeda/easyeda-viewer @f7d44877 官方 Apache-2.0
  epro2 样本：
  - viewer_fulltest.epro2 882158B SHA 3dca9157…，606/668=90.7%，
    1 绿+11 灰；BRD-SIZE-ERR 灰灯；
  - ReuseBlock_A3967.epro2 315582B SHA c17291c2…，108/128=84.4%，
    7 灰；BRD-SIZE-ERR 灰灯；
  - 均无红/黄、exit3，随目录 LICENSE/LICENSE_AND_SOURCE.md；
- Benchmark 20 块（12 上游仓库，easyeda-viewer 4 块），findings 223
  （灰 209/223=0.937，绿 14），解析 20/20，worst 20/20；
  RESULTS_REAL/REAL_BENCHMARK/README/CHANGELOG/FAQ/CROSS_PROMO/
  COMMENT_REPLIES/DEMO_FALLBACK 同步；
- 测试新增 tests/test_epro2_samples_v143.py 2 例，v1.42 断言泛化；
  版本 1.43.0；全套 979。

## v1.42（2026-12-31）

- epro2 板框字段修复：
  - _path_points 新增 _is_finite_num/_rect_path_points 支持 R 矩形
    （x/y/w/h 不再当点；rotation 非零按中心旋转四角取包围盒）；
    支持 ARC 段端点（3 数字形态，弧高不展开）；未知命令/畸形
    返回 None；
  - _extract_outline 聚合首个含板框 PCB 文档全部 layer 7/11/
    BOARD_OUTLINE POLY 并集；任一段不可解析返回 None 并灰灯，
    不返回部分包围盒；
  - 实测 fullobjects 板宽 106.553→99.314mm（假红消除），
    SimpleFOC 47.744×0.041→55.419×53.255mm（假红消除），
    ESP32 119.888→114.3mm（仍 >100 真红），RA6E2 不变；
- 新增第 17 块 easyeda/easyeda-viewer full-objects.epro2 @f7d44877
  （Apache-2.0，1133264B，SHA b4436365…，645/714，3 绿+10 灰）与
  第 18 块 simplefoc/Arduino-SimpleFOCShield v4 @2a5743bc（MIT，
  581259B，SHA 41992c66…，1023/1716，3 绿+31 灰）；
- 18 块来自 12 上游仓库，findings 204（灰 191/204=0.936，绿 13），
  解析 18/18，worst 18/18；RESULTS_REAL/REAL_BENCHMARK/README/
  CHANGELOG/FAQ/CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK 同步；
- 测试新增 tests/test_epro2_outline_v142.py 3 例，v140 断言泛化；
  版本 1.42.0；全套 977。

## v1.41（2026-12-31）

- MCP check_board 新增 official_drc_json：
  - inputSchema 增 object/array/string 属性与说明；_known 白名单加入；
  - 新增 _load_official_drc_arg（对象/数组直返；字符串路径白名单
    resolve、普通文件、<=128MB UTF-8、拒绝 NaN/Infinity 常量）；
  - 在 checks 之后、coupon 之前调用 drc_bridge.check_official_drc
    (raw=...) 与 dedupe_findings 合并，findings/verdict/has_red 与
    CLI --official-drc-json 一致；异常降 OFFICIAL-DRC-ERR 灰；
  - 测试新增 tests/test_mcp_official_drc_v141.py 3 例；版本 1.41.0；
    全套 974；README/CHANGELOG/FAQ 同步。

## v1.40（2026-12-31）

- epro2 新格式初步支持：
  - eprj3_parser.py 新增 _looks_like_epru2 / _split_epru2_sections /
    parse_epru2_lines / parse_epru2_bytes_multi；parse_epro_archive
    按首行检测 epru2 并路由，按 DOCHEAD 行头拆段，parse_record_line
    + resolve_records 归约，format=epru2-log；parse_project 增
    epru2_field_layout 未知灰灯与 stats.epru2_documents；
  - 新增官方 easyeda/easyeda-viewer @f7d44877 RA6E2.epro2 样本
    （Apache-2.0，1370446B，SHA 39a1686a…）为第 16 块：坏行 0，
    97 文档/220 元件，提取 1650/3348=49.28%，31 灰+3 绿，exit3；
    其余 epro2 候选有可疑红/异常板框，暂不入 Benchmark；
  - real_samples.json 16 条、RESULTS_REAL.md 重算：16/16 解析，
    灰 150/157（0.955），worst 16/16，11 上游仓库，Recall/Precision
    无样本；REAL_BENCHMARK/README/CHANGELOG/FAQ/CROSS_PROMO/
    COMMENT_REPLIES/DEMO_FALLBACK 同步；
  - 测试新增 tests/test_epro2_v140.py 2 例，v1.37 断言泛化；版本
    1.40.0；全套 971。

## v1.39（2026-12-31）

- dot 18:05 DRC 残余：
  - drc_bridge.py 新增 _wrapper_value_checks：检查 wrapper value 的
    _status_pairs、passed 布尔/false、_FAIL_FLAGS、error、全部
    _ALL_COUNT_KEYS（畸形或数值 != 实际叶子数均灰）；_wrapper_outer_checks
    增 extra=value 调用，ok/value 分支透传 value；
  - 七类元数据 × result [] 或 {passed:true,details:[]} 14 形态不再绿；
    红明细 + 元数据保红另列灰，CLI exit1/3 正确；
  - 同容器单位别名冲突 v1.38 已聚合，本轮补 5 类专项回归；
  - REAL_BENCHMARK 注明 .epro2/epru2 新格式当前 0/0 不入样局限；
  - 测试新增 tests/test_drc_wrapper_meta_v139.py 2 例；版本 1.39.0；
    全套 969；README/CHANGELOG/FAQ 同步。

## v1.38（2026-12-31）

- dot 18:01 P1/安全假绿：
  - motor.py：删除 _enable_evidence_ok 文本关键词+数字判定，新增
    _enable_evidence_check 结构化校验（method/probe=SD/window 覆盖
    0–3ms/max_voltage_v/low_threshold_v≤0.8V 且 max≤阈值/
    high_pulse=false 布尔）；文本、旧示例、declared/unknown/未测/
    数字/布尔/列表及 dot 六例（SD=5.0V、SD>2.5V、VCC=12V SD未测、
    预计<0.1V 尚未实测、仅复位后 0.05V、multimeter motor 12V）一律
    灰且不声称实测；结构化正控绿；docstring 更新；
  - drc_bridge.py：_coords 聚合选中容器全部单位别名（unit/units/
    coord_unit/coordinate_unit）与记录级 unit/units/pos_unit，取消
    break；同对象/记录级别名冲突返回 conflict，不写 mm；真机裸 xy
    多别名 mm/mil 也 conflict；
  - 测试新增 tests/test_motor_drc_v138.py 3 例；v1.25/v1.34 正控改
    结构化；版本 1.38.0；全套 967；README/CHANGELOG/FAQ 同步。

## v1.37（2026-12-31）

- 真实公开样本再补 4 块（11→15，N≥15）：
  - micro-profilometer @2c57b3bb（MIT，375118B，2297/2507，8 灰+2 绿）；
  - origin @dc35d5a8（GPL-3.0，678953B，7357/7820，8 灰）；
  - stm32 电赛开发板 @87f2af34（GPL-3.0，811448B，3469/3589，8 灰）；
  - esp32-brewha @b57aeef0（GPL-3.0，396967B，1671/1935，8 灰）；
  - 各目录附 LICENSE/LICENSE_AND_SOURCE.md（GPL-3.0 仅样本目录）；
    real_samples.json 15 条、RESULTS_REAL.md 重算：15/15 解析成功，
    灰 119/123（0.967），worst match 15/15，Recall/Precision 无样本；
  - 10 个上游仓库，仍注明同仓库多板卡不独立；
  - 测试新增 test_real_samples_v137.py 2 例，v1.33/v1.35 断言泛化；
    全套 964；版本 1.37.0；README/CHANGELOG/FAQ/REAL_BENCHMARK/
    CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK 同步。

## v1.36（2026-12-31）

- Claude Code 2.1.358 真客户端 MCP 连接证据（隔离临时配置）：
  - 临时安装 @anthropic-ai/claude-code@2.1.358；claude mcp add --scope
    local + mcp get/list 均 √ Connected；
  - 透明日志代理捕获 server/discover(-32601 未知方法) → initialize
    (claude-code 2.1.358, 2025-11-25 → 服务端 2025-06-18,
    serverInfo couponguard 1.35.0) → notifications/initialized →
    tools/list (check_board/explain_rule/list_rules)；
  - claude -p 隔离配置无凭证 no_credential，未完成模型 tools/call，
    如实记为连接/握手证据而非端到端模型调用；
  - docs/MCP_EVIDENCE.md 状态条目与专节、README MCP 说明同步；
  - 新增 tests/test_mcp_claude_evidence_v136.py 2 例；版本 1.36.0；
    全套 962；FAQ 同步。

## v1.35（2026-12-31）

- 真实公开样本再补 4 块（7→11）：kraken-kit-ethernet/nfc/subghz
  @38f81bbf（MIT，131214B 293/306、189523B 241/423、194129B 288/296，
  各 8 灰）与 ros-car-wireless-serial @fdb5646f（MIT，359215B
  824/915，8 灰）；随目录保存 LICENSE/LICENSE_AND_SOURCE.md（ROS-Car
  另存 THIRD_PARTY_NOTICES.md）；
  - real_samples.json 追加 4 条（run_version 1.34.0 e4711ba + rules/
    couponguard SHA-256），RESULTS_REAL.md 重算：11/11 解析成功，
    灰 87/89（0.978），worst match 11/11，Recall/Precision 无样本；
  - REAL_BENCHMARK.md/CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK 计数
    7→11 同步；
  - 测试：新增 tests/test_real_samples_v135.py 2 例；v0.65/v1.32/
    v1.33 断言泛化为按登记数量自洽；版本 1.35.0；全套 960；
    README/CHANGELOG/FAQ 同步。

## v1.34（2026-12-31）

- dot 17:31/17:32/17:34 残余：
  - motor.py：_check_enable 增 enable.pin 精确 SD 校验；reset/pull
    枚举白名单（非法灰）；low/high 分支 open_drain/unknown 灰；
    新增 _enable_evidence_ok（须含测量手段 token 与数字读数，拒
    declared/unknown/未测/gibberish/纯数字）；import re；
  - drc_bridge.py：_coords 重写为单源坐标容器（不跨容器借单位，
    pos.unit 与 entry unit 冲突仍 conflict，真机裸 xy 顶层非 mm 仅
    标 raw、mm 不采信，legacy 兼容保留）；_wrapper_same_level_conflict
    支持 extra=value 检查 value.result 与 value.errors/findings 并列；
    畸形计数与未知状态分支先 _flatten_status_payload 保留红再列灰；
  - real_samples.json 与 v1.32 三样本 LICENSE_AND_SOURCE.md 来源
    commit/URL 从 64 位文件 SHA 更正为 40 位 Git commit（文件
    SHA-256 行保留）；
  - 测试新增 tests/test_motor_drc_links_v134.py 5 例；版本 1.34.0；
    全套 958；README/CHANGELOG/FAQ 同步。

## v1.33（2026-12-31）

- 真实公开样本再补 3 块（总数 7）：
  - iox-77-devboard-f441a880（silkscreen-studio/IOX-77-Devboard
    @f441a880，MIT，2899742B，3236/3551，9 findings：7 灰 + 2 绿
    BRD-SIZE-100/MIN 69×42mm，exit3）；
  - ros-car-stm32-main-fdb5646f 与 ros-car-rgb-board-fdb5646f
    （goatwzz/ROS-Car-STM32-RDKX5 @fdb5646f，MIT，1010596B 9759/10168
    与 403654B 1580/1626，各 8 灰；随目录保存根 LICENSE 与
    THIRD_PARTY_NOTICES.md）；
  - real_samples.json 追加 3 条（run_version 1.32.0 2c45de4 + rules/
    couponguard SHA-256），RESULTS_REAL.md 重算：7/7 解析成功，灰
    55/57（0.965，Wilson [0.881,0.990]），worst match 7/7，Recall/
    Precision 无样本；
  - REAL_BENCHMARK.md/CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK 计数
    4→7 同步；
  - 测试：新增 tests/test_real_samples_v133.py 2 例，更新
    test_real_benchmark_v065.py / test_real_samples_v132.py；版本
    1.33.0；全套 953；README/CHANGELOG/FAQ 同步。

## v1.32（2026-12-31）

- 真实公开样本补量 1→4：
  - 新增 benchmark/samples/n20-motorhall-16da13a2（RealCorebb/N20-MotorHall
    @16da13a2，MIT，111218B，440/460）、kraken-kit-bitpirate-main-38f81bbf
    （Lab217MX/Kraken-Kit @38f81bbf，MIT，415430B，630/676）、
    ant-board-rev1-23bd5b40（chilly23/ant-board-rev1 @23bd5b40，
    CERN-OHL-S-2.0，76071B，857/895）；各目录含原件、上游 LICENSE、
    LICENSE_AND_SOURCE.md（来源/提交/SHA-256/许可/局限/当前统计）；
  - benchmark/real_samples.json 追加 3 条登记（run_version 1.31.0
    精确 rules.toml/couponguard.py SHA-256；extraction 与 findings
    实际运行生成；均 8 灰无预登记缺陷）；RESULTS_REAL.md 重算 4 块
    32/32 灰、解析成功 4/4、worst match 4/4；
  - docs/REAL_BENCHMARK.md 与 CROSS_PROMO/COMMENT_REPLIES/DEMO_FALLBACK
    当前计数同步；仍声明 Recall/Precision 无样本、非准确率；
  - 测试：新增 tests/test_real_samples_v132.py 3 例；更新
    test_real_benchmark_v065.py；版本 1.32.0；全套 951；README/
    CHANGELOG/FAQ 同步。

## v1.31（2026-12-31）

- dot 14:46「MCP 缺同结构 extraction」：
  - couponguard 新增 extraction_summary(ir)（rate/extracted_records/
    total_records/by_type/denominator；ir=None 返回 None），CLI --json
    改用同一 helper；
  - mcp_server check_board 响应新增 extraction 字段透传工程输入，
    JSON 输入 None；与 CLI 逐字段一致；
  - 新增 tests/test_mcp_extraction_v131.py 3 例；版本 1.31.0；
    全套 948；README/CHANGELOG/FAQ 同步。

## v1.30（2026-12-31）

- dot 17:04 v1.26/v1.27 残余：
  - order_params：板厚别名收集区分显式 null（_present_thk/_null_thk），
    null 别名与有效数值别名并存 → malformed「板厚别名语义冲突…」灰
    不采用并清残留键；resolve_claim_fields 宽高覆盖旧值记录
    superseded/conflict；新增 geometry_conflict_findings 输出
    ORDER-GEOMETRY-CONFLICT 黄灯；
  - couponguard/mcp_server：claim 溯源后追加 geometry_conflict_findings；
  - coupons：ENIG >20% 硬拒红移到板厚无法识别/越界灰之前。
- 测试：新增 tests/test_order_geometry_edges_v130.py 4 例；版本
  1.30.0；全套 945；README/CHANGELOG/FAQ 同步。

## v1.29（2026-12-31）

- **dot 17:01 P0（电机极性）**：
  - motor.py：KNOWN_DRIVERS['IR2104'] 更正为 shutdown_polarity
    active_low / enable_level high / shutdown_level low / default_open
    disabled；来源改为 Infineon 数据手册第 4 页 SD 内部下拉、第 5 页
    Figure 1/3；_check_enable 全面重写（低关断/高使能；高阻无上拉
    默认关断绿、上拉/复位高黄、复位低绿、矛盾灰、开漏未知撤销灰、
    proven 严格布尔、active_high 拒收并说明真实极性）；
  - _one_bridge：独立电源布尔与字符串矛盾/非布尔灰、未知供电灰、
    衰减白名单 _KNOWN_DECAY、refresh_low_min_us 缺失或 <=0 灰；
  - _group_finding：证据字段 _evidence_text_ok 只收 true/肯定描述，
    拒 false/[]/否定未知文本；layers 严格 1-32 整数；
  - MOTOR-SCOPE 增「未实机验证，不用于实际硬件安全决策」；
  - examples/motor_driver_anonymous.json polarity active_low；
  - tests/test_motor_anonymous_v125.py 按真实极性重写。
- **dot 17:02 P1（官方 DRC）**：
  - drc_bridge：_valid_count_value/_flatten_status_payload/
    _status_pairs/_wrapper_outer_checks/_wrapper_same_level_conflict；
    状态 failed/running 等保留显式 details/violations 红并另列
    OFFICIAL-DRC-STATUS-ERROR 灰；_result_like 增 state/totalCount/
    total/error 等；passed=true 缺 details 灰、passed 非布尔灰、
    passed + 同层容器按容器展开；wrapper 外层 failed/failedItems
    与内层叶子矛盾灰；状态别名冲突灰；_ALL_COUNT_KEYS 畸形计数灰；
    _coords 增 _unit_key：pos 内 x_mm/y_mm、coord_unit 可记 mm，
    顶层泛化 unit 未绑定坐标对象不再洗裸 xy，显式单位冲突标
    conflict 保留原值；_normalize_entry detail 增单位冲突文案。
- 测试：新增 tests/test_motor_drc_v129.py 6 例；更新
  test_official_wrapper_v124.py 坐标用例；版本 1.29.0；全套 941；
  README/CHANGELOG/FAQ 同步。

## v1.28（2026-12-31）

- dot 16:34 残余「非工程 ZIP 伪 .epro：grey 但类型提示不一致」：
  - eprj3_parser：新增 ProjectInputError；parse_project 在
    epro-archive 且 docs/index_files 为空、唯一警告为「工程包内
    没找到可解析的 .epru 文档」时抛错，文案列成员扩展名（空包
    标「空压缩包」）与所需工程文档，不把普通 ZIP 当工程解析；
  - couponguard：parse_project 捕获 ProjectInputError → stderr
    「输入类型错误：…」exit 2，与 v1.20 普通 .zip 拒收同口径，
    不再输出误导性 IR-PARSE-WARNINGS 灰灯报告。
- Cursor 3.36.4 配置发现证据（部分）：隔离临时 profile 打开含
  `.cursor/mcp.json` 的工作区，MCPService 日志显示发现并注册
  project-0-...-couponguard（status disconnected），未握手/未调用；
  docs/MCP_EVIDENCE.md 与 README 如实记录，不计入端到端成功。
- 测试：新增 tests/test_fake_epro_v128.py 3 例；版本 1.28.0；
  全套 935；README/CHANGELOG/FAQ 同步。

## v1.27（2026-12-31）

- dot 16:34 残余 Q41/Q42：真实工程提取缺板框宽高时旧版 flags/TOML/
  MCP 全拒，人工明知实际尺寸无门。本版加宽高人工声明层：
  - order_params：CLAIM_FIELDS 增 width_mm/height_mm（标签板宽/
    板高 mm，CLI --width-mm/--height-mm）；_CLAIM_ALIASES 增
    width/board_width_mm/height/board_height_mm；_validate_claim
    分支严格数值 0<v<=10000（拒 bool/str/null/NaN）；resolve_claim_
    fields 覆盖输入旧值在 source 标「覆盖输入文件旧值」；
    claim_provenance_finding 显示 mm 数值并更新说明文字；
  - couponguard：两个 append 参数 + _one_flag 传入 resolve_claim_fields；
  - mcp_server：check_board 顶层与 order_params schema 增
    width_mm/height_mm（exclusiveMinimum 0, maximum 10000）。
- 与 board_outline.candidate_finding 联动：声明与几何候选不一致
  报黄、一致/转 90° 不另报；候选不喂券。
- 测试：新增 tests/test_geometry_declaration_v127.py 5 例（CLI 解锁
  券与溯源、非法/重复拒收、TOML/MCP 严格类型、候选冲突黄灯与覆盖
  标注、真实 RP2350 声明后 ORDER-CLAIMS/BRD-SIZE-100/COUPON-OSP 绿
  且灰灯仍在）；版本 1.27.0；全套 932；README 同步。

## v1.26（2026-12-31）

- dot 16:34/16:35 紧急 P1 与边角：
  - couponguard：--enig-area-ratio help `%` → `%%`（--help 不再
    ValueError 崩溃）；四制造参数 append + _one_flag 上移共用冲突
    检测；
  - drc_bridge：常量 REASON_STATE_ERROR/REASON_CONFLICT、_FAIL_STATES/
    _OK_STATES/_FAIL_FLAGS/_FAIL_COUNT_KEYS；_flatten_official 增加
    ok 任意层级先验、workflow-vs-leaf 分类、status/state、失败布尔、
    error 字段、重复结果容器冲突、count/failedItems 计数一致校验；
    _coords 显式非 mm 单位（mil）优先于 legacy、pos 显式 x_mm/y_mm
    与 pos.unit=mm；_normalize_entry pos 保留原值，measured/required
    按显式 mm/unit=mm 标注，裸值标原始单位未声明；
  - order_params：board_thickness 三别名逐别名校验+冲突/非法处理，
    冲突未采用时清残留别名键；别名同值溯源列出键名；
  - mcp_server：_extract_order_params 逐来源 _norm_source 严格校验
    后再比较，显式 null 拒绝。
- 测试：新增 tests/test_cli_drc_and_order_v126.py 6 例；版本 1.26.0；
  全套 927 测试；dist 重建；benchmark 无变化；README 同步。

## v1.25（2026-12-31）

- CG026 匿名合成电机驱动诊断切片（dot 15:02/15:13 需求 B–E）：
  - 新增 motor.py（check_motor）：MOTOR-EN-DEFAULT（IR2104 已核
    事实 + 复位窗口场景 ①②③ + 已证实风险优先）、MOTOR-BOOTSTRAP
    （每桥臂连续高边导通/开关节点低电平刷新、独立高侧电源阴性
    对照、已证实风险优先于缺证灰）、MOTOR-LOAD/COPPER/BUS/STACKUP
    证据灰灯、MOTOR-SCOPE 边界声明；coupon_impact 永不为
    voucher_void；
  - CLI --checks 允许 motor 并补 help；MCP checks enum/校验/错误
    文案同步；
  - 新增 examples/motor_driver_anonymous.json。
- 测试：新增 tests/test_motor_anonymous_v125.py 6 例；版本 1.25.0；
  全套 921 测试；dist 重建；benchmark 无变化；README 同步。

## v1.24（2026-12-31）

- 官方 DRC wrapper 与坐标单位（dot 14:46 残余）：
  - drc_bridge._flatten_official 新增 wrapper 解包：{ok,value}（ok
    必须为 true，否则灰 OFFICIAL-DRC-WRAPPER-ERROR / OFFICIAL-UNKNOWN）、
    value 内 {board,result}、{board,result} 直接形态；wrapper 上下文
    记 state["official_wrapper"]；
  - `_coords(entry, raw_units)` 返回 (x_mm,y_mm,raw_xy,unit)：仅
    显式 x_mm/y_mm 或 unit=mm 记 mm；真机形态原始 x/y、pos{x,y}
    不记 x_mm/y_mm，detail 标原始单位未声明/原厂单位与禁止猜比例，
    extra 增 coordinate_raw；旧扁平演示 x/y、position:[x,y] 保持 mm；
  - `_normalize_entry` 增 raw_units 参数并传入 detail/extra。
- 测试：新增 tests/test_official_wrapper_v124.py 5 例；版本 1.24.0；
  全套 915 测试；dist 重建；benchmark 无变化；README 同步。

## v1.23（2026-12-31）

- 板级适用性与实际资格区分（dot 16:03 残余）：
  - coupons 新增 `_free_thickness_range`（读 rules.toml
    PCB-THICK-FREE threshold，缓存）；`_match_pcb_finish` 增加板厚
    红/灰判定（4/6 层仅 1.6mm；缺/畸形/越界灰点名
    board_thickness_mm）；
  - 缺或未知 solder_mask → 券灰点名 solder_mask；缺 width_mm/
    height_mm → 券灰点名字段；硬拒红仍先于缺声明灰。
- 测试：新增 tests/test_board_conditions_v123.py 4 例；14 个既有
  夹具补 width/height/mask/thickness；v1.17 缺阻焊语义测试改为灰；
  版本 1.23.0；全套 910 测试；dist 重建；benchmark 无变化；
  README 同步。

## v1.22（2026-12-31）

- 声明层补齐（dot 16:03 残余）：CLAIM_FIELDS 增 enig_area_ratio /
  impedance / via_in_pad（别名 enig_area、impedance_control）；
  `_validate_claim` 增 enig_area_ratio 0–100 校验（CLI 文本模式
  另收百分号串；TOML/MCP 严格数值）；布尔组增 impedance/via_in_pad；
  CLI 新增 --enig-area-ratio/--impedance/--via-in-pad（append +
  冲突检测）；MCP schema 顶层与 order_params 同名键同步。
- 测试：新增 tests/test_declaration_layers_v122.py 5 例；版本 1.22.0；
  全套 906 测试；dist 重建；benchmark 无变化；README 同步。

## v1.21（2026-12-31）

- dot 16:03 验收 P1：
  - 删除 `_jlc_panel_state` parser 失败 fallback 与 `_panel_dim_conflict`；
    `_jiepei_panel_state` 字典分支改用 `parse_panelization`，解析失败
    一律未知；
  - `_match_general` 未发货红移至实付非法/未达检查之前；
  - CLI 五个补录参数改 append + `_one_flag` 冲突检测（同参数不同值
    exit 2）；
  - `_validate_claim` 增 `allow_bool_text` / `strict_int`；TOML
    `load_order_config` 逐键先验证再比较；MCP `_extract_claim_fields`
    逐来源严格类型验证（bool 真布尔、quantity int、拒 null）后比较；
  - 新增 `claim_provenance_finding`（ORDER-CLAIMS 🟢，含 provenance），
    CLI/MCP 报告与 --json 可见；`resolve_claim_fields` 增 `cli_source`。
- 测试：新增 tests/test_claims_hardening_v121.py 5 例；版本 1.21.0；
  全套 901 测试；dist 重建；benchmark 无变化；README 同步。

## v1.20（2026-12-31）

- 图片/PDF/非工程 ZIP 等二进制输入友好拒绝（dot CG026）：新增
  `detect_binary_input` / `non_json_input_message`（文件头
  PNG/JPEG/GIF/BMP/WebP/TIFF/PDF/ZIP/GZIP/7z/RAR/ELF/PE/ICO，
  扩展名兜底）；CLI 与 MCP path 读取前识别并中文说明、exit 2 /
  isError；CLI 另捕获 UnicodeDecodeError；MCP path 改读字节再
  解码（保留重复键 hook/非标准常量拒绝）。
- 测试：新增 tests/test_non_json_input_v120.py 4 例；版本 1.20.0；
  全套 896 测试；dist 重建；benchmark 无变化；README 同步。

## v1.19（2026-12-31）

- 真实工程/JSON 输入订单补录声明（dot 15:33 Q28 未关闭项）：
  order_params 新增 CLAIM_FIELDS（quantity/is_panel/
  prior_month_paid_cny/prior_month_shipped/eda_native）、
  `_validate_claim`、`resolve_claim_fields`（CLI > 配置 > 输入，未提供
  不改 board）；`load_order_config` 接受这些键（未知键仍拒）。
  CLI 新增 --quantity/--is-panel/--prior-paid/--prior-shipped/
  --eda-native；MCP check_board 顶层或 order_params 同名键，冲突/
  非法 isError；schema 同步。
- 测试：新增 tests/test_claim_fields_v119.py 4 例；更新 schema 断言；
  版本 1.19.0；全套 892 测试；dist 重建；benchmark 无变化；README 同步。

## v1.18（2026-12-31）

- 券到期日严格只认 YYYY-MM-DD（dot P2 日期格式统一）：`apply_expiry`
  在使用 `date.fromisoformat` 前校验 10 位 YYYY-MM-DD 形态，
  `20271231` / `2027-W52-5` / 带时间 / 斜杠 / 空串均判格式非法灰灯
  （旧版 Python 3.11+ 接受基本格式与 ISO 周日期判绿）。
- 测试：新增 tests/test_date_format_v118.py 3 例（含 CLI/MCP 两路）；
  版本 1.18.0；全套 888 测试；dist 重建；benchmark 无变化；README 同步。

## v1.17（2026-12-31）

- 阻焊颜色不在免费范围时券种判定自身红（dot 15:33：4 层红油
  券绿/总体红分栏）：`_match_pcb_finish` 层数判定后检查已声明且
  可识别的 solder_mask——单/四/六层非绿油 → red voucher_void
  （detail 写明层数与绿油要求）；「红油」等中文后缀油归一；
  2 层杂色、绿油各层仍绿；缺省/未知颜色不新增灰灯。
- 测试：新增 tests/test_solder_mask_coupon_v117.py 4 例；版本
  1.17.0；全套 885 测试；dist 重建；benchmark 无变化；README 同步。

## v1.16（2026-12-31）

- JSON 同名重复键拒绝（dot 15:33：prior_month_shipped false→true
  被后值吞假绿）：新增 `_reject_duplicate_json_keys`
  （object_pairs_hook，递归全部对象，重复键抛 ValueError 并点名）；
  CLI 输入 JSON 与 MCP path 读取传入该 hook，MCP stdio 请求行解析
  同挂并捕获 ValueError → -32700 Parse error。
- 测试：新增 tests/test_dup_keys_v116.py 4 例；版本 1.16.0；全套
  881 测试；dist 重建；benchmark 无变化；README 同步。

## v1.15（2026-12-31）

- 沉金券缺/空沉金面积声明判灰（dot 15:30：缺 enig_area_ratio 仍券绿
  不能声称符合 ≤20%）：`_match_pcb_finish` ENIG 分支在返回绿前检查
  `enig_area_ratio`，缺/None/空串 → unknown（detail 点名字段与 20%）；
  非法/越界错误文案补字段名；板级红与设计门红仍在前。
- 测试：新增 tests/test_enig_area_required_v115.py 3 例（缺/空/合法/
  越界/非法、通用券沉金同判、CLI exit 3/0/1）；13 个既有夹具补
  `enig_area_ratio: 10`；版本 1.15.0；全套 877 测试；dist 重建；
  benchmark 无变化；README/CHANGELOG 同步。

## v1.14（2026-12-31）

- dot 15:30/15:33 验收残余：
  - 非原生 + `prior_month_shipped=false` 即红（删 paid≥20 前置，
    缺实付/负实付也不遮）；
  - `_match_general` 重排：板级硬拒（`bf` 红）→ 实付非法灰 →
    实付 <20 红 → 发货证据；负付款 + 200mm/8 层券 finding 直接红；
  - `cost_breakdown` PCB-ENIG-FEE 的 recheck_command 补
    `--coupon osp`；
  - `_jlc_panel_state`：`{enabled:false, rows:"2"}` 等矛盾/不可解析
    行列 → 灰（新增 `_panel_dim_conflict`）。
- 测试：新增 tests/test_acceptance_v114.py 4 例；版本 1.14.0；全套
  874 测试；dist 重建；benchmark 无变化；README 同步。

## v1.13（2026-12-31）

- 捷配券不再借用嘉立创盘中孔规则判红（dot 14:46：捷配 240
  错借嘉立创盘中孔）：`JLC_ONLY_RULE_IDS` 增 `PCB-VIA-IN-PAD`、
  `PCB-VIA-IN-PAD-CANDIDATE`、`PCB-VIA-IN-PAD-FILL`；`filter_for_coupon`
  对 `jiepei*` 丢弃；不带券嘉立创检查与嘉立创券不受影响。
- 测试：新增 tests/test_jiepei_via_rule_v113.py 3 例（filter
  仅对捷配丢弃、CLI exit 1→0、MCP free_possible=true 且无
  VIA-IN-PAD、不带券仍红）；版本 1.13.0；全套 870 测试；dist 重建；
  benchmark 无变化；README 同步。

## v1.12（2026-12-31）

- 沉金费用拆分（dot 14:46 / 15:03：同一费用双计 surcharge2、
  free_possible=false、fix_detail 误导改喷锡）：
  - `coupons._match_pcb_finish` ENIG：按官网 65083 政策（符合限定
    沉金券范围 2–4/6 层、面积 ≤20%、5 片等应抵扣至 0 元）返回
    green / impact none，不再在券种判定里计沉金费；删除
    `_ENIG_FEE_CNY` 表。
  - `rules.toml` PCB-ENIG-FEE：severity 仍 yellow，voucher_impact
    surcharge → unknown；message_zh 改「沉金工艺费实收待结算页
    核实：官网 65083 政策…应抵扣至 0 元；记录口径 2 层 ¥30/4 层
    ¥40/6 层 ¥50 未找到官网页面出处，未证账号结算——不判已确定
    收费或 0 元」；fix_hint 明确喷锡 Q6 不免费不要选；source 写
    政策来源 + 记录金额无出处 + 待 dot 真机结算页。
  - `cost_breakdown`：PCB-ENIG-FEE 归 unknown_items →
    surcharge_count 0、free_possible None；`_FIX_DETAIL` 只建议
    OSP（复检 `--surface-finish OSP`），不再推荐喷锡。
  - `billing.py` 沉金行改「沉金工艺费（待结算页核实是否抵 0 元）」；
    `couponguard.py` 兜底文案/建议同步。
- 测试：新增 tests/test_enig_split_v112.py 3 例（单条沉金费、
  surcharge_count=0、free_possible None、fix_detail 无喷锡、HASL+
  OSP 券红/OSP 绿、rules.toml impact unknown）；更新受影响期望
  （v1.05/v1.06/v0.28/v0.66/v0.74/v0.85/v0.99/v1.00/v1.02/v1.03/
  v1.07/MCP/cost_breakdown）；版本 1.12.0；全套 867 测试；dist
  重建；README/FAQ/GLOSSARY 同步。

## v1.11（2026-12-31）

- 通用券门槛补「订单已发货」证据（dot 14:46 反例：≥¥20 无发货
  证据仍绿）。官网 65083（2026-11-17）：上月 PCB 实付订单金额
  ≥20 元，且订单已发货 → 本月可领通用券或 EDA 专用券；未达
  20 元 → 只能领 EDA 专用券。
- 新增 board 字段 `prior_month_shipped`（true/false）与
  `_shipped_state`；`_match_pcb_finish` 设计门：通用券分支须
  `prior_month_paid_cny ≥ 20` 且 `prior_month_shipped is True`；
  非原生 + ≥¥20 + 未发货 → 红；非原生/原生未知 + ≥¥20 + 缺发货
  证据 → 灰（点名 prior_month_shipped）；非布尔 → 灰「参数非法」；
  `eda_native: true` 不受影响；板级红仍优先。
- `_match_general`：paid<20 红；板级红优先；`prior_month_shipped`
  非布尔 → 灰参数非法；明确 False → 红「上月 PCB 实付订单未发货，
  本月还不能领通用券…只能领 EDA 专用券」；paid≥20 + 缺发货证据
  → 灰；缺实付但已发货 → 灰（prior_month_paid_cny）。
- 测试：新增 tests/test_shipped_gate_v111.py 6 例；既有夹具
  （v1.05/v1.06/v0.28/v0.38/v1.09/v1.10/MCP）补
  `prior_month_shipped: true`；版本 1.11.0；全套 864 测试；dist
  重建；benchmark 无变化；README/FAQ 字段与读法更新（顺手把
  FAQ 测试数从 840 修正为 864）。

## v1.10（2026-12-31）

- 修复 dot 报告的数量不符被其他未知项遮蔽的问题。嘉立创 OSP、沉金和
  通用券先检查已确认的下单数量。即使缺层数、表面处理或阻抗声明无法
  识别，明确的非 5 片订单仍判废券。数量缺失、非法或别名冲突仍待确认。
- 新增 `tests/test_quantity_priority_v110.py` 6 例，覆盖数量优先级、
  样板限量提示、别名冲突、其他券种隔离和 CLI/MCP 输出。全套 858 测试。
  CLI 与 MCP 版本均为 1.10.0，已重建发行包及 SHA-256 校验文件。

## v1.09（2026-12-31）

- 修复嘉立创免费打样券缺少下单数量或拼板声明仍显示可用的问题。
  OSP、沉金及通用券共用同一检查。缺项时提示待确认，工程候选值
  不填入订单。明确拼板或数量不符时，另一项缺失也保留废券红灯。
- 新增 `tests/test_order_declarations_v109.py` 6 例，覆盖字段缺失、
  别名、冲突、候选值、红灯优先和 CLI/MCP 输出。全套 852 测试。
  CLI 和 MCP 版本均为 1.09.0，已重建发行包及 SHA-256 校验文件。

## v1.08（2026-12-31）

- 修复 dot 报告的 CG022 到期日误判。板内两处日期相同也会核对外部
  日期，冲突判灰并保留已有废券红灯。CLI 重复传参时逐项比对，
  显式空值和 MCP 非文本到期日不再被忽略。
- 新增 `tests/test_expiry_sources_v108.py` 6 例，覆盖来源顺序、
  日期一致与临期边界、红灯优先、CLI、MCP 和捷配券。全套 846 测试。
  CLI 与 MCP 版本均为 1.08.0，已重建发行包及 SHA-256 校验文件。

## v1.07.1（2026-12-31）

- v1.07 余留断言式「券不覆盖」文案收尾：`billing.py` 账单行 item
  改「沉金工艺费（记录口径：券不覆盖，待结算页核实）」；README
  图例/案例表、PROJECT_PAGE、AGENT_GUIDE、TUTORIAL、FINAL_CHECKLIST
  统一为「记录口径…官网称免费沉金，以结算页是否 0 元为准」。
- 新增 test_enig_fee_provenance_v107.py 第 4 例（账单行 + 三份
  文档一致性）；版本 1.07.1；全套 840 测试；dist 重建；benchmark
  无变化。

## v1.07（2026-12-31）

- 沉金工艺费出处诚实化（不改灯色/金额，避免「记录」冒充「官网
  核对」）：
  - 复核官方页面：65083（2026-11-17）免费范围表沉金（沉金券，
    面积 ≤20%）、「选中后订单金额应被抵扣至 0 元」、Q7 只列面积/
    单面板/每月 1 次/交期；领券页（2026-11-28）沉金工艺限制只列
    面积 20%；q7i42818（2024-03-05）「2-6 层全面支持免费沉金打样」；
    65741（2026-12-16）「6 层板沉金+盘中孔免费打样」。`jlc.com/coupons`
    现页 HTML 无「工艺费」「沉金费」「元/」「加收」字样；未见
    2 层 ¥30/4 层 ¥40/6 层 ¥50 的官方页面出处。
  - `rules.toml` PCB-ENIG-FEE：source 改记录口径 + 官方免费沉金
    冲突说明 + 待 dot 真机结算页核实；message_zh「沉金是否另收
    工艺费待结算页核实（记录口径：券不覆盖，2 层 ¥30/4 层 ¥40/
    6 层 ¥50；官网页面称免费沉金，未见该金额官方出处）」；fix_hint
    「核对结算页是否 0 元；预算敏感可改 OSP」。severity/impact
    仍 yellow/surcharge，verified 仍未填。
  - `coupons` 沉金 yellow 详情：不再写「官网核对：2 层 ¥30…」，
    改「不覆盖沉金工艺费（记录口径，待核实）：记录工艺费 ¥X 自付
    （2026-12-29 下单页记录，未找到官网页面出处；官网称「免费沉金
    打样」，请以结算页是否 0 元为准）」；catalog enig known/
    unknown_conditions 同步。
  - `couponguard.py` 兜底文案与未知表面处理 advice、`cost_breakdown`
    PCB-ENIG-FEE 建议文案同步；README/FAQ/GLOSSARY/COUPON_CALENDAR/
    PROJECT_PAGE/RULE_VERIFICATION_HANDBOOK/THRESHOLD_TRACEABILITY 更新。
- 测试：新增 tests/test_enig_fee_provenance_v107.py 3 例；版本 1.07.0；
  全套 839 测试；dist pyz+sha256 重建；benchmark 无变化。

## v1.06（2026-12-31）

- OSP/沉金免费券「通用券 vs EDA 专用券」设计来源判定（官网核对
  2026-11-17，<https://www.jlc.com/portal/server_guide_65083.html>）：
  - 官网：「上月 PCB 实付 ≥20 元且订单已发货 → 可领通用券或 EDA
    专用券；未达 20 元 → 只能领 EDA 专用券」「EDA 专用券须 PCB 完全
    使用嘉立创 EDA 原生设计（通用券不限制设计软件）」。
  - 旧版 `coupons._match_pcb_finish` 对 osp/enig 一律要求
    `eda_native=true`（v0.41 账号记录口径），两类错误：
    ① 假红——非原生工程（KiCad/Altium）+ 上月实付 ≥¥20 本可用
    通用券，却报「仅嘉立创 EDA 原生设计工程可用」红；
    ② 假灰——上月实付 ≥¥20 时原生与否无关，却仍因缺 eda_native 灰。
  - v1.06 网关（置于板级红：表面处理/层数/尺寸/下限/拼板/阻抗/
    盘中孔/参数非法/样板限量/非 5 片/沉金面积之后，灰灯不遮蔽红灯）：
    `eda_native=true` 通过；`prior_month_paid_cny≥20` 通过（通用券，
    green/yellow 文案「不限设计软件（通用券：上月实付 ≥¥20）」）；
    非原生且上月 <¥20 → 红「未达通用券门槛 ¥20，只能领 EDA 专用券
    （须原生），此券不适用」；非原生缺上月实付 → 灰「只能用通用券」；
    缺 eda_native 且上月 <¥20 → 灰「只能领 EDA 专用券」；两者皆缺
    或上月金额为负 → 灰（参数非法）。
  - catalog osp/enig known_conditions 与 unknown_conditions 更新；
    README/FAQ 券种表四行同步。
- 测试：新增 tests/test_eda_general_v106.py 7 例；test_coupons.py
  imported eda_native=False 期望改灰（+paid25 绿 / +paid10 红）；
  test_general_v105.py 同板 osp 改绿（paid25）并补灰/红分支；版本
  1.06.0；全套 836 测试；dist pyz+sha256 重建；benchmark 无变化。

## v1.05（2026-12-31）

- 通用券（`--coupon general` / MCP `coupon=general`）官网口径修正：
  - 官方《PCB免费打样规则及领券使用教程》（页面更新 2026-11-17，
    <https://www.jlc.com/portal/server_guide_65083.html>）：通用券 =
    不限设计软件的免费打样券（OSP 通用券 1–6 层、沉金通用券 2–4 层
    与 6 层），与 EDA 专用券相对；领券页（2026-11-28，
    <https://www.jlc.com/coupons>）：上月 PCB 实付 ≥¥20 且已发货可领
    通用券，未达 ¥20 只能领 EDA 专用券；每月 2 张、30 天有效。
  - 旧版 v0.28 记录口径把通用券当「满 ¥20/¥50 档抵扣券」，只查
    `prior_month_paid_cny` 即判绿，不查板级免费条件：200mm 大板、
    8 层、20 片、非 5 片、阻抗/拼板/盘中孔声明全部假绿。
  - v1.05：新增 `coupons._match_general`——表面处理 OSP → 复用
    `_match_pcb_finish(OSP, 1–6 层, native_required=False)`；ENIG →
    `_match_pcb_finish(ENIG, 2–4/6 层, native_required=False)`（含沉金
    面积 ≤20% 红、工艺费黄灯，文案「不限设计软件」）；缺表面处理
    灰、HASL 等红；上月实付 <¥20 红「只能领 EDA 专用券」；缺上月
    实付时板级已红仍红，否则灰（`prior_month_paid_cny`）。
  - `_match_pcb_finish` 增 `native_required` 参数：为 False 时不查
    `eda_native`、不要求「eda_native: true」；OSP/沉金券默认仍为 True。
    沉金面积与工艺费分支改按 `want_finish == "ENIG"` 触发，通用
    沉金券同判。
  - catalog general 条目改写（known/unknown_conditions、applies_to）；
    README 两张券种表、FAQ 券种表、GLOSSARY「通用券」行同步。
- 测试：新增 tests/test_general_v105.py 6 例；test_coupons.py
  general 门槛用例补齐表面处理/层数；test_coupons_verified.py
  test_general_terms_filled 按新口径；版本 1.05.0；全套 829 测试；
  dist pyz+sha256 重建；benchmark 无变化（无 general 样本）。

## v1.04.1（2026-12-31）

- install.ps1 Windows PowerShell 5.1 实测与修复：
  - 实测环境 Windows 11 + Windows PowerShell 5.1.22621；原脚本
    UTF-8 无 BOM，`powershell -ExecutionPolicy Bypass -File
    install.ps1` 按 ANSI 解析中文报 `Missing closing '}' in
    statement block`（行 82/67/65/93/105），普通用户 clone 后直接
    执行会失败。
  - 修复：install.ps1 加 UTF-8 BOM（内容零改动）。复测：
    `-File install.ps1` 全链路通过（下载 pyz → sha256 校验通过 →
    `--demo` 四色灯 → 生成 couponguard.cmd → 写用户 PATH →
    `couponguard.cmd --version` 输出 1.04.0）；`irm ... | iex` 同日
    实测通过（输出 CouponGuard 1.04.0，rc=0）。测试使用临时
    `COUPONGUARD_HOME`，结束精确还原用户 PATH（逐字节相等）并
    删除临时目录。
  - 新增 tests/test_install_v063.py::test_install_ps1_has_utf8_bom
    （防回归）；FAQ 安装节补一键安装命令与 PowerShell 5.1 说明。
- 版本 1.04.1；dist pyz+sha256 重建；全套 823 测试。docs 无涉
  规则；benchmark 无变化。

## v1.04（2026-12-31）

- MCP 真客户端端到端闭环（无引擎改动，证据 + 文档）：
  - 定位 v0.90「Codex CLI 0.166 `codex mcp add` 后模型侧未拿到 MCP
    工具」的根因：无头 `codex exec` 的 `approval: never` 以「MCP
    tool call requires approval, but approval policy is never」
    自动拒绝 MCP 调用（`mcp: couponguard/check_board (failed)`）。
  - 在 `~/.codex/config.toml` 的 `[mcp_servers.couponguard]` 下加
    `default_tools_approval_mode = "approve"` 后，Codex CLI 0.166.0
    （gpt-6.3-astra）`codex exec` 自行发起
    `mcp: couponguard/check_board started → completed`，返回
    「🔴 免费券大概率失效 / 必须改版或付费；SMT-BGA-04 level=red；
    bill.admission=standard」，rc=0、19.9 s、26,693 tokens，未用
    shell 读文件。
  - 官方 MCP Inspector 2.21.0 复验 `tools/list`（3 工具）与
    `tools/call check_board`（path=examples/bga-trap.json、
    coupon=enig、bill=true → 返回 coupon_type/bill/cost_breakdown）。
  - `docs/MCP_EVIDENCE.md` 状态与「待补证据」勾选更新、新增
    「v1.04 Codex CLI 端到端工具调用记录」节（注册命令、失败原文、
    成功节选、撤销命令）；FAQ「MCP 接入」过时表述（协议版本待核对/
    尚未真客户端联调）更正为已核对 23 项 + Inspector/Codex 实测。
- 新增 tests/test_mcp_evidence_v104.py 3 例（证据文档关键串与版本
  一致性）；版本 1.04.0；dist pyz+sha256 重建；全套 822 测试。

## v1.03（2026-12-31）

- 免费券数量须恰为 5 片（官网 Q5 核对）：嘉立创《PCB免费打样规则
  及领券使用教程》（页面更新 2026-11-17，
  <https://www.jlc.com/portal/server_guide_65083.html>）免费范围表
  「数量 / 出货：5 片，单片出货（不拼板）」；Q5「…数量是否为 5…
  任一项超出，券即不可用」；6 层板免费规则「数量 5 片」；《6层板
  优惠券使用规则》<http://sz-jlc.com/portal/server_guide_37576.html>
  「1.6 板厚、数量 5 片、绿油、单片出货」。
  - `coupons._match_pcb_finish`：旧版 6–10 片判黄灯「超出部分大概率
    自付」与 Q5 不符 → 改 `quantity != 5`（多/少均）红
    `voucher_void`「N 片 ≠ 官网免费数量 5 片，券不可用（官网 Q5…」
  - 样板限量检查（2 层 >20 片、4-6 层 >10 片）仍先判红「不属样板
    订单」；非法/别名冲突灰灯不变
  - coupons osp/enig known_conditions 增「数量须恰为 5 片，非 5 片券
    不可用（官网 Q5）」；enig unknown_conditions 记 6 层沉金工艺费
    ¥50 与 2026-12-16 官方通知「6 层板沉金+盘中孔免费打样」口径
    冲突待真机下单核实
- 文档：FAQ 更正「verified 一律为假」过时表述（嘉立创 OSP/沉金/
  通用/SMT 与捷配三档已于 2026-12-29～31 核对），新增「数量不是
  5 片会怎样」问答；README/CHANGELOG 同步
- 测试：新增 tests/test_qty_5_v103.py 5 例；v066/v088 相关期望更新
  （quantity=10 由黄改红、CLI 需 --coupon 才走券匹配）；版本
  1.03.0；dist pyz+sha256 重建；全套 819 测试

## v1.02（2026-12-31）

- 盘中孔按层数分档（官网通知全文核对 2026-12-31）：
  - 嘉立创《PCB免费打样规则变更通知 | 相关限制取消》
    <https://www.jlc.com/portal/factoryVisitDetails/65741>
    （2026-12-16）：「行业内仅有嘉立创提供免费沉金打样，同时也是
    唯一提供 6 层板沉金+盘中孔免费打样服务的平台」「嘉立创在
    6 层及以上的所有板子中全部采用盘中孔制作」；同时取消 1-4 层
    沉金券题库考试与 6 层板（沉金+盘中孔）强制晒图。
  - 《关于暂停“双面/四层板树脂塞孔+电镀盖帽盘中孔”接单服务的
    通知》<https://www.jlc.com/portal/factoryVisitDetails/62081>
    （2026-12-22）：「暂停开放收费服务项｛双面、四层板树脂塞孔+
    电镀盖帽盘中孔｝的接单服务」——双面/四层盘中孔为收费服务项。
  - `PCB-VIA-IN-PAD`（rules.toml version 2，回填 verified）与
    `via_in_pad.check_via_in_pad`、申报路径、券匹配统一分层：
    6 层及以上 → 绿（出厂标配、免费；不再附填孔灰/黄灯）；
    双面/四层 → 红 `voucher_void`（收费项、2026-12-22 起暂停
    接单）；单层、3/5 层、>32、缺失/非法层数 → 灰灯待确认。
    旧版逢盘中孔一律红：6 层免费券（沉金+盘中孔标配）真机假红。
  - `check_via_in_pad(data, layers=None)` 新增层数参数（缺省读
    data["layers"]）；CLI 与 MCP 调用方传 board["layers"]。
  - `coupons._match_pcb_finish` 新增 `via_in_pad` 声明门 +
    `parse_via_in_pad`（同 parse_impedance 布尔口径）：双面/四层
    红、6 层不阻挡、其它/畸形灰。
- 联动：billing 账单 PCB-VIA-IN-PAD 行只对双面/四层出现；
  cost_breakdown 改板建议改 6 层或移孔；FAQ/GLOSSARY/PROJECT_PAGE/
  HANDBOOK/THRESHOLD_TRACEABILITY（11/12 已核对，核对记录加行）/
  M1_CHECKLIST/SUBMISSION_COUNTDOWN/README/README.en 同步。
- 遗留口径冲突（不改金额，记档待 dot 真机下单核对）：本仓
  `PCB-ENIG-FEE` 记 6 层沉金工艺费 ¥50 自付（2026-12-29 下单页），
  而 2026-12-16 官方通知称「6 层板沉金+盘中孔免费打样」；二者
  可能分别指券面免板费而工艺费另计/或 6 层券已含沉金，待实测。
- 新增 tests/test_via_in_pad_layers_v102.py 7 例；旧几何用例补
  layers 声明；版本 1.02.0；dist pyz+sha256 重建；全套 814 测试。

## v1.01（2026-12-31）

- 经济型 SMT 三条规则官网核对（嘉立创《SMT贴片：可贴工艺/
  数量/交期/收费介绍》<https://www.jlc.com/portal/t6i4025.html>，
  2026-12-31 全文核对）：「局限:不支持潮敏、中低温、沉板与
  夹板式结构，片式元件＜0402、IC pin间距＜0.4mm、BGA球径
  间距＜0.5mm等精密器件。」
  - SMT-BGA-04：阈值由 ≤0.4 改 <0.5（恰 0.5 支持；0.45/0.49
    现红，旧版 0.45 假绿）；条件运算符 "<"、`pitch < threshold
    − EPS`；version 2、effective_from 2026-12-31、回填 verified
  - SMT-PIN-04（<0.4，恰 0.4 支持）与 SMT-PKG-MICRO（<0402，
    0201/01005）阈值与官网一致，回填 verified/verified_date/
    source_url/source_quote
  - coupons.py `_smt_board_reasons` 自查阈值改为从 rules.toml
    现读（与规则同源；此前写死 BGA 0.4，两处分叉）
- 联动：billing 准入在 0.5 边界翻转（0.45→标准型、0.5→经济型）；
  cost_breakdown 三条改板建议更新为官网口径并去掉「待核对」；
  coupons smt known_conditions、FAQ/GLOSSARY/PROJECT_PAGE/
  HANDBOOK（SMT 表重写）/THRESHOLD_TRACEABILITY（10/12 已核对，
  核对记录加 3 行，边界示例改 0.5）/M1_CHECKLIST/
  SUBMISSION_COUNTDOWN/README/README.en 同步
- 规则 12 条中 10 条已核对，剩余 2 条：PCB-ENIG-FEE 工艺费金额、
  PCB-VIA-IN-PAD；新增 tests/test_smt_admission_v101.py 6 例；
  版本 1.01.0；dist pyz+sha256 重建；全套 807 测试

## v1.00（2026-12-31）

- 沉金券沉金面积与单面板条件（嘉立创《PCB免费打样规则及领券
  使用教程》页面更新 2026-11-17，2026-12-31 在线核对）：
  表面处理「沉金（沉金券，沉金面积 ≤ 整板 20%）」；Q7「沉金
  面积不得超过整板面积的 20%，超出则不享受免费；单面板不支持
  沉金免费」
- 新规则 PCB-ENIG-AREA（rules.toml，verified，effective_from
  2026-12-31，threshold 20.0%）：沉金板（ENIG/沉金/化金）——
  单面板直接红「单面板不支持沉金免费」；声明 `enig_area_ratio`
  （0–100 数值或 "15%"/"15％"）≤20% 绿、>20% 废券级红、
  非法/越界灰；非沉金板与未声明面积不新增发现（沉金工艺费
  PCB-ENIG-FEE 仍黄灯）
- coupons.py 新增 parse_enig_area_ratio（couponguard 共用）；
  沉金券匹配：面积 >20% 红 voucher_void、非法灰、≤20% 与
  未声明仍走工艺费黄灯（¥30/¥40/¥50）；OSP 券不看沉金面积；
  known_conditions 补「沉金面积 ≤ 整板 20%，超出不享受免费；
  单面板不支持沉金免费」
- billing：PCB-ENIG-AREA 红灯并入「PCB 打样（免费券失效）」；
  cost_breakdown 新增参数级改板建议；捷配券不套用
- 规则 12 条（7 条已核对：+PCB-ENIG-AREA），MCP list_rules 12；
  THRESHOLD_TRACEABILITY/HANDBOOK/M1_CHECKLIST/
  SUBMISSION_COUNTDOWN/README.en/FAQ/GLOSSARY 同步
- 新增 tests/test_enig_area_free_v100.py 7 例；版本 1.00.0；
  dist pyz+sha256 重建；全套 801 测试

## v0.99（2026-12-31）

- 阻抗不支持（嘉立创《PCB免费打样规则及领券使用教程》
  页面更新 2026-11-17，2026-12-31 在线核对）：「阻抗：不支持」；
  Q5「6 层是否勾了阻抗」；6 层条件「不需要阻抗」
- 新规则 PCB-IMPEDANCE（rules.toml，verified，effective_from
  2026-12-31，threshold true）：JSON/MCP 显式声明 `impedance`
  才判——true/yes/1/需要/是/阻抗 → 废券级红；false/no/0/
  不需要/否/none → 绿；无法识别（"maybe"/2/{}/[true]/3）→ 灰；
  未声明/None 不新增发现（声明式口径同 via_in_pad）
- coupons.py 新增 parse_impedance（couponguard 共用）；OSP/沉金
  券匹配：声明需要阻抗红 voucher_void、非法灰、false 照常；
  known_conditions 补「阻抗不支持（官网核对 2026-12-31）」
- billing：PCB-IMPEDANCE 红灯并入「PCB 打样（免费券失效）」；
  cost_breakdown 新增参数级改板建议；捷配券不套用
- 规则 11 条（6 条已核对：+PCB-IMPEDANCE），MCP list_rules 11；
  THRESHOLD_TRACEABILITY 核对记录加行、HANDBOOK 加行、
  M1_CHECKLIST/SUBMISSION_COUNTDOWN/README.en/FAQ/GLOSSARY 同步
- 新增 tests/test_impedance_free_v099.py 7 例；版本 0.99.0；
  dist pyz+sha256 重建；全套 794 测试

## v0.98（2026-12-31）

- 券种匹配（coupons.py `_match_pcb_finish`）补官网核对项：
  嘉立创《PCB免费打样规则及领券使用教程》（页面更新
  2026-11-17，2026-12-31 在线核对）「数量/出货 5 片，单片
  出货（不拼板）」，Q5 排查顺序含「数量是否为 5；是否选择
  拼板」，任一项超出券即不可用；「长或宽小于 1cm 的板不在
  免费范围」
  - 声明拼板（panelization True / "2x3" / 带 rows/cols 的
    dict / {enabled:true} / is_panel True）→ 红 voucher_void
    「免费仅单片出货（不拼板），此券不适用」；{enabled:false}
    与 none/single/no 为显式单片放行；声明非法/多处冲突 →
    灰；未声明不要求（沿用既有口径）
  - 新增 `_jlc_panel_state`（复用 panelization.parse_panelization
    口径，仅用于 JLC 券匹配；捷配 `_jiepei_panel_state` 不动）
  - 长或宽 <10mm → 红 voucher_void「小于 1cm 不在免费范围」；
    恰 10mm 放行（>100mm 上限判定不变）
  - 券种目录 osp/enig known_conditions 同步（单片出货不拼板、
    长或宽 ≥1cm、板厚/阻焊/阻抗另见规则）
- 数量 >5 仍黄灯「超出部分自付」不擅改：Q5「数量是否为 5」
  与样板限量「2 层 ≤20 片、4-6 层 ≤10 片」并存，语义待 dot
  结合下单页确认
- 新增 tests/test_coupon_panel_size_v098.py 6 例；版本 0.98.0；
  dist pyz+sha256 重建；全套 787 测试

## v0.97.1（2026-12-31）

- 文档同步：README.en.md 免费范围口径（>100mm、<1cm、>6 层、
  0.8–1.6mm/4·6 层仅 1.6mm、单/四/六层仅绿油、10 条规则 5 条
  已核对）；FAQ 旧测试数 195→781 与已核对/待核对口径；
  VIDEO_ASSETS oversize-black 红灯；COMPETITOR_DIFF 与
  RULE_VERIFICATION_HANDBOOK 去掉「黑板差价」表述
- 新增 2 条回归测试：v097 新规则重复条目冲突降灰（CLI exit 3）、
  非整数/容器/布尔层数不判绿（PCB-BLK-2L 灰）；全套 781 测试；
  版本 0.97.1；dist 重建

## v0.97（2026-12-31）

- 免费打样适用范围补齐（嘉立创《PCB免费打样规则及领券使用
  教程》页面更新 2026-11-17，2026-12-31 在线核对）：
  - 新增规则 BRD-SIZE-MIN：长或宽 <10mm（1cm）不在免费范围，
    废券级红；恰 10mm 绿（含 EPS 边界）；宽高缺失/非法交由
    BRD-SIZE-ERR 灰灯，不重复报；旧版 5x5mm 小板曾判绿
  - 新增规则 PCB-LAYERS-6：免费打样层数 1–6 层（FR-4），
    >6 层废券级红；1–6 层绿；层数缺失/非法交由 PCB-BLK-2L
    与入口 ORDER-PARAMS 灰灯，不重复报；旧版 >6 层无规则
    （仅 --coupon osp 券匹配才红）
  - BRD-SIZE-100 同步回填 verified/verified_date/source_url/
    source_quote（阈值与判定不变）
- 规则 10 条（5 条已核对：BRD-SIZE-100/BRD-SIZE-MIN/PCB-BLK-2L/
  PCB-THICK-FREE/PCB-LAYERS-6；其余 5 条待核对）；_REQUIRED_
  RULE_IDS/_THRESHOLD_KIND（BRD-SIZE-MIN positive_number、
  PCB-LAYERS-6 positive_int）与 JLC_ONLY 同步
- 账单红灯并入「PCB 打样（免费券失效）」；cost_breakdown
  新增 BRD-SIZE-MIN / PCB-LAYERS-6 参数级改板建议；
  benchmark 重算 results_synthetic.json / RESULTS_SYNTHETIC.md
  （正样本 Finding 34/板组，TP=34/FN=2、Recall 0.944 不变，
  GRAY 2/1300）
- MCP list_rules 计数 8→10；THRESHOLD_TRACEABILITY（核对记录
  表加 3 行）/RULE_VERIFICATION_HANDBOOK/M1_CHECKLIST/
  SUBMISSION_COUNTDOWN 同步；新增 tests/test_size_layers_free_
  v097.py 6 例；版本 0.97.0；dist pyz+sha256 重建；全套 779 测试

## v0.96（2026-12-31）

- 阻焊颜色规则按官网核对重写（PCB-BLK-2L）：嘉立创《PCB
  免费打样规则及领券使用教程》（页面更新 2026-11-17，
  2026-12-31 在线核对）「阻焊颜色：双面板支持杂色；单、四、
  六层板仅支持绿油」；Q5 阻焊不是绿油券即不可用
- 旧规则只挡「黑色阻焊 >2 层」黄灯，4/6 层红/蓝/白/紫等与
  单层非绿曾判绿假绿；现 2 层任意已知颜色绿、绿油 1–6 层绿、
  1/4/6 层非绿废券级红（voucher_void）、层数 3/5 或 >6 与
  颜色未知/缺失/非法灰；规则 version 2、effective_from
  2026-12-31，回填 verified/verified_date/source_url/
  source_quote
- 账单：PCB-BLK-2L 红灯进「PCB 打样（免费券失效）」（v0.95
  PCB-THICK-FREE 红灯同补）；cost_breakdown 参数级改板建议
  更新 PCB-BLK-2L 并新增 PCB-THICK-FREE 映射
- benchmark：black_board_4layer / solder_mask_to_black 变异
  期望改红并重算 results_synthetic.json / RESULTS_SYNTHETIC.md
  （含 v0.95 新增板厚绿项，正样本 Finding 15→16/板；
  TP=34/FN=2/Recall 0.944 不变）
- 文档同步：README/TUTORIAL/GLOSSARY/VIDEO_ASSETS/
  COMPETITOR_DIFF/FINAL_CHECKLIST/PRODUCTION/PROJECT_PAGE/
  RULE_VERIFICATION_HANDBOOK/THRESHOLD_TRACEABILITY（核对
  记录表加 PCB-BLK-2L 行）/M1_CHECKLIST/SUBMISSION_COUNTDOWN/
  BASEBOARD_TEST_PLAN/CROSS_PROMO；既有 6 处测试断言按
  官网口径改红
- 新增 tests/test_solder_mask_free_v096.py 8 例；版本
  0.96.0；dist pyz+sha256 重建；全套 773 测试

## v0.95（2026-12-31）

- CG023 残留修复（只修真复现）：原始 JSON/MCP board 的
  `board_thickness_mm` = −1、0、False、banana、[]、20.1、
  0.0001 时 ORDER-PARAMS 照判绿、free_possible=true、CLI 0；
  现输入文件字段与 CLI/TOML/MCP 同口径校验（合理界
  0.05–10.0mm，与 board_thickness 候选同一口径），非法值
  ORDER-PARAMS 灰灯（退出码 3、free_possible 待确认），
  不采用也不猜默认；合法 10k 以上正常值行为不变
- 新增规则 PCB-THICK-FREE（rules.toml，第 8 条，已回填
  verified/verified_date/source_url/source_quote）：嘉立创
  《PCB免费打样规则及领券使用教程》（页面更新 2026-11-17，
  2026-12-31 在线核对）免费打样板厚 0.8–1.6mm，4 层和 6 层
  只能是 1.6mm 板厚；2 层等 0.8–1.6 绿、界外红；4/6 层
  1.6 绿、1.2 等红（废券级）；层数不在 1–6 或未知灰；未声明
  时由 ORDER-PARAMS 灰灯（check() 不重复报）；捷配券不套用
- 规则引擎：threshold 新类型 number_pair（[下限, 上限] 两正数
  且下限 ≤ 上限，类型错整体灰灯）；rules.toml meta 版本与
  RULE_VERSION 2026-12-31；MCP board_thickness_mm schema
  0.05–10
- 新增 tests/test_thickness_free_v095.py 10 例；README/
  THRESHOLD_TRACEABILITY/M1_CHECKLIST/SUBMISSION_COUNTDOWN
  同步；版本 0.95.0；dist pyz+sha256 重建；全套 765 测试

## v0.94（2026-12-31）

- MCP 协议规范逐项核对（2025-06-18 基础协议 / 生命周期 /
  stdio / Tools，对照 JSON-RPC 2.0，共 23 项）：
  核对记录新增 docs/MCP_PROTOCOL_CHECK.md
- 修复两处违规：① 无 id 的消息（ping/tools/list/initialize/
  tools/call/未知方法）曾被当请求回 `{"id": null, ...}`，
  违反「通知不得回包」；现无 id 一律按通知处理不回包
  （notifications/* 仍直接忽略）② 请求 id 为 null/bool/
  小数/数组/对象时曾被照常执行并回显，违反「请求 id 必须
  是字符串或整数、不得为 null」；现回 -32600 且响应 id 为
  null（非法请求的 JSON-RPC 规定），合法字符串/整数 id 不变
- 新增 tests/test_mcp_protocol_v094.py 3 例；版本同步
  0.94.0（couponguard.__version__、MCP SERVER_INFO 与版本
  断言），README 测试数同步 755，dist pyz+sha256 重建；
  全套 755 测试

## v0.93（2026-12-31）

- 对抗硬化第十五轮（只修真实复现）：五个候选模块
  （surface_finish / solder_mask / board_thickness / quantity /
  panelization）字段总预算只计字段数，10000 条 × 10000 字符
  值（均在 `_MAX_TEXT=10000` 内）实测 panelization 18.68 s、
  surface_finish 7.42 s、solder_mask 7.37 s、quantity 5.88 s、
  board_thickness 5.82 s；现字符串字符总数（含嵌套与 dict
  键）计入 `_MAX_TOTAL_TEXT=2000000` 预算，超限快速灰灯
  （沿用 `too_many_*_fields`）
- 修复后同探针 0.12–0.34 s 灰灯；正常 10k 小 ATTR 记录五
  模块候选不变（enig / green / 1.6mm / 5 / 2x3）
- 新增 tests/test_adversarial_v093.py 5 例（合成样本）；
  版本同步 0.93.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），README 测试数同步 752，dist
  pyz+sha256 重建；全套 752 测试

## v0.92（2026-12-31）

- 对抗硬化第十四轮（只修真实复现）：surface_finish /
  solder_mask / board_thickness 的字段总预算只累加 dict
  记录，list/tuple 记录不计入；且 `_entry_finishes` /
  `_entry_colors` / `_entry_values` 对 ATTR 数组整数组复制、
  无长度上限——10000 条 × 100 万元素 ATTR 数组实测各约
  30 秒并仍给候选（绕过 `_MAX_TOTAL_FIELDS=200000`）。现
  超长 ATTR（>1000）直接判畸形灰灯（malformed_*_record），
  list/tuple 记录计入总预算，超限快速灰灯
  `too_many_*_fields` 不给残缺候选
- 正常小 ATTR 记录（len 9 × 100 条）候选不变；
  `PYTHONIOENCODING=gbk` 与全量回归通过
- 新增 tests/test_adversarial_v092.py 3 例（合成样本）；
  版本同步 0.92.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），README 测试数同步 747，dist
  pyz+sha256 重建；全套 747 测试

## v0.91（2026-12-31）

- 真客户端联调发现并修复：MCP 服务端在 Windows 默认
  cp936 控制台下，`check_board` 响应含 emoji（🔴）时
  `stdout.write` 抛 `UnicodeEncodeError` 崩溃，客户端
  （Antigravity CLI）等 3 分钟超时；中文入参也按 cp936
  解码错位。现 `emit` 直接写 UTF-8 字节（`stdout.buffer`），
  `main` 启动时把 stdin/stdout/stderr 统一切到 UTF-8
- 新增 tests/test_mcp_utf8_v091.py 2 例：gbk 文本流上
  emoji 报告输出为合法 UTF-8；子进程 `PYTHONIOENCODING=gbk`
  下不崩、退出码 0、中文券种入参正确解析为 enig
- 版本同步 0.91.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），README 测试数同步 744，dist
  pyz+sha256 重建；全套 744 测试

## v0.90（2026-12-31）

- 对抗硬化第十三轮（只修真实复现）：v0.89 panelization
  `_candidate` 字段总预算只累加 `len(entry)` 顶层键，
  record 的嵌套 dict 值（`panelization: {990 键}`）与
  嵌套 list 值不计入预算，10000 条×千键记录曾绕过
  `_MAX_TOTAL_FIELDS=200000` 逐键扫描 13–21 秒，嵌套
  dict 带 rows/cols 时 9.5 秒后仍给候选；现
  `_count_fields` 迭代统计嵌套容器字段（数到超限即停），
  超限快速灰灯 `too_many_panelization_fields` 不给
  残缺候选
- 万级正常记录（panelization:"2x3"×10000）候选不变
  且 <5s；小块嵌套 dict（rows/cols/designs）候选不变，
  嵌套计数不误伤
- 新增 tests/test_adversarial_v090.py 3 例（合成样本）；
  版本同步 0.90.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），README 测试数同步 742，dist
  pyz+sha256 重建；全套 742 测试

## v0.89（2026-12-30）

- 拼板候选防御：新增 `panelization.py`，
  `candidate_from_geometry` 从属性/订单记录防御提取
  拼板候选（是否拼板/行列/款数），仅显式
  source_complete=True + 明确拼板证据
  （panelization/is_panel/拼板/是否拼板键、
  panel_rows/拼板行数、款数、panelization/拼板
  记录名、ATTR 数组 key/value）+ 多来源一致才给
  状态；2x3/2行3列/3款 全角归一，单维为 1 另一维
  未知时是否拼板不明恒灰灯
- 完整性不明、无明确来源（通用 rows/cols/designs
  不冒充）、未知/否定式/荒谬行列（0/负数/小数/
  区间/约数/超大整数）、多来源冲突、模板/禁用/
  隐藏等矛盾标记一律 unknown 灰灯不给状态、不挑
  子集；字段总预算超限灰灯
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（券只按声明 panelization）：与声明
  冲突黄灯、一致不另报、无声明灰灯；伪造候选自洽
  复核、双来源不一致灰灯，panelization/panel/
  is_panel 多处声明冲突不藏。JSON 板参
  panelization_geometry / panelization_candidate
  接入 check，解析器 IR 附候选旁证不进判定输入。
  拼板属性键未逐字段定版，待 dot 真机样本，不宣称
  真实检出率
- 新增 tests/test_panelization_v089.py 12 例
  （合成样本）；版本同步 0.89.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 739，dist
  pyz+sha256 重建；全套 739 测试

## v0.88（2026-12-30）

- 对抗硬化第十二轮（只修真实复现）：下单数量
  explicit 键旁身份状态矛盾（removed/deleted/
  cancelled/template/已取消）或领域矛盾（元件/BOM/
  库存/丝印/阻焊）曾冒充候选，现灰灯，顶层
  name/type 同纪律，正常身份不误伤
- quantity/pieces 别名冲突藏假绿：quantity=5 与
  pieces=100 并存曾判 OSP 券绿、quantity 畸形被
  pieces 藏住，现别名在场须一致合法否则灰灯；
  捷配金额/已用张数、元器件券金额别名与候选双
  声明比对同口径
- 超长 ATTR 数组曾整表拷贝且不计字段预算，现超
  上限灰灯、数组记录计入总预算；万级正常记录
  候选不变。组合检查组+券合法可用、畸形 isError
  回归断言
- 新增 tests/test_adversarial_v088.py 8 例
  （合成样本）；版本同步 0.88.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 727，dist
  pyz+sha256 重建；全套 727 测试

## v0.87（2026-12-30）

- 下单数量候选防御：新增 `quantity.py`，
  `candidate_from_geometry` 从属性/订单记录防御提取
  下单数量候选，仅显式 source_complete=True + 明确
  下单数量证据（order_quantity/下单数量/片数键、
  order quantity/下单数量记录名、ATTR 数组
  key/value）+ 多来源一致才给正整数；5/5片/5 pcs
  全角归一
- 完整性不明、无明确来源（元件/库存通用
  quantity/count 不冒充）、未知/否定式/荒谬数值
  （0/负数/小数/区间/约数/超大整数）、多来源冲突、
  模板/禁用/隐藏等矛盾标记一律 unknown 灰灯不给
  数值、不挑子集；字段总预算超限灰灯
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（券只按声明 quantity）：与声明冲突
  黄灯、一致不另报、无声明灰灯；伪造候选自洽复核、
  双来源不一致灰灯。JSON 板参 quantity_geometry /
  quantity_candidate 接入 check，解析器 IR 附候选
  旁证不进判定输入。下单数量属性键未逐字段定版，
  待 dot 真机样本，不宣称真实检出率
- 新增 tests/test_quantity_v087.py 12 例
  （合成样本）；版本同步 0.87.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 719，dist
  pyz+sha256 重建；全套 719 测试

## v0.86（2026-12-30）

- 对抗硬化第十一轮（只修真实复现）：板厚候选待定/
  未知类否定身份变体（板厚待定/未知/未确认/缺失/
  为空、BoardThicknessUnknown/Pending/TBD/Missing/
  Empty/Unconfirmed/NotSpecified、StackupUnknown
  等）曾冒充板厚给候选，现身份否定一律灰灯
- 矛盾语义键变体（has_board_thickness/
  board_thickness_exists=False、
  board_thickness_removed/no_board_thickness/
  without_board_thickness/board_thickness_none/
  thickness_unknown/board_thickness_pending=True，
  顶层同类）曾照常给候选，现灰灯，非矛盾方向
  不误伤
- 否定式板厚记录/ATTR 否定键与有效记录并存曾被
  静默忽略藏冲突，现灰灯（无关单层铜厚不误伤）；
  层叠已删除/模板层参与求和曾冒充成品板厚，现
  灰灯（介质芯层 is_copper=False 不误伤）
- 组合检查组+券合法组合仍可用、形态畸形明确
  isError；嵌套层叠字段计入总预算超限灰灯快速
  返回、万级正常记录候选不变
- 新增 tests/test_adversarial_v086.py 8 例
  （合成样本）；版本同步 0.86.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 707，dist
  pyz+sha256 重建；全套 707 测试

## v0.85（2026-12-30）

- 板厚候选防御：新增 `board_thickness.py`，
  `candidate_from_geometry` 从层叠/属性记录防御提取
  板厚候选，仅显式 source_complete=True + 明确板厚
  证据（board_thickness/板厚键、board thickness/板厚/
  层叠记录名、ATTR 数组 key/value、层叠 layers 逐层
  求和）+ 多来源归一一致才给数值；单位只认 mm/毫米
  与 mil/密耳（1 mil = 0.0254mm），无单位裸数值只在
  键名自带单位或 unit 字段明确时认，冲突不猜
- 完整性不明、无明确来源（单层 thickness 不冒充）、
  未知/否定式/荒谬数值、多来源冲突、模板/禁用/隐藏
  等矛盾标记一律 unknown 灰灯不给数值、不挑子集；
  字段总预算超限灰灯
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（券只按声明 board_thickness_mm）：
  与声明冲突黄灯、一致不另报、无声明灰灯；伪造候选
  自洽复核、双来源不一致灰灯。JSON 板参
  board_thickness_geometry / board_thickness_candidate
  接入 check，解析器 IR 附候选旁证不进判定输入。
  板厚/层叠属性键未逐字段定版，待 dot 真机样本，
  不宣称真实检出率
- 新增 tests/test_board_thickness_v085.py 12 例
  （合成样本）；版本同步 0.85.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 699，dist
  pyz+sha256 重建；全套 699 测试

## v0.84（2026-12-30）

- 对抗硬化第十轮（只修真实复现）：表面处理候选
  否定式身份变体（没有表面处理/表面处理不存在/
  SurfaceFinishNone/Free/Off、AntiSurfaceFinish 等）
  曾冒充给候选，现灰灯（无铅不误伤）；矛盾语义键
  变体（has_surface_finish/finish_exists=False、
  finish_disabled/no_surface_finish/deprecated/
  inactive=True，顶层 deprecated/cancelled/void 等）
  曾照常给候选，现灰灯
- 身份同时自认丝印/阻焊与表面处理带明确
  surface_finish 键曾绕过矛盾检查，现灰灯；明确
  处理旁无 key 归属 value 已知异值曾藏冲突，现
  冲突灰灯（key=color 的 value 不算证据）
- 组合检查组+券合法组合可用、形态畸形明确
  isError；字段总预算超限灰灯快速返回、万级
  正常记录候选不变（回归断言）
- 新增 tests/test_adversarial_v084.py 8 例
  （合成样本）；版本同步 0.84.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），README 测试数同步 687，dist
  pyz+sha256 重建；全套 687 测试

## v0.83（2026-12-30）

- 表面处理候选防御：新增 `surface_finish.py`，
  `candidate_from_geometry` 从属性/层记录防御提取
  表面处理候选，仅显式 source_complete=True + 明确
  表面处理证据（surface_finish/表面处理键、surface
  finish/表面处理记录名、ATTR 数组 key/value）+
  多来源归一一致才给处理；沉金/ENIG/化金归一
  enig、OSP/抗氧化归一 osp，有铅喷锡/无铅喷锡/
  泛称喷锡（HASL）归一为不同规范处理不合并，
  镀金（电金）与沉金不合并
- 完整性不明、无明确来源（通用 finish 不冒充）、
  未知/否定式（not ENIG/非沉金）/复合写法、多来源
  冲突、模板/禁用/隐藏等矛盾标记一律 unknown
  灰灯不给处理、不挑子集；字段总预算超限灰灯
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（沉金费/OSP·沉金券只按声明
  surface_finish）：与声明冲突黄灯、一致不另报、
  无声明灰灯；伪造候选自洽复核、双来源不一致
  灰灯。JSON 板参 surface_finish_geometry /
  surface_finish_candidate 接入 check，解析器 IR
  附候选旁证不进判定输入。表面处理属性键未逐
  字段定版，待 dot 真机样本，不宣称真实检出率
- README 自查修正：全套测试数旧值 339 改为实际
  679（Ran 679 tests OK），覆盖范围说明同步
- 新增 tests/test_surface_finish_v083.py 12 例
  （合成样本）；版本同步 0.83.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 679 测试

## v0.82（2026-12-30）

- 对抗硬化第九轮：专打 v0.81 solder_mask、组合
  检查组+券、性能大输入，只修真实复现
- 阻焊候选：否定式层名（NotSolderMask/非阻焊层/
  SolderMaskRemoved 等）含阻焊子串曾冒充阻焊层给
  候选，现身份否定灰灯，名字否定却带阻焊颜色键
  证据矛盾同样灰灯；明确阻焊色旁通用 color 已知
  异色曾静默忽略藏冲突，现冲突灰灯（未知展示色
  不误报）；key 别名矛盾（key=solder_mask 而
  attr_key=color）曾静默取阻焊侧，现灰灯；矛盾
  语义键（is_solder_mask/is_mask/mask_present=False、
  顶层 disabled/removed/hidden/deleted）曾照常给
  候选，现灰灯；身份同时自认丝印与阻焊靠通用色
  给色曾冒充，现灰灯；伪造候选 color 为 list/dict
  曾崩溃，现灰灯；字段总预算超限灰灯不给残缺
  候选（万级记录×千字段曾扫描数秒）
- 组合检查组+券入口形态畸形明确 isError 不静默
  忽略，合法组合仍可用
- 新增 tests/test_adversarial_v082.py 8 例
  （合成样本）；版本同步 0.82.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 667 测试

## v0.81（2026-12-30）

- 阻焊颜色候选防御：新增 `solder_mask.py`，
  `candidate_from_geometry` 从层记录/属性防御提取
  阻焊颜色候选，仅显式 source_complete=True + 明确
  阻焊证据（solder_mask/阻焊颜色键、solder mask/阻焊
  层名、ATTR 数组 key/value）+ 多来源归一一致才给
  颜色；哑黑/哑黑色/哑光黑与黑/黑色归一为不同规范色
  不合并，完整性不明、无明确来源（通用 color 不
  冒充）、未知/否定/复合色、多来源冲突、模板/禁用/
  隐藏矛盾标记恒 unknown 灰灯，不挑子集
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（BRD-MASK-CANDIDATE）：与声明
  solder_mask 冲突黄灯、一致不另报、无声明/声明
  畸形灰灯；伪造候选自洽复核不过灰灯；
  couponguard.check 认板参 solder_mask_geometry /
  solder_mask_candidate，双来源不一致灰灯；解析器
  IR 附 solder_mask_candidate 旁证 + stats 状态，
  不进 board_to_check_input 判定输入
- 阻焊层代码/颜色属性键未逐字段定版，标注待 dot
  真机样本，不宣称真实阻焊颜色检出率
- 新增 tests/test_solder_mask_v081.py 12 例
  （合成样本）；版本同步 0.81.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 659 测试

## v0.80（2026-12-30）

- 对抗硬化第八轮：专打 v0.79 layer_count、组合
  检查组+券、性能大输入，只修真实复现
- 铜层候选：荒谬厚度（1e14 / 1e-320）设宽界灰灯，
  超大整数厚度/状态具体原因灰灯不崩；否定式材料
  （not copper / copper-free / 无铜）恒 unknown；
  矛盾语义键（disabled/visible/is_copper、顶层
  template/incomplete/partial）不静默忽略；Inner0
  畸形灰灯；逻辑层零厚度灰灯；单条记录超 1000 键
  设界灰灯
- 券到期日：新增 coupons.merge_expiry，CLI/MCP
  外部到期日不覆盖板内已过期日洗绿，冲突走双字段
  灰灯；超大整数/超长到期日安全灰灯不崩不撑爆
- MCP 组合参数：mode/checks/path/board/bill 假值或
  形态畸形明确 isError，不静默忽略/不当 True
- 新增 tests/test_adversarial_v080.py 7 例
  （合成样本）；版本同步 0.80.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 647 测试

## v0.79（2026-12-30）

- 铜层计数几何候选防御：新增 `layer_count.py`，
  `candidate_from_geometry` 从 LAYER/LAYER_PHYS
  记录防御计算铜层数候选，仅显式 stack_complete=True
  + 每层启用状态明确、且每代码同时有 LAYER 启用
  确认与 LAYER_PHYS 正厚度才给数；完整性/状态
  不明、模板层、禁用层、零厚度占位（数组形态
  LAYER_PHYS 厚度未确认）、冲突、代码缺口/未知
  代码恒 unknown 灰灯，不挑子集、不把逻辑层数
  冒充物理叠层
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定（BRD-LAYER-CANDIDATE）：与声明
  layers 冲突黄灯、一致不另报、无声明/声明畸形
  灰灯；伪造候选自洽复核（计数与代码集一致等）
  不过灰灯；couponguard.check 认板参
  layer_count_geometry / layer_count_candidate，
  双来源不一致灰灯；解析器 IR 附
  layer_count_candidate 旁证 + stats 状态，不进
  board_to_check_input 判定输入
- LAYER_PHYS 厚度单位/材料与模板层语义未逐字段
  定版，标注待 dot 真机样本，不宣称真实层数
  检出率
- 新增 tests/test_layer_count_v079.py 11 例
  （合成样本）；版本同步 0.79.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 640 测试

## v0.78（2026-12-30）

- 对抗硬化第七轮：专打 v0.77 board_outline、组合
  检查组+券、性能大输入，只修真实复现
  （合成探针逐项实证，非真实工程证据）
- 板框候选：大偏移坐标鞋带公式抵消（面积 2.2e12/
  误判退化）改平移原点计算；全角键归一，冲突不
  再被静默忽略；has_arc 真值字符串/1 恒灰；
  亚微米面积四舍五入 0.0 不报候选；伪造候选
  周长下界 sqrt(2)*(宽+高)、三角形面积上界
  包围盒一半
- 性能：共线细分点压缩后自交审查（2 万点细分
  矩形曾超预算降灰 2.9s，现正常候选）；点数
  超 100 万灰灯不逐点解析
- 组合参数：CLI --coupon-expiry 无 --coupon、
  --coupons 与输入/券/检查组并传明确报错退出 2；
  MCP 未知顶层键、coupon_expiry 无 coupon、
  board+path 同传 isError；MCP coupon_expiry
  入 schema 并真正生效，与板内到期日冲突灰灯
  不覆盖（CLI 同改双字段口径）
- 新增 tests/test_adversarial_v078.py 9 例
  （合成样本）；版本同步 0.78.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 629 测试

## v0.77（2026-12-30）

- 板框尺寸几何候选防御：`board_outline.candidate_from_geometry`
  从板框多边形点列防御计算包围盒宽高/面积/周长候选，
  仅显式 geometry_complete=True + 坐标单位明确
  （mm/mil，全角归一）才给数；完整性/单位不明、
  单位冲突、弧线段标记（bulge/半径/扫角/type=arc/
  路径串 A/C/Q 命令）、自交/自触（扫描线预筛+
  审查预算，超预算降灰）、重复顶点、共线退化、
  坐标畸形/别名冲突、宽高荒谬一律 unknown 灰灯
  不给宽高、不挑子集
- 候选恒 candidate_only=True、feeds_coupon=False，
  永不喂券判定：与声明 width_mm/height_mm 冲突
  黄灯（宽高互换视为一致）、一致不另报、无声明/
  声明畸形灰灯，coupon_impact 恒 unknown；
  伪造候选自洽复核（面积≤包围盒、bbox 与宽高
  一致、点数设界）不过灰灯；预计算+几何现算
  双来源不一致灰灯
- JSON 板参可带 board_outline_geometry 或预计算
  board_outline_candidate；解析器 IR 附候选旁证
  （点列未保留/完整性未确认恒 unknown）但不进
  board_to_check_input 判定输入；板框 POLY 弧线
  段编码/线宽口径未逐字段定版，待 dot 真机样本，
  不宣称真实板框检出率
- 新增 tests/test_board_outline_v077.py 12 例
  （合成样本）；版本同步 0.77.0
  （couponguard.__version__、MCP SERVER_INFO 与
  版本断言），dist pyz+sha256 重建；全套 620 测试

## v0.76（2026-12-30）

- 对抗硬化第六轮：专打 v0.75 via_in_pad 候选、
  组合检查组+券、性能大输入，只修真实复现
  （合成探针逐项实证，非真实工程证据）
- 盘中孔几何：极小/荒谬半径与坐标、超大整数
  坐标/标签、NaN/inf 标签曾崩溃或判红，现灰灯；
  畸形尺寸别名（半径合法直径垃圾）不再被吞；
  coordinate_unit/unit 冲突、layer_code/层名
  冲突一律 unknown；生成标签避开显式标识
- 伪造候选复核设界：full+partial 不得超过
  焊盘×过孔总对数，计数/标签/距离设上限，
  pairs 规范形查重；预计算候选与几何现算
  双来源冲突灰灯，不再静默藏掉冲突黄灯；
  全角 via_in_pad 声明归一识别
- 性能：配对改同几何分组乘计数 + 空间网格 +
  审查预算，5000×5000 同点 31s→约 0.2s 精确
  计数；异坐标密集超预算候选降灰不给残缺
  计数，显式判定计数报「至少」并附灰灯
- MCP/组合入口：畸形 checks 条目（不可哈希/
  超大整数）、畸形 coupon/mode 明确 isError
  不崩溃；直接 API 超大整数 mode/球距/券种
  安全展示不崩
- 新增 tests/test_adversarial_v076.py 12 例；
  版本同步 0.76.0（couponguard.__version__、
  MCP SERVER_INFO 与版本断言），dist pyz+
  sha256 重建；全套 608 测试

## v0.75（2026-12-30）

- 盘中孔几何候选防御：`via_in_pad.candidate_from_geometry`
  从焊盘/过孔坐标防御计算完全落入/部分重叠候选，与
  既有显式几何判定（check_via_in_pad 红/黄）分开；
  空间网格判定抽为共用 helper，行为不变
- 灰灯纪律：仅显式 `geometry_complete=True` + 坐标
  单位明确（mm/mil，NFKC 全角归一）才给候选计数；
  完整性/单位不明、条目畸形、坐标/尺寸别名冲突、
  荒谬几何、层形态畸形、标识规范形重复一律
  `status="unknown"` 不给计数、不挑子集
- 候选恒 `candidate_only=True`、`feeds_coupon=False`、
  `layout_unverified=True`，永不直接喂券判定；
  `candidate_finding` 与声明 via_in_pad 冲突黄灯
  （coupon_impact 恒 unknown）、一致不另报、无声明/
  声明畸形灰灯；伪造候选（feeds_coupon 自称、计数
  不自洽、unknown_reasons 非空等）复核不过灰灯
- `couponguard.check` 接 `via_in_pad_geometry` /
  `via_in_pad_candidate` 板参；解析器 IR 附
  `via_in_pad_candidate` 旁证 + stats 状态，不进
  board_to_check_input。字段布局未逐字段定版，
  待 dot 真机样本，不宣称真实检出率
- 新增 tests/test_via_in_pad_v075.py 11 例（合成
  样本）；版本同步 0.75.0（couponguard.__version__、
  MCP SERVER_INFO 与版本断言），dist pyz+sha256
  重建；全套 596 测试

## v0.74（2026-12-30）

- 对抗硬化第五轮：专打 v0.73 package_pitch、组合券+
  检查组、Unicode/全角位号与 01 焊盘号，只修真实
  复现（合成探针逐项实证，非真实工程证据）
- 标识规范形查重：NFKC 全角归一、去零宽/BOM、数字段
  去前导零——焊盘号 01/１/A01 与 1/A1、位号 Ｕ１/U01
  与 U1、封装名/id 与 SYMBOL 引脚号/名规范形碰撞
  一律 duplicate unknown 灰灯（曾双双 extracted/
  候选照常给数）；同焊盘别名两写法规范形相同不误报
  冲突；封装/符号 join 与 board 位号去重同口径
- 全角封装 ＢＧＡ/ＷＬＣＳＰ 无球距灰灯、０２０１
  红灯（曾全绿）；package_pitch kind/坐标单位全角
  归一（ｍｍ/ＭＩＬ/㎜/㏕）；亚微米间距四舍五入
  0.0 降 unknown；伪造候选 pad_count/nearest_pair/
  unknown_reasons/layout_unverified/kind 自洽复核
- 组合券假绿：--mode pcb_only + --coupon smt 时 SMT
  检查被跳过、0.35mm BGA 曾报 SMT 券绿，现 coupons
  独立自查元件红线（findings 只作补充），无封装/间距
  证据、BGA 缺球距、间距非法灰灯；billing 兜底同修
- 入口归一：券种 ＯＳＰ/捷配２４０、--checks
  ｅｒｃ，ｐｏｕｒ、--mode/MCP mode 与 checks、
  阻焊 ｂｌａｃｋ/表面处理 ＥＮＩＧ 全角写法 NFKC
  归一后判定，非法仍报错/灰灯不猜
- 新增 tests/test_adversarial_v074.py 10 例（合成
  样本：规范形查重、全角封装/候选/单位、微间距与
  伪造候选、SMT 券自查、pcb_only+SMT 券 CLI/MCP、
  全角券种/检查组/工艺、捷配过滤、MCP 下单参数）；
  旧 SMT 券两处「只有位号判绿」断言改灰灯；版本同步
  0.74.0（couponguard.__version__、MCP SERVER_INFO
  与版本断言），dist pyz+sha256 重建；全套 585 测试

## v0.73（2026-12-30）

- 封装几何间距防御提取：新增 package_pitch.py，从
  FOOTPRINT 焊盘中心坐标算最小中心距候选（分治最近
  点对，万级焊盘不 O(n²)）；仅显式声明几何完整
  （geometry_complete=True）+ 坐标单位明确（mm/mil）
  时给出数值，单位/完整性不明、焊盘号缺失/重复、
  坐标缺失/畸形/多别名冲突、中心重合、间距荒谬
  一律 unknown 灰灯不给数、不挑子集
- 候选恒 candidate_only=True、feeds_smt=False，永不
  喂经济型 SMT 判定；与声明 pitch 冲突报黄灯
  （SMT-PITCH-CANDIDATE）提示核对，不取较小者冒充
  声明值，SMT 仍只按声明 bga/pin pitch 判定；无声明
  pitch 报灰灯不能据候选放行，一致时不另报；伪造
  候选（feeds_smt=True/间距字符串/完整性自称等）
  复核不过一律灰灯
- 解析器：native FOOTPRINT 段局部 PAD centerX/centerY、
  .epru 封装文档 PAD 数组坐标、显式 FOOTPRINT 记录
  焊盘表三路收集几何，声明多来源冲突/畸形降 unknown；
  候选挂 footprints[].package_pitch_candidate，统计
  footprint_pitch_candidates/unknown 单列，unknowns
  新增 package_pitch_candidate 灰项；唯一 join 组件
  以旁证透传 board_to_check_input，绝不写进
  bga_pitch_mm/pin_pitch_mm。字段形态未逐字段定版，
  待 dot 真机样本，不宣称真实 pitch 提取率
- 新增 tests/test_package_pitch_v073.py 13 例（合成
  样本：BGA mil 网格、单位/完整性不明、mm 引脚、
  畸形焊盘、冲突黄/无声明灰、伪造候选、native 段
  显式声明与无声明、记录单位冲突、.epru 封装文档、
  check 冲突与不喂 SMT、万焊盘网格）；版本同步
  0.73.0（couponguard.__version__、MCP SERVER_INFO
  与版本断言），dist pyz+sha256 重建（含
  package_pitch.py）；全套 575 测试

## v0.72（2026-12-30）

- 对抗硬化第四轮：专打 v0.71 COMPONENT/FOOTPRINT
  新边界、组合检查组与万级大输入性能，只修真实
  复现（合成探针逐项实证，非真实工程证据）
- COMPONENT/FOOTPRINT：焊盘号空白变体（"1"/" 1 "）
  归一后查重、封装名大小写重名双双 unknown、组件
  id 形态归一查重（1.0/1/"1" 同 id）、封装 id 空白
  strip 后 join；超大整数焊盘号/位号/封装 id 不再
  str() 崩溃（4300 位上限），5000 位数字字符串层值
  不再 int() 崩溃，坐标/角度浮点与整数同 10^15
  上限（1e308 灰灯）；字段收集改单趟扫描
- power：nets[].pins 为整数计数（或字符串/dict）曾
  TypeError 崩溃，现只认 list 形态；trace：全垃圾
  条目曾三子规则假绿、合法+垃圾混杂绿灯全称结论，
  现子规则降灰并说明未判定条数（红黄实证不动）
- 组合检查组：CLI --checks 与 MCP checks 重复组
  保序去重（曾整组 findings 重复）；MCP 大小写/空白
  归一与 CLI 同口径，非法组仍报错/退出码 2
- 性能：ERC 差分命名配对/长度/过孔改词干与按网
  索引，20000 网络 3.5s→0.26s（合成探针）；铺铜
  同网同几何分组代表块判定、点判定共享缓存（签名
  小整数 id）、多边形点定位粗网格（边界格精确
  判定）、栅格扫描线区间填充、锚点坐标去重，
  1000 块同形铺铜×10000 锚点 >300s→0.10s、
  20 块不同形×10000 不同坐标锚点 0.62s；判定
  标准与灰灯口径不变，网格与精确判定逐点对照
  入测试
- 新增 tests/test_adversarial_v072.py 15 例（合成
  样本：焊盘空白重复、超大整数不崩、长数字层、
  1e308 几何、浮点 id 重复、封装 id 空白 join、
  封装名大小写重名、power 整数 pins、trace 全
  垃圾、CLI/MCP 重复组去重、ERC 差分 20000 网络、
  铺铜同形/异形万锚点、解析器 10000 组件）；
  版本同步 0.72.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 562 测试

## v0.71（2026-12-30）

- COMPONENT/FOOTPRINT 防御提取骨架：eprj3_parser.py
  对 native COMPONENT 的位号/封装引用与名称/符号引用
  与名称/坐标/角度/层多形态防御提取（ATTR 多来源保留
  不后写胜、记录内层/dict 尾巴、.epru 位置布局、
  RefDes/Package/SymbolName/positionX/rotation/
  BottomLayer 等别名、角度 mod 360、层只认铜层代码）；
  多来源冲突、形态畸形（bool/容器/字符串坐标/超大
  整数/非铜层）、同文档重位号/重 id 一律
  component_fields_status=unknown，冲突字段置空；
  符号引用缺失不判 unknown（PCB 实例未必携带），
  冲突/畸形判 unknown
- COMPONENT 提取率口径不变（只计记录识别），字段
  完整性单列 stats.components_fields_extracted/
  unknown 与 unknowns 灰项，不互相冒充；裸 COMPONENT
  仍记录已提取、字段 unknown
- FOOTPRINT 段/文档/显式记录防御提取并新进提取率
  分母：段须 id+名称+焊盘齐全、记录须 id+名称且无
  冲突才算已提取，缺名称/无焊盘/缺焊盘号/重复焊盘
  号/重 id/重名 unknown；IR 新增 footprints（无条目
  不带键）、stats.footprints* 与封装 join 统计，组件
  引用唯一对上只标 candidate_unverified
- 字段形态未逐字段定版，待 dot 真机样本；提取不
  升级 geometry_complete，组件/封装 unknown 时降为
  false，不宣称真实字段提取率
- 新增 tests/test_component_footprint_v071.py 10 例
  （合成样本：native 完整提取+封装 join、别名形态、
  位号/封装冲突、畸形不崩、重位号/重 id、裸组件
  口径、.epru 位置布局与角度冲突、封装段 unknown
  变体、显式记录与重名、符号冲突与引用对不上）；
  版本同步 0.71.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 547 测试

## v0.70（2026-12-30）

- 对抗硬化第三轮：专打 pour/SYMBOL/cli_bridge/
  real_samples 新模块畸形输入、组合券、HTML 注入与
  退出码，只修真实复现（探针构造后逐项实证）
- pour：非铜层铺铜（丝印层 3/层 99）曾锚定判绿、
  过孔 span 小数截断假锚定、垃圾 pads/vias/traces
  条目静默丢弃全绿（含空铜皮+畸形信号走线判绿），
  现灰灯；锚点网络名空白与地回流同口径 strip
- 超大整数（10**400）坐标/板框/价格/层数曾
  OverflowError 崩溃（pour/coupons/couponguard/
  html_report/order_params），现灰灯/待确认/参数
  错误，退出码 3 不崩
- cli_bridge：candidates/search_paths/environ/timeout
  形态畸形曾崩溃，现结构化失败（恒灰灯不变）；
  字符串候选按单个命令名不拆字符；路径进报告清洗
- real_samples：重复 sample_id（直读登记表路径）与
  重复标注 rule 曾刷大指标分母、垃圾 findings 条目
  静默忽略照常计分、预期绿/灰标注恒 FN 污染
  Recall，现拒绝计入并列原因；样本名/ID Markdown
  转义防拆表注入；--out-md 写失败退出码 2 不崩
- html_report：bill snapshot_status 非 dict 曾崩溃；
  free_possible 只认 True/False 本体（1 曾因
  1==True 洗成可纯白嫖）；账单/清单非列表不迭代
- coupons 组合：OSP/沉金板框写了但畸形（字符串/
  NaN/bool）曾判绿；expiry_date=None 遮住
  coupon_expiry_date 过期日、两处到期日冲突、基准
  日畸形现红/灰如实；SMT components 垃圾、3D 负数/
  NaN 尺寸、捷配禁用字段非布尔、板材两处冲突灰灯
- SYMBOL：隐藏判定多来源冲突/形态畸形曾先到先得
  判 extracted，现 hidden_state_unverified；同符号
  PIN id 重复标 duplicate_pin_id；join 引用多处
  冲突 unknown、畸形 components/pins/attributes
  不崩；uuid/title 畸形不崩分组
- 新增 tests/test_adversarial_v070.py 11 例；版本
  同步 0.70.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 537 测试

## v0.69（2026-12-30）

- 地回流骨架：pour.py 新增 ERC-POUR-003 并入检查组
  pour（CLI --checks pour、MCP checks=["pour"] 同
  口径）：几何不完整恒灰灯；仅显式完整几何
  （pours_complete=true）判定同名地网（GND/AGND/
  DGND/PGND/0V）铺铜分割（同层分离/跨层无缝合
  过孔）、挖空/REGION 切断地铜（栅格连通判定，
  分辨率随 measured 报出）、参考平面缺失（有信号
  走线无地铺铜）与地铺铜悬浮，黄灯；AGND/DGND
  不同地网名互不连通不判黄（有意分地不误报）；
  锚点层跨度未知/坐标畸形灰灯
- 缝合过孔数、密度（个/cm²）、平均间距估算与挖空
  窄颈宽度估算只报实测 measured（thresholds_
  verified=false）：密度/颈宽阈值未经数据手册/
  官方核对，不判定是否足够，不内置阈值；绿灯范围
  仅未检出分割/切断/缺失，不宣称回流路径良好
- POUR 字段布局未逐字段定版，待 dot 真机样本，
  不宣称真实地回流检出；test_pour_v068 两处断言
  改为按 rule_id 过滤（001/003 同灰、002 独立计）
- 新增 tests/test_ground_v069.py 10 例（合成样本：
  同层分割/搭接、REGION 切断/异层不切、挖空窄颈
  实测、参考缺失/无数据灰、AGND/DGND 分地、跨层
  缝合密度/span 未知、悬浮/地网变体、恒灰口径、
  锚点未知灰、CLI/MCP 检查组）
- 版本同步 0.69.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 526 测试

## v0.68（2026-12-30）

- POUR 提取+孤岛灰灯骨架：eprj3_parser.py 防御性
  提取 POUR/FILL/REGION 记录（只计 PCB 文档/段；
  网络/层/多边形点列多形态兼容——dict 显式键、
  ATTR 关联、类 LINE/POLY 数组候选布局、命令式
  M/L 点列，弧线命令不猜轮廓；多来源冲突/缺网络/
  缺层/点列畸形一律 unknown）；提取几何只标
  candidate、geometry_complete 恒 false、IR
  pours_complete 恒 false，unknowns 新增
  pour_geometry 灰项，stats 新增 pours/extracted/
  unknown
- 提取率分母口径同步：POUR/FILL/REGION 纳入目标
  记录（网络（REGION 可缺）+层+点列齐全才算已
  提取），extraction_denominator 说明更新
- 新增 pour.py 孤岛检查并入新检查组 pour（CLI
  --checks pour、MCP checks=["pour"] 同口径）：
  ERC-POUR-001 几何不完整恒灰灯、如实说明孤岛
  判定尚未对真实工程实现；ERC-POUR-002 仅显式
  完整几何（pours_complete=true）做连通图判定
  （同网焊盘/过孔锚点含挖空排除、走线桥接、
  同网同层搭接；孤岛黄灯、锚点层跨度未知灰灯、
  REGION 不参与判定）
- POUR 字段布局未逐字段定版，待 dot 真机样本，
  不宣称真实孤岛检出
- 新增 tests/test_pour_v068.py 9 例（合成样本：
  .epru 位置/dict 形态、弧线/缺网/冲突 unknown、
  legacy native、孤岛黄/锚定绿、搭接/走线桥接、
  挖空/span 未知、恒灰口径、CLI/MCP 检查组）
- 版本同步 0.68.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 516 测试

## v0.67（2026-12-30）

- SYMBOL 引脚 join 骨架：eprj3_parser.py 防御性提取
  SYMBOL 文档/段 PIN 记录关联属性（Pin Name/Pin
  Number、NAME/NUMBER、Pin Type；ATTR 关联 + 记录
  内层显式键，两路冲突 unknown）；缺名/缺号/重名/
  重号/多单元/隐藏脚（含隐藏电源脚）一律 unknown
  灰灯不猜；join 到实例 components/pins 只认组件
  Symbol/SymbolId/SymbolName 引用唯一对上者，只标
  candidate_unverified，对不上/多义计数 unknown，
  pins_complete 恒 false
- 提取率分母口径同步：PIN 纳入目标记录（只计
  SYMBOL 文档/段，name+number 齐全无冲突才算已
  提取），extraction_denominator 说明更新；stats
  新增 symbol_pins/extracted/unknown 与 join 计数，
  unknowns 新增 symbol_pin_join 灰项
- PIN 记录布局与符号→实例引用字段未逐字段定版，
  待 dot 真机定版，不宣称真实 join 率
- 新增 tests/test_symbol_join_v067.py 9 例（合成
  样本：正常 join、NAME/NUMBER 别名、重名/重号、
  多单元、隐藏电源脚、冲突/缺字段、引用对不上、
  分母口径、.epru SYMBOL、无符号不带键）
- 版本同步 0.67.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 507 测试

## v0.66（2026-12-30）

- 对抗硬化第二轮（组合条件/顺序依赖/重复输入/HTML
  注入/退出码聚合/MCP 畸形参数/性能大输入）：修
  5 处真实复现假绿——表面处理中文「沉金/化金」漏报
  沉金工艺费（couponguard.py 别名判定、coupons.py
  `_finish` 补化金）；元件型号只写 `type` 字段时
  power/erc 身份文本识别不到（LDO/I2C「未检出」绿，
  补 type）；嘉立创 OSP/沉金券负片数/0 片/非整数/
  bool 片数、负板框、非法层数绿灯适用（补参数门禁，
  与捷配路径同口径）；`check(mode=写错)` 静默跳过
  经济型 SMT 检查（现 INPUT-ERR 灰灯）；同一 I2C
  元件重复行与自己报同址冲突（条目去重，不同位号
  同址仍报）
- 新增 tests/test_adversarial_v066.py 9 例（含 HTML
  注入转义、退出码 1/3 聚合、MCP 畸形参数拒绝、
  2 万元件/2 千 ESP32 性能不超时回归断言）
- 版本同步 0.66.0（couponguard.__version__、MCP
  SERVER_INFO 与版本断言），dist pyz+sha256 重建；
  全套 498 测试

## v0.65（2026-12-30）

- 真实样本 Benchmark 骨架：新增 benchmark/real_samples.py
  ——登记表结构（样本名/来源/来源类别/脱敏状态/预登记
  标注问题清单/预期最严重灯色，口径见
  docs/REAL_BENCHMARK.md）、登记校验（缺标注、标注条目
  缺 rule_id/预期灯色/说明、空标注未注明无已知问题、
  未脱敏 pending、sample_id 重复一律拒绝计入指标）、
  真实指标计算（Recall/Precision/GRAY 占比/解析成功率/
  最严重灯色一致率，附分母与 Wilson 95%CI，严格口径
  GRAY 不算检出，未运行样本不计分）；与合成变异指标
  严格隔离、分开呈现，禁止合并成总检出率
- 脚本入口 python3 -m benchmark.real_samples：--registry
  读登记表 JSON、--out-md 生成 Markdown 登记表+指标表、
  --json 输出指标；真实样本尚未接入（待 dot 复跑与
  副屏底板工程），登记表为空，如实输出「真实样本 0，
  指标未建立」，比例分母为 0 报无样本，不编造数字
- 新增 tests/test_real_benchmark_v065.py（10 例），
  全套 489 测试通过；MCP 0.65.0；
  dist/couponguard.pyz + sha256 重建

## v0.64（2026-12-30）

- 官方 CLI 只读桥接骨架：新增 cli_bridge.py 与 CLI
  `--official-cli`——探测 lceda-pro（环境变量
  COUPONGUARD_LCEDA_PRO > PATH > 常见安装路径候选，
  候选路径 UNVERIFIED 未经实机核对、命中如实标注），
  跑 `--version` 带超时（纯标准库 subprocess、不用
  shell）解析版本号；不存在/超时/非零退出/输出
  解析不了全报 ⚪ 灰灯 OFFICIAL-CLI-001，探测成功
  也只灰灯记录版本——官方 DRC/工程数据命令模板
  仍 UNVERIFIED 占位、本版不执行，命令细节待 dot
  实机核对，未联调、绝不假绿
- 新增 tests/test_cli_bridge_v064.py（9 例，mock
  subprocess），全套 479 测试通过；MCP 0.64.0；
  dist/couponguard.pyz + sha256 重建

## v0.63（2026-12-30）

- 一键上手：CLI 新增 `--version`（输出工具版本 0.63.0 +
  规则版本）；新增 install.sh（macOS/Linux）与
  install.ps1（Windows）——从 GitHub raw 下载单文件
  dist/couponguard.pyz 到用户目录，无管理员权限
  （Windows 只加当前用户 PATH、不改系统 PATH；
  macOS/Linux 不改 shell 配置），同名 .sha256 校验文件
  可得时校验完整性、拿不到明说未校验，--demo 四色灯
  自检通过才替换旧版，下载/校验/自检失败中文报错并
  保留旧版，生成 couponguard 启动脚本；Python 3.11+
  前提只检查不代装
- tools/build_zipapp.py 构建同步产出
  couponguard.pyz.sha256 校验文件
- 实测抓修：安装临时文件名不带 .pyz 后缀时，内嵌
  rules.toml 靠后缀识别归档失败、--demo 全灰退出码 2；
  _embedded_rules_bytes 改为认内容（zipfile.is_zipfile）
  不认后缀，安装脚本临时文件亦带 .pyz 双保险
- README 新增「一键安装」节（命令、边界、卸载、
  install.ps1 未在真实 Windows 实测如实标注）与
  「维护承诺」节（规则跟官网、赛后继续维护、版本
  策略、个人项目无 SLA 诚实边界）
- 新增 tests/test_install_v063.py（4 例），
  全套 470 测试通过；MCP 0.63.0

## v0.62（2026-12-30）

- 对抗硬化（自构造畸形/边界输入猎杀，只修真实复现）：
  BGA/WLCSP 只声明封装、无球距曾静默全绿→灰灯（0.4mm
  球距废券本体）；捷配 board_category「开源复刻」/
  open-source 等复合词绕过禁用类目→子串匹配红灯；
  differential_name/diff_pair 空字符串被吞成未检出绿→
  显式字段形态非法问题；等长类负压轨（-12V）漏检→
  电压证据、voltage_v 畸形（字符串/NaN/bool）灰灯；
  ULN COM 与线圈电源轨实证不同网（COM 接 VCC、线圈
  12V）曾绿→黄灯；垃圾 components/nets 条目被丢弃后
  「未检出」全绿→降灰、_parts_known 须全部元件可识别；
  cost_breakdown 畸形 findings 假免费→计 unknown；
  解析器 1e999 溢出 inf（ticket 永久胜出）→严格 JSON
  拒绝非有限浮点
- 新增 tests/test_adversarial_v062.py（9 例），
  全套 466 测试通过；MCP 0.62.0

## v0.61（2026-12-30）

- dot 独立回归（Drive 2026-12-30 10:04）真实 X86 native
  字段落地：NET body 提取 netType/differentialName/
  isPositiveNet/equalLengthGroupName（类型不符/同网冲突
  记 net_body_fields_unknown 灰灯）；equalLengthGroupName
  非空合成等长类（X86 实测全 null 不合成）；
  RULE_SELECTOR/DIFFER_ENTAIL 防御深搜
  differPairLenTolerMax + context.unit（mil×0.0254 换算
  mm 并标注），关联名对不上不套用、单位非法计
  malformed（记录内部形态未逐字段定版，如实标注）
- 差分优先 differentialName+isPositiveNet 显式配对
  （117 组口径，命名 _P/_N 降兜底）；差分类成员按极性/
  词干配对禁止相邻误配；缺负端/同极性重复数据完整红、
  提取不完整灰；CAN 终端须一端 CANH 网一端 CANL 网，
  CANH/CANH 不判终端
- 合成 12 问题假绿/崩溃修复：ESP32 重复 GPIO9
  None/有网合并黄不崩、ULN OUT 无负载关联不绿（继电器
  覆盖须 OUT 连线圈网）、4017 缺 RESET 灰、EN 上拉
  VBUS/高轨黄、CC1/CC2 短同网不双绿、缺 CC2 字段灰、
  非命名供电网靠 netType/电压/引脚类型证据检出等长
  误入、I2C 上拉跨轨不并联等效、malformed 等长成员灰
- 新增 tests/test_dot_regression_v061.py（16 例），
  全套 457 测试通过；MCP 0.61.0

## v0.60（2026-12-30）

- dot 09:30 v0.55 独立回归（c6f4653）新增 P0/P1 修复：
  SMD 哨兵必须 plated is False 才认无孔，plated=None/2
  与 plated=true+null 孔一律 hole_classification_unknown
  灰灯、geometry_complete=false，不再字段未知假完整
- NPTH 声明/确认分列：npth_declared_holes（全部 plated=0
  声明）与 npth_holes（仅 geometry_valid 确认孔，可与
  CAM 对等）；stats 新增 npth_declared/npth_valid，
  无效孔不混确认计数
- CAM 语义：钻孔累计已知 span，span=null 不吞后续两种
  冲突 span；summarize_drill_files 新增
  coverage_complete（须传 expected_unique_holes）与
  geometry_complete；飞针同网脚坐标必查、整脚缺失计
  missing_pins，coverage/geometry 双门，未覆盖不假绿
- P1 哑黑/哑黑色别名恢复（CLI 已知颜色表 + MCP 枚举
  同口径）；新增 tests/test_dot_regression_v060.py
  （6 例），全套 441 测试通过；MCP 0.60.0

## v0.59（2026-12-30）

- 小红书队列 P1-7+P1-9 落地（并入 `--checks power`）：
  PWR-LDO-001 LDO 功耗/压差（关键词识别、弱候选灰；
  P=(Vin-Vout)×Iout 估算，电压声明/网络名推断封顶黄，
  Iout 声明或 loads/负载元件求和、无来源灰；超声明
  上限红、≥1W 通用提示黄建议换 DC-DC，dropout
  未核对只黄）、PWR-LDO-002 输入/输出电容存在性
  （缺失黄）、PWR-LDO-003 散热铜皮（POUR 未提取灰）；
  PWR-VOLT-001 器件耐压（voltage_rating 等属性 vs
  网络电压，红/余量黄/缺失灰，降额 1.25× 配置提示）、
  PWR-VOLT-002 反激环路静态查不了灰灯
- 新增 tests/test_ldo_voltage_v059.py（14 例），空 IR
  power 期望 4→9，benchmark 基线不变（无 LDO/耐压
  候选绿灯不适用），全套 435 测试通过；MCP 0.59.0

## v0.58（2026-12-30）

- 小红书队列 P0-6+P1-8 落地：ERC-DIFF-001 差分对
  （显式差分类/命名 _P/_N、+/- 配对；等长实测、
  显式超公差红/命名只黄、过孔不对称黄、参考平面
  不一致黄、数据缺失灰）、ERC-DIFF-002 CAN 终端
  120Ω（位置无法确认黄、未检出不假红）、I2C 上拉
  并联等效判定+拉错轨黄（顶层 pins 计入连接）、
  ERC-I2C-003 地址脚悬空黄；advanced 新增
  ADV-002-CAP 晶振负载电容对/对称/就近接地/CL
  反推估算（待核对）
- 新增 tests/test_diff_i2c_v058.py（14 例），空 IR
  ERC 期望 12→15，全套 421 测试通过；MCP 0.58.0

## v0.57（2026-12-30）

- 小红书队列 P0-1+P0-4 落地（并入 `--checks erc`）：
  ERC-ESP32-001 绑带脚候选被外设驱动/强拉/悬空黄灯
  （profile 未核对不假红）、ERC-ESP32-002 EN/BOOT
  （EN 无上拉黄/直连地红/有上拉绿、BOOT 悬空黄）、
  ERC-ESP32-003 Type-C CC 下拉（无 5.1k 红、阻值
  未知/提取不完整灰、偏离黄）、ERC-ESP32-004 3V3
  去耦存在性（缺失黄、查不到灰）、ERC-NETCLASS-001
  电源/地网误入等长类（命名+类型多路证据红、仅命名
  黄、网络类字段未提取灰待 dot 定版；字段为空绿）
- 新增 tests/test_esp32_powernet_v057.py（14 例），
  benchmark 基线补 net_classes 空字段，全套 407
  测试通过；MCP 0.57.0

## v0.56（2026-12-30）

- 小红书 16 条真实求助队列第一梯队落地（并入
  `--checks erc`，CLI/MCP 同口径）：ERC-RELAY-001
  继电器/线圈续流（关键词识别线圈器件、线圈两端
  网表判定续流二极管并联、极性可确认时判方向、
  方向不明黄灯、引脚不完整灰灯、K/RL 弱识别灰灯）、
  ERC-RELAY-002 ULN2003/2803 COM 脚（悬空/接地
  内部续流无效红灯、提取不完整黄灯、无 COM 脚
  灰灯、接电源网绿灯）、ERC-CTRL-001 控制脚悬空
  （4017 INH/RESET、计数/译码使能清零、SWD
  NRST/VDDA 悬空黄灯；器件 profile 未经数据手册
  核对，不假红）
- 新增 tests/test_relay_control_v056.py（13 个正/
  反/灰例），全套 393 个测试通过；MCP 0.56.0

## v0.55（2026-12-30）

- dot 03:00 P0 真机反例（9f15e80）+ 03:30 验收表
  （539476f）落地：layer12=MULTI 多层不等于 NPTH，
  PAD 镀孔/非镀孔改读下标 15 plated 位（空网镀孔
  不再误判 NPTH，6 PAD 预期 NPTH=1 而非 5）；图层
  名 12 改 MULTI(多层,dot实测)
- 旧数组 SLOT=[总长,槽宽] 定版（与 API 相反，CAM
  刀径=槽宽），槽几何有效性按总长≥槽宽>0；孔中心
  按铜中心+R(padAngle)·offset（下标 12/13/14）计算，
  槽 G85 端点输出 slot_endpoints_mm；SMD 无孔哨兵
  ROUND 0.03937mil 仅外层+非镀时认无孔
- plated 缺失/非法、非镀带网、未知孔型（方孔未实证）、
  尺寸/偏移无效一律 hole_classification_unknown 灰灯，
  stats.pad_hole_unknown + unknowns.pad_hole，
  geometry_complete 不再仅凭记录提取率假完整
- 新增 tests/test_dot_regression_v055.py（4 个，含
  S123 CAM 端点对照），全套 380 个测试通过；
  MCP 版本同步 0.55.0

## v0.54（2026-12-30）

- dot 02:30 CAM 钻孔/飞针证据（b52d297）落地：
  新增 cam_semantics.py 固化已实测导出语义——
  Drill_PTH_Through_Via 是 PTH_Through 的子集，
  独立孔按位置+孔径+种类兼容+跨度不冲突合并
  （真板 219+18 子集+6 NPTH=225，不是 243）；
  同 XY 不同孔径/镀孔非镀孔冲突/未知种类文件不
  粗暴去重，标 complete=false 灰灯
- 飞针 FlyingProbeTesting.json 每脚 2 行仅 PIN_NO
  不同，归并为唯一脚（402 行=201 脚）；空网脚
  NET_1..27 别名只在未声明+原生空网+坐标吻合
  三条件全成立时认定，用户真命名 NET_n 不误删，
  坐标不吻合按真实差异报；同脚多行字段冲突灰灯
- 本模块只是 CAM 辅助语义，不是通用 Gerber/
  Excellon 解析器，不改真实网表；新增
  tests/test_dot_regression_v054.py（7 个），
  全套 376 个测试通过；MCP 版本同步 0.54.0

## v0.53（2026-12-30）

- dot 02:00 native 封装实例焊盘几何证据（b190714）
  修复：ATTR Footprint/Device 值按 DOCHEAD.uuid
  定位 FOOTPRINT/DEVICE 段，局部 PAD 只在指定
  封装段内按 id 查并核对 body.num（裸 id 跨封装
  复用不去重，归约按 DOCHEAD 段隔离）；DEVICE
  META attributes.Footprint 不一致不提取
- 变换定版：底层先镜像 Y 再 CCW 旋转、pad 角=
  (angle-β) mod 360（真板 184/184 ≤0.1mil，不
  镜像仅 124/184）；顶层无镜像、pad 角=
  (angle+β) mod 360（旧板顶层 40/40 全 0°）。
  顶层非零角/底层任意角/specialPad/非 ROUND 孔/
  大 padOffset 标 geometry_unverified 灰灯；
  找不到封装段/局部 PAD、num 不一致、几何字段
  缺失计 native_pad_geometry_unresolved +
  unknowns，不猜坐标；封装母版 PAD 不进提取率
  PAD 分母，geometry_complete 仍 false
- 新增 tests/test_dot_regression_v053.py（6 个），
  全套 369 个测试通过；MCP 版本同步 0.53.0；
  native LINE/VIA/ARC 仍 0/n，COMPONENT 几何
  字段名待 dot 复跑确认

## v0.52（2026-12-30）

- dot 01:30 native keyed 记录证据（9cc46ee）修复：
  PAD_NET 四段/三段混格式真提取（body.padNet、
  位号 ATTR 关联），同键不同网迁移冲突不认定
  权威（net 置空+conflict），孤儿行/未声明 net
  计数灰灯，pins_complete 恒 false
- NET 网络名按 header id[1] 提取（数字开头/空/
  含+$），非 keyed 形态仍 0/n 进分母
- LAYER_PHYS material 不作铜层判据：层号 header
  id[1] + 正厚度计物理铜层候选，FR4/零厚度占位
  不计；native 逻辑启用与物理候选分开报告，
  layers 仍 null/灰
- 新增 tests/test_dot_regression_v052.py（5 个），
  全套 363 个测试通过；MCP 版本同步 0.52.0；
  native LINE/PAD/VIA/ARC 仍 0/n

## v0.51（2026-12-30）

- dot 独立试件定版（8ad8d42，嘉立创 EDA 4.1.140，
  非生产板）三项修复：ARC 数组真提取进 traces
  （kind=arc，net/层/起终坐标 mm/有符号角/线宽 mm/
  锁定，空 net 保留几何；退化/非铜层仍未提取灰灯，
  traces_complete 随 LINE+ARC 联动），trace 检查对
  弧段几何报灰不拿弦长当弧长
- VIA 保存 rule_name，跨度靠同文档 RULE blindVia
  按 name 关联 sta/endLayerId（1→15 盲、15→16 埋、
  空 ruleName 普通通孔）；缺规则/同名冲突/起止层
  禁用或无 LAYER 记录时 span unknown、
  geometry_complete=false + unknowns.via_span 灰项，
  不按下标 9/孔径猜（此前假完整）
- LAYER 旧数组启用状态定版（下标 4：3=启用、
  0=禁用、其它非零未确认不计），逻辑启用铜层
  [1,2,15,16] 单列；LAYER_PHYS 零厚度占位不定版
  物理叠层，physical_stack_confirmed=false，
  layers 仍 null/灰，不宣称物理 4 层
- 新增 tests/test_dot_regression_v051.py（7 个），
  全套 358 个测试通过；MCP 版本同步 0.51.0；
  native ARC/VIA 仍 0/n、真实四层物理栈与 CAM
  盲埋钻表待 dot 实据

## v0.50（2026-12-30）

- dot v0.49 复验（74dccfd）四项修复实测通过，新反例
  修复：MH 编号只证明用途声明不证明几何有效——
  ROUND 缺尺寸/负尺寸/两尺寸不一致、SLOT 尺寸参数
  未经真实 CAM 验证的孔标 geometry_valid=false +
  geometry_issue，用途回 unknown，不进 mounting_holes
- stats 新增 npth_invalid_geometry 计数，IR unknowns
  新增 npth_geometry 灰项；panel PNL-004 对
  geometry_valid=false 定位孔报灰不假绿
- 新增 tests/test_dot_regression_v050.py（4 个），
  全套 351 个测试通过；MCP 版本同步 0.50.0

## v0.49（2026-12-29）

- dot v0.47/v0.48 复验修复：真实 PCB ATTR 布局
  （下标 3=parent/7=key/8=value）同文档关联位号，
  PAD_NET pins 位号不再全 null，pins_complete 仍 false
- NPTH 单列 npth_holes，安装孔须编号 MH* 明确用途；
  普通 CUTOUT/槽型/带 net 矛盾行用途 unknown
- PAD_NET 去重键含局部 pad id，pins 带 pad_id
- ARC 未提取置 traces_complete=false，trace 报灰
  不报「无走线」假绿；unextracted_records 与
  extraction_by_type 同口径同步，native 不再显示 {}
- 新增 tests/test_dot_regression_v049.py（5 个），
  全套 347 个测试通过；MCP 版本同步 0.49.0

## v0.48（2026-12-29）

- dot v0.46 提取率复验修复：native 旧日志格式
  NET/LINE/PAD/VIA 未提取却漏计分母（官方 X86 虚高
  99.5%、合成对照 1/1 应为 1/5），现未提取目标类型
  按 0/n 计入分母，含 native ARC/PAD_NET 与 .epru ARC
- 分母口径说明补 PAD_NET（只计 PCB 文档）与记录计数
  口径声明（不等于字段完整性/DRC/ERC/免费资格）；
  CLI 摘要同步，MCP 版本同步 0.48.0
- 新增 tests/test_dot_regression_v048.py（3 个），
  全套 342 个测试通过；真实工程新口径提取率待 dot 复跑

## v0.47（2026-12-29）

- dot v0.45 实板复跑修复：数字开头电源网络名
  （5V/3V3/5V_CORE）不再被拒，纯数字仍不认网络名
- NPTH 机械孔 PAD（layer12/空 net/ROUND 孔型，MH1
  原文坐标 6mm、孔径 3.2mm）提取为 mounting_holes，
  空 net 合法不算未提取
- PAD_NET 定版提取 pins（元件 id/引脚号/网络名，
  位号映射、去重键含引脚号、pin_count 计数）；
  pins_complete 仍为 false，悬空引脚检查在完整性
  未确认时报灰灯不假绿
- 新增 tests/test_dot_regression_v047.py（4 个），
  全套 339 个测试通过；真实工程 NPTH/pins 提取与
  提取率待 dot 复跑回填

## v0.46（2026-12-29）

- 提取率统计：BoardIR stats 新增 extraction_rate
  （已提取/目标记录总数）+ extracted/total 计数 +
  extraction_by_type 按类型拆分 + 分母口径说明；
  分母只含 COMPONENT/NET/LINE/PAD/VIA/板框 POLY/
  LAYER/LAYER_PHYS 目标记录，辅助记录不进分母，
  分母 0 时 rate=None 不报 0%/100%
- CLI BoardIR 摘要新增提取率一行（无目标记录 ⚪
  待确认）；--json 新增 extraction 字段，JSON 板参
  输入为 null
- 新增 tests/test_extraction_rate_v046.py（5 个），
  全套 335 个测试通过；真实工程提取率待 dot 复跑

## v0.45（2026-12-29）

- dot v0.42 复跑 P0 修复：真实 .epro PAD/LINE/VIA/POLY
  数组布局定版提取（此前真实记录返回 None、POLY 只剩
  首点、板框提取不到），弧线命令不猜灰灯，VIA 层跨度
  未定版如实 None
- 捷配拼版语义：{enabled: false} 为显式单板；拼版/板材/
  已用张数/会员状态声明缺失、非法、冲突或已用张数
  非整数一律灰灯，不再缺失判绿
- 新增 tests/test_dot_regression_v045.py（6 个），旧捷配
  用例补齐声明字段；MCP 版本同步 0.45.0；全套 330 个
  测试通过，真实工程提取率待 dot 复跑

## v0.44（2026-12-29）

- 新增 examples/mcp.json：Cursor / Claude Code
  mcpServers 配置示例（command python3 + mcp_server.py
  绝对路径占位 + --allow-root 工程目录占位，可重复
  追加），README MCP 段加引用与白名单说明，新增
  v0.44 节、更新日志索引改 v0.2–v0.44
- 示例 JSON 已校验可解析，启动参数形状本地冒烟
  initialize 跑通；如实标注尚未在 Cursor / Claude
  Code 真机联调，真实客户端证据待补
- 纯示例+文档无代码变更，全套 324 个测试通过

## v0.43（2026-12-29）

- MCP stdio 真客户端冒烟实测跑通（initialize →
  tools/list → tools/call check_board 合成 BGA
  样本，isError=false、结论 🔴、退出码 0），
  方法与结果新增 docs/MCP_EVIDENCE.md；如实
  标注为 stdio 冒烟、非 Cursor 等第三方客户端
  联调，真实客户端/.epro 证据待补
- SERVER_INFO 版本 0.39.0 → 0.43.0，
  tests/test_mcp_coupon.py 版本号断言同步；
  README 新增 v0.43 节与文档索引条目，
  EVIDENCE.md MCP 节更新，全套 324 个测试通过

## v0.42（2026-12-29）

- dot 复跑剩余 5 项修复：SILK-003 已知红不被缺角度
  容差吞；MECH-002 缺内壳高度单项灰；禁用 LAYER
  模板 use:false 不计 used_codes、隐藏启用内层算；
  .epro 板框 POLY layer=11 提取 + DOCHEAD/DOCTYPE
  拆分归属（PAD/LINE/VIA 只归 PCB 文档、警告按文档）；
  捷配 DRC 红非废券文案 + 摘要平台名随所选券
- 坐标单位定版 1 单位=1 mil=0.0254mm（dot 实测，
  旧 0.1 mil 撤回；DRC pos 单位独立）
- 新增 tests/test_dot_regression_v042.py（8 个），
  全套 324 个测试通过

## v0.41（2026-12-29）

- 捷配券种官网核对回填（2026-12-29，
  https://jiepei.com/Activity/newfree.html）：240 档
  单双面/铝基 5 片≤¥240；400 档四层 3 片≤¥400
  企业；600 档六层 3 片≤¥600 企业；每月领 2、
  企业用 2/非企业用 1、当月有效、不支持拼版、
  禁用开源复刻/键盘/工艺品/洞洞板/无电气、
  板材不含铜基/高频/HDI/FPC/无卤。已核对项
  verified=True 带 source_url/verified_date
- 判定同步：400/600 层数不符红、超片数黄、拼版红、
  排除板材红、本月已用达上限红；--coupons 目录
  v0.41 显示捷配来源链接
- 新增 tests/test_coupons_jiepei_verified.py（8 个），
  旧测试预期随核对更新，全套 316 个测试通过

## v0.40（2026-12-29）

- README 首屏重构：真实事故开场（0.4mm BGA 废券/
  沉金工艺费）+ 一句话定位 + 一分钟上手命令 +
  灯色速读，原有内容下移保留，话题保留
- 新增 EVIDENCE.md 证据链索引（官网核对/dot 真机/
  假绿修复/MCP/Benchmark 状态如实标注）
- 纯文档无代码变更，全套 308 个测试通过

## v0.39（2026-12-29）

- dot 真机回归 P0 假绿修复（证据分支
  dot/realboard-panel-evidence-20261229）：模板层
  use:false 不计层数、BOTTOM=2 计入；.epro 无后缀
  成员内容嗅探；PNL-002 分板方式缺失/非法/none 灰；
  SILK/ADV/MECH 条目不全灰、红灯不被吞、晶振
  cap-only 不崩；捷配券隔离嘉立创红线；捷配缺
  quantity/board_category/expiry 或负值灰；键盘红
  不被非法日期覆盖；临期非加钱项；MCP checks 接受
  panel/silkscreen/advanced/mech
- 新增 tests/test_dot_regression_v039.py（10 个），
  全套 308 个测试通过

## v0.38（2026-12-29）

- 嘉立创券种官网核对回填（2026-12-29，
  https://jlc.com/coupons 等）：OSP 1-6 层/尺寸
  ≤10x10cm/免费 5 片/样板限量 2 层 ≤20 片、
  4-6 层 ≤10 片；沉金 2-4 层及 6 层、工艺费
  2 层 ¥30/4 层 ¥40/6 层 ¥50 不抵券；通用券
  上月消费 ≥¥20、满 ¥20/¥50 档、每月 2 张
  单次 1 张、不含运费、有效期 30 天；元器件
  ¥15 满 ¥16 等；SMT 盲盒；3D 打印 X 树脂
  月 1 张 ≤100x100x50mm。已核对项 verified=True
  带 source_url/verified_date
- 彩色丝印券、CNC 券官网查不到现行，如实标注
  verified=False；捷配/活动券仍记录口径
- 判定同步：沉金 6 层黄灯工艺费 ¥50、超尺寸
  红/超 5 片黄/超样板限量红、3D 尺寸超限红；
  --coupons 目录显示核对状态与来源链接
- 新增 tests/test_coupons_verified.py（7 个），
  全套 298 个测试通过

## v0.37（2026-12-29）

- docs/FAQ.md 新增「全券种问答」节（嘉立创 9 种
  + 捷配 3 档一表、--coupons/--coupon/到期用法、
  判定读法、叠加未核对不假设、条件待官网核对）
- 新增 docs/MAINTENANCE.md 长期维护计划
  （维护优先级/月季年节奏/规则保鲜降级回填/
  零依赖与安全边界/降级归档/比赛后自用节奏）；
  README 文档索引同步
- 无代码变更，全套 291 个测试通过

## v0.36（2026-12-29）

- 新增 CONTRIBUTING.md 贡献指南（贡献类型/
  灰灯纪律/阈值价格核对/提交前自查/Issue 与
  PR 约定/AI 参与披露，许可证以根目录实际
  文件为准）
- 新增 docs/GLOSSARY.md 术语表（灯色退出码/
  券与费用/工艺/ERC·DRC·DFM/工程格式/接入，
  未核对项如实标注）；README 文档索引同步
- 无代码变更，全套 291 个测试通过

## v0.35（2026-12-29）

- 新增 docs/TUTORIAL.md 新手教程（六步：准备/
  验收案例/查自己的板子/按券判定/不能白嫖清单/
  改版复检，真实命令实测预期，样本标注合成）
- 新增 docs/ERROR_RECOVERY.md 错误恢复（退出码
  2/3/1 与 MCP 报错症状—原因—恢复对照）；
  README 文档索引同步
- 无代码变更，全套 291 个测试通过

## v0.34（2026-12-29）

- 新增 docs/USER_INTERVIEW.md 用户访谈提纲
  （分层/筛选题/核心问题/试用任务/隐私授权，
  访谈线索不作规则事实）
- 新增 docs/PLUGIN_ECOSYSTEM.md 插件生态设想
  （规则/检查插件接口草案/沙箱安全/贡献流程，
  标注规划未实现）；README 文档索引同步
- 无代码变更，全套 291 个测试通过

## v0.33（2026-12-29）

- 新增 docs/PRODUCTION.md 量产与小批量（口径
  过渡/BOM 锁定/替代料/核价模板，价格不估算）
- 新增 docs/COMPLIANCE.md 认证与合规提示
  （触发清单/设计预留/自查模板，不下结论）
- 新增 docs/RETROSPECTIVE_2026.md 年度复盘
  （v0.2–v0.32、89 commit、291 测试、dot
  证据、未完成项）；README 文档索引同步
- 无代码变更，全套 291 个测试通过

## v0.32（2026-12-29）

- 新增 mech.py 外壳配合/高度开孔/烧录接口检查
  （--checks mech，JSON enclosure/programming，
  缺失灰灯 strict 只报实测，verified 阈值才判定）
- 新增 9 个测试，全套 291 个通过（原 282 无一改动）

## v0.31（2026-12-29）

- 新增 docs/FINAL_CHECKLIST.md 下单前最终清单
  （券/参数/电路/费用/灰灯认领/下单后记录）
- 新增 docs/COUPON_CALENDAR.md 月度领券日历
  （嘉立创+捷配每月节奏、临期处理、记录模板，
  日期以券包实际显示为准）
- FAQ 新增捷配券节（三档判定/禁用类目/企业
  权益/临期）；README 文档索引同步
- 无代码变更，全套 282 个测试通过

## v0.30（2026-12-29）

- coupons.py 新增捷配三档券种（240 档 1-2 层/铝基 5 片
  上限 ¥240、400 档上限 ¥400 企业权益待核对、600 档
  6 层上限 ¥600 企业专享），--coupon jiepei240 等判定，
  禁用类目（开源/复刻/键盘/工艺品/洞洞板/无电气连接）
  命中红灯提示撤券风险；已知条件标 2026-12-28 账号
  记录来源、待官网核对
- 券到期判定：expiry_date 字段 + CLI --coupon-expiry，
  过期红灯、7 天内临期黄灯、非法日期灰灯，全券种生效
- 全套 282 个测试通过（原 271 无一改动）

## v0.29（2026-12-29）

- MCP check_board 新增 coupon 券种参数，与 CLI --coupon
  同口径：id/中文名/别名解析、不认识的券种 isError、
  COUPON-* finding 并入报告与费用清单，cost_breakdown
  与结果顶层带 coupon_type，未传不匹配
- 新增 docs/AGENT_GUIDE.md AI 智能体接入指南（MCP/CLI
  接入、提示词模板、退出码口径、禁止编造价格）
- 全套 271 个测试通过（原 263 无一改动）

## v0.28（2026-12-29）

- 新增 coupons.py 嘉立创券种目录与匹配（OSP 1-6 层/
  沉金 2-4 层不抵工艺费/通用券上月消费门槛/彩色丝印/
  元器件 LCSC/SMT/3D 打印/CNC/桌面有灵活动券），
  CLI --coupons 列目录、--coupon 按券判定适用/不适用/
  待确认，cost_breakdown 带 coupon_type；已知条件标
  来源日期、未知标待官网核对不编造，缺数据灰灯
- 全套 263 个测试通过（原 252 无一改动）

## v0.27（2026-12-29）

- 新增 docs/COMMUNITY_PLAN.md 社区运营月计划、
  docs/INTEGRITY_CHECKS.md 电源/信号完整性检查
  设计（待实现标注）
- README 索引与版本节同步；无代码变更，
  全套 252 个测试通过

## v0.26（2026-12-29）

- 新增 advanced.py 差分对/晶振/热管理/ESD/测试点检查
  （ADV-001~005），CLI --checks advanced；JSON 字段
  diff_pairs/crystal/thermal/esd/test_points，缺失灰灯、
  阈值未核对 strict 灰灯只报实测，verified 阈值才判定
- 全套 252 个测试通过（原 241 无一改动）

## v0.25（2026-12-29）

- 新增 silkscreen.py 丝印/阻焊开窗/极性朝向检查
  （SILK-001~003），CLI --checks silkscreen；JSON 字段
  silkscreen/solder_mask_openings/polarity，缺失灰灯、
  阈值未核对 strict 灰灯只报实测，verified 阈值才判定
- 全套 241 个测试通过（原 232 无一改动）

## v0.24（2026-12-29）

- 新增 docs/COMMENT_REPLIES.md 评论回复话术、
  docs/RELEASE_PROCESS.md 版本发布流程
- FAQ 新增「X 反馈预答」节；README 索引与版本节同步
- 无代码变更；全套 232 个测试通过

## v0.23（2026-12-29）

- 新增 panel.py 拼板/邮票孔/板边/定位孔检查
  （PNL-001~004），CLI --checks panel；JSON 字段
  panelization/mounting_holes，缺失灰灯、阈值未核对
  strict 灰灯只报实测，verified 阈值才判定
- 全套 232 个测试通过（原 223 无一改动）

## v0.22（2026-12-29）

- cost_breakdown 每项新增 fix_detail 参数级改板建议
  （target_param/suggested/side_effects/recheck_command），
  CLI 同步显示；未知规则如实回退，不保证改完必免费
- 新增 docs/PRICE_CHECK_SOP.md 计价器核价 SOP、
  docs/M1_CHECKLIST.md 里程碑检查表
- 全套 223 个测试通过

## v0.21（2026-12-29）

- 新增 `tools/build_zipapp.py` 离线打包：`dist/couponguard.pyz`
  内嵌模块 + `rules.toml` + demo 四色灯样本，`--demo` 冒烟
  断言退出码/灯色，构建可复现；`load_rules` 支持归档内嵌
  规则，显式坏 `--rules` 不偷换
- 新增 `docs/DEMO_FALLBACK.md` 评审现场预案；FAQ 补演示包/
  隐私条目
- 全套 220 个测试通过（原 217 中 1 条 zipfile
  白名单断言随内嵌规则更新）

## v0.20（2026-12-29）

- 新增 `cost_breakdown.py`「不能白嫖的部分」：纯白嫖判定
  `free_possible`（True/False/None）+ `non_free_items`
  （废券级/加钱项逐项价格与 AI 判断提示）+
  `unknown_items` + `summary_for_ai`；价格未官方核对
  保持 unknown 不编造，加多少钱去嘉立创官网计价器核
- CLI 报告/HTML 新增该节，`--json` 改对象
  `{findings, cost_breakdown}`，MCP `check_board` 同步字段
- 项目两部分定版：纯白嫖判定（费用）+ 电路通
  （ERC/电源/官方 DRC 聚合），互不洗白
- 全套 217 个测试通过（原 208 无一改动）

## v0.19（2026-12-29）

- 新增 `PRIVACY.md`（本地处理不上传无遥测，逐项对照
  代码核实，未实现标规划）、`docs/APPROVAL_FOLLOWUP.md`
  （立项审核跟进）、`docs/CROSS_PROMO.md`（与副屏联动）
- 无代码变更；全套 208 个测试通过

## v0.18（2026-12-29）

- 新增 `demo/` 演示数据包：绿/黄/红/灰四合成样本 +
  `manifest.json`（来源/sha256/预期灯色退出码 0/0/1/3）+
  `run_demo.py` 一键复现断言并生成报告
- 安全二轮复审（`docs/SECURITY_REVIEW.md`）：4 项必修
  实测复现后修复——终端转义/换行伪造、孤代理崩溃、
  FIFO 阻塞、TOML 无上限；一轮防护复核成立
- 全套 208 个测试通过（原 197 无一改动）

## v0.17（2026-12-29）

- Issue 四模板 + `README.en.md` 英文摘要 + 性能回归
  测试 2 个；无检查逻辑变更；全套 197 个测试通过

## v0.16（2026-12-29）

- 新增 GitHub Actions CI（`.github/workflows/test.yml`）：
  push/PR 触发，Python 3.11/3.12 矩阵，零第三方依赖，
  标准库 unittest 跑全套 + 三验收案例退出码断言（0/1/1），
  并断言收集测试数 ≥195 防 0 测试假绿
- 新增 `tests/test_unittest_adapter.py`：`load_tests` 协议把
  裸 `test_` 函数包装给 unittest，`tmp_path` 注入临时目录；
  此前 `unittest discover` 只收集 TestCase 会跑 0 个
- 新增 `docs/WORDING.md`（对外文案规范）与
  `docs/BASEBOARD_TEST_PLAN.md`（副屏底板真实工程实测预案）
- 无检查逻辑变更；全套 195 个测试通过

## v0.15（2026-12-29）

- MCP `check_board` 接下单参数（顶层四字段或 `order_params`
  对象，枚举校验、冲突/非法走 isError、溯源进结果）与
  盘中孔几何判定，与 CLI v0.13 同口径
- 新增 `docs/ROADMAP.md`、`docs/PROJECT_PAGE.md`；FAQ 补
  下单参数/盘中孔与 MCP 说明
- 全套 195 个测试通过（原 183 无一改动）

## v0.14（2026-12-29）

- 新增 `docs/RULE_VERIFICATION_HANDBOOK.md`（规则官网核对
  手册）、`docs/REAL_BENCHMARK.md`（真实样本接入规范，
  真实指标空表待填）、`docs/VIDEO_ASSETS.md`（视频素材清单）
- 无代码变更；全套 183 个测试通过

## v0.13（2026-12-29）

- 下单参数输入（`order_params.py`）：CLI 参数/`--order-config`
  TOML，优先级与溯源明确，缺失 ⚪ `ORDER-PARAMS` 灰灯
  不静默默认，非法配置退出码 2
- 盘中孔几何判定（`via_in_pad.py`）：pads/vias 圆心距判定
  完全落入 🔴/部分重叠 🟡/填孔未知 ⚪，空间网格配对
- 全套 183 个测试通过（原 166 无一改动）

## v0.12（2026-12-29）

- 新增 `docs/FAQ.md`、`docs/THRESHOLD_TRACEABILITY.md`、
  `docs/SUBMISSION_COUNTDOWN.md`；未核对数字标【待核对】
- 无代码变更；全套 166 个测试通过

## v0.11（2026-12-29）

- 按 dot 真机证据（嘉立创 EDA 专业版 V4.1.140）修复：
  官方 DRC 嵌套分类树递归归一化（2 分类 4 叶子得 4 条）、
  `.epru` 数组记录解析、`.epro` ZIP 安全只读（拒穿越/限大小/
  不落盘）、完整性标记驱动灰灯
- 坐标单位矛盾如实标注（0.1 mil 表述与板框反推差 10 倍，
  按板框范围换算，待复跑确认）
- 全套 166 个测试通过；完整真实工程仍待 dot 复跑

## v0.10（2026-12-29）

- 合成变异 benchmark（`benchmark/`，18 算子、SEED 确定性、
  Wilson 95% CI、严格口径 GRAY 不算检出）；合成实测
  Recall 0.944，不宣称真实检出率，真实表空表待填
- README 新增「安全与局限」节
- 全套 151 个测试通过

## v0.9（2026-12-29）

- 对抗审查 24 条逐项核实硬化：假绿灯传播链修复（空元件/
  非法层数色值/NaN 间距/规则错类型/解析警告进 findings 等），
  推演不成立项写证明性测试
- 退出码新增 `3`（无红有灰，CI 不得放行）；MCP 路径白名单；
  DRC 去重保留更严重者
- 全套 135 个测试通过

## v0.8（2026-12-29）

- 走线质量检查（`trace.py`：锐角/stub/缩颈）与官方 DRC
  聚合桥骨架（`drc_bridge.py`：探测/归一化/中文归因/去重；
  命令接口未实机确认前灰灯，不编造命令名）
- 全套 98 个测试通过

## v0.7（2026-12-29）

- DFM 几何检查（`dfm.py`：盘中孔孔边距/环宽/阻焊桥/MARK），
  阈值未官方核对 strict 灰灯只报实测值
- 新增 `docs/COMPETITOR_DIFF.md`、`docs/VIDEO_SCRIPT.md`
- 全套 79 个测试通过

## v0.6（2026-12-29）

- 单文件离线 HTML 报告（`--html`）、纯标准库 MCP Server
  （check_board/explain_rule/list_rules）、SMT 三态准入与
  费用账单（`--bill`，未知价不冒充 0，价格占位待核对）
- 全套 66 个测试通过

## v0.5（2026-12-29）

- ERC（I2C 地址冲突/上拉/电源短路/悬空引脚）与电源静态
  校核（IPC-2221 线宽/压降/去耦/BQ25640 外围），
  `--checks erc,power`，缺字段灰灯
- 全套 48 个测试通过

## v0.4（2026-12-29）

- 规则引擎 TOML 化（`rules.toml` 7 条规则外置、冲突消解、
  损坏降级灰灯退出码 2、浮点边界容差）
- 全套 23 个测试通过

## v0.3（2026-12-29）

- `.eprj3` 离线解析器原型 + BoardIR（合成 fixture 验证），
  CLI 自动识别输入，`--dump-ir`
- 全套 12 个测试通过

## v0.2（2026-12-29）

- 首个公开版本：板子参数 JSON 检查（板框/黑板层数/沉金费/
  BGA 球距/引脚间距/盘中孔/微型封装），红黄绿灰报告，
  rule_id + 券影响分级，沉金费不写死金额，`--mode pcb_only`、
  `--json`，脏数据降级灰灯
- 3 个验收案例（正常板全绿、0.4mm BGA 红、超尺寸黑板红+黄）
