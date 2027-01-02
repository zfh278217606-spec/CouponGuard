#!/usr/bin/env python3
"""CouponGuard — 免费打样工艺风险检查器

读取一块板子的工艺参数（JSON），按嘉立创免费打样券与经济型 SMT 的
已知限制逐项检查，输出红/黄/绿/灰分级的中文风险报告。

v0.2：规则带 rule_id 与券影响分级（废券/加钱/待确认），支持
--mode pcb_only（只查 PCB，不报 SMT 红线），脏数据降级为灰灯
待确认而不是假绿灯。
v0.3：离线解析 .eprj3 工程目录 / .epcb2 / .esch2（见 eprj3_parser.py），
提取 BoardIR 后跑同一套规则；提取不到的字段报灰灯。解析器目前只有
合成 fixture 验证，真实工程验证待完成。
v0.4：规则引擎 TOML 化。阈值/文案/券影响外置到 rules.toml（标准库
tomllib 解析，零第三方依赖），--rules 可指定规则文件。规则文件
缺失/损坏/字段不全时整体降级灰灯并明确报错，不崩溃、不假绿。
同 rule_id 多条规则冲突时按 priority 高优先、effective_from 新优先、
voucher_void > surcharge > unknown > none 消解；未决冲突该规则
降灰灯待确认。
v0.5：可选 ERC（erc.py）与电源静态校核（power.py），--checks erc,power
启用，默认不启用以保持 v0.4 行为；BoardIR 暂无 nets/pins 时 ERC
报灰灯说明待真实工程字段，不假绿。
v0.6：--html 输出单文件离线 HTML 报告（html_report.py），--bill 附
SMT 三态准入与费用账单（billing.py，价格未知待确认不编造）；
另有 mcp_server.py 供 AI Agent 经 MCP 调用。默认行为不变。
v0.7：可选 DFM 几何检查（dfm.py，--checks dfm）：盘中孔孔边距/
环宽/阻焊桥/MARK 点。阈值未经官方核对时 strict 灰灯只报实测值，
JSON 输入可带 dfm_thresholds（verified 阈值）才判定红黄绿。
v0.8：可选走线质量检查（trace.py，--checks trace：锐角/stub/
缩颈）与官方 DRC 聚合桥骨架（drc_bridge.py，--official-drc）：
探测 lceda-pro、归一化官方结果并中文归因、与自有结果去重
（官方优先）；DRC 命令接口未实机确认前如实灰灯，--official-
drc-json 可喂官方结果 JSON 做归一化演示。默认行为不变。
v0.9：硬化。空元件/未检元件/非法层数颜色表面处理一律灰灯，
规则文件错类型/过期整体灰灯退出码 2，空报告不得全绿；
退出码：0 全绿或仅黄灯，1 有红灯，2 输入/规则错误，
3 无红灯但有灰灯待确认（CI 不得把灰灯当通过）。
v0.11：按 dot 真机证据（嘉立创 EDA 专业版 V4.1.140）修复：
官方 DRC 嵌套分类树递归归一化；解析 .epru 数组记录与
.epro ZIP 工程包（安全只读），提取元件/网络/走线/焊盘/过孔/
板框/铜层候选，字段布局不确定处灰灯不编造。
v0.13：下单参数显式输入（order_params.py：--solder-mask/
--surface-finish/--layers/--board-thickness 与 --order-config
TOML，优先级 CLI>配置>输入文件，工程铜层计数仅供核对，缺失灰灯退出码 3
不猜默认值，溯源进报告，层数冲突黄/灰）+ 盘中孔几何判定
（via_in_pad.py：pads/vias 圆心距判定完全落入/部分重叠，
空间网格避 O(n²)，填孔未知灰灯，数据不全灰灯不假绿）。
v0.20：不能白嫖的部分结构化（cost_breakdown.py）：报告新增
「不能白嫖的部分」节，--json 改为 {findings, cost_breakdown}
对象，MCP check_board 同步带 cost_breakdown——free_possible
（True/False/None）+ non_free_items（废券级/加钱项逐项价格
与 AI 判断提示）+ unknown_items + summary_for_ai。价格未
官方核对保持 unknown 不编造金额，加多少钱由 AI/用户拿清单
去嘉立创官网计价器核。项目两部分：纯白嫖判定（费用）+
电路通（ERC/电源/官方 DRC 聚合），互不洗白。
v0.21：zipapp 离线打包（tools/build_zipapp.py 生成
dist/couponguard.pyz，内嵌模块+rules.toml+demo 样本，
--demo 四色灯冒烟）；load_rules 默认路径在归档内时读
内嵌规则，显式坏 --rules 不偷换。
v0.25：可选丝印/阻焊开窗/极性朝向检查（silkscreen.py，
--checks silkscreen）：JSON 字段 silkscreen/
solder_mask_openings/polarity，缺失灰灯，阈值未核对
strict 灰灯只报实测，verified 阈值才判定。
v0.26：可选高速/可靠性检查（advanced.py，
--checks advanced）：差分对/晶振/热管理/ESD/测试点，
JSON 字段 diff_pairs/crystal/thermal/esd/test_points，
缺失灰灯，阈值未核对 strict 灰灯只报实测。
v0.32：可选外壳配合/烧录接口检查（mech.py，
--checks mech）：JSON 字段 enclosure/programming，
缺失灰灯，阈值未核对 strict 灰灯只报实测。
v0.63：一键上手。--version 输出工具版本+规则版本；
install.sh / install.ps1 从 GitHub raw 下载单文件
couponguard.pyz 到用户目录（无管理员权限，sha256
校验文件可得时校验，--demo 自检通过才替换旧版）。
v0.64：官方 CLI 只读桥接骨架（cli_bridge.py，
--official-cli）：探测 lceda-pro（环境变量/PATH/
常见安装路径候选，后者 UNVERIFIED 待实机核对）并
跑 --version（带超时）；命令模板除版本探测外全部
UNVERIFIED 占位不执行，探测成功也只报灰灯记录
版本，官方 DRC 未运行绝不假绿，未联调如实标注。
v0.73：封装几何间距防御提取（package_pitch.py）：从
FOOTPRINT 焊盘坐标算最小中心距候选，仅显式完整几何 +
明确坐标单位时给出，单位/完整性不明恒 unknown 灰灯；
候选只作旁证永不喂 SMT 判定，与声明 pitch 冲突报
黄灯不取较小者冒充，待 dot 真机定版。
v0.74：对抗硬化第五轮。标识 NFKC 规范形查重（01/全角
焊盘号与位号碰撞灰灯）、全角封装/券种/检查组归一、
SMT 券独立自查（pcb_only 模式不再洗白 SMT 红线）。
v0.77：板框尺寸几何候选防御（board_outline.py）：从
板框多边形点列算包围盒宽高候选，仅显式完整几何 +
明确坐标单位时给出，弧线/自交/畸形/单位不明恒
unknown 灰灯；候选只作旁证永不喂券判定，与声明
宽高冲突报黄灯不取较小者冒充，待 dot 真机定版。
v0.79：铜层计数几何候选防御（layer_count.py）：从
LAYER/LAYER_PHYS 记录算铜层数候选，仅显式完整层叠 +
启用状态明确时给数，模板/禁用/零厚度占位/冲突恒
unknown 灰灯；候选只作旁证永不喂券判定，与声明
layers 冲突报黄灯不取较小者冒充，待 dot 真机定版。
v0.80：对抗硬化第八轮。铜层候选荒谬厚度/否定材料/
矛盾语义键/Inner0 灰灯；券到期日外部声明不覆盖板内
已过期日洗绿；MCP 假值组合参数不静默忽略。
v0.81：阻焊颜色候选防御（solder_mask.py）：从层记录/
属性防御提取阻焊颜色候选，哑黑/黑等别名归一不合并，
仅显式完整来源 + 明确阻焊证据 + 多来源一致时给出，
冲突/不明恒 unknown 灰灯；候选只作旁证永不喂券判定，
与声明 solder_mask 冲突报黄灯，待 dot 真机定版。
v0.82：对抗硬化第九轮。阻焊候选否定式层名/通用色
冲突/key 别名矛盾/矛盾语义键/伪造候选崩溃/字段
总预算灰灯；组合检查组+券畸形入口不静默忽略。
v0.83：表面处理候选防御（surface_finish.py）：从属性/
层记录防御提取表面处理候选，沉金/ENIG/化金、OSP/
抗氧化等别名归一，有铅/无铅/泛称喷锡不合并，仅
显式完整来源 + 明确表面处理证据 + 多来源一致时
给出，冲突/否定/不明恒 unknown 灰灯；候选只作旁证
永不喂券判定，与声明 surface_finish 冲突报黄灯，
待 dot 真机定版。README 全套测试数自查修正。
v0.84：对抗硬化第十轮。表面处理候选否定式身份变体/
矛盾语义键变体/丝印身份带明确键冒充/explicit+value
冲突被藏灰灯；组合检查组+券与性能设界回归断言。
v0.85：板厚候选防御（board_thickness.py）：从层叠/
属性防御提取板厚候选，mm/mil 单位归一、层叠逐层
求和，仅显式完整来源 + 明确板厚证据 + 多来源一致
时给数值，冲突/荒谬/不明恒 unknown 灰灯；候选只作
旁证永不喂券判定，与声明 board_thickness_mm 冲突
报黄灯，待 dot 真机定版。
v0.86：对抗硬化第十一轮。板厚候选待定/未知类否定身份/
矛盾语义键变体/否定记录并存被藏/层叠已删除模板层求和
灰灯；嵌套层叠字段计入总预算，组合检查组+券回归断言。
v0.87：下单数量候选防御（quantity.py）：从属性/订单
记录防御提取下单数量候选，正整数片数归一，仅显式完整
来源 + 明确下单数量证据 + 多来源一致时给数值，冲突/
荒谬/不明恒 unknown 灰灯；候选只作旁证永不喂券判定，
与声明 quantity 冲突报黄灯，待 dot 真机定版。
v0.88：对抗硬化第十二轮。下单数量身份状态/领域矛盾、
quantity/pieces 与金额/已用别名冲突藏假绿灰灯；
ATTR 超长数组计入预算，组合检查组+券回归断言。
v0.89：拼板候选防御（panelization.py）：从属性/订单
记录防御提取拼板候选（是否拼板/行列/款数），仅显式
完整来源 + 明确拼板证据 + 多来源一致时给状态，冲突/
荒谬/不明恒 unknown 灰灯；候选只作旁证永不喂券判定，
与声明 panelization 冲突报黄灯，待 dot 真机定版。
v0.90：对抗硬化第十三轮。拼板候选嵌套字段计入总预算，
防嵌套 dict/list 绕过（万级×千键曾逐键扫描十余秒）；
组合检查回归断言。
v0.91：MCP 服务端 Windows 非 UTF-8 控制台输出崩溃修复
（真客户端联调发现）：cp936 下含 emoji 报告写 stdout 抛
UnicodeEncodeError 崩服务端、客户端 3 分钟超时；现直接写
UTF-8 字节并在启动时统一切 stdio 为 UTF-8。
v0.92：对抗硬化第十四轮。阻焊/表面处理/板厚候选的
list/tuple 记录计入字段总预算，超长 ATTR 数组直接判畸形
（曾整数组复制：万级×百万元素各约 30 秒仍给候选）。
v0.93：对抗硬化第十五轮。五候选模块文本字符总量计入
预算（_MAX_TOTAL_TEXT）：万级×万字符值曾跑 5.8–18.7 秒，
现快速灰灯；正常万级小 ATTR 记录候选不变。
v0.94：MCP 协议规范逐项核对（2025-06-18）：无 id 通知不再
回 id:null 响应；非法请求 id（null/bool/小数/容器）回
-32600；核对记录见 docs/MCP_PROTOCOL_CHECK.md。
v0.95：板厚统一校验 + 免费打样板厚范围：输入文件字段与
CLI/TOML/MCP 同口径（合理界 0.05–10.0mm），非法值
ORDER-PARAMS 灰灯不再假绿（CG023 残留）；新增官网核对规则
PCB-THICK-FREE：免费打样板厚 0.8–1.6mm、4/6 层仅 1.6mm。
v0.96：阻焊颜色规则按官网核对重写（PCB-BLK-2L）：双面板
支持杂色；单、四、六层板仅支持绿油——4/6 层红/蓝/白/紫等
与单层非绿曾假绿，现红（废券级）；2 层任意已知色绿；
绿油 1–6 层绿；层数 3/5 或 >6 灰。
v0.97：免费打样适用范围补齐（官网核对）：新增 BRD-SIZE-MIN
（长或宽 <1cm 不在免费范围，红）与 PCB-LAYERS-6（1–6 层
FR-4，>6 层红）；BRD-SIZE-100 同步回填 verified。
v0.98：券种匹配（coupons.py）补「单片出货（不拼板）」与
「长或宽 ≥1cm」官网核对：声明拼板（panelization True/
"2x3"/带行列 dict）废券级红、声明非法/多处冲突灰、未声明
不要求；长或宽 <10mm 废券级红；券种目录 known_conditions
同步。
v0.99：阻抗不支持（官网核对）：新规则 PCB-IMPEDANCE（JSON/MCP
声明 impedance：true 红、false 绿、非法灰、未声明不报）；
券种匹配同步；parse_impedance 共用。
v1.00：沉金面积 ≤20% 与单面板沉金不支持（官网核对）：新规则
PCB-ENIG-AREA（声明 enig_area_ratio：≤20% 绿、>20% 红、
非法灰；单面板沉金红；非沉金/未声明不报）；沉金券匹配同步。
v1.01：经济型 SMT 三条规则官网核对（jlc.com/portal/t6i4025）：
SMT-BGA-04 阈值 ≤0.4 改 <0.5（恰 0.5 支持，0.45 曾假绿）；
SMT-PIN-04（<0.4）与 SMT-PKG-MICRO（<0402）回填 verified；
券种 smt 自查阈值改为从 rules.toml 现读同源。
v1.02：盘中孔按层数分档（官网通知 2026-12-16 / 2026-12-22）：
6 层及以上盘中孔为出厂标配且免费（绿）、双面/四层属收费服务项
且 2026-12-22 起暂停接单（红废券级）、单层与 3/5 层/缺失灰；
声明路径、几何判定与 osp/enig 券匹配同步；旧版逢盘中孔一律红，
6 层板免费券（沉金+盘中孔标配）会假红。
v1.44：dot 18:31/18:32 P1 修复——motor method 仅示波器、
官方 DRC 严格唯一键/非有限/顶层对象或数组、epru2 板框闭合/
弧极值与 layer7 不再当板框、单独 epru2 直读；SimpleFOC 转灰。
v1.99.95 板框点列含多余坐标或未核实的附加字段时，尺寸返回灰灯。
v1.45.4 矩形板框 R 参数异常或斜转圆角极值未核实时，尺寸返回灰灯。
v1.45.3 电机复位禁能检查遇到矛盾的测量声明时不再回退到静态绿灯。
v1.45.2 统一离线官方 DRC 数值校验，接受有限小数，拒绝指数溢出。
v1.45.1 修复嵌入库中错误类型或重复 UUID 仍可生成实例焊盘坐标的问题。
v1.45：dot 18:38 遗留——motor 实际复位时长必填/字段白名单/
measured false 拒；DRC 顶层 coordinate_unit+unit 两容器冲突；
epru2 多 PCB 未选板灰/畸形列表拒/包内 UUID epru2 嗅探。
v1.47：dot 22:33 Q70——同实例不同活跃 ATTR ID Footprint/Device
冲突阻断（同 ID 高 ticket 更新保留）、递归严格重复 JSON 键灰标、
旧 array DOCHEAD uuid 跨格式冲突索引、混合工程 native 网表保留与
geometry_complete=false。
v1.48：dot 23:34 旧 4 拓扑——往返重边/共线闭环/自交蝴蝶结/
重复顶点与 4 度接触均保守灰灯；合法闭合轮廓保留原包围盒。
v1.49：dot 00:01 P1——BRD-SIZE 规则只读权威 width_mm/height_mm，
外部 width_mm_exact 不能洗绿；解析器内部精确值以 width_mm 透传；
声明覆盖报 ORDER-GEOMETRY 黄灯并按声明真实红；临界文案保精度。
v1.50：dot 00:04——板框坏行按解码类型/去转义原文归属，META 标题
POLY 不误杀；legacy/旧 array 板框坏行与 ARC 阻断；BRD-SIZE 与券
评估共享权威 width_mm/height_mm。
v1.51：dot 00:43——BRD-SIZE 去 EPS 严格临界、严格数值类型、
临界文案 12 位小数；引用 FOOTPRINT/DEVICE 段严格 JSON 错误传播
阻断焊盘绑定。
v1.52：dot 00:43 Q72——R 矩形纳入统一拓扑（R+R/R+L 重复、
R 与 POLY 相交灰），顶点度 >2 四度接触拒绝。
v1.53：dot 00:43——板框只读 PCB 段（内嵌库段不污染）、
正常 LAYER layerId11 不误灰、同文件多 PCB 段保守灰。
v1.54：dot 01:04——R 正交旋转精确边长、临界文案 repr 可往返、
极端整数/1e308 坐标不丢红（OverflowError/去重键安全）。
v1.55：dot 01:04——旧 array 板框层 ARC 先行按 f[4] 归属、
LINE 层7/11 纳入链校验、literal 数组坏 JSON 捕获。
v1.56：dot 01:04——绑定关键记录坏行（PAD/META/DOCHEAD/ATTR）
计数传播并阻断旧坐标绑定；无关 TEXT 负控保留。
v1.57：dot 01:04——真实基准更新，IOX/Micro 多 PCB 段板框
BRD-SIZE-ERR 灰、旧2绿标历史，RESULTS 219/223 同步。
v1.58：dot 01:04——合法相邻共线矩形共享完整边按 union
单矩形校验，重复/重叠仍灰。
v1.59：dot 01:04——非正交旋转 R 带误差界，临界 100/10mm
规则/券保守 unknown；正交精确仍绿。
v1.60：dot 01:04——.epro2 同成员双 PCB 段/双成员对照；
Q67 dedupe 混合正常红与巨大坐标红全部保留。
v1.61：dot 01:04——板框坏行提示只读顶层字段，嵌套元数据
type POLY/layerId11 不误灰，顶层 POLY 坏行仍阻断。
v1.62：Q68 父层7——motor_driver 父层错放的禁能测量/
反证字段拒收并撤销局部绿，静态绿对照保留。
v1.63：dot 01:04——相邻轴对齐矩形 L/T 形 union 通过，
面积重叠/角点接触仍灰。
v1.64：dot 01:04——REGRESSION_STATUS 更新为当前 v1.64 实测，
v0.58 降历史基线并标明不代表当前测量。
v1.65：EVIDENCE MCP/真实 Benchmark 更新为当前口径，旧1块/
未联调表述替换为有限客户端证据与20块219/223灰。
v1.66：MCP 证据分级修正（Inspector/Codex 端到端已测，
Claude/Cursor 仅配置/握手，真实 .epro 经 MCP 未测）。
v1.67：新增 MCP stdio 可复现探针（真实管道 initialize/
tools/list/tools/call 校验红灯）。
v1.68：降灰/防假绿批次——KiCad 原生 DRC 报告拒收灰灯，
多 PCB pitch/层数候选/坏 LINE/旧格式保守补提。
v1.69：KiCad 未支持报告中的显式已知红保留，
不随拒收灰灯丢失。
v1.70：dot 20:54 严重性口径锁定（starved_thermal=error
不按规则名降级）。
v1.71：回归状态文档同步 v1.71/1111/CI #312 与 P0 当前口径。
v1.72：dot 21:06 探索性残余——未支持 wrapper 下
嵌套显式已知红保留，仍拒收灰灯。
v1.73：dot 21:07 PTH layer scope——元件侧与有效焊盘
物理层分开（layerId=12 MULTI 贯穿），不再误记 Top。
v1.74：dot 21:07 Origin 多 PCB 原理图显式 footprint
冲突按 ambiguous_pcb_footprint 灰灯保留，不再 name-only。
v1.75：dot 21:33/21:35 回归修复——报告层 items/违例叶
details 保留红；底面 local1 镜像为 Bottom2 不再误记 Top。
v1.76：dot 21:35 via span/层边界——through 优先、盲埋
限层、unknown/code99/MULTI 矛盾降灰。
v1.77：dot 21:48 装配审查离线 API（DNP/BOM/CPL/MPN
A–E 匿名合成，unknown 阻断、不自动放行、不接 CLI）。
v1.78：dot 21:35 残留——PTH 原孔内重复钻不冒充
盘中孔 VIP，保持 unknown 灰灯。
v1.79：dot 22:02/22:03——DRC warning/wrapper 不假红；
装配审查不吞局部并堵输入卫生；span 真实层序/异常端点降灰。
v1.80：dot 22:05 span 精确锁定——4层bottom blind
2↔16不含Inner15，畸形端点/越界层数降灰。
v1.81：dot 22:18 MPN 占位 TBD/unknown/待定
分类 unknown；匿名150-ref 29占位+27模型回归。
v1.82：新增 mpn_review 批准/实际 MPN 身份与
功能/封装三类审查 API（仅审查）。
v1.83：dot 22:33——DRC provenance 叶不丢红；
装配缺源不吞红/条件双源；span 兼容 blind_via_rule。
v1.84：span 非布尔/非法盲埋/越界层降灰；
PTH 偏心孔/槽孔 capsule 几何灰灯。
v1.85：DFM-SMB-01 同面/唯一id/真实shape；
跨面/矛盾/单畸形降灰，矩形圆真实净距。
v1.86：via 旁证候选遇未知 span/带孔 pad
保持 unknown，不再一律 full1。
v1.87：DFM-SMB-01 别名/旋转/超限冲突灰，
畸形条目保留独立red；数值JSON安全。
v1.88：via_span.declared 非字符串降灰；
SMD 无孔哨兵不误当 drilled。
v1.89：装配 bad_source 不吞独立红/alias冲突；
MPN API 安全repr与跨ref冲突。
v1.90：非法/矛盾 SMD 无孔哨兵保 HOLE-UNKNOWN，
不误清钻误红。
v1.91：SMB 非空 incomplete 不绿；别名/畸形保红；
重复ID分组消歧；side/layer冲突灰。
v1.92：DRC 叶元数据红不降灰；warning items不虚红；
深包装保红；dedupe保globalIndex。
v1.93：span lookup_failed 矛盾降灰；
integral float layers 一致解析。
v1.94：MPN 非文本元数据保红不崩；DRC 根报告
角色不误红；VIP typed 矛盾灰；SMB 局部红保留。
v1.95：装配 excluded 对 fitted 专项灰；
bom_items ref/reference alias冲突专报。
v1.96：DRC leaf checks 保真ID；report_status根；
同ID不同detail/无ID不同net不误并。
v1.97：DRC 根容器/别名；SMB 阈值冲突灰；
VIP provenance/layer 畸形灰。
v1.99：--assembly-review/--mpn-review 离线 CLI；
MCP review_assembly/review_mpn。
v1.98：SMB 冲突别名ID歧义剔除；同物理对
来源/唯一计数。
v1.99：--assembly-review/--mpn-review CLI；
MCP review_assembly/review_mpn。
v1.99.95：FOC span 18 组合成回归。
v1.99.95：修 DRC 根索引包装虚绿；VIP 原生层名哨兵。
v1.99.95：SMB 不完整保局部测量/零规范化；DRC snake/详情去重。
v1.99.95：DRC indexed wrapper 空/false passed 不虚绿。
v1.99.95：DRC provider 无 type 报告头不误红；objs 去重。
v1.99.95：SMB 空白差异坏 ID 归歧义降灰。
v1.99.95：DRC value/result 嵌套保 child；空 details 旁清；objs canonical。
v1.99.95：DRC typed+index 真 leaf 保 31；warning 34 不冒 9 红。
v1.99.95：DRC 长 detail 尾哈希；globalIndex 冲突降灰。
v1.99.95：SMB verified+不完整区分几何完整性灰。
v1.99.95：ERP 1.8 COMPONENT/len22 ATTR null XY/PAD_NET 6字段。
v1.99.95：DRC 泛severity根/空状态/长objs/红计数。
v1.99.95：DRC warning根items显式红child不吞。
v1.99.95：DRC passed+globalIndex list/result/value 容器保 child31。
v1.99.95：Kraken 纯PTH阵列 source-only 候选字段。
v1.99.95：efoo bare UUID/HEAD title join。
v1.99.95：Kraken generic pad bindings；严格空占位过滤。
v1.99.95：ERP 重复 ATTR ID 冲突先于后写胜。
v1.99.95：Origin PCB-only 27 hex fp冲突标 ambiguous_pcb_footprint。
v1.99.95：efoo 重复 PAD ID raw 冲突检测。
v1.99.95：ERP 1.8 partition=1 真实三例位置正确。
v1.99.95：DRC ok=true 空 value 不绿。
v1.99.95：SMB 同记录等义 alias 规范化。
v1.99.95：DRC ok=true 空结果容器不绿。
v1.99.95：Kraken 严格占位负控测试。
v1.99.95：DRC warning items 显式类型身份红 child 保留。
v1.99.95：混合 VIA+PAD 库 generic pad binding。
v1.99.95：warning checks/list errorType 红 child 保留。
v1.99.95：warning checks 显式红+errorType 无 type 保红。
v1.99.95：混合库缺 VIA 绑定负控。
v1.99.95：native PAD 大写字段别名容错。
v1.99.95：warning checks errorType 强身份红 child。
v1.99.95：重复 ATTR ID 跨 parent 冲突广播。
v1.99.95：跨板同引用局部 PAD 绑定分歧归 ambiguous。
v1.99.95：SMB 等义 alias 规范化全等消冲突灰。
v1.99.95：warning checks/items/list 显式红+定位 child。
v1.99.95：ok 根带红 child 不整板绿，裸空容器不假绿。
v1.99.95：status ok errors=[] 假绿修复。
v1.99.95：ok=true 直接空容器不假绿。
v1.99.95：pad binding 局部中心单位断言。
v1.99.95：多板 array instance geometry 支持。
v1.99.95：多板 array 坏板负控。
v1.99.95：DRC 嵌套字典 checks 红 child 不假绿。
v1.99.95：DRC 纯映射字典红 child 保留。
v1.99.95：DRC 畸形映射不假绿/passed 红保留。
v1.99.95：DRC passed=false 其他容器红保留。
v1.99.95：DRC failed 空 details 其他容器红保留。
v1.99.95：DRC status ok 空 details 其他容器红保留。
v1.99.95：DRC 252 组合回归固化。
v1.99.95：多板不同 ref 端到端歧义回归。
v1.43：新增 easyeda-viewer viewer_fulltest/ReuseBlock 两块样本到
20 块（209/223 灰，12 上游仓库）；板框缺失 BRD-SIZE-ERR 灰灯。
v1.42：epro2 板框 R 矩形 x/y/w/h 误当点与分段 POLY/ARC 并集
修复（fullobjects 106.6→99.3mm、SimpleFOC 0.04→53.3mm 假红
消除）；新增 full-objects 与 SimpleFOC 两块样本到 18 块。
v1.41：MCP check_board 支持 official_drc_json（对象/数组或白名单
JSON 文件路径），与 CLI --official-drc-json 同口径合并 findings；
schema 公开字段，越界/畸形 isError。
v1.40：.epro2/.epru `{meta}||{data}|` 新格式初步解析（按 DOCHEAD
拆段复用旧 eprj3 防御提取）；首个官方 RA6E2.epro2 Apache-2.0
样本入 Benchmark 到 16 块（150/157 灰）。
v1.39：DRC wrapper value 兄弟元数据（passed/status/count/
failedItems）14 形态不再假绿，红保留另列灰；5 类同容器单位
冲突回归；REAL_BENCHMARK 注明 epro2/epru2 0/0 格式缺口。
v1.38：motor proven 证据改结构化（method/probe=SD/窗口覆盖 0-3ms/
max≤low_threshold≤0.8V/high_pulse=false），文本不再判绿；DRC
同对象多单位别名 unit:mm+units:mil 显式冲突灰。
v1.37：真实公开样本再补 4 块到 15 块（Micro-Profilometer MIT、
Origin/STM32 电赛板/ESP32 BrewHA GPL-3.0；15/15 解析、灰 119/123）。
v1.36：Claude Code 2.1.358 隔离临时配置 mcp get/list Connected，
捕获 initialize→tools/list（3工具）；未登录 no_credential 未完成
模型 tools/call，证据记 docs/MCP_EVIDENCE.md。
v1.35：真实公开样本再补 4 块到 11 块（Kraken-Kit Ethernet/NFC/
SubGHz 与 ROS-Car 无线串口板，均 MIT；11/11 解析、灰 87/89）。
v1.34：motor pin 必须 SD、reset/pull 枚举白名单、proven 证据须实测
含读数；DRC value.result 与 value.errors 冲突保红、未知状态/畸形
计数保红、坐标单位不跨容器借；v1.32 样本来源链接改 40 位 commit。
v1.33：真实公开样本再补 3 块到 7 块（IOX-77 MIT 首个工程内
识别 69×42mm 板框 2 绿 7 灰；ROS-Car 控制板/RGB 灯板 MIT 各 8 灰）。
v1.32：真实公开样本 Benchmark 补量到 4 块（N20-MotorHall MIT、
Kraken-Kit MIT、Ant Board Rev1 CERN-OHL-S-2.0，均固定提交/
SHA-256、附上游 LICENSE；4/4 解析、32/32 灰、无预登记缺陷）。
v1.31：MCP check_board 工程输入补与 CLI 同结构 extraction 统计
（rate/extracted_records/total_records/by_type/denominator），
JSON 输入 None；提取完整度不是识别准确率。
v1.30：板厚 null+数值别名语义冲突灰；ENIG 超面积红先于畸形板厚；
宽高外部声明覆盖输入旧值不一致输出 ORDER-GEOMETRY-CONFLICT 黄灯。
v1.29：IR2104 SD 低电平关断/高电平使能（更正 v1.25 反极性 P0）；
MOTOR-BOOTSTRAP/证据字段严格类型语义；官方 DRC 状态 failed 保留
真实违规红 + 状态灰，passed/容器/计数/单位冲突边角不假绿。
v1.28：普通 ZIP 改名 .epro 按输入类型错误 exit 2（ProjectInputError，
不再输出误导性解析完整性灰灯）；Cursor 配置发现证据记入 docs。
v1.27：板框宽高人工声明层 --width-mm/--height-mm（TOML/MCP 同名），
0<值<=10000 严格数值、来源写 ORDER-CLAIMS、覆盖旧值显式标注；
与板框几何候选冲突报黄，不伪造工程解析。
v1.26：--help 的 % 转义修复；官方 DRC status/ok/failedItems/容器
冲突校验（错误优先不假绿）；坐标 mil/pos mm/measured 单位来源；
四制造参数重复值拒收与 MCP/TOML 逐来源严格类型；板厚别名冲突灰；
ENIG 超面积红优先于缺尺寸灰。
v1.25：--checks motor CG026 匿名合成电机驱动切片（使能/复位
默认禁能、自举刷新、负载/铜/母线/叠层证据灰灯、静态 DRC 边界；
IR2104 SD 低电平关断/高电平使能，缺证灰不猜极性，独立高侧电源阴性对照；
v1.29 按原厂数据手册第4/5页更正旧版写反的极性）。
v1.24：官方 DRC wrapper {ok,value:{board,result}} 自动解包，
ok=false 灰灯；真机原始 x/y、pos 不再冒充 mm（仅显式 x_mm/
y_mm 或 unit=mm 记 mm），禁止猜换算比例。
v1.23：板厚并入券判定（0.8-1.6mm，4/6 层仅 1.6，读 rules.toml）；
缺/未知 mask、缺板厚、缺宽高判券灰并点名字段；4 层 0.8mm 券红。
v1.22：声明层补齐 enig_area_ratio / impedance / via_in_pad（CLI
--enig-area-ratio/--impedance/--via-in-pad、--order-config、MCP
同名键；TOML/MCP 严格类型）。
v1.21：拼板 parser 失败不 fallback；通用券未发货红先于实付非法灰；
CLI 重复参数不同值拒；MCP/TOML 逐来源严格类型后再比较；订单补录
溯源 ORDER-CLAIMS 对外可见。
v1.20：图片/PDF/非工程 ZIP 等二进制输入按文件头识别并友好拒绝
（中文说明，CLI exit 2 / MCP isError，不暴露 codec 异常）。
v1.19：真实工程/JSON 订单补录声明（--quantity/--is-panel/--prior-paid/
--prior-shipped/--eda-native 与 --order-config/MCP 同名键）。
v1.18：券到期日严格只认 YYYY-MM-DD（拒绝 20271231 / ISO 周日期
等 fromisoformat 宽松形态，判格式非法灰灯）。
v1.17：阻焊颜色不在免费范围（单/四/六层非绿油）时券种判定自身红
（消灭 4 层红油券绿/总体红分栏）；2 层杂色仍绿；缺省不新增灰灯。
v1.16：JSON 同名重复键拒绝（object_pairs_hook，CLI exit 2 / MCP
-32700 / path 工具 isError，递归全部对象）。
v1.15：沉金券缺/空 enig_area_ratio → 券灰并点名字段（官网 ≤20% 为
必需条件）；0–20 绿、>20 红、非法灰。
v1.14：非原生+明确未发货即红；通用券板级硬拒优先于实付非法灰；
沉金费改 OSP 复检带 --coupon osp；拼板 {enabled:false,rows:'2'} 矛盾灰。
v1.13：捷配券不再借用嘉立创盘中孔规则（PCB-VIA-IN-PAD 等 3 个 id 加入
JLC_ONLY_RULE_IDS，捷配判定丢弃；嘉立创检查照旧）。
v1.12：沉金费用拆分——政策允许抵 0 券给绿；实收待核单列 PCB-ENIG-FEE
（yellow/impact unknown），不再双计 surcharge；fix_detail 不再推荐喷锡。
v1.11：通用券门槛补「订单已发货」证据（prior_month_shipped）——缺证灰、
明确未发货红；eda_native=true 仍可走 EDA 专用券。
v1.07：沉金工艺费出处诚实化——官网称「免费沉金打样」，未找到 2 层 ¥30/
4 层 ¥40/6 层 ¥50 官方页面出处；保留黄灯提示，文案改「记录口径、
待结算页核实是否 0 元」。
v1.06：OSP/沉金券设计来源判定（官网 2026-11-17）：通用券不限软件
（上月 PCB 实付 ≥¥20）、EDA 专用券须嘉立创 EDA 原生设计——原生或
上月 ≥¥20 任一满足即通过；非原生 + 上月 <¥20 红；缺数据灰。
v1.05：通用券官网口径修正（官网 2026-11-17）：通用券 = 不限设计软件的
免费打样券（OSP 1–6 层 / 沉金 2–4 层与 6 层），上次实付 ≥¥20；
旧版只查上月消费即判绿（200mm/8 层/非 5 片假绿），现复用 OSP/沉金
券板级判定（不查 eda_native）。
v1.04：MCP 真客户端端到端闭环（Codex CLI 0.166 模型自动调
check_board + Inspector 2.21.0 复验）：仅证据/文档/测试，无引擎改动。
v1.03：免费券数量须恰为 5 片（官网 Q5「数量是否为 5…任一项超出，
券即不可用」+ 6 层券规则「数量 5 片」）：非 5 片（多或少）由旧版
黄灯「超出部分大概自付」改红废券级；样板限量（2 层 ≤20 片、
4-6 层 ≤10 片）仍先判红。

限制数值来自 2026-12 实际下单踩坑，规则以嘉立创官网当期下单页为准。
"""
import argparse, io, json, math, stat, sys, unicodedata
from datetime import date as _date
from pathlib import Path

__version__ = "1.104.0"
RULE_VERSION = "2026-12-31"
DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.toml"

# 浮点边界容差：0.4mm 这类阈值在二进制浮点下并不精确（如工程文件
# mil→mm 换算、JSON 解析都可能带来 1e-16 量级误差）。比较时用
# 1e-9mm 容差吸收表示误差——它远小于任何真实工艺尺寸差（0.001mm），
# 不会把真实超限误判为合格：
#   BGA 球距 < 0.5 红灯：pitch < threshold - EPS，0.5 本身不判红
#   （v1.01 官网核对：经济型 BGA 球径间距＜0.5mm 不支持）；
#   引脚间距 < 0.4 红灯：pin < threshold - EPS，0.4 本身不判红；
#   板框 > 100 红灯：dim > threshold + EPS，100 本身判绿。
EPS = 1e-9
# v0.95：下单板厚合理界，与 order_params._THICK_MIN_MM/MAX_MM、
# board_thickness._MIN_MM/_MAX_MM 同一口径（只挡荒谬值，不冒充
# 工艺限值）；tests/test_thickness_free_v095.py 断言三处一致。
THICK_VALID_MIN_MM = 0.05
THICK_VALID_MAX_MM = 10.0

SMT_SERVICE_RULE_IDS = {"SMT-BGA-04", "SMT-PIN-04", "SMT-PKG-MICRO"}

_REQUIRED_RULE_IDS = {
    "BRD-SIZE-100", "BRD-SIZE-MIN", "PCB-BLK-2L", "PCB-ENIG-FEE",
    "PCB-ENIG-AREA", "PCB-VIA-IN-PAD", "PCB-THICK-FREE",
    "PCB-LAYERS-6", "PCB-IMPEDANCE",
    "SMT-BGA-04", "SMT-PIN-04", "SMT-PKG-MICRO",
}
_REQUIRED_FIELDS = {
    "rule_id", "title", "version", "effective_from", "effective_to",
    "source", "severity", "voucher_impact", "condition", "message_zh",
    "fix_hint", "priority", "applies_to",
}
_IMPACT_RANK = {"voucher_void": 3, "surcharge": 2, "unknown": 1, "none": 0}
_SEVERITIES = {"red", "yellow", "green", "unknown"}


def _reject_json_constant(val):
    raise ValueError(f"非标准 JSON 常量 {val}")

def _reject_duplicate_json_keys(pairs):
    """v1.16（dot 15:33）：JSON 对象同名重复键拒绝——默认 json 后值
    静默覆盖前值（prior_month_shipped false→true 曾导致假绿）。
    object_pairs_hook 递归检查所有对象；重复键抛 ValueError，CLI
    exit 2、MCP 返回错误，不猜哪一值有效。"""
    seen = set()
    dups = []
    for k, _v in pairs:
        if k in seen and k not in dups:
            dups.append(k)
        seen.add(k)
    if dups:
        raise ValueError(
            "JSON 对象含重复键（同名键后值会静默覆盖前值，已拒绝）："
            + "、".join(str(k) for k in sorted(dups)[:5]))
    return dict(pairs)

_BINARY_MAGIC = (
    (b"\xff\xd8\xff", "JPEG 图片"),
    (b"\x89PNG\r\n\x1a\n", "PNG 图片"),
    (b"GIF87a", "GIF 图片"),
    (b"GIF89a", "GIF 图片"),
    (b"BM", "BMP 图片"),
    (b"%PDF", "PDF 文档"),
    (b"PK\x03\x04", "ZIP 压缩包"),
    (b"PK\x05\x06", "ZIP 压缩包"),
    (b"PK\x07\x08", "ZIP 压缩包"),
    (b"\x1f\x8b", "GZIP 压缩包"),
    (b"7z\xbc\xaf\x27\x1c", "7z 压缩包"),
    (b"Rar!", "RAR 压缩包"),
)
_SUFFIX_KINDS = {".jpg": "JPEG 图片", ".jpeg": "JPEG 图片",
                 ".png": "PNG 图片", ".gif": "GIF 图片",
                 ".bmp": "BMP 图片", ".webp": "WebP 图片",
                 ".tif": "TIFF 图片", ".tiff": "TIFF 图片",
                 ".zip": "ZIP 压缩包", ".rar": "RAR 压缩包",
                 ".7z": "7z 压缩包", ".gz": "GZIP 压缩包",
                 ".pdf": "PDF 文档"}


def detect_binary_input(head, suffix=""):
    """v1.20（CG026）：按文件头识别图片/压缩包/PDF 等非 JSON 输入；
    识别不到且扩展名是已知二进制类型时按扩展名归类；否则 None。"""
    head = head or b""
    for sig, kind in _BINARY_MAGIC:
        if head.startswith(sig):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WebP 图片"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF 图片"
    if head[:4] == b"\x00\x00\x01\x00":
        return "ICO 图标"
    if head[:4] == b"\x7fELF":
        return "可执行文件（ELF）"
    if head[:2] == b"MZ":
        return "可执行文件（PE）"
    # 文本 JSON/UTF-8 以 { [ 空白 BOM 开头，不像二进制；仅扩展名命中且
    # 无文本特征时才按扩展名归类（避免把写着 JSON 的 .jpg 误判）
    stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped[:1] not in (b"", b"{", b"[") \
            and suffix.lower() in _SUFFIX_KINDS:
        return _SUFFIX_KINDS[suffix.lower()]
    return None


def non_json_input_message(kind, suffix=""):
    """CG026 友好拒绝文案：说明是什么、需要什么，不暴露 codec 异常。"""
    if kind and "压缩包" in kind:
        return (f"输入是 {kind}，不是板子参数 JSON；若是嘉立创 EDA 工程"
                "包请保留 .epro 扩展名（或传解压后的工程目录 .eprj3/"
                ".epcb2/.esch2/.epru），本工具不会解压普通压缩包")
    if kind and ("图片" in kind or "图标" in kind):
        return (f"输入是 {kind}，不是板子参数 JSON 或嘉立创 EDA 工程"
                "（.epro/.eprj3/.epru/.epcb2/.esch2）；截图/照片不能自动"
                "提取参数，请把参数写成 JSON 或直接传工程文件")
    if kind:
        return (f"输入是 {kind}，不是板子参数 JSON 或嘉立创 EDA 工程；"
                "请传板子参数 JSON 或工程文件")
    return ("输入不是 UTF-8 文本（二进制文件），无法当作板子参数 JSON；"
            "请传 JSON 文本或嘉立创 EDA 工程（.epro/.eprj3 等）")


# v0.18 安全二轮复审：不可信文本（板名/元件名/规则文案/路径等）
# 进终端前统一清洗。控制字符（ESC 终端转义、\r 覆写、\n 伪造
# 报告行）、C1 控制符与双向文本控制符一律替换为可见的 �；
# 孤代理（JSON \ud800 这类）编码替换，避免 print/write 崩溃。
_BIDI_CONTROLS = frozenset(
    list(range(0x202A, 0x202F)) + list(range(0x2066, 0x206A))
    + [0xFEFF])


def safe_text(val) -> str:
    """把任意值变成可安全打印的单行文本（不含控制字符/孤代理）。"""
    s = "" if val is None else str(val)
    s = s.encode("utf-8", "replace").decode("utf-8")
    return "".join(
        " " if ch in "\t\r\n" else
        "�" if (ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                or ord(ch) in _BIDI_CONTROLS) else ch
        for ch in s)


def _is_regular_file(path) -> bool:
    """只认普通文件：FIFO/设备/socket 打开会阻塞或无限读（v0.18）。"""
    try:
        return stat.S_ISREG(Path(path).stat().st_mode)
    except OSError:
        return False


# TOML 配置（规则/下单参数）大小上限：合法文件远小于此，
# 超限拒绝而非整文件进内存（v0.18）。
MAX_TOML_BYTES = 16 * 1024 * 1024


def _is_finite_number(val):
    if not isinstance(val, (int, float)) \
            or isinstance(val, bool):
        return False
    try:
        return math.isfinite(val)
    except OverflowError:
        return False  # v0.70：超大整数不崩


# 已知规则的 threshold 期望类型；未知规则只做通用类型检查
_THRESHOLD_KIND = {
    "BRD-SIZE-100": "positive_number",
    "BRD-SIZE-MIN": "positive_number",
    "PCB-BLK-2L": "positive_int",
    "PCB-ENIG-FEE": "nonempty_str",
    "PCB-ENIG-AREA": "positive_number",
    "PCB-VIA-IN-PAD": "bool",
    "PCB-THICK-FREE": "number_pair",
    "PCB-LAYERS-6": "positive_int",
    "PCB-IMPEDANCE": "bool",
    "SMT-BGA-04": "positive_number",
    "SMT-PIN-04": "positive_number",
    "SMT-PKG-MICRO": "str_list",
}


def _validate_rule_types(rule):
    """校验一条规则的字段类型，返回错误说明或 None。"""
    rid = rule.get("rule_id")
    if not isinstance(rid, str) or not rid.strip():
        return f"规则 rule_id 必须是非空字符串：{rid!r}"
    for field in ("title", "version", "source", "message_zh", "fix_hint"):
        if not isinstance(rule[field], str):
            return f"规则 {rid} 的 {field} 必须是字符串"
    for field in ("effective_from", "effective_to"):
        val = rule[field]
        if not isinstance(val, str):
            return f"规则 {rid} 的 {field} 必须是日期字符串"
        if val:
            try:
                _date.fromisoformat(val)
            except ValueError:
                return f"规则 {rid} 的 {field} 不是合法日期：{val}"
    if rule["severity"] not in _SEVERITIES:
        return f"规则 {rid} 的 severity 非法：{rule['severity']}"
    if rule["voucher_impact"] not in _IMPACT_RANK:
        return (f"规则 {rid} 的 voucher_impact 非法："
                f"{rule['voucher_impact']}")
    if not _is_finite_number(rule["priority"]):
        return f"规则 {rid} 的 priority 必须是有限数字"
    if not isinstance(rule["applies_to"], list) or not all(
            isinstance(x, str) for x in rule["applies_to"]):
        return f"规则 {rid} 的 applies_to 必须是字符串列表"
    cond = rule["condition"]
    if not isinstance(cond, dict) or not {"field", "operator", "threshold"} <= set(cond):
        return f"规则 {rid} 的 condition 缺 field/operator/threshold"
    if not isinstance(cond["field"], str) or not isinstance(cond["operator"], str):
        return f"规则 {rid} 的 condition.field/operator 必须是字符串"
    thr = cond["threshold"]
    kind = _THRESHOLD_KIND.get(rid)
    if kind == "positive_number" and not (_is_finite_number(thr) and thr > 0):
        return f"规则 {rid} 的 threshold 必须是正数：{thr!r}"
    if kind == "positive_int" and not (
            isinstance(thr, int) and not isinstance(thr, bool) and thr > 0):
        return f"规则 {rid} 的 threshold 必须是正整数：{thr!r}"
    if kind == "nonempty_str" and not (isinstance(thr, str) and thr.strip()):
        return f"规则 {rid} 的 threshold 必须是非空字符串：{thr!r}"
    if kind == "bool" and not isinstance(thr, bool):
        return f"规则 {rid} 的 threshold 必须是布尔值：{thr!r}"
    if kind == "number_pair" and not (
            isinstance(thr, list) and len(thr) == 2
            and all(_is_finite_number(x) and x > 0 for x in thr)
            and thr[0] <= thr[1]):
        return f"规则 {rid} 的 threshold 必须是 [下限, 上限] 两个正数：{thr!r}"
    if kind == "str_list" and not (
            isinstance(thr, list) and thr
            and all(isinstance(x, str) and x.strip() for x in thr)):
        return f"规则 {rid} 的 threshold 必须是非空字符串列表：{thr!r}"
    if kind is None and not (_is_finite_number(thr)
                             or isinstance(thr, (str, bool))
                             or (isinstance(thr, list) and all(
                                 isinstance(x, str) for x in thr))):
        return f"规则 {rid} 的 threshold 类型非法：{thr!r}"
    return None


def _embedded_rules_bytes():
    """zipapp（.pyz）内嵌 rules.toml 读取（v0.21）。

    打包成单文件后 __file__ 在压缩包内，DEFAULT_RULES_PATH 不是
    真实文件；此时从所在归档只读取出同名条目。非归档环境或
    条目缺失返回 None，调用方照旧报规则缺失灰灯，不假绿。
    """
    here = Path(__file__)
    import zipfile
    for parent in here.parents:
        # v0.63：不认后缀只认内容——一键安装下载到临时文件名
        # （不带 .pyz）时自检曾因认不出归档而全灰。普通目录
        # 环境下 parents 全是目录、is_file() 为假，不会误触发。
        if parent.is_file() and zipfile.is_zipfile(parent):
            try:
                with zipfile.ZipFile(parent) as zf:
                    info = zf.getinfo("rules.toml")
                    if info.file_size > MAX_TOML_BYTES:
                        return None
                    return zf.read(info)
            except Exception:
                return None
    return None


def load_rules(path=None) -> dict:
    """加载并校验 rules.toml，返回规则集 dict：
    {"rules": {rule_id: rule}, "conflicts": {rule_id: 说明},
     "version": str, "error": None 或错误说明, "path": str}

    文件缺失/损坏/字段不全/缺必需规则时 error 非空，调用方必须降级
    灰灯，不得用默认阈值冒充检查通过。同 rule_id 冲突按 priority、
    effective_from、voucher_impact 依次消解，未决的进 conflicts。
    """
    rules_path = Path(path) if path is not None else DEFAULT_RULES_PATH
    result = {"rules": {}, "conflicts": {}, "version": RULE_VERSION,
              "error": None, "path": str(rules_path)}
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        result["error"] = "当前 Python 无 tomllib（需 3.11+），无法加载规则文件"
        return result
    if rules_path.exists() and not _is_regular_file(rules_path):
        result["error"] = f"规则文件不是普通文件，已拒绝：{rules_path}"
        return result
    try:
        with open(rules_path, "rb") as f:
            raw = f.read(MAX_TOML_BYTES + 1)
        if len(raw) > MAX_TOML_BYTES:
            result["error"] = (f"规则文件超过 {MAX_TOML_BYTES // 1024 // 1024}MB "
                               f"上限，已拒绝：{rules_path}")
            return result
        data = tomllib.load(io.BytesIO(raw))
    except (FileNotFoundError, NotADirectoryError):
        # v0.21：默认路径在 zipapp 归档内时读内嵌 rules.toml
        # （归档内路径 open 抛 NotADirectoryError）；
        # 显式 --rules 指向不存在文件仍如实报错，不偷换内嵌版。
        raw = _embedded_rules_bytes() if path is None else None
        if raw is None:
            result["error"] = f"规则文件不存在：{rules_path}"
            return result
        result["path"] = f"{rules_path}（zipapp 内嵌）"
        try:
            data = tomllib.load(io.BytesIO(raw))
        except Exception as exc:
            result["error"] = f"内嵌规则文件损坏：{exc}"
            return result
    except Exception as exc:  # TOMLDecodeError / OSError 等一律降级不崩
        result["error"] = f"规则文件损坏或无法读取：{rules_path}（{exc}）"
        return result

    meta = data.get("meta")
    if meta is not None and not isinstance(meta, dict):
        result["error"] = f"规则文件 {rules_path} 的 [meta] 不是表结构"
        return result
    meta = meta or {}
    if isinstance(meta.get("version"), str) and meta["version"]:
        result["version"] = meta["version"]
    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        result["error"] = f"规则文件 {rules_path} 没有 [[rules]] 规则条目"
        return result

    by_id: dict[str, list[dict]] = {}
    for idx, rule in enumerate(raw_rules):
        if not isinstance(rule, dict):
            result["error"] = f"规则文件第 {idx + 1} 条规则不是表结构"
            return result
        missing = _REQUIRED_FIELDS - set(rule)
        if missing:
            result["error"] = (f"规则 {rule.get('rule_id', f'第{idx + 1}条')} "
                               f"缺字段：{', '.join(sorted(missing))}")
            return result
        # v0.9 错类型一律整体灰灯：错类型阈值曾让黑板/BGA 规则
        # 静默跳过判定给出假绿，宁可整份规则不用也不部分生效。
        type_err = _validate_rule_types(rule)
        if type_err:
            result["error"] = type_err
            return result
        by_id.setdefault(rule["rule_id"], []).append(rule)

    missing_ids = _REQUIRED_RULE_IDS - set(by_id)
    if missing_ids:
        result["error"] = (f"规则文件缺必需规则：{', '.join(sorted(missing_ids))}，"
                           "拒绝用残缺规则给出结论")
        return result

    for rule_id, candidates in by_id.items():
        def sort_key(r):
            return (r["priority"] if isinstance(r["priority"], (int, float)) else 0,
                    str(r["effective_from"]),
                    _IMPACT_RANK[r["voucher_impact"]])
        candidates.sort(key=sort_key, reverse=True)
        top = candidates[0]
        if len(candidates) > 1 and sort_key(candidates[1]) == sort_key(top) \
                and candidates[1] != top:
            # priority / 生效日期 / 券影响都分不出高下且内容不同：未决冲突
            result["conflicts"][rule_id] = (
                f"规则 {rule_id} 有 {len(candidates)} 条同优先级冲突条目，"
                "无法消解，降灰灯待确认")
        result["rules"][rule_id] = top
    today = _date.today().isoformat()
    for rule_id, rule in result["rules"].items():
        eff_to = rule.get("effective_to") or ""
        if eff_to and eff_to < today:
            result["error"] = (f"规则 {rule_id} 已于 {eff_to} 过期，"
                               "拒绝用过期规则给出结论，请更新 rules.toml")
            result["rules"] = {}
            return result
    return result


def _to_float(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _norm_text(val):
    """标识符文本归一（v0.74）：NFKC 全角转半角、去零宽/
    BOM。全角 ＢＧＡ/０２０１/ＥＮＩＧ/ｂｌａｃｋ 曾
    绕过封装与工艺识别判假绿/落灰，归一后同口径判定；
    只归一写法，不把未知值猜成熟悉值。"""
    text = unicodedata.normalize("NFKC", str(val))
    return "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")


def _norm_pkg(pkg):
    if not isinstance(pkg, str):
        return ""
    s = _norm_text(pkg).strip().upper()
    if len(s) > 1 and s[0] in "CRL" and s[1:].isdigit():
        s = s[1:]
    return s


def _safe_repr(val):
    """畸形值安全展示：超大整数 repr 曾触发 int->str
    位数上限崩溃（v0.76），超长文本截断。"""
    if isinstance(val, int) and not isinstance(val, bool) \
            and abs(val) >= 10 ** 15:
        return "<超大整数>"
    if isinstance(val, str):
        return repr(val[:80])
    if isinstance(val, (list, dict, tuple, set)):
        return f"<{type(val).__name__} len={len(val)}>"
    return repr(val)[:80]


def _norm_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = _norm_text(val).strip().lower()
        if low in {"true", "1", "yes"}:
            return True
        if low in {"false", "0", "no"}:
            return False
    return None


# 已知阻焊颜色/表面处理（中英文）。不在表内的值报灰灯待确认，
# 不把拼写错误/未知工艺当免费绿灯。黑系含哑光黑。
_KNOWN_MASK_COLORS = {"green", "black", "red", "blue", "yellow", "white",
                      "purple", "matte black", "matte green",
                      "绿", "绿色", "黑", "黑色", "哑光黑", "哑黑", "哑黑色", "红", "红色",
                      "蓝", "蓝色", "黄", "黄色", "白", "白色", "紫", "紫色"}


def _parse_layers(val):
    """层数：正整数（数字字符串/整数值浮点可），其余 None 待确认。
    2.9 层、-1 层、99 层这类非法/异常值不截断冒充。"""
    num = _to_float(val)
    if num is None or num != int(num) or num <= 0 or num > 32:
        return None
    return int(num)


def _dim_text(v):
    """板框尺寸文案：保留足够精度，临界值不显示成假 100/10。"""
    try:
        fv = float(v)
        s = repr(fv)
        if s.endswith(".0"):
            s = s[:-2]
        return s if s not in ("", "-0", "-0.0") else "0"
    except (TypeError, ValueError):
        return str(v)


def _strict_dim(val):
    """v1.51（dot 00:43）：板框尺寸只接受真实数值，字符串/布尔/
    非有限一律非法（与券评估 _num 的类型口径一致）。"""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        num = float(val)
    except (OverflowError, ValueError, TypeError):
        return None
    return num if math.isfinite(num) else None


def _fmt(template, fallback, **kwargs):
    """规则文案模板填充；模板写错时退回内置文案，不崩溃。"""
    if isinstance(template, str) and template:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return fallback


# v0.39 dot 回归：选捷配券时不套嘉立创专属红线
# （100mm 板框/黑板层数/沉金工艺费/经济型 SMT 准入），
# 捷配按其券面档位/禁用类目判定（coupons.py）。
# v1.13（dot 14:46 反例）：盘中孔规则 PCB-VIA-IN-PAD 及其候选/填充
# 提示来自嘉立创 2026-12-16 / 2026-12-22 公告，只适用于嘉立创；捷配
# 券没有对应规则，旧版 --coupon jiepei240 仍保留该红灯（2 层
# via_in_pad=true 被嘉立创盘中孔政策判红）——假红。加入本集合后
# 捷配判定不再借用嘉立创盘中孔规则。
JLC_ONLY_RULE_IDS = {"BRD-SIZE-100", "BRD-SIZE-MIN", "BRD-SIZE-ERR",
                     "PCB-BLK-2L", "PCB-ENIG-FEE", "PCB-ENIG-AREA",
                     "PCB-THICK-FREE", "PCB-LAYERS-6", "PCB-IMPEDANCE",
                     "PCB-VIA-IN-PAD", "PCB-VIA-IN-PAD-CANDIDATE",
                     "PCB-VIA-IN-PAD-FILL"}


def filter_for_coupon(findings, coupon_type):
    # v0.74：券种标识全角/空白/大小写归一后判定，
    # 直接 API 传 JIEPEI240 曾不滤嘉立创专属红线
    if isinstance(coupon_type, str) and coupon_type \
            and _norm_text(coupon_type).strip() \
            .lower().startswith("jiepei"):
        return [f for f in findings if isinstance(f, dict)
                and f.get("rule_id") not in JLC_ONLY_RULE_IDS
                and not str(f.get("rule_id", "")).startswith("SMT-")]
    return findings


def check(board: dict, mode: str = "smt_econ", rules=None) -> list[dict]:
    """返回检查项列表：level(red/yellow/green/unknown)、rule_id、item、
    detail、advice、coupon_impact(voucher_void/surcharge/none/unknown)。

    rules：None 用同目录 rules.toml；可传规则文件路径，或 load_rules()
    返回的规则集 dict。规则加载失败时只返回一条灰灯，绝不假绿。
    """
    if not isinstance(board, dict):
        return [{"level": "unknown", "rule_id": "INPUT-ERR",
                 "item": "板子参数",
                 "detail": "板子参数不是对象，无法检查，结论待确认",
                 "advice": "按 JSON 对象格式补齐板子参数后复检",
                 "coupon_impact": "unknown"}]
    ruleset = rules if isinstance(rules, dict) and "rules" in rules \
        else load_rules(rules)
    if not ruleset.get("error") and (
            not isinstance(ruleset.get("rules"), dict)
            or not _REQUIRED_RULE_IDS <= set(ruleset["rules"])):
        ruleset = {**ruleset,
                   "error": "规则集残缺（缺必需规则），拒绝给出结论"}
    if ruleset.get("error"):
        return [{"level": "unknown", "rule_id": "RULES-LOAD-ERR",
                 "item": "规则文件",
                 "detail": f"{ruleset['error']}；未执行工艺检查，结论待确认",
                 "advice": "修复 rules.toml 后复检（可用 --rules 指定规则文件）",
                 "coupon_impact": "unknown"}]
    rule_map = ruleset["rules"]
    conflicts = ruleset.get("conflicts") or {}
    out = []
    if mode not in ("smt_econ", "pcb_only"):
        # v0.66 对抗：mode 写错曾静默跳过 SMT 检查全绿
        out.append({"level": "unknown", "rule_id": "INPUT-ERR",
                    "item": "检查模式",
                    "detail": f"mode={_safe_repr(mode)} 不认识（可选 smt_econ/"
                              "pcb_only），经济型 SMT 检查未执行，"
                              "结论待确认",
                    "advice": "改对 mode 后复检",
                    "coupon_impact": "unknown"})

    def add(level, rule_id, item, detail, advice="", impact="none",
            *, finish_scope=None):
        row = {"level": level, "rule_id": rule_id, "item": item,
               "detail": detail, "advice": advice, "coupon_impact": impact}
        if finish_scope is not None:
            row["surface_finish_scope"] = finish_scope
        out.append(row)

    def rule(rule_id):
        return rule_map[rule_id]

    def threshold(rule_id):
        return rule_map[rule_id]["condition"]["threshold"]

    def conflicted(rule_id, item):
        """未决冲突规则降灰灯；返回 True 表示已处理、跳过正常判定。"""
        if rule_id in conflicts:
            add("unknown", rule_id, item, conflicts[rule_id],
                "人工确认应生效的规则条目后复检", "unknown")
            return True
        return False

    def _dim_err(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return 0.0
        return x if math.isfinite(x) and x > 0 else 0.0
    _err_w, _err_h = (_dim_err(board.get("width_error_mm")),
                      _dim_err(board.get("height_error_mm")))

    # 板框尺寸
    r = rule("BRD-SIZE-100")
    if not conflicted("BRD-SIZE-100", r["title"]):
        max_mm = _to_float(threshold("BRD-SIZE-100"))
        # v1.49（dot 00:01 P1）：规则只读权威声明 width_mm/height_mm；
        # 不接受任意输入 width_mm_exact 覆盖声明（解析器内部精确值由
        # board_to_check_input 以 width_mm 传入）。
        w, h = _strict_dim(board.get("width_mm")), \
            _strict_dim(board.get("height_mm"))
        if w is None or h is None or w <= 0 or h <= 0 or max_mm is None:
            add("unknown", "BRD-SIZE-ERR", r["title"],
                "板框宽高缺失或非法，无法确认是否在免费范围内",
                "补齐板框尺寸后复检", "unknown")
        elif (_err_w and abs(w - max_mm) <= _err_w) or \
                (_err_h and abs(h - max_mm) <= _err_h):
            add("unknown", "BRD-SIZE-100", r["title"],
                _fmt("板框 {w}x{h}mm 处于旋转/解析误差界内，"
                     "是否超过 {threshold:g}mm 待确认",
                     f"板框 {_dim_text(w)}x{_dim_text(h)}mm 处于旋转/"
                     f"解析误差界内，是否超过 {max_mm:g}mm 待确认",
                     w=_dim_text(w), h=_dim_text(h), threshold=max_mm),
                "补充无旋转/正交板框或人工确认尺寸后复检", "unknown")
        elif w > max_mm or h > max_mm:
            add(r["severity"], "BRD-SIZE-100", r["title"],
                _fmt(r["message_zh"],
                     f"{_dim_text(w)}x{_dim_text(h)}mm 超过免费券 {max_mm:.0f}x{max_mm:.0f}mm 上限，券失效",
                     w=_dim_text(w), h=_dim_text(h), threshold=max_mm),
                r["fix_hint"], r["voucher_impact"])
        else:
            add("green", "BRD-SIZE-100", r["title"],
                _fmt(r.get("message_zh_ok"), f"{_dim_text(w)}x{_dim_text(h)}mm 在免费券范围内",
                     w=_dim_text(w), h=_dim_text(h), threshold=max_mm))

    # 板框尺寸下限（v0.97，官网核对 2026-12-31，页面更新 2026-11-17）：
    # 免费打样「长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）」。
    # 旧版只查上限，长或宽 <10mm 的小板仍判绿。
    r = rule("BRD-SIZE-MIN")
    if not conflicted("BRD-SIZE-MIN", r["title"]):
        min_mm = _to_float(threshold("BRD-SIZE-MIN"))
        w, h = _strict_dim(board.get("width_mm")), \
            _strict_dim(board.get("height_mm"))
        if min_mm is None or min_mm <= 0:
            add("unknown", "BRD-SIZE-MIN", r["title"],
                "规则阈值类型非法，板框尺寸下限待确认",
                "修复 rules.toml 后复检", "unknown")
        elif w is None or h is None or w <= 0 or h <= 0:
            pass  # 宽高缺失/非法：BRD-SIZE-ERR 已灰灯
        elif (_err_w and abs(w - min_mm) <= _err_w) or \
                (_err_h and abs(h - min_mm) <= _err_h):
            add("unknown", "BRD-SIZE-MIN", r["title"],
                _fmt("板框 {w}x{h}mm 处于旋转/解析误差界内，"
                     "长或宽是否小于 {threshold:g}mm 待确认",
                     f"板框 {_dim_text(w)}x{_dim_text(h)}mm 处于旋转/"
                     f"解析误差界内，长或宽是否小于 {min_mm:g}mm 待确认",
                     w=_dim_text(w), h=_dim_text(h), threshold=min_mm),
                "补充无旋转/正交板框或人工确认尺寸后复检", "unknown")
        elif w < min_mm or h < min_mm:
            add(r["severity"], "BRD-SIZE-MIN", r["title"],
                _fmt(r["message_zh"],
                     f"长或宽 {_dim_text(min(w, h))}mm 小于 {min_mm:g}mm（1cm），"
                     "官网核对不在免费范围，券不可用【废券级】",
                     w=_dim_text(w), h=_dim_text(h),
                     min_dim=_dim_text(min(w, h)), threshold=min_mm),
                r["fix_hint"], r["voucher_impact"])
        else:
            add("green", "BRD-SIZE-MIN", r["title"],
                _fmt(r.get("message_zh_ok"),
                     f"长宽 {_dim_text(w)}x{_dim_text(h)}mm 均 ≥{min_mm:g}mm"
                     "（官网核对：长或宽小于 1cm 不在免费范围）",
                     w=_dim_text(w), h=_dim_text(h),
                     min_dim=_dim_text(min(w, h)), threshold=min_mm))

    if "board_outline_candidate" in board \
            or "board_outline_geometry" in board:
        # v0.77：板框尺寸几何候选只作旁证——unknown/无
        # 声明灰灯、与声明宽高冲突黄灯、一致不另报；
        # 候选永不产生红灯、不喂券判定（BRD-SIZE-100
        # 只按上面显式声明的 width_mm/height_mm）。
        try:
            import board_outline as _outline_mod
            has_candidate = "board_outline_candidate" in board
            has_geometry = "board_outline_geometry" in board
            candidate = board.get("board_outline_candidate")
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                # （与 via_in_pad v0.76 同纪律）
                computed = _outline_mod.candidate_from_geometry(
                    board.get("board_outline_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("width_mm"), c.get("height_mm"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-OUTLINE-CANDIDATE",
                        "item": "板框尺寸几何候选",
                        "detail": "预计算候选与几何现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _outline_mod.candidate_finding(
                        candidate, board.get("width_mm"),
                        board.get("height_mm"))
            else:
                if not has_candidate:
                    candidate = \
                        _outline_mod.candidate_from_geometry(
                            board.get("board_outline_geometry"))
                finding = _outline_mod.candidate_finding(
                    candidate, board.get("width_mm"),
                    board.get("height_mm"))
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-OUTLINE-CANDIDATE",
                "item": "板框尺寸几何候选",
                "detail": "板框候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 width_mm/height_mm 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])


    if "layer_count_candidate" in board \
            or "layer_count_geometry" in board:
        # v0.79：铜层计数几何候选只作旁证——unknown/无
        # 声明灰灯、与声明 layers 冲突黄灯、一致不另报；
        # 候选永不产生红灯、不喂券判定（券层数只按
        # 显式声明的 layers）。
        try:
            import layer_count as _layer_mod
            has_candidate = "layer_count_candidate" in board
            has_geometry = "layer_count_geometry" in board
            candidate = board.get("layer_count_candidate")
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                # （与 via_in_pad v0.76 同纪律）
                computed = _layer_mod.candidate_from_geometry(
                    board.get("layer_count_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("copper_layer_count"),
                            tuple(c.get("copper_layer_codes")
                                  or ()))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-LAYER-CANDIDATE",
                        "item": "铜层计数几何候选",
                        "detail": "预计算候选与层叠现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _layer_mod.candidate_finding(
                        candidate, board.get("layers"))
            else:
                if not has_candidate:
                    candidate = \
                        _layer_mod.candidate_from_geometry(
                            board.get("layer_count_geometry"))
                finding = _layer_mod.candidate_finding(
                    candidate, board.get("layers"))
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-LAYER-CANDIDATE",
                "item": "铜层计数几何候选",
                "detail": "铜层候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 layers 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    if "solder_mask_candidate" in board \
            or "solder_mask_geometry" in board:
        # v0.81：阻焊颜色候选只作旁证——unknown/无声明
        # 灰灯、与声明 solder_mask 冲突黄灯、一致不另报；
        # 候选永不产生红灯、不喂券判定（黑板/券颜色只按
        # 显式声明的 solder_mask）。
        try:
            import solder_mask as _mask_mod
            has_candidate = "solder_mask_candidate" in board
            has_geometry = "solder_mask_geometry" in board
            candidate = board.get("solder_mask_candidate")
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                # （与 via_in_pad v0.76 同纪律）
                computed = _mask_mod.candidate_from_geometry(
                    board.get("solder_mask_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("color"),
                            c.get("source_count"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-MASK-CANDIDATE",
                        "item": "阻焊颜色候选",
                        "detail": "预计算候选与来源现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _mask_mod.candidate_finding(
                        candidate, board.get("solder_mask"))
            else:
                if not has_candidate:
                    candidate = \
                        _mask_mod.candidate_from_geometry(
                            board.get("solder_mask_geometry"))
                finding = _mask_mod.candidate_finding(
                    candidate, board.get("solder_mask"))
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-MASK-CANDIDATE",
                "item": "阻焊颜色候选",
                "detail": "阻焊候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 solder_mask 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    if "surface_finish_candidate" in board \
            or "surface_finish_geometry" in board:
        # v0.83：表面处理候选只作旁证——unknown/无声明
        # 灰灯、与声明 surface_finish 冲突黄灯、一致不
        # 另报；候选永不产生红灯、不喂券判定（沉金费/
        # OSP·沉金券只按显式声明的 surface_finish）。
        try:
            import surface_finish as _finish_mod
            has_candidate = "surface_finish_candidate" in board
            has_geometry = "surface_finish_geometry" in board
            candidate = board.get("surface_finish_candidate")
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                # （与 via_in_pad v0.76 同纪律）
                computed = _finish_mod.candidate_from_geometry(
                    board.get("surface_finish_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("finish"),
                            c.get("source_count"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-FINISH-CANDIDATE",
                        "item": "表面处理候选",
                        "detail": "预计算候选与来源现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _finish_mod.candidate_finding(
                        candidate, board.get("surface_finish"))
            else:
                if not has_candidate:
                    candidate = \
                        _finish_mod.candidate_from_geometry(
                            board.get("surface_finish_geometry"))
                finding = _finish_mod.candidate_finding(
                    candidate, board.get("surface_finish"))
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-FINISH-CANDIDATE",
                "item": "表面处理候选",
                "detail": "表面处理候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 surface_finish 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    if "board_thickness_candidate" in board \
            or "board_thickness_geometry" in board:
        # v0.85：板厚候选只作旁证——unknown/无声明灰灯、
        # 与声明 board_thickness_mm 冲突黄灯、一致不另
        # 报；候选永不产生红灯、不喂券判定（券只按显式
        # 声明的 board_thickness_mm）。
        try:
            import board_thickness as _thick_mod
            has_candidate = \
                "board_thickness_candidate" in board
            has_geometry = \
                "board_thickness_geometry" in board
            candidate = board.get(
                "board_thickness_candidate")
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                computed = _thick_mod.candidate_from_geometry(
                    board.get("board_thickness_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("thickness_mm"),
                            c.get("source_count"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-THICKNESS-CANDIDATE",
                        "item": "板厚候选",
                        "detail": "预计算候选与来源现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _thick_mod.candidate_finding(
                        candidate,
                        board.get("board_thickness_mm"))
            else:
                if not has_candidate:
                    candidate = \
                        _thick_mod.candidate_from_geometry(
                            board.get(
                                "board_thickness_geometry"))
                finding = _thick_mod.candidate_finding(
                    candidate,
                    board.get("board_thickness_mm"))
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-THICKNESS-CANDIDATE",
                "item": "板厚候选",
                "detail": "板厚候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 board_thickness_mm 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    if "quantity_candidate" in board \
            or "quantity_geometry" in board:
        # v0.87：下单数量候选只作旁证——unknown/无声明
        # 灰灯、与声明 quantity 冲突黄灯、一致不另报；
        # 候选永不产生红灯、不喂券判定（券/样板限量
        # 只按显式声明的 quantity/pieces）。
        try:
            import quantity as _qty_mod
            has_candidate = "quantity_candidate" in board
            has_geometry = "quantity_geometry" in board
            candidate = board.get("quantity_candidate")
            # v0.88：quantity/pieces 双声明冲突或一侧
            # 畸形曾静默取 quantity 与候选比对藏冲突；
            # 别名只要在场就须一致合法，否则灰灯
            _declared_vals = [
                board[k] for k in ("quantity", "pieces")
                if k in board]
            if len(_declared_vals) > 1:
                _parsed = [_qty_mod.parse_quantity(v)
                           for v in _declared_vals]
                declared = _parsed[0] \
                    if None not in _parsed \
                    and len(set(_parsed)) == 1 \
                    else _declared_vals
            elif _declared_vals:
                declared = _declared_vals[0]
            else:
                declared = None
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                computed = _qty_mod.candidate_from_geometry(
                    board.get("quantity_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("quantity"),
                            c.get("source_count"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-QUANTITY-CANDIDATE",
                        "item": "下单数量候选",
                        "detail": "预计算候选与来源现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _qty_mod.candidate_finding(
                        candidate, declared)
            else:
                if not has_candidate:
                    candidate = \
                        _qty_mod.candidate_from_geometry(
                            board.get("quantity_geometry"))
                finding = _qty_mod.candidate_finding(
                    candidate, declared)
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-QUANTITY-CANDIDATE",
                "item": "下单数量候选",
                "detail": "下单数量候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 quantity 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    if "panelization_candidate" in board \
            or "panelization_geometry" in board:
        # v0.89：拼板候选只作旁证——unknown/无声明灰灯、
        # 与声明 panelization 冲突黄灯、一致不另报；
        # 候选永不产生红灯、不喂券判定（捷配不支持
        # 拼版等券判定只按显式声明 panelization/panel/
        # is_panel）。
        try:
            import panelization as _panel_mod
            has_candidate = "panelization_candidate" in board
            has_geometry = "panelization_geometry" in board
            candidate = board.get("panelization_candidate")
            # panelization/panel/is_panel 多处声明只要
            # 在场就须一致合法，否则灰灯不藏冲突
            # （同 v0.88 quantity/pieces 别名纪律）
            _declared_vals = [
                board[k] for k in
                ("panelization", "panel", "is_panel")
                if k in board]
            if len(_declared_vals) > 1:
                _parsed = [_panel_mod.parse_panelization(v)
                           for v in _declared_vals]
                declared = _parsed[0] \
                    if None not in _parsed and all(
                        p == _parsed[0] for p in _parsed) \
                    else _declared_vals
            elif _declared_vals:
                declared = _declared_vals[0]
            else:
                declared = None
            if has_candidate and has_geometry:
                # 双来源并存不静默取预计算候选藏冲突
                computed = _panel_mod.candidate_from_geometry(
                    board.get("panelization_geometry"))

                def _key(c):
                    if not isinstance(c, dict) \
                            or c.get("status") != "candidate":
                        return None
                    return (c.get("is_panel"), c.get("rows"),
                            c.get("cols"), c.get("designs"),
                            c.get("source_count"))
                if _key(candidate) is None \
                        or _key(candidate) != _key(computed):
                    finding = {
                        "level": "unknown",
                        "rule_id": "BRD-PANEL-CANDIDATE",
                        "item": "拼板候选",
                        "detail": "预计算候选与来源现算候选"
                                  "不一致/待确认，双来源冲突"
                                  "待核对，候选不喂券判定",
                        "advice": "只保留一处候选来源后复检",
                        "coupon_impact": "unknown"}
                else:
                    finding = _panel_mod.candidate_finding(
                        candidate, declared)
            else:
                if not has_candidate:
                    candidate = \
                        _panel_mod.candidate_from_geometry(
                            board.get("panelization_geometry"))
                finding = _panel_mod.candidate_finding(
                    candidate, declared)
        except Exception:
            finding = {
                "level": "unknown",
                "rule_id": "BRD-PANEL-CANDIDATE",
                "item": "拼板候选",
                "detail": "拼板候选模块不可用/异常，"
                          "候选待确认，不喂券判定",
                "advice": "声明 panelization 后复检",
                "coupon_impact": "unknown"}
        if finding is not None:
            add(finding["level"], finding["rule_id"],
                finding["item"], finding["detail"],
                finding["advice"], finding["coupon_impact"])

    # 层数上限（v0.97，官网核对 2026-12-31，页面更新 2026-11-17）：
    # 免费打样「层数 1–6 层（FR-4）」。旧版 7 层以上无规则，仅
    # OSP 券匹配在 --coupon osp 时判红；未声明/非法由其它规则灰灯。
    r = rule("PCB-LAYERS-6")
    if not conflicted("PCB-LAYERS-6", r["title"]):
        max_layers = threshold("PCB-LAYERS-6")
        if not isinstance(max_layers, int) or isinstance(max_layers, bool) \
                or max_layers < 1:
            add("unknown", "PCB-LAYERS-6", r["title"],
                "规则阈值类型非法，免费层数范围待确认",
                "修复 rules.toml 后复检", "unknown")
        else:
            layers = _parse_layers(board.get("layers"))
            if layers is None:
                # 原先有工程计数的板仍逐项报告，缺声明时不能按候选判绿或判红。
                if board.get("_layers_candidate_only") is True:
                    add("unknown", "PCB-LAYERS-6", r["title"],
                        "工程 LAYER_PHYS 铜层计数仅为候选，目标板下单层数未确认",
                        "核对目标板叠层后用 --layers 或下单配置声明层数", "unknown")
            elif layers > max_layers:
                add(r["severity"], "PCB-LAYERS-6", r["title"],
                    _fmt(r["message_zh"],
                         f"{layers} 层超出免费打样 1-{max_layers} 层"
                         "（FR-4）范围，券不可用【废券级】",
                         layers=layers, threshold=max_layers),
                    r["fix_hint"], r["voucher_impact"])
            else:
                add("green", "PCB-LAYERS-6", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         f"{layers} 层在免费打样 1-{max_layers} 层"
                         "（FR-4）范围内",
                         layers=layers, threshold=max_layers))

    # 阻焊颜色（v0.96，官网核对 2026-12-31，页面更新 2026-11-17）：
    # 双面板支持杂色；单、四、六层板仅支持绿油（其它颜色券不可用）。
    # 旧版只挡「黑色阻焊 >2 层」黄灯，4/6 层红/蓝/白/紫等与单层
    # 非绿曾判绿假绿。
    r = rule("PCB-BLK-2L")
    if not conflicted("PCB-BLK-2L", r["title"]):
        free_layers = threshold("PCB-BLK-2L")
        if not isinstance(free_layers, int) or isinstance(free_layers, bool) \
                or free_layers < 1:
            add("unknown", "PCB-BLK-2L", r["title"],
                "规则阈值类型非法，阻焊颜色免费范围待确认",
                "修复 rules.toml 后复检", "unknown")
        else:
            layers = _parse_layers(board.get("layers"))
            color_raw = board.get("solder_mask")
            color = _norm_text(color_raw).strip().lower() \
                if isinstance(color_raw, str) else ""
            is_green = "green" in color or "绿" in color
            if not color:
                add("unknown", "PCB-BLK-2L", r["title"],
                    "阻焊颜色未知（下单选项，不在工程文件里），"
                    "无法确认免费范围",
                    "下单时确认颜色与层数组合", "unknown")
            elif color not in _KNOWN_MASK_COLORS:
                add("unknown", "PCB-BLK-2L", r["title"],
                    f"阻焊颜色 {color} 不在已知颜色表内，免费范围待确认",
                    "核对下单选项颜色写法后复检", "unknown")
            elif layers is None:
                add("unknown", "PCB-BLK-2L", r["title"],
                    "层数未知或非法，无法确认阻焊颜色免费范围",
                    "补齐合法层数后复检", "unknown")
            elif is_green and layers <= 6:
                add("green", "PCB-BLK-2L", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         f"{color} / {layers} 层在免费范围内",
                         layers=layers, threshold=free_layers,
                         color=color))
            elif is_green:
                add("unknown", "PCB-BLK-2L", r["title"],
                    f"层数 {layers} 超出免费打样 1-6 层（FR-4）范围，"
                    "阻焊颜色/免费结论待确认",
                    "核对下单层数与券的适用层数后复检", "unknown")
            elif layers == free_layers:
                add("green", "PCB-BLK-2L", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         f"{color} / {layers} 层在免费范围内",
                         layers=layers, threshold=free_layers,
                         color=color))
            elif layers in (1, 4, 6):
                add(r["severity"], "PCB-BLK-2L", r["title"],
                    _fmt(r["message_zh"],
                         f"官网核对：双面板支持杂色，单、四、六层板仅"
                         f"支持绿油；{color} / {layers} 层不在免费范围，"
                         "券不可用【废券级】",
                         layers=layers, threshold=free_layers,
                         color=color),
                    r["fix_hint"], r["voucher_impact"])
            else:
                add("unknown", "PCB-BLK-2L", r["title"],
                    f"层数 {layers} 不在免费打样常见档（1/2/4/6 层）或"
                    "超出 1-6 层范围，阻焊颜色免费范围待确认",
                    "核对下单层数与券的适用层数后复检", "unknown")

    # 表面处理 / 沉金费：保留 v1.99.97 的规则ID与红黄灰约定；
    # 仅以明确精确声明标记工艺范围，隔离真实ENIG账单/快照，防止
    # HASL 黄灯继承沉金收费和数值。工程候选不升级为下单声明。
    from surface_finish import normalize_declared_finish
    finish_raw = board.get("surface_finish")
    declared_finish = normalize_declared_finish(finish_raw)
    r = rule("PCB-ENIG-FEE")
    if not conflicted("PCB-ENIG-FEE", r["title"]):
        enig_raw = threshold("PCB-ENIG-FEE")
        enig = enig_raw.strip().upper() if isinstance(enig_raw, str) else ""
        finish = _norm_text(finish_raw).strip().upper() \
            if isinstance(finish_raw, str) else ""
        if normalize_declared_finish(enig_raw) != "enig":
            add("unknown", "PCB-ENIG-FEE", r["title"],
                "规则阈值类型非法或非 ENIG，表面处理费用待确认",
                "修复 rules.toml 后复检", "unknown")
        elif declared_finish == "enig":
            add(r["severity"], "PCB-ENIG-FEE", r["title"],
                _fmt(r["message_zh"],
                     "沉金工艺费实收待结算页核实：官网 65083 政策为符合限定沉金券范围（2–4/6 层、沉金面积 ≤20% 等）应抵扣至 0 元；本仓 2026-12-29 记录口径 2 层 ¥30/4 层 ¥40/6 层 ¥50 未找到官网页面出处，未证账号结算——不判已确定收费或 0 元",
                     finish=finish, threshold=enig),
                r["fix_hint"], r["voucher_impact"], finish_scope="enig")
        elif declared_finish in ("hasl", "hasl_lead", "hasl_leadfree"):
            add("yellow", "PCB-ENIG-FEE", r["title"],
                f"表面处理 {finish} 为喷锡（HASL）：官网 2026-08-07 通知与 2026-11-17 免费打样规则 Q6 显示喷锡不属免费打样范围、按付费订单处理（不等同所有账户券作废）；喷锡费用与券资格待结算页/官方确认",
                "按实际喷锡订单和券面核费；工艺要求允许时才另评估 OSP，不预判金额",
                "unknown", finish_scope="hasl")
        elif declared_finish == "enepig":
            add("unknown", "PCB-ENIG-FEE", r["title"],
                f"表面处理 {finish} 为 ENEPIG（镍钯金），并非沉金 ENIG；未获中国免费打样支持或价格证据，费用与券资格待确认",
                "核对下单页表面处理选项、券面与结算价格后复检",
                "unknown", finish_scope="enepig")
        elif finish == "镍钯金":
            # v1.99.97 已有此范围灰提示；仅凭泛称不能自动认定明确
            # ENEPIG 订单选项或不匹配所选券。
            add("unknown", "PCB-ENIG-FEE", r["title"],
                f"表面处理 {finish} 可能涉及 ENEPIG 或其他镍钯金工艺，明确工艺、接单选项、免费范围与价格待确认",
                "核对下单页明确工艺、券面与结算价格后复检", "unknown")
        elif declared_finish == "osp":
            add("green", "PCB-ENIG-FEE", r["title"],
                _fmt(r.get("message_zh_ok"), f"{finish} 属免费打样常规工艺，未见额外工艺费规则风险（实际券资格与结算以下单页为准）",
                     finish=finish, threshold=enig))
        elif finish:
            add("unknown", "PCB-ENIG-FEE", r["title"],
                f"表面处理 {finish} 不在已核对的 OSP/沉金/喷锡工艺范围内，费用待确认",
                "核对下单选项表面处理写法后复检", "unknown")
        else:
            add("unknown", "PCB-ENIG-FEE", r["title"],
                "表面处理未知（下单选项，不在工程文件里），沉金工艺费风险待确认",
                "下单时确认表面处理；沉金是否抵扣至 0 元以结算页为准（政策允许，实际结算未证）", "unknown")

    # 沉金面积 ≤20% 与单面板（v1.00，官网核对 2026-12-31，页面
    # 更新 2026-11-17）：沉金券「沉金面积 ≤ 整板 20%」；Q7 超出
    # 则不享受免费、单面板不支持沉金免费。面积比例不在工程文件
    # 里：JSON/MCP 声明 enig_area_ratio（0–100 百分比）才判；
    # 未声明不新增灰灯（PCB-ENIG-FEE 黄灯、impact unknown：政策允许
    # 抵扣至 0，实际结算待核，不计入加钱项）。
    r = rule("PCB-ENIG-AREA")
    if not conflicted("PCB-ENIG-AREA", r["title"]):
        max_pct = _to_float(threshold("PCB-ENIG-AREA"))
        is_enig = declared_finish == "enig"
        if max_pct is None or max_pct <= 0:
            add("unknown", "PCB-ENIG-AREA", r["title"],
                "规则阈值类型非法，沉金面积上限待确认",
                "修复 rules.toml 后复检", "unknown")
        elif is_enig:
            layers = _parse_layers(board.get("layers"))
            ratio_raw = board.get("enig_area_ratio")
            if layers == 1:
                reason = "单面板不支持沉金免费"
                add(r["severity"], "PCB-ENIG-AREA", r["title"],
                    _fmt(r["message_zh"],
                         f"官网核对：{reason}，沉金券不享受免费【废券级】",
                         reason=reason, threshold=max_pct),
                    r["fix_hint"], r["voucher_impact"])
            elif ratio_raw is not None:
                import coupons as _enig_coupons
                ratio = _enig_coupons.parse_enig_area_ratio(ratio_raw)
                if ratio is None:
                    add("unknown", "PCB-ENIG-AREA", r["title"],
                        f"enig_area_ratio 声明无法识别或越界"
                        f"（{repr(ratio_raw)[:40]}；应为 0–100 百分比"
                        "数值），沉金面积是否 ≤20% 待确认",
                        "改为 0–100 的百分比数值（如 15 或 \"15%\"）后复检",
                        "unknown")
                elif ratio > max_pct + EPS:
                    reason = (f"沉金面积 {ratio:g}% 超整板 "
                              f"{max_pct:g}%")
                    add(r["severity"], "PCB-ENIG-AREA", r["title"],
                        _fmt(r["message_zh"],
                             f"官网核对：{reason}，沉金券不享受免费"
                             "【废券级】",
                             reason=reason, ratio=ratio,
                             threshold=max_pct),
                        r["fix_hint"], r["voucher_impact"])
                else:
                    add("green", "PCB-ENIG-AREA", r["title"],
                        _fmt(r.get("message_zh_ok"),
                             f"沉金面积 {ratio:g}% ≤ 整板 {max_pct:g}%"
                             "（官网核对 2026-12-31）",
                             ratio=ratio, threshold=max_pct))

    # 板厚免费范围（v0.95，嘉立创免费打样规则 2026-11-17 更新页）：
    # 板厚 0.8-1.6mm，4 层和 6 层只能是 1.6mm 板厚。只认显式声明
    # board_thickness_mm（候选旁证永不喂券）；未声明时由入口层
    # ORDER-PARAMS 灰灯负责，check() 不重复报，保持旧输入兼容。
    r = rule("PCB-THICK-FREE")
    if not conflicted("PCB-THICK-FREE", r["title"]):
        pair = threshold("PCB-THICK-FREE")
        bounds_ok = (isinstance(pair, list) and len(pair) == 2
                     and all(_is_finite_number(x) and x > 0 for x in pair)
                     and pair[0] <= pair[1])
        has_key = "board_thickness_mm" in board or "thickness_mm" in board
        raw_t = board.get("board_thickness_mm")
        if raw_t is None:
            raw_t = board.get("thickness_mm")
        # 板厚只认数值类型（字符串 "1.6"/bool/容器都算非法，
        # 与 order_params 输入文件校验同口径）；layers 仍沿用
        # _parse_layers 的数字字符串宽容。
        t = float(raw_t) if isinstance(raw_t, (int, float)) \
            and not isinstance(raw_t, bool) \
            and _is_finite_number(raw_t) else None
        layers = _parse_layers(board.get("layers"))
        if not bounds_ok:
            add("unknown", "PCB-THICK-FREE", r["title"],
                "规则阈值类型非法，板厚免费范围待确认",
                "修复 rules.toml 后复检", "unknown")
        elif not has_key:
            pass  # 未声明板厚：入口层 ORDER-PARAMS 已灰灯
        elif raw_t is None:
            add("unknown", "PCB-THICK-FREE", r["title"],
                "板厚未声明（空值），免费板厚范围待确认",
                "用 --board-thickness 声明板厚后复检", "unknown")
        elif t is None or not (THICK_VALID_MIN_MM <= t
                               <= THICK_VALID_MAX_MM):
            add("unknown", "PCB-THICK-FREE", r["title"],
                f"板厚值非法或超出合理界（{THICK_VALID_MIN_MM:g}-"
                f"{THICK_VALID_MAX_MM:g}mm），免费板厚范围待确认",
                "修正板厚后复检", "unknown")
        elif layers is None or layers > 6:
            add("unknown", "PCB-THICK-FREE", r["title"],
                f"层数 {layers if layers is not None else '未知/非法'} "
                "不在免费打样 1-6 层（FR-4）范围内或待确认，"
                "板厚免费范围待确认",
                "补齐层数后复检", "unknown")
        else:
            lo, hi = float(pair[0]), float(pair[1])
            only_hi = layers in (4, 6)
            in_range = abs(t - hi) <= EPS if only_hi \
                else (lo - EPS <= t <= hi + EPS)
            if in_range:
                add("green", "PCB-THICK-FREE", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         f"板厚 {t:g}mm 在免费打样范围"
                         f"（{lo:g}-{hi:g}mm；4/6 层仅 {hi:g}mm）内"
                         f"（{layers} 层），此项合规，"
                         "其余免费条件另看其它规则",
                         thickness=t, layers=layers, lo=lo, hi=hi,
                         threshold=hi),
                    "", "none")
            else:
                add(r["severity"], "PCB-THICK-FREE", r["title"],
                    _fmt(r["message_zh"],
                         f"板厚 {t:g}mm 不在免费打样范围"
                         f"（{lo:g}-{hi:g}mm；4 层和 6 层只能 "
                         f"{hi:g}mm 板厚），券不可用【废券级】",
                         thickness=t, layers=layers, lo=lo, hi=hi,
                         threshold=hi),
                    r["fix_hint"], r["voucher_impact"])

    # 阻抗（v0.99，官网核对 2026-12-31，页面更新 2026-11-17）：
    # 免费打样「阻抗：不支持」；Q5 排查顺序「6 层是否勾了阻抗」；
    # 6 层工艺条件「不需要阻抗」。下单选项不在工程文件里：JSON/
    # MCP 声明 impedance 才判，未声明不新增灰灯（声明式口径同
    # via_in_pad）。
    r = rule("PCB-IMPEDANCE")
    if not conflicted("PCB-IMPEDANCE", r["title"]):
        if "impedance" in board and board.get("impedance") is not None:
            import coupons as _imped_coupons
            imp = _imped_coupons.parse_impedance(board.get("impedance"))
            if imp is True:
                add(r["severity"], "PCB-IMPEDANCE", r["title"],
                    _fmt(r["message_zh"],
                         "官网核对：免费打样不支持阻抗；已声明需要"
                         "阻抗控制，券不可用【废券级】"),
                    r["fix_hint"], r["voucher_impact"])
            elif imp is False:
                add("green", "PCB-IMPEDANCE", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         "未要求阻抗（官网核对：免费打样不支持阻抗）"))
            else:
                add("unknown", "PCB-IMPEDANCE", r["title"],
                    "impedance 声明无法识别（应 true/false），"
                    "是否要求阻抗待确认",
                    "改为 true/false 后复检", "unknown")

    # 盘中孔（v1.02 官网核对分层：6 层及以上标配免费，双面/四层收费）
    r = rule("PCB-VIA-IN-PAD")
    if not conflicted("PCB-VIA-IN-PAD", r["title"]):
        via = _norm_bool(board.get("via_in_pad"))
        if via is True:
            _via_layers = _parse_layers(board.get("layers"))
            if _via_layers is not None and _via_layers >= 6:
                add("green", "PCB-VIA-IN-PAD", r["title"],
                    _fmt(r.get("message_zh_ok"),
                         "需要盘中孔；6 层及以上盘中孔为出厂标配且免费"
                         "（官网核对 2026-12-16），不构成废券项"))
            elif _via_layers in (2, 4):
                add(r["severity"], "PCB-VIA-IN-PAD", r["title"],
                    _fmt(r["message_zh"],
                         "需要盘中孔；双面/四层板盘中孔属收费服务项"
                         "（官网 2026-12-22 通知暂停接单），"
                         "免费券失效【废券级】"),
                    r["fix_hint"], r["voucher_impact"])
            elif _via_layers == 1:
                add("unknown", "PCB-VIA-IN-PAD", r["title"],
                    "单面板盘中孔无标准口径，待确认",
                    "确认工艺路线后复检", "unknown")
            else:
                add("unknown", "PCB-VIA-IN-PAD", r["title"],
                    "盘中孔层数口径待确认（仅 6 层及以上免费标配、"
                    "双面/四层收费已核对），不判红不假绿",
                    "声明板子层数（layers）后复检", "unknown")
        elif via is None and "via_in_pad" in board:
            add("unknown", "PCB-VIA-IN-PAD", r["title"], "盘中孔状态无法确认",
                "导出工程后复核", "unknown")
        if "via_in_pad_candidate" in board \
                or "via_in_pad_geometry" in board:
            # v0.75：盘中孔几何候选只作旁证——unknown/无
            # 声明灰灯、与声明冲突黄灯、一致不另报；候选
            # 永不产生红灯、不喂券判定（券只按声明值）。
            declared = via if via is not None else (
                "malformed" if board.get("via_in_pad") is not None
                else None)
            try:
                import via_in_pad as _via_mod
                has_candidate = "via_in_pad_candidate" in board
                has_geometry = "via_in_pad_geometry" in board
                candidate = board.get("via_in_pad_candidate")
                if has_candidate and has_geometry:
                    # 双来源并存曾静默取预计算候选、藏掉
                    # 几何现算的冲突黄灯（v0.76）：两边
                    # 不一致/任一待确认一律灰灯
                    computed = _via_mod.candidate_from_geometry(
                        board.get("via_in_pad_geometry"))
                    def _key(c):
                        if not isinstance(c, dict) \
                                or c.get("status") != "candidate":
                            return None
                        return (c.get("via_in_pad"),
                                c.get("full_count"),
                                c.get("partial_count"))
                    if _key(candidate) is None \
                            or _key(candidate) != _key(computed):
                        finding = {
                            "level": "unknown",
                            "rule_id": "PCB-VIA-IN-PAD-CANDIDATE",
                            "item": "盘中孔几何候选",
                            "detail": "预计算候选与几何现算候选"
                                      "不一致/待确认，双来源冲突"
                                      "待核对，候选不喂券判定",
                            "advice": "只保留一处候选来源后复检",
                            "coupon_impact": "unknown"}
                    else:
                        finding = _via_mod.candidate_finding(
                            candidate, declared)
                else:
                    if not has_candidate:
                        candidate = _via_mod.candidate_from_geometry(
                            board.get("via_in_pad_geometry"))
                    finding = _via_mod.candidate_finding(
                        candidate, declared)
            except Exception:
                finding = {
                    "level": "unknown",
                    "rule_id": "PCB-VIA-IN-PAD-CANDIDATE",
                    "item": "盘中孔几何候选",
                    "detail": "盘中孔候选模块不可用/异常，"
                              "候选待确认，不喂券判定",
                    "advice": "声明 via_in_pad 后复检",
                    "coupon_impact": "unknown"}
            if finding is not None:
                add(finding["level"], finding["rule_id"],
                    finding["item"], finding["detail"],
                    finding["advice"], finding["coupon_impact"])

    if mode == "smt_econ":
        bga_rule, pin_rule, pkg_rule = (rule("SMT-BGA-04"), rule("SMT-PIN-04"),
                                        rule("SMT-PKG-MICRO"))
        bga_min = _to_float(threshold("SMT-BGA-04"))
        pin_min = _to_float(threshold("SMT-PIN-04"))
        micro_raw = threshold("SMT-PKG-MICRO")
        micro = {_norm_pkg(p) for p in micro_raw} \
            if isinstance(micro_raw, list) and micro_raw else None
        # 阈值非法（手写规则集绕过 load 校验时）灰灯，不静默跳过
        for rid, thr, rule_obj in (("SMT-BGA-04", bga_min, bga_rule),
                                   ("SMT-PIN-04", pin_min, pin_rule),
                                   ("SMT-PKG-MICRO", micro, pkg_rule)):
            if thr is None:
                add("unknown", rid, rule_obj["title"],
                    "规则阈值类型非法，经济型 SMT 适配待确认",
                    "修复 rules.toml 后复检", "unknown")
        comps_raw = board.get("components")
        if not isinstance(comps_raw, list) or not comps_raw:
            add("unknown", "IR-COMP-UNKNOWN", "元件封装/间距",
                "无元件信息，无法确认经济型 SMT 适配",
                "补齐 components 后复检", "unknown")
            comps_raw = []
        conflict_reported = set()
        unchecked, bad_entries = [], 0
        for comp in comps_raw:
            if not isinstance(comp, dict):
                bad_entries += 1
                continue
            name = comp.get("name", "未命名元件")
            if not isinstance(name, str):
                name = str(name)[:100]
            seen = False
            pitch = _to_float(comp.get("bga_pitch_mm"))
            if "bga_pitch_mm" in comp:
                seen = True
                if pitch is None or pitch <= 0 or pitch > 10:
                    add("unknown", "SMT-BGA-04",
                        f"{bga_rule['title']} · {name}",
                        f"球距数据非法（{_safe_repr(comp.get('bga_pitch_mm'))}），待确认",
                        "补齐合法球距（mm）后复检", "unknown")
                elif "SMT-BGA-04" in conflicts:
                    if "SMT-BGA-04" not in conflict_reported:
                        conflicted("SMT-BGA-04", bga_rule["title"])
                        conflict_reported.add("SMT-BGA-04")
                # v1.01 官网核对：BGA 球径间距＜0.5mm 不支持经济型
                # （恰 0.5 支持），pitch < threshold − EPS 判红
                elif bga_min is not None and pitch < bga_min - EPS:
                    add(bga_rule["severity"], "SMT-BGA-04",
                        f"{bga_rule['title']} · {name}",
                        _fmt(bga_rule["message_zh"],
                             f"球距 {pitch:g}mm < {bga_min}mm，经济型 SMT 不支持；"
                             "制板券/盲盒券资格、扇出与是否需盘中孔或 HDI 须另证",
                             pitch=pitch, threshold=bga_min),
                        bga_rule["fix_hint"], bga_rule["voucher_impact"])
            pin = _to_float(comp.get("pin_pitch_mm"))
            if "pin_pitch_mm" in comp:
                seen = True
                if pin is None or pin <= 0 or pin > 10:
                    add("unknown", "SMT-PIN-04",
                        f"{pin_rule['title']} · {name}",
                        f"引脚间距数据非法（{_safe_repr(comp.get('pin_pitch_mm'))}），待确认",
                        "补齐合法引脚间距（mm）后复检", "unknown")
                elif "SMT-PIN-04" in conflicts:
                    if "SMT-PIN-04" not in conflict_reported:
                        conflicted("SMT-PIN-04", pin_rule["title"])
                        conflict_reported.add("SMT-PIN-04")
                elif pin_min is not None and pin < pin_min - EPS:
                    add(pin_rule["severity"], "SMT-PIN-04",
                        f"{pin_rule['title']} · {name}",
                        _fmt(pin_rule["message_zh"],
                             f"引脚间距 {pin:g}mm < {pin_min}mm，经济型 SMT 不支持；"
                             "制板券/盲盒券影响须另证",
                             pin=pin, threshold=pin_min),
                        pin_rule["fix_hint"], pin_rule["voucher_impact"])
            if "package" in comp and comp.get("package") not in (None, ""):
                seen = True
                pkg = _norm_pkg(comp.get("package"))
                if not pkg:
                    unchecked.append(name)
                elif ("BGA" in pkg or "WLCSP" in pkg) \
                        and "bga_pitch_mm" not in comp:
                    # v0.62 对抗猎杀：只声明 BGA/WLCSP 封装、无
                    # 球距数据时曾静默全绿——0.4mm 球距正是废券
                    # 事故本体，球距未知必须灰灯不假绿。
                    add("unknown", "SMT-BGA-04",
                        f"{bga_rule['title']} · {name}",
                        f"封装 {pkg} 为球栅阵列但缺 bga_pitch_mm "
                        "球距数据，经济型 SMT 是否支持待确认",
                        "补齐球距（mm）后复检；官网经济型 SMT 小于0.5mm 不支持，"
                        "扇出及制板券/盲盒券另核", "unknown")
                elif micro is not None and pkg in micro:
                    if "SMT-PKG-MICRO" in conflicts:
                        if "SMT-PKG-MICRO" not in conflict_reported:
                            conflicted("SMT-PKG-MICRO", pkg_rule["title"])
                            conflict_reported.add("SMT-PKG-MICRO")
                    else:
                        add(pkg_rule["severity"], "SMT-PKG-MICRO",
                            f"{pkg_rule['title']} · {name}",
                            _fmt(pkg_rule["message_zh"],
                                 f"{pkg} 小于 0402，经济型 SMT 不支持；"
                                 "制板券/盲盒券影响须另证", pkg=pkg),
                            pkg_rule["fix_hint"], pkg_rule["voucher_impact"])
            if "package_pitch_candidate" in comp:
                # v0.73：FOOTPRINT 几何间距候选只作旁证——
                # unknown/无声明 pitch 灰灯、与声明冲突
                # 黄灯，不取较小者冒充，SMT 判定仍只按
                # 上面显式声明的 bga/pin pitch。
                seen = True
                candidate = comp.get("package_pitch_candidate")
                kind = candidate.get("kind") \
                    if isinstance(candidate, dict) else None
                if kind == "ball_pitch_candidate":
                    declared = comp.get("bga_pitch_mm")
                elif kind in ("pin_pitch_candidate",
                              "pad_spacing_candidate"):
                    declared = comp.get("pin_pitch_mm")
                else:
                    declared = comp.get("bga_pitch_mm")
                    if declared is None:
                        declared = comp.get("pin_pitch_mm")
                try:
                    import package_pitch
                    finding = package_pitch.candidate_finding(
                        candidate, declared, name)
                except Exception:
                    finding = {
                        "level": "unknown",
                        "rule_id": "SMT-PITCH-CANDIDATE",
                        "item": f"封装几何间距候选 · {name}",
                        "detail": "间距候选模块不可用/异常，"
                                  "候选待确认，不喂 SMT 判定",
                        "advice": "按数据手册声明 pitch 后复检",
                        "coupon_impact": "unknown"}
                if finding is not None:
                    add(finding["level"], finding["rule_id"],
                        finding["item"], finding["detail"],
                        finding["advice"],
                        finding["coupon_impact"])
            if not seen:
                unchecked.append(name)
        if bad_entries:
            add("unknown", "IR-COMP-UNKNOWN", "元件封装/间距",
                f"{bad_entries} 条元件记录格式非法，未参与检查，"
                "经济型 SMT 适配待确认",
                "修复 components 数据后复检", "unknown")
        if unchecked:
            add("unknown", "IR-COMP-UNKNOWN", "元件封装/间距",
                f"{len(unchecked)} 个元件没有可识别的封装/间距信息"
                f"（{', '.join(unchecked[:5])}），经济型 SMT 适配待确认",
                "补齐封装/间距属性后复检", "unknown")
    return out


def smt_service_findings(board, rules=None):
    """复用正式三项元件服务红线，供独立账单与券种接口调用。

    只传元件清单，过滤其余 PCB 条件；不从球距推断布线或制板券。
    使用和 check 同一规则集、数值验证与严格小于阈值（EPS 表示容差）。
    规则冲突/规则不可用、组件缺项照常待确认；不声称整单 SMT 准入。
    """
    comps = board.get("components") if isinstance(board, dict) else None
    missing_declarations = []
    if isinstance(comps, list):
        # 几何间距候选从来不是元件间距声明。只有候选的组件不能因
        # 正式 checker 对候选另列灰灯，而在独立服务筛查中被误当已查。
        # 普通已声明的 EIA 两端元件尺寸（例如 0402/0603）不能因
        # 两个 PAD 的 pin 候选而被当成 IC 引脚间距检查对象。
        passive_sizes = {"01005", "0201", "0402", "0603", "0805", "1008",
                         "1206", "1210", "1218", "1812", "2010", "2512"}
        for c in comps:
            if not isinstance(c, dict):
                continue
            candidate = c.get("package_pitch_candidate")
            kind = candidate.get("kind") if isinstance(candidate, dict) else None
            if kind not in ("pin_pitch_candidate", "ball_pitch_candidate"):
                continue
            pkg = _norm_pkg(c.get("package"))
            declared_key = ("bga_pitch_mm" if kind == "ball_pitch_candidate"
                            else "pin_pitch_mm")
            if declared_key in c:
                continue  # 实际对应声明由正式规则解析，候选不能覆盖其结果。
            if ("BGA" in pkg or "WLCSP" in pkg) and "bga_pitch_mm" in c:
                continue  # 明示球栅封装的实有球距声明不被错误 pin 候选取代。
            if kind == "pin_pitch_candidate" and pkg in passive_sizes:
                continue  # 已声明普通片式封装仅适用封装尺寸红线。
            missing_declarations.append({
                "level": "unknown", "rule_id": "SMT-PITCH-CANDIDATE",
                "item": "经济型 SMT 元件间距声明",
                "detail": "存在球距/引脚间距几何候选，但缺实际球距或引脚间距声明；"
                          "候选不是声明，服务筛查待确认",
                "advice": "按真实器件规格补齐声明，候选不用于判定准入",
                "coupon_impact": "unknown"})
        comps = [{k: v for k, v in c.items() if k != "package_pitch_candidate"}
                 if isinstance(c, dict) else c for c in comps]
    relevant = SMT_SERVICE_RULE_IDS | {"IR-COMP-UNKNOWN", "RULES-LOAD-ERR"}
    rows = [f for f in check({"components": comps}, mode="smt_econ", rules=rules)
            if f["rule_id"] in relevant]
    return rows + missing_declarations


def scoped_check_mode(mode, coupon_type):
    """申请 SMT 盲盒匹配时，即使 PCB-only 也需该服务的独立红线核验。
    仅检查服务限制，不把它当实有券面费率或制板优惠券资格。
    """
    return "smt_econ" if coupon_type == "smt" and mode == "pcb_only" else mode


def extraction_summary(ir):
    """v1.31（dot 14:46「MCP 缺同结构 extraction」）：工程输入返回与 CLI
    --json 完全同结构的提取率统计；JSON 输入 ir=None 返回 None 不冒充
    已提取。rate/records/by_type 只是提取完整度，不是识别准确率。"""
    if ir is None:
        return None
    s = ir.get("stats") or {}
    out = {
        "rate": s.get("extraction_rate"),
        "extracted_records": s.get("extraction_extracted_records"),
        "total_records": s.get("extraction_total_records"),
        "by_type": s.get("extraction_by_type") or {},
        "denominator": s.get("extraction_denominator"),
    }
    # Additional source-only evidence: not a finding or order parameter.
    key = "legacy_array_r_fill_source_evidence"
    if key in ir:
        out[key] = ir[key]
    # Source layer evidence is not an order declaration or finding.
    key = "native_copper_layer_source_evidence"
    if key in ir:
        out[key] = ir[key]
    # Full source-segment evidence is in BoardIR; bounded cross-entry receipt only.
    key = "native_line_source_geometry_evidence"
    if key in ir:
        import native_line_evidence
        out[key] = native_line_evidence.summary(ir[key])
    # Nominal old native via receipt is separate from real/main via geometry.
    key = "native_legacy_via_source_geometry_evidence"
    if key in ir:
        import native_line_evidence
        out[key] = native_line_evidence.legacy_via_summary(ir[key])
    key = "native_unrepresented_suture_via_source_geometry_evidence"
    if key in ir:
        import native_line_evidence
        out[key] = native_line_evidence.migrated_suture_summary(ir[key])
    key = "native_modern_pcb_source_evidence"
    if key in ir:
        import native_modern_pcb_source_evidence
        out[key] = native_modern_pcb_source_evidence.summary(ir[key])
    return out


def report(board: dict, results: list[dict],
           rules_version: str = RULE_VERSION,
           cost_breakdown: dict = None, line_width_review=None) -> str:
    """中文报告：结论 + 下单参数溯源 + findings 明细 +
    「不能白嫖的部分」节（v0.20，cost_breakdown 未传时
    按 results 现算，价格 unknown 不编造）。"""
    icon = {"red": "🔴", "yellow": "🟡", "green": "🟢", "unknown": "⚪"}
    results = [r if isinstance(r, dict) and r.get("level") in icon
               else {"level": "unknown", "rule_id": "INVALID-FINDING",
                     "item": "检查结果", "detail": "结果条目非法，待确认",
                     "advice": "", "coupon_impact": "unknown"}
               for r in (results or [])]
    if not results:
        worst, verdict = "unknown", "无检查结果，结论待确认"
    elif any(r["level"] == "red" for r in results):
        worst = "red"
        # v0.42：DRC/电路红灯是可制造性问题，不等于废券/付费；
        # 只有废券级/加钱项红灯才说免费券失效。
        if any(r["level"] == "red" and r.get("coupon_impact") in
               ("voucher_void", "surcharge") for r in results):
            verdict = "免费券大概率失效 / 必须改版或付费"
        elif any(r["level"] == "red" and r.get("rule_id") in
                 SMT_SERVICE_RULE_IDS for r in results):
            verdict = "经济型 SMT 不支持（券面与其他工艺待确认，不等于制板券失效）"
            if any(r["level"] == "red" and r.get("rule_id") not in
                   SMT_SERVICE_RULE_IDS for r in results):
                verdict += "；另有红灯，逐项复检"
        else:
            verdict = ("有电路/可制造性红灯，必须改版后复检"
                       "（不等于废券或必须付费）")
    elif any(r["level"] == "unknown" for r in results):
        worst, verdict = "unknown", "有待确认项，补齐数据后复检"
    elif any(r["level"] == "yellow" for r in results):
        worst = "yellow"
        verdict = ("有额外自付项待确认；券资格与实际结算以下单页为准" if any(
            r["level"] == "yellow" and r.get("coupon_impact")
            == "surcharge" for r in results)
            else "有黄灯，按明细复核；不等于确认加钱或券适用")
    else:
        worst, verdict = "green", "本次已检查范围内未报告红、灰或黄灯；实际券资格、费用、服务、下单、制造与电气须分别核实"
    board_name = safe_text(board.get("name") or "未命名板")[:200] \
        if isinstance(board, dict) else "未命名板"
    lines = [f"CouponGuard 报告 — {board_name}"
             f"（规则 {safe_text(rules_version)}）",
             f"结论：{icon[worst]} {verdict}", ""]
    if line_width_review is not None:
        from source_nominal_width_review import format_composite_status
        lines[1:2] = [
            f"综合状态：{format_composite_status(worst == 'red')}",
            f"基础审查结论（不含独立名义线宽）：{icon[worst]} {verdict}"]
    provenance = board.get("_order_provenance") \
        if isinstance(board, dict) else None
    if isinstance(provenance, dict) and provenance:
        labels = {"solder_mask": "阻焊颜色", "surface_finish": "表面处理",
                   "layers": "层数", "board_thickness_mm": "板厚"}
        parts = []
        for field, label in labels.items():
            entry = provenance.get(field) or {}
            val = entry.get("value")
            shown = "缺失" if val is None else \
                f"{val:g}mm" if field == "board_thickness_mm" \
                and isinstance(val, (int, float)) else safe_text(val)
            parts.append(f"{label}={shown}"
                         f"（{safe_text(entry.get('source', '?'))}）")
        lines.append("下单参数溯源：" + "；".join(parts))
        lines.append("")
    for r in results:
        lines.append(f"{icon[r['level']]} [{safe_text(r.get('rule_id', ''))}] "
                     f"{safe_text(r.get('item', ''))}："
                     f"{safe_text(r.get('detail', ''))}")
        if r.get("advice"):
            lines.append(f"   建议：{safe_text(r['advice'])}")
    # 不能白嫖的部分（v0.20）：纯白嫖判定 + 废券/加钱清单 +
    # 待确认项 + 给 AI 的一句话。模块缺失时如实灰灯说明，
    # 不静默省略让调用方误以为可免费。
    try:
        import cost_breakdown as _cb
        breakdown = cost_breakdown if isinstance(
            cost_breakdown, dict) else _cb.build_cost_breakdown(results)
        lines.append(_cb.format_cost_breakdown(breakdown))
    except ImportError:
        lines.append("\n不能白嫖的部分\n纯白嫖判定：⚪ 待确认"
                     "（找不到 cost_breakdown.py，费用清单未生成）")
    return "\n".join(lines)


def ir_summary(ir: dict) -> str:
    """BoardIR 人读摘要：文档、元件、能提取的板级参数与待确认项。"""
    stats, board = ir["stats"], ir["board"]
    lines = [f"BoardIR — 工程 {safe_text(ir['project']['name'])}"
             f"（{safe_text(ir['schema'])}）",
             f"文档 {stats['documents']} 个，元件记录 {stats['components']} 条，"
             f"归约后记录 {stats['records_resolved']} 条，坏行 {stats['bad_lines']} 行"]
    rate = stats.get("extraction_rate")
    if rate is None:
        lines.append("提取率：⚪ 无目标记录，提取率待确认"
                     "（分母 0 不报 0% 也不报 100%）")
    else:
        lines.append(
            f"提取率：{rate:.1%}（已提取 "
            f"{stats.get('extraction_extracted_records')}/目标记录 "
            f"{stats.get('extraction_total_records')}；分母只含"
            "元件/网络/走线/焊盘/过孔/弧线/引脚/板框/图层等"
            "目标记录，未提取类型按 0/n 计，"
            "不含辅助记录）")
    for d in ir["documents"]:
        lines.append(f"  - [{safe_text(d['kind'])}] {safe_text(d['path'])}"
                     + (f"（{safe_text(d['doc_type'])}）"
                        if d["doc_type"] else ""))
    if board["width_mm"] is not None:
        lines.append(f"板框（估算）：{board['width_mm']:g}x{board['height_mm']:g}mm"
                     f"（{safe_text(board['outline']['method'])}）")
    else:
        lines.append("板框：⚪ 未提取到，待确认")
    cand = board["layers_candidate"]
    lines.append(f"层数：⚪ 待确认（候选：LAYER_PHYS 铜层 "
                 f"{cand.get('layer_phys_copper_count')}，实际用到的铜层代码 "
                 f"{cand.get('copper_layer_codes_used') or cand.get('epru_copper_layer_codes_used')}）")
    if "nets" in ir or "traces" in ir:
        lines.append(f"网络 {len(ir.get('nets') or [])} 个，走线 "
                     f"{len(ir.get('traces') or [])} 条，焊盘 "
                     f"{len(ir.get('pads') or [])} 个，过孔 "
                     f"{len(ir.get('vias') or [])} 个"
                     "（.epru 候选布局提取，完整性待确认）")
    for u in ir["unknowns"]:
        lines.append(f"  ⚪ 待确认 {safe_text(u['field'])}："
                     f"{safe_text(u['reason'])}")
    for w in ir["warnings"]:
        lines.append(f"  ⚠️ {safe_text(w['source'])}:{w['line']} "
                     f"{safe_text(w['message'])}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="CouponGuard 免费打样工艺风险检查器")
    ap.add_argument("--version", action="version",
                    version=f"CouponGuard {__version__}"
                            f"（规则 {RULE_VERSION}）",
                    help="输出工具版本与规则版本后退出")
    ap.add_argument("input", nargs="?", default=None,
                    help="板子参数 JSON，或 .eprj3 工程目录 / .eprj3 索引 / .epcb2 / .esch2 / .epru / .epro 工程包")
    ap.add_argument("--coupons", action="store_true",
                    help="列嘉立创券种目录（OSP/沉金/通用/彩印/"
                         "元器件/SMT/3D打印/CNC/活动券）后退出")
    ap.add_argument("--coupon", default=None, metavar="TYPE",
                    help="按所选券种判定适用/不适用/待确认"
                         "（osp/enig/general/color_silkscreen/lcsc/"
                         "smt/3d_print/cnc/event/jiepei240/jiepei400/"
                         "jiepei600，--coupons 看目录）")
    ap.add_argument("--source-outline-material", action="append", metavar="MATERIAL",
                    help="源名义板框尺寸局部筛查的明确板材场景（仅FR-4已核）；不替代实际板材或券资格")
    ap.add_argument("--coupon-expiry", action="append", metavar="DATE",
                    help="所选券到期日 YYYY-MM-DD（券面有效期）；"
                         "过期红灯、7 天内临期黄灯（v0.30）")
    ap.add_argument("--mode", default="smt_econ",
                    help="pcb_only 只查 PCB 免费范围，不报经济型 SMT 红线")
    ap.add_argument("--json", action="store_true",
                    help="同时输出机器可读 JSON 对象 "
                         "{findings, cost_breakdown, extraction}"
                         "（v0.20/v0.46）")
    ap.add_argument("--line-width-screen", action="store_true",
                    help="独立检查原生单段名义线宽（仅局部来源，不代替DRC/下单）")
    ap.add_argument("--line-width-profile", default=None,
                    choices=("jlc-cn-fr4-4l-1oz-nominal",),
                    help="明确选择假设普通FR-4四层1oz名义线宽参考，需与 --line-width-screen 同用")
    ap.add_argument("--dump-ir", action="store_true",
                    help="工程输入时输出 BoardIR JSON")
    ap.add_argument("--rules", default=None,
                    help="规则文件路径（默认 couponguard.py 同目录 rules.toml）")
    ap.add_argument("--checks", default="",
                    help="额外检查，逗号分隔：erc（I2C/上拉/电源短路/悬空/"
                         "继电器续流/ULN COM/控制脚/ESP32绑带/电源网等长类）、"
                         "power（线宽/压降/去耦/BQ25640）、"
                         "dfm（盘中孔/环宽/阻焊桥/MARK，阈值未核对灰灯）、"
                         "trace（锐角/stub/缩颈）、"
                         "panel（拼板/邮票孔/板边/定位孔，阈值未核对灰灯）、"
                         "silkscreen（丝印/阻焊开窗/极性朝向，阈值未核对灰灯）、"
                         "advanced（差分对/晶振/热管理/ESD/测试点，"
                         "阈值未核对灰灯）、"
                         "mech（外壳配合/高度开孔/烧录接口，"
                         "阈值未核对灰灯）、"
                         "pour（铺铜孤岛/地回流：几何未定版恒灰灯，"
                         "显式完整几何才判定，缝合密度只报实测）、"
                         "motor（匿名合成电机驱动：使能/复位默认禁能、"
                         "自举刷新、负载/铜/母线/叠层证据灰灯，静态 "
                         "DRC 不冒充功能/热/安全）；默认不启用")
    ap.add_argument("--official-drc", action="store_true",
                    help="聚合官方 DRC：探测 lceda-pro 并归一化结果；"
                         "命令接口未实机确认前报灰灯，不假绿")
    ap.add_argument("--official-drc-json", default=None, metavar="PATH",
                    help="嘉立创 EDA 官方 DRC 结果 JSON 文件，不支持 KiCad 原生报告"
                         "（演示/离线结果；implies --official-drc）")
    ap.add_argument("--official-cli", action="store_true",
                    help="官方 CLI 只读桥接骨架：探测 lceda-pro 并"
                         "记录版本；命令细节未实机核对前恒报灰灯，"
                         "不假绿（v0.64）")
    ap.add_argument("--html", default=None, metavar="PATH",
                    help="把报告另存为单文件离线 HTML（内嵌 CSS、无外链）")
    ap.add_argument("--bill", action="store_true",
                    help="报告后附 SMT 三态准入与费用账单（价格待确认不编造）")
    # v1.26（dot 16:34）：四个制造/订单参数重复传不同值（曾最后值
    # 覆盖：--solder-mask red --solder-mask green 假绿）改 append +
    # 统一冲突检测；同值重复可接受。
    ap.add_argument("--solder-mask", action="append", default=None,
                    metavar="COLOR",
                    help="下单阻焊颜色（如 black/green/黑色）；下单选项"
                         "不在工程文件里，缺失报灰灯不猜默认值；重复"
                         "不同值拒绝")
    ap.add_argument("--surface-finish", action="append", default=None,
                    metavar="FINISH",
                    help="下单表面处理（如 OSP/ENIG/沉金）；缺失报灰灯；"
                         "重复不同值拒绝")
    ap.add_argument("--layers", action="append", type=int, default=None,
                    metavar="N",
                    help="下单层数（正整数）；与工程候选不一致报冲突；"
                         "重复不同值拒绝")
    ap.add_argument("--board-thickness", action="append", type=float,
                    default=None, metavar="MM",
                    help="下单板厚（mm，如 1.6）；缺失报灰灯；重复不同值"
                         "拒绝")
    ap.add_argument("--quantity", action="append", type=int, default=None,
                    metavar="N",
                    help="订单默认片数（v1.19 订单补录：工程输入不含片数；"
                         "官网免费券为 5 片）")
    ap.add_argument("--is-panel", action="append", default=None,
                    metavar="true|false",
                    help="是否拼板（v1.19 订单补录：单片出货填 false；"
                         "工程输入不含拼板选择）")
    ap.add_argument("--prior-paid", action="append", type=float,
                    default=None, metavar="CNY",
                    help="上月 PCB 实付金额（元，通用券门槛 ≥¥20；"
                         "v1.19 订单补录）")
    ap.add_argument("--prior-shipped", action="append", default=None,
                    metavar="true|false",
                    help="上月 PCB 实付订单是否已发货（通用券门槛；"
                         "v1.19 订单补录）")
    ap.add_argument("--eda-native", action="append", default=None,
                    metavar="true|false",
                    help="是否嘉立创 EDA 原生设计（v1.19 订单补录：工程"
                         "输入未声明时需补录；原生用 EDA 专用券/通用券）")
    ap.add_argument("--enig-area-ratio", action="append", default=None,
                    metavar="PCT",
                    help="沉金面积占整板百分比 0-100（v1.22 声明层："
                         "官网沉金券要求 ≤20%%；工程输入需补录）")
    ap.add_argument("--impedance", action="append", default=None,
                    metavar="true|false",
                    help="是否需要阻抗控制（v1.22 声明层：官网免费打样"
                         "不支持阻抗；工程输入需补录）")
    ap.add_argument("--width-mm", action="append", type=float,
                    default=None, metavar="MM",
                    help="板框宽度人工声明（mm，0-10000 正数值；v1.27："
                         "真实工程提取缺宽高时独立补录，来源写入 "
                         "ORDER-CLAIMS，不伪造解析；与板框几何候选冲突"
                         "报黄/灰）")
    ap.add_argument("--height-mm", action="append", type=float,
                    default=None, metavar="MM",
                    help="板框高度人工声明（mm，0-10000 正数值；v1.27："
                         "同上，独立来源写入 ORDER-CLAIMS）")
    ap.add_argument("--via-in-pad", action="append", default=None,
                    metavar="true|false",
                    help="是否有盘中孔（v1.22 声明层：2/4 层盘中孔不在"
                         "免费券范围；工程输入需补录）")
    ap.add_argument("--assembly-review", default=None, metavar="PATH",
                    help="离线装配审查 JSON（DNP/BOM/CPL/MPN 局部一致性，"
                         "release_allowed 恒 false；v1.99）")
    ap.add_argument("--mpn-review", default=None, metavar="PATH",
                    help="离线 MPN 身份审查 JSON（批准与实际 MPN/厂商/"
                         "功能/封装；v1.99）")
    ap.add_argument("--order-config", default=None, metavar="PATH",
                    help="下单参数 TOML（solder_mask/surface_finish/"
                         "layers/board_thickness_mm，v1.19 起还可写 "
                         "quantity/is_panel/prior_month_paid_cny/"
                         "prior_month_shipped/eda_native，v1.22 起 "
                         "enig_area_ratio/impedance/via_in_pad）；优先级 "
                         "CLI > 配置 > 输入文件，工程铜层计数仅供核对")
    args = ap.parse_args(argv)
    # v0.74：--mode 全角写法归一，非法仍退出码 2
    args.mode = _norm_text(args.mode).strip().lower()
    if args.mode not in ("smt_econ", "pcb_only"):
        ap.error("--mode 非法（可选 smt_econ/pcb_only）")
    # v0.78：组合参数不静默忽略——--coupon-expiry 无
    # --coupon 曾被吞（用户以为查了到期其实没查）；
    # --coupons 与输入/券/检查组并传曾只列目录退出 0，
    # 脚本会把目录当检查通过。明确报错退出码 2。
    if args.coupon_expiry is not None and not args.coupon:
        print("--coupon-expiry 需与 --coupon 一起用"
              "（单独传不会做到期判定）", file=sys.stderr)
        return 2
    if args.line_width_profile is not None and not args.line_width_screen:
        print("--line-width-profile 需与 --line-width-screen 一起用", file=sys.stderr)
        return 2
    if args.line_width_screen and (args.assembly_review or args.mpn_review):
        print("--line-width-screen 与装配/MPN独立审查不可并传", file=sys.stderr)
        return 2
    if args.coupons and (args.input or args.coupon or args.source_outline_material
                         or args.line_width_screen or args.checks.strip()):
        print("--coupons 只列券种目录，不能与输入文件/"
              "--coupon/--checks 并传（要检查请去掉 --coupons）",
              file=sys.stderr)
        return 2
    if args.coupons:
        try:
            import coupons as _coupons
        except ImportError:
            print("找不到 coupons.py：--coupons 需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        print(_coupons.format_catalog())
        return 0
    if args.assembly_review or args.mpn_review:
        if args.assembly_review and args.mpn_review:
            print("--assembly-review 与 --mpn-review 不能同时使用",
                  file=sys.stderr)
            return 2
        if args.input:
            print("--assembly-review/--mpn-review 是独立离线审查，"
                  "不能与板输入文件同时传", file=sys.stderr)
            return 2
        review_path = Path(args.assembly_review or args.mpn_review)
        try:
            if not review_path.exists() or not _is_regular_file(review_path):
                print("审查输入不是普通文件，已拒绝", file=sys.stderr)
                return 2
            payload = json.loads(review_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            print(f"审查输入 JSON 读取失败：{safe_text(exc)}",
                  file=sys.stderr)
            return 2
        try:
            if args.assembly_review:
                import assembly_review as _ar
                result = _ar.review_assembly(payload)
            else:
                import mpn_review as _mr
                result = _mr.review_mpn_identity(payload)
        except ImportError:
            print("找不到审查模块：需要与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2)
              .encode("utf-8", "replace").decode("utf-8"))
        if any(f.get("level") == "red"
               for f in result.get("findings", [])):
            return 1
        return 3  # release_allowed 恒 false：灰/局部一致均不得当通过
    if not args.input:
        ap.error("需要输入文件（或用 --coupons 列券种目录）")
    coupon_type = None
    if args.coupon:
        try:
            import coupons as _coupons
        except ImportError:
            print("找不到 coupons.py：--coupon 需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        coupon_type = _coupons.resolve_coupon_type(args.coupon)
        if coupon_type is None:
            print(f"--coupon 不认识的券种：{args.coupon}"
                  f"（可选 {', '.join(_coupons.coupon_ids())}，"
                  "--coupons 看目录）", file=sys.stderr)
            return 2
    # v0.72：重复检查组去重（erc,erc 曾整组 findings
    # 重复两遍、费用清单重复计数），保序
    # v0.74：--checks ｅｒｃ，ｐｏｕｒ 全角名/逗号归一
    extra_checks = list(dict.fromkeys(
        c.strip().lower()
        for c in _norm_text(args.checks).split(",")
        if c.strip()))
    invalid = [c for c in extra_checks
               if c not in ("erc", "power", "dfm", "trace", "panel",
                            "silkscreen", "advanced", "mech", "pour",
                            "motor")]
    if invalid:
        print(f"--checks 不认识的检查：{', '.join(invalid)}"
              "（可选 erc,power,dfm,trace,panel,silkscreen,advanced,mech,"
              "pour,motor）", file=sys.stderr)
        return 2

    path = Path(args.input)
    is_project = path.is_dir() or path.suffix.lower() in (
        ".eprj3", ".epcb2", ".esch2", ".epan2",
        ".epru", ".epro", ".epro2", ".eprj2")
    ir = None
    if is_project:
        try:
            import eprj3_parser
        except ImportError:
            print("找不到 eprj3_parser.py：解析工程文件需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        try:
            ir = eprj3_parser.parse_project(path)
        except eprj3_parser.ProjectInputError as exc:
            # v1.28：普通 ZIP 伪 .epro 明确按输入类型错误拒绝（exit 2），
            # 与 v1.20 普通 .zip 拒绝同口径，不输出误导性灰灯报告。
            print(f"输入类型错误：{safe_text(exc)}", file=sys.stderr)
            return 2
        board = eprj3_parser.board_to_check_input(ir)
        # Preserve the historic default. On explicit line-width screening,
        # defer the (potentially very long) source inventory so the actual
        # combined status is visible before any project detail.
        if not args.line_width_screen:
            print(ir_summary(ir))
            print()
    else:
        try:
            if path.exists() and not _is_regular_file(path):
                print("输入不是普通文件（FIFO/设备等），已拒绝",
                      file=sys.stderr)
                return 2
            if path.stat().st_size > 128 * 1024 * 1024:
                print("输入 JSON 超过 128MB 上限，拒绝解析", file=sys.stderr)
                return 2
            with open(path, "rb") as fb:
                _head = fb.read(4096)
            # v1.20（CG026）：文本 JSON（{ / [ 开头）不误拒；
            # 其余按文件头/扩展名识别图片、压缩包、PDF 等并给友好说明
            _json_text = _head.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] \
                in (b"{", b"[")
            _kind = None if _json_text \
                else detect_binary_input(_head, path.suffix)
            if _kind is not None:
                print(non_json_input_message(_kind, path.suffix),
                      file=sys.stderr)
                return 2
            with open(path, encoding="utf-8-sig") as f:
                board = json.load(
                    f, parse_constant=_reject_json_constant,
                    object_pairs_hook=_reject_duplicate_json_keys)
        except UnicodeDecodeError:
            _k = detect_binary_input(b"", path.suffix) or "二进制文件"
            print(non_json_input_message(_k, path.suffix), file=sys.stderr)
            return 2
        except (OSError, ValueError, RecursionError) as exc:
            print(f"输入读取失败：{safe_text(exc)}", file=sys.stderr)
            return 2
        if not isinstance(board, dict):
            print("板子参数 JSON 顶层必须是对象", file=sys.stderr)
            return 2
    # Opt-in source-only evidence; keep it independent of check()/coupon/
    # billing and do not accept a caller-supplied BoardIR from JSON input.
    line_width_review = None
    if args.line_width_screen:
        import source_nominal_width_review
        line_width_review = source_nominal_width_review.review_project(
            path if is_project else None, ir, args.line_width_profile)
        line_width_text = source_nominal_width_review.format_review(line_width_review)

    # 下单参数：CLI > --order-config > 输入文件，缺失灰灯
    # 不猜默认值（v0.13，order_params.py）。配置/取值非法退出码 2。
    try:
        import order_params
    except ImportError:
        print("找不到 order_params.py：下单参数需要它与 couponguard.py 同目录",
              file=sys.stderr)
        return 2
    # v1.21/v1.26：同参数重复传不同值拒绝，不再最后值静默覆盖；
    # 同值重复可接受（CLI 四制造参数与八订单补录声明共用）。
    def _one_flag(vals, flag):
        if not vals:
            return None
        uniq = []
        for v in vals:
            if v not in uniq:
                uniq.append(v)
        if len(uniq) > 1:
            raise order_params.OrderConfigError(
                f"{flag} 重复传入且取值不同：{uniq}；拒绝猜测，请只传一次")
        return vals[0]
    try:
        nominal_outline_material = _one_flag(args.source_outline_material, "--source-outline-material")
        config = order_params.load_order_config(args.order_config) \
            if args.order_config else {}
        board, provenance, order_findings = \
            order_params.resolve_order_params(
                board,
                cli={"solder_mask": _one_flag(args.solder_mask,
                                              "--solder-mask"),
                     "surface_finish": _one_flag(args.surface_finish,
                                                 "--surface-finish"),
                     "layers": _one_flag(args.layers, "--layers"),
                     "board_thickness_mm": _one_flag(
                         args.board_thickness, "--board-thickness")},
                config=config, config_path=args.order_config, ir=ir)
    except order_params.OrderConfigError as exc:
        print(f"下单参数错误：{safe_text(exc)}", file=sys.stderr)
        return 2
    # v1.19：订单补录声明（真实工程/JSON 输入之外的订单选项字段）
    try:
        board, _claim_prov = order_params.resolve_claim_fields(
            board,
            cli={"quantity": _one_flag(args.quantity, "--quantity"),
                 "is_panel": _one_flag(args.is_panel, "--is-panel"),
                 "prior_month_paid_cny": _one_flag(args.prior_paid,
                                                   "--prior-paid"),
                 "prior_month_shipped": _one_flag(args.prior_shipped,
                                                  "--prior-shipped"),
                 "eda_native": _one_flag(args.eda_native, "--eda-native"),
                 "enig_area_ratio": _one_flag(args.enig_area_ratio,
                                              "--enig-area-ratio"),
                 "impedance": _one_flag(args.impedance, "--impedance"),
                 "via_in_pad": _one_flag(args.via_in_pad,
                                         "--via-in-pad"),
                 "width_mm": _one_flag(args.width_mm, "--width-mm"),
                 "height_mm": _one_flag(args.height_mm, "--height-mm")},
            config=config, config_path=args.order_config)
    except order_params.OrderConfigError as exc:
        print(f"订单声明错误：{safe_text(exc)}", file=sys.stderr)
        return 2
    if _claim_prov:
        board["_claim_provenance"] = _claim_prov
        order_findings.append(
            order_params.claim_provenance_finding(_claim_prov))
        order_findings.extend(
            order_params.geometry_conflict_findings(_claim_prov))
    board["_order_provenance"] = provenance
    ruleset = load_rules(args.rules)
    if ruleset["error"]:
        print(f"规则文件错误：{safe_text(ruleset['error'])}", file=sys.stderr)
    results = check(board, mode=scoped_check_mode(args.mode, coupon_type),
                    rules=ruleset)
    if not ruleset["error"]:
        results = order_findings + results
        # 盘中孔几何判定（v0.13）：IR/JSON 带 pads/vias 时圆心距判定，
        # 替代「状态无法确认」占位灰灯；无几何输入保持原语义。
        try:
            import via_in_pad
            geometry = via_in_pad.check_via_in_pad(
                ir if ir is not None else board, layers=board.get("layers"))
            results = via_in_pad.merge_via_findings(results, geometry)
        except ImportError:
            print("找不到 via_in_pad.py：盘中孔几何判定需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        except Exception as exc:  # 几何判定异常降灰灯，不崩不假绿
            results.append({
                "level": "unknown", "rule_id": "PCB-VIA-IN-PAD",
                "item": "盘中孔（几何判定）",
                "detail": f"盘中孔几何判定异常（{exc}），结论待确认",
                "advice": "修复 pads/vias 数据后复检",
                "coupon_impact": "unknown"})
    if ir is not None and not ruleset["error"]:
        parse_finding = eprj3_parser.parse_warning_finding(ir)
        if parse_finding:
            results.append(parse_finding)
        metadata_finding = eprj3_parser.legacy_device_footprint_default_finding(ir)
        if metadata_finding:
            results.append(metadata_finding)
    if extra_checks and not ruleset["error"]:
        # ERC/电源输入：工程输入用 BoardIR，JSON 输入用板子 dict 本身
        # （可含 components/nets/pins/power 字段）；缺字段时各规则灰灯。
        check_input = ir if ir is not None else board
        for name in extra_checks:
            try:
                module = __import__(name)
                results.extend(getattr(module, f"check_{name}")(check_input))
            except ImportError:
                print(f"找不到 {name}.py：--checks {name} 需要它与 "
                      "couponguard.py 同目录", file=sys.stderr)
                return 2
            except Exception as exc:  # 检查模块异常降灰灯，不崩不假绿
                results.append({
                    "level": "unknown", "rule_id": f"{name.upper()}-CHECK-ERR",
                    "item": f"{name} 检查",
                    "detail": f"{name} 检查执行异常（{exc}），结论待确认",
                    "advice": "修复输入数据后复检", "coupon_impact": "unknown"})
    if args.official_drc or args.official_drc_json:
        try:
            import drc_bridge
        except ImportError:
            print("找不到 drc_bridge.py：--official-drc 需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        raw_official = None
        if args.official_drc_json:
            try:
                if not _is_regular_file(args.official_drc_json):
                    raise ValueError("官方 DRC 结果 JSON 不是普通文件")
                if Path(args.official_drc_json).stat().st_size \
                        > 128 * 1024 * 1024:
                    raise ValueError("官方 DRC 结果 JSON 超过 128MB 上限")
                with open(args.official_drc_json, encoding="utf-8-sig") as f:
                    raw_official = json.load(
                        f, parse_constant=_reject_json_constant,
                        object_pairs_hook=_reject_duplicate_json_keys)
                # v1.44（dot 18:32 P1）：官方 DRC JSON 顶层必须是对象或
                # 数组；null/标量/重复键/NaN 一律拒绝（重复键曾
                # passed:false→true 静默吞红）。
                if not isinstance(raw_official, (dict, list)):
                    raise ValueError(
                        "官方 DRC 结果 JSON 顶层必须是对象或数组")
            except (OSError, ValueError, RecursionError) as exc:
                print(f"官方 DRC 结果 JSON 读取失败：{safe_text(exc)}", file=sys.stderr)
                return 2
        try:
            if raw_official is None:
                official = drc_bridge.check_official_drc(
                    ir if ir is not None else args.input)
            else:
                official = drc_bridge.normalize_official_findings(
                    raw_official, strict_json=True, for_merge=True)
            results = drc_bridge.merge_official_findings(results, official)
        except drc_bridge.InvalidOfficialJSON as exc:
            print(f"官方 DRC 结果 JSON 读取失败：{safe_text(exc)}", file=sys.stderr)
            return 2
        except Exception as exc:
            results.append({
                "level": "unknown", "rule_id": "OFFICIAL-DRC-ERR",
                "item": "官方 DRC", "detail": f"官方 DRC 聚合异常（{exc}），待确认",
                "advice": "核对官方结果后复检", "coupon_impact": "unknown"})
    if args.official_cli:
        try:
            import cli_bridge
        except ImportError:
            print("找不到 cli_bridge.py：--official-cli 需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        try:
            results.extend(cli_bridge.check_official_cli())
        except Exception as exc:  # 桥接异常降灰灯，不崩不假绿
            results.append({
                "level": "unknown", "rule_id": "OFFICIAL-CLI-001",
                "item": "官方 CLI 桥接",
                "detail": f"官方 CLI 探测异常（{exc}），待确认",
                "advice": "核对 lceda-pro 安装后复检",
                "coupon_impact": "unknown"})
    if coupon_type and not ruleset["error"]:
        results = filter_for_coupon(results, coupon_type)
        # 券种匹配（v0.28）：按所选券判定适用/不适用/待确认，
        # finding 并入报告与费用清单（红=此券不适用）。
        try:
            _board = dict(board) if isinstance(board, dict) else {}
            # CG022：空串也要校验，重复传参时不能只保留最后一个日期。
            for expiry in args.coupon_expiry or ():
                _board = _coupons.merge_expiry(_board, expiry)
            results.append(_coupons.match_coupon(
                _board, coupon_type, findings=results, rules=ruleset))
        except Exception as exc:  # 匹配异常降灰灯，不崩不假绿
            results.append({
                "level": "unknown", "rule_id": "COUPON-MATCH-ERR",
                "item": "券种匹配",
                "detail": f"券种匹配异常（{exc}），适用性待确认",
                "advice": "核对券种与下单参数后复检",
                "coupon_impact": "unknown"})
    # Independent local size evidence runs AFTER coupon matching. Never feed
    # derived source dimensions into board, coupon matcher or price rules.
    if not ruleset["error"]:
        import nominal_outline_review
        nominal_finding = nominal_outline_review.finding(
            ir, board, coupon_type, ruleset, nominal_outline_material)
        if nominal_finding:
            results.append(nominal_finding)
    bill = None
    if args.bill or args.html:
        try:
            import billing
        except ImportError:
            print("找不到 billing.py：--bill/--html 需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        bill = billing.assess_smt(board, results, rules=ruleset)
    # 不能白嫖的部分（v0.20）：报告节 / --json / MCP 同一份
    # 结构化清单；价格未官方核对保持 unknown。
    try:
        import cost_breakdown as _cb
        breakdown = _cb.build_cost_breakdown(
            results, bill=bill, coupon_type=coupon_type)
    except ImportError:
        print("找不到 cost_breakdown.py：费用清单需要它与 "
              "couponguard.py 同目录", file=sys.stderr)
        return 2
    print(report(board, results, rules_version=ruleset["version"],
                 cost_breakdown=breakdown, line_width_review=line_width_review))
    if line_width_review is not None:
        print(line_width_text)
        if ir is not None:
            print(ir_summary(ir))
            print()
    if args.bill:
        print(billing.format_bill(bill))
    if args.html:
        try:
            import html_report
        except ImportError:
            print("找不到 html_report.py：--html 需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        html_text = html_report.render_html(
            results, bill=bill, cost_breakdown=breakdown,
            ir=ir, checked_board=board, line_width_review=line_width_review,
            meta={"name": board.get("name"),
                  "rules_version": ruleset["version"]})
        if line_width_review is not None:
            import html
            section = ("<section><h2>独立名义线宽筛查</h2><pre>"
                       + html.escape(line_width_text) + "</pre></section>")
            html_text = html_text.replace("</body>", section + "</body>", 1)
        try:
            Path(args.html).write_text(html_text, encoding="utf-8")
        except OSError as exc:
            print(f"HTML 报告写入失败：{safe_text(exc)}", file=sys.stderr)
            return 2
        print(f"HTML 报告已写入：{safe_text(args.html)}")
    if args.json:
        # v0.20：--json 输出对象 {findings, cost_breakdown}，
        # 不再是裸 findings 列表（demo/run_demo.py 已适配）。
        # v0.46：工程输入另带 extraction 提取率（分母 0 时
        # rate=None），JSON 输入为 None 不冒充已提取。
        extraction = extraction_summary(ir)
        payload = {"findings": results, "cost_breakdown": breakdown,
                   "extraction": extraction}
        if line_width_review is not None:
            payload["line_width_review"] = line_width_review
        print(json.dumps(payload, ensure_ascii=False, indent=2)
              .encode("utf-8", "replace").decode("utf-8"))
    if args.dump_ir:
        if ir is None:
            print("--dump-ir 只对工程输入有效", file=sys.stderr)
            return 2
        print("--- BoardIR JSON ---")
        print(json.dumps(ir, ensure_ascii=False, indent=2)
              .encode("utf-8", "replace").decode("utf-8"))
    if ruleset["error"]:
        return 2
    if any(r["level"] == "red" for r in results):
        return 1
    if any(r["level"] == "unknown" for r in results) or (line_width_review is not None
            and line_width_review.get("overall_status") == "unknown"):
        return 3  # 原红仍优先；显式请求但局部/适用性未证，不用0冒充通过
    return 0


if __name__ == "__main__":
    sys.exit(main())
