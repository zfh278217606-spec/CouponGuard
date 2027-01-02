# 真实工程回归状态

## 当前状态（截至 2027-01-02，v1.100.1）

- **本机测试**：全套 **1368/1368** 通过（Python 3.13，103–115s）；公开 CI #446（`9815d08`，v1.100.0 docs）success。版本化 pyz 重建并实测。
- **真实公开样本（20 块）**：`benchmark/real_samples.json` 登记 20 块；历史 v1.56 登记 findings 223 条（灰 **219/223=0.982**，Wilson95% [0.955, 0.993]，绿 4）；当前 v1.100.1 CLI 实测 **findings 696 条全部 unknown（696/696）**，红黄绿 0，解析成功 20/20，最严重灯色与预期一致 20/20；预登记缺陷 0，Recall/Precision 无样本，**不计算准确率**，提取率为记录识别口径而非准确率。
- **多 PCB 段样本当前实测**：IOX-77 54 条 finding 全灰（含 45 条间距灰按 13 个审查组展示，原 JSON 仍 54 条；记录识别 3249/3551，91.4954% 非准确率）；Micro-Profilometer 9 条全灰（`BRD-SIZE-ERR unknown`，提取 2297/2507 不变）；旧 v1.32/v1.37 的板框双绿已在登记备注标为历史测量，不再当作当前结果。
- **v1.99.93 多条 PCB DOCTYPE 结构冲突拒绝组件位置**：conflicting_doctype unknown、position None；全套 1312。
- **v1.99.92 重复 HEAD 即使完全相同也拒绝**：任意多条 HEAD 均 unknown；全套 1311。
- **v1.99.91 多条 HEAD 全缺字段也拒绝**：重复不完整 HEAD 不静默接受；全套 1310。
- **v1.99.90 多条 HEAD 缺失字段冲突拒绝**：缺 title/uuid 也 unknown；全套 1309。
- **v1.99.89 原生 KiCad 实际 schema 不支持边界**：combined unconnected error+dangling warning 仍仅 OFFICIAL-DRC-UNSUPPORTED unknown。
- **v1.99.88 公开仓库私链/私钥扫描**：0 命中。
- **v1.99.87 数组 PCB 重复 COMPONENT id 整批拒绝**：正控保留 generic binding，重复整批空绑定。
- **v1.99.86 重复 COMPONENT id 原始行检出**：duplicate_component_id -> unknown；公开 940 条不变。
- **v1.99.85 DOCTYPE 1.8 截断 COMPONENT 行**：少于 9 字段 malformed_component_truncated -> unknown；公开 940 条不变。
- **v1.99.84 COMPONENT 多余字段保守 unknown**：len>10 即使 None 亦 malformed_component_extra_fields -> unknown；公开 940 条不变。
- **v1.99.83 公开 940 条状态分布**：811 extracted + 129 unknown 锁定。
- **v1.99.82 COMPONENT 第 10 字段必须 None**：显式非 None malformed_component_tail10 -> unknown；公开 940 条不变。
- **v1.99.81 COMPONENT partition 仅 int 0 或数字字符串**：bool/非数字/其余整数 malformed_component_partition -> unknown；公开 940 条不变。
- **v1.99.80 COMPONENT 第 9 字段仅整型 0/1**：bool/字符串/None/2 等 malformed_component_tail -> unknown；公开 940 条 932×0+8×1 不变。
- **v1.99.79 COMPONENT 第 8 字段非 meta dict 拒绝**：malformed_component_meta -> unknown；公开 940 条不变。
- **v1.99.78 公开 .epro 层数候选 strict unknown**：15 样本有层使用下界仍 0 铜层数/不喂券/物理堆叠 false。
- **v1.99.77 数组 PAD_NET 重复/冲突拒绝**：同 local_id 重复/异网/异脚均空绑定、不后写胜。
- **v1.99.76 数组 HEAD uuid-only 冲突**：title 相同 uuid 不同同样告警/清空/unknown 不 join。
- **v1.99.75 Origin 原始 27 不同封装/13 距离差异锁定**：U8/U6 等局部距不同仍 0 数值/不喂 SMT。
- **v1.99.74 Origin 85 库 pitch 候选锁定**：85/85 min_center_spacing_mm=None、feeds_smt=false、geometry=false。
- **v1.99.73 generic pad 8 变体矩阵**：层/孔/坐标变化仅 generic binding，无 PTH/layer_code；全套 1294。
- **v1.99.72 generic pad binding 锁定**：`layout=epro-footprint-pad-binding`，无 kind/PTH 字符串/layer_code，几何 false。
- **v1.99.71 project.json footprint 内 uuid 一致性**：条目 uuid 与键冲突保守 unknown。
- **v1.99.70 dict HEAD 冲突拒绝**：dict 形态 HEAD title/uuid 冲突同样告警/清空/unknown 不 join。
- **v1.99.69 Origin PCB-only 27 歧义锁定**：移除原理图仍 110 候选/27 显式歧义，0 数值/不喂 SMT。
- **v1.99.68 DOCTYPE 1.8 畸形组件禁止旧布局回退**：畸形 layer/x/y/angle 直接 unknown 且 position None；公开 940 条字段不变。
- **v1.99.67 940 条真实遗留组件字段回归**：公开 15 `.epro` 940/940 字段一致、0 假 extracted；Device 940/Footprint 812。
- **v1.99.66 数组 HEAD 冲突拒绝**：多条 HEAD title/uuid 冲突告警并清空元数据，库条目 unknown 不 join。
- **v1.99.65 project.json footprint title 一致性**：项目声明 title 与库 HEAD title 冲突置 unknown（project_footprint_title_mismatch）；公开 Origin 85 项一致不变。
- **v1.99.64 HEAD.uuid 文件名一致性**：HEAD.uuid 与库文件名显式不一致置 unknown（head_uuid_filename_mismatch），不 join；公开 Origin 不变。
- **v1.99.63 Origin 数组 HEAD 读取**：85 库 title/uuid 解析；81 库 extracted/4 重复焊盘号 unknown；171 PCB 组件 join 166/5；27 显式歧义 + 83 局部候选但 0 数值 pitch/SMT 喂入；132 源绑定/几何不变。
- **v1.99.62 重复 project.json 拒绝后写覆盖**：重复成员发出成员名重复警告并保持无绑定/灰灯。
- **v1.99.61 畸形局部坐标不编造**：库 PAD 局部坐标为畸形字符串时不输出 local_x/y，仅保留 source-only 身份；无 layer_code、不升几何。
- **v1.99.60 legacy 模板缓存顺序修复**：库模板按库缓存、库头版本按来源逐次判定；显式 1.6 拒绝不污染后续合法 Device 回退。
- **v1.99.59 SMB 等义重排回归**：等义 alias 逆序/±0.0 仅保留负间隙红与 1 对物理配对计数；几何不完整仅保留局部测量灰，不夹带别名冲突灰。
- **v1.99.58 STM 7 目标身份精确断言**：测试逐条核对 (component_id, local_id, number, net, footprint_document)；代码无行为变化。
- **v1.99.57 Origin 16-hex 绑定**：公开 Origin 输出 132 个 source-only 绑定（16-hex 库名）；跨板签名不含网络名，C25 仅网络不同 name-only，显式不同封装 27 例仍 ambiguous、0 数值 pitch；pads/几何不升。
- **v1.99.56 legacy 回退负控**：新增正向+5 类负控测试（显式坏引用/重复 Device/缺或矛盾 PAD_NET/库重复本地 ID 均空输出）。
- **v1.99.55 STM legacy Device 绑定**：公开 STM 目标 DC1/SCREW1–4 经 project.json Device→Footprint 唯一映射+PAD_NET 双射输出 7 个 generic source-only 绑定（总 121），不写 pads/不升 geometry/孔属性。
- **v1.99.54 公开实板元数据回归**：Kraken 实际 9/9 extracted（e265 44 source-only 绑定）、STM 105 件 100 extracted/5 missing_footprint（C1 等 −90° 恢复 270°）、Origin 27 ambiguous/0 数值间距；固化回归测试。
- **v1.99.53 DRC 218/218 私有回放**：本地只读私证 218 例匿名 DRC 矩阵语义匹配 218/218（v1.99.14 186/218；v1.99.51 210/218），无假绿；修复剩余 7 个 affected false red 与 1 个回归（typed warning details/items/checks affected、untyped warning affected、scoped KiCad provider error/warning、unknown provider report wrapper）。
- **v1.99.52 1.8 COMPONENT 结构定类**：私证 bad_angle 45°、bad_layer 99、bad_partition 1、component_true_xy 1/2 与两个显式冲突变体核对，消除旧回退读错（45°恢复 Top1[2.54,.0508]；layer99 unknown malformed_layer 保位置正确；partition/正控 extracted；冲突保持 unknown）。
- **v1.99.51 DRC 角色/身份边界（本地私证回放）**：对 dot 02:38 私有 218 例匿名 DRC 矩阵本地回放，语义匹配 210/218（v1.99.14 为 186/218；25 修复 / 1 退化），残余 8 均为 unsupported 报告 affected 元数据 false red，无假绿；仍待 dot 独立复验，不宣称真实板修复。
- **本批新增关闭/待复验**：KiCad 原生 drc.v1 报告（含独立 `unconnected_items`/`schematic_parity` 通道或 provider/schema/版本标记）统一返回 `OFFICIAL-DRC-UNSUPPORTED`，不再把空 `violations` 当 OFFICIAL-DRC 绿；顶层显式 error/fatal/critical 已知红保留、warning-only 不误红（v1.68–v1.70 合成回归）。Q98–Q108 的解析降灰（多 PCB pitch、层数候选、坏 LINE、旧格式补提）已在本地套件与 20 工程复跑，仍待 dot 独立复验。
- **历史已关闭的 dot 01:04 项**：正交 100×50 R 四向板框/券全绿；nextafter 临界红且文案可往返；10**400/1e308 极端值不丢红（`_num` 捕 OverflowError、`_coord_quant` 防去重键溢出）；旧 array ARC 7/11 层先行归属、LINE 11 纳入板框链、literal 坏 JSON 捕获；绑定关键坏行（PAD/META/DOCHEAD/ATTR）阻断旧坐标；相邻共线矩形同高/异高（L/T 形）union 通过；非正交旋转 R 带误差界、100/10mm 临界保守灰；嵌套元数据 type POLY 不误灰；motor_driver 父层错放禁能反证撤绿。
- **仍未关闭/未声明**：原厂 EDA 官方 DRC 端到端调用未做（仅离线 JSON 回放）；未做真实下单/制造/硬件安全认证；MCP 已有官方 Inspector CLI（tools/list/call rc0）与 Codex CLI 0.166.0 模型自动 tools/call 成功证据；Cursor/Claude Code 仅配置发现/握手（尚未在登录客户端完成端到端工具调用），真实 `.epro` 经 MCP 未测；promo 准备待维护者确认；`board` 级低可信父层边界与部分位置数组剩余待 dot 复验反馈。

## 历史基线（v0.58，2026-12-30；仅作历史记录，不代表当前测量）

**范围**：用户授权的 Dot 云端独立快照 `97572b728d3f29241f4bdced856d1c83ab29130f`。421 项 pytest 全通过，历史真实官方 DRC 分类树叶子 4→4。后者是历史记录回放，不是当次调用嘉立创。三个公共样本 CLI 均完成，并保留真实灰/红项。没有新的官方 DRC、真实下单或制造通过声明。

| 样本 | 目标记录提取 | CLI 退出与灯色（绿/黄/灰/红） |
|---|---:|---|
| 旧公共 400×100 .epro | 1010/1013 | 3；16/27/891/0 |
| 旧公共板 native PCB | 372/828 | 3；12/27/35/0 |
| 官方 X86 native PCB | 15739/57903 | 1；11/1937/53/1 |

三份 extraction 对象与 v0.55 相同；X86 唯一红项 BRD-SIZE-100，398.221×404.317mm 超 100×100 券界限。记录计数不是字段完整性、ERC/DRC 或免费资格。旧公共板不代表任何新生产版。

## 版本化准绳和复现入口

- [变更日志](../CHANGELOG.md) 与 [证据链](../EVIDENCE.md) 记软件演进、官网来源、通过与未通过项。公开固定版本 [历史真 DRC/探针 ccc1632](https://github.com/zfh278217606-spec/CouponGuard/tree/ccc16322853e6cf20ade903eb014c6810c598969/tests)、[v0.49真实门槛](https://github.com/zfh278217606-spec/CouponGuard/blob/539476f0141c7516a368024166132b653bb53d7d/tests/evidence/v049-release-gates-20261230.md)、[v0.55 脱敏复现证据与负控](https://github.com/zfh278217606-spec/CouponGuard/tree/c6f465306bb0f75ecfdc684734729686a6e3ca49/tests/evidence/)。固定历史分支与对象不删；不是公开当前私人工程的许可。
- 公开历史对照输入来自 [NewYear240 独立原型](https://github.com/zfh278217606-spec/NewYearFireworksPCB/tree/e18e4fcbf5be8779cd326c8d0e92e6fa8194bb71/hardware/prototype240-dot/)，与正式走马灯分板无关。NewYear240.epro SHA256 `b86ca4a18e902dd48cfb1d7b3d9de55465d44f1e70c6861273aa6450f572515f`；原厂 Gerber REVIEW ZIP `2f0aea84adc9769b543408a646f71ae981e8d34d95a5ab26bded2c3eef208734`，勿误用另一个捷配 CAM 包。使用固定公开原件、真实官方导出及网表交叉核对。
- 新版本先固定 SHA、独立工作区，运行 `python3 -m pytest tests -q`。历史真 DRC 脱敏样本与探针取 ccc1632 中三份文件，在新版本快照以 `python3 tests/manual_live_drc_tree_probe.py --require-flat` 验证叶子守恒，不调用 EDA。
- 对公开文件运行 `python3 couponguard.py <文件副本> --mode pcb_only --checks erc,power,dfm,trace,panel,silkscreen,advanced,mech --json`；真实旧板明确下单参数，未知参数不猜。退出 0/1/2/3 分别为无红灰、有红、输入/规则错误、有灰而无红。--json 可同时输出可读摘要，机器端须识别完整 JSON 对象。必要时 --dump-ir 核对字段。真实版须分别以原厂 EDA 和导出 CAM 做独立验证，见 [官方 CLI 文档](https://prodocs.lceda.cn/cn/api/guide/cli.html)。

## 已定版字段语义与仍需验证的边界

- .epro 数组坐标 **1 mil=0.0254mm**；DRC marker 单位另证。LINE net3/layer4/起终坐标5–8/宽9；PAD net3/layer4/中心6–7/孔9/形10，镀孔下标15；VIA net3/中心5–6/孔7/径8，以同 PCB RULE blindVia 规则关联跨度；POLY layer11 为实测板框，命令式路径不猜。ARC layer4/坐标5–8/有符号角9/宽10/lock11；弦长不冒充弧长。逻辑启用铜层不推定物理层数；LAYER_PHYS 正厚度铜层候选仍需叠层对照。
- ATTR parent3/key7/value8 同文档关联；native keyed PAD_NET 归约按 PCB 实例/pin/局部 pad id，同键不同网冲突灰，孤儿／未声明不裁权威；pins_complete 仍 false。native 封装定位 DOCHEAD.uuid/Device/Footprint，与 pad num 同段核对。底层镜像 Y 再旋转，pad 角减本地角；顶层加，实测与未验证几何区分。历史真样本 72×92 184 与旧 400×100 201 官方 pin/几何对照，中心容差 ≤0.1mil；官方 X86 13,145 PAD_NET、8 PCB ARC；未覆盖 LINE/VIA/ARC 提取不能写已通过。
- 多层 layer12 不等于 NPTH；六 PAD 实测预期 4 镀孔、1 非镀槽、1 无孔。SLOT 旧格式为总长/槽宽，按角度旋转偏移得到孔中心和端点，CAM 钻孔容差 0.002mm。CAM PTH via 是全集子集；旧公开板独立孔225而非243，飞针402行→201端点、27空网别名必须未声明+原生空网+坐标吻合；不泛删 NET_n，不重复计孔。真 CAM 辅助模块并非通用 Gerber/Excellon 解析器。
- 捷配拼板 enabled:false 为单板；缺失、冲突、非法、已用次数非整数均灰。领券和费用以当期官方条款、实际下单审核为准。

## 未关闭的回归门槛

v0.58 对既有 v055-p0-controls.py 独立运行仍 **rc1，四项 FAIL**：missing_plated、invalid_plated、plated_nullhole 不应 geometry_complete=true 且 pad_hole_unknown=0；unknown span 后两个冲突已知 span 不应 complete=true/conflicts=0。旧 bug 必须确切修复并复跑，不以 421 项通过覆盖。另同网坐标差异的补充边界待核。v0.55 独立无效孔对照（3非法、1合法）已证 mounting_holes=1，但 npth_holes 仍列4项（3项几何无效且 classification_unknown），不可把候选孔数当确认物理孔数；v0.58 尚待对此组同口径复验。v0.55/0.58 阻焊“哑黑”“哑黑色”PCB-BLK-2L 从 v0.49 green 退回 unknown，“哑光黑”不变；另有灰项故总退出均3，不能夸大为整板通过/不通过逆转。

v0.56–0.58 的继电器/ULN/控制脚、ESP32/Type-C、等长类、差分/CAN、I2C/晶振规则已加入软件测试，但旧公共样本中多数为未识别、不适用，真器件验证仍缺。网络类字段三样本均灰；差分命名推断旧 .epro/旧 native 各 1、X86 15 条灰，不能冒充官方差分类/参考平面。独立读取 X86 真文件发现117组显式差分定义，当前产品15个命名候选仅11组与显式组吻合、106组未识别（另4候选未在显式表，不直接判错）。真实显式差分字段与命名猜测要分开。

同版另有15项独立合成规则控制，12项暴露问题（并非真板物理失效）：继电器 COM 与不相连的 ULN OUT 误绿；4017 缺 RESET 功能脚、ESP32 EN 接未证 VBUS、Type-C 缺 CC2/两 CC 共用一个 Rd、任意名字但强证据的电源网进入等长类、非法 members 字符串、差分按列表邻接误配及缺成员误绿、跨 CAN 总线错误终端、I2C 混轨并联未提醒；冲突 GPIO9 net null/字符串可使 ERC 抛 TypeError。优先修复并用独立合成控制锁回归；完整最新脱敏报告/证据待维护者发布，不冒称已有正式公开链。后续按真实不同 PCB/原理图对照功能名/器件属性/网络类成员与公差、长度/过孔/参考平面数据。

原始 PadShape0300/arcspan-plus-span 与现版 72×92 控制板尚未在本轮云端同一授权原件上复跑；云端原厂编辑器不可用，不将合成控件、脱敏历史记录或公开旧版原件当真机替代。未知字段安全灰灯，按真实变更闭合门槛。
