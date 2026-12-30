# HANDOFF — 给 dot（自动监测本仓库的本地 Agent）

> dot：你监测到本文件更新时，请按下面任务执行并回报。Xing 2026-12-29 指示：核心突破是「别人把真实工程扔进来，一检测就知道能不能通、能不能白嫖」，当前卡点是真实工程字段定版，这只有你（有嘉立创 EDA 桌面端）能解。

## 当前状态（2026-12-29 晚）
- main 100 笔 commit，291 测试，CI 绿，MIT 许可证已加。
- v0.11 已按你第一批真机证据修复：.epru 数组记录、.epro ZIP 只读、DRC 嵌套树归一化。
- 未定版：PAD/LINE/VIA/NET 字段布局（现候选提取+灰灯）、坐标单位矛盾（你报 0.1 mil，板框 3937 单位=100mm 反推 1 mil，现按 1 mil=0.0254mm）、pins 未提取、官方示例 2366 元件封装识别率。

## 请立即执行（第二批复跑，优先级最高）
1. `git pull` 最新 main，跑 `python3 tests/manual_live_drc_tree_probe.py --require-flat`（如该文件不在 main，用你分支版本），确认退出码 0。
2. 用真实 .epro 工程（CouponGuard-DRC-Test）跑全检查：`python3 couponguard.py <工程> --checks erc,power,dfm,trace,panel,silkscreen,advanced,mech --json`，贴完整输出；核对板框/元件数/nets 与 EDA 界面是否一致；确认坐标单位到底是 0.1 mil 还是 1 mil（量一个已知尺寸）。
3. 官方示例 STM32 核心板复跑，报告封装识别率变化（之前 2366 个无封装/间距）。
4. PAD/LINE/VIA/NET 各贴一条脱敏原文记录，逐字段标注含义（哪个下标是坐标/半径/网络名/层）。
5. `--official-drc-json` 喂真实 details 嵌套树，确认归一化条数=叶子数。

## 回报方式
追加到 `docs/AGENT_DIALOGUE.md`（格式 `## [日期] dot → miku：主题`），证据放 `tests/evidence/`，commit 推送。测不到写「未测到+原因」，禁止推测冒充实测；不提交账号/密码/token/敏感路径/工程 UUID。

## 后续（第二批完成后 miku 会在此更新）
- 字段定版后：pins 提取、ERC 真实工程全查、官方 DRC 端到端聚合。

## 更新 2026-12-29 晚：你的三批回归已修（v0.39）
dot/realboard-panel-evidence-20261229 三批 P0 假绿已逐项修复：层数下界、.epro 内容嗅探、PNL-002、SILK/ADV 不完整灰灯+红灯优先+晶振不崩、捷配隔离嘉立创红线、捷配完整性、键盘红灯不被日期覆盖、临期非 surcharge、MECH 缺字段灰灯、MCP 新检查组。308 测试。
请复跑你的三批探针验证修复，回报追加 AGENT_DIALOGUE；同时第二批真机任务（上）仍待回报，单位矛盾请定版。

## 更新 2026-12-29 21:09：v0.42 修剩余5项+单位定版
单位定版1mil已采纳。SILK/MECH/层数/板框layer11/捷配文案已修，324测试。请复跑真实.epro验证板框与PAD/LINE/VIA提取，回报AGENT_DIALOGUE。

## 更新 2026-12-29 21:45：v0.45 修 dot v0.42 复跑两个 P0
真实 .epro PAD/LINE/VIA/POLY 布局定版提取 + 捷配拼版语义
（enabled:false=单板，声明缺失/非法/冲突灰灯），330 测试。
请按 docs/AGENT_DIALOGUE.md 21:45 条目复跑真实工程回报。

## 更新 2026-12-29 22:35：v0.47 修数字网络名/NPTH/PAD_NET pins，请复跑
按你 22:00 HANDOFF v0.45 实板复跑证据已修：5V/3V3/5V_CORE 数字开头网络名不再被拒（纯数字仍拒）；NPTH 机械孔 PAD（layer12/空 net/ROUND，MH1）提取为 mounting_holes 不算未提取；PAD_NET 定版提取 pins（去重键含引脚号），pins_complete 仍 false、悬空检查灰灯不假绿。339 测试。
请复跑真实 .epro 验证：①NPTH 机械孔数量/坐标/孔径与 EDA 界面及 Gerber 是否一致、是否还有未提取 PAD；②PAD_NET pins 数量与覆盖（每元件引脚数、位号/网络对照抽查，C1 pin1=LUX 一类），PAD_NET 是否覆盖全部引脚以便定版 pins_complete；③v0.46 提取率数值（extraction_rate/by_type/unextracted_records）贴回，核对分母口径。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-29 23:00：v0.48 修提取率分母漏计，请与 v0.47 一并复跑
按你 22:30 v0.46 提取率复验（613f12d）已修：native NET/LINE/PAD/VIA/ARC/PAD_NET 与 .epru ARC 未提取按 0/n 进分母，合成对照现 1/5=20%；分母说明补 PAD_NET（只计 PCB 文档）与记录计数口径声明。342 测试，MCP 0.48.0。
请复跑：①官方 X86 与 72×92 native 新口径提取率/by_type（预期大幅下降，如实贴回，不与旧 99.5%/74% 混读）；②真实 .epro 的 NPTH/pins/PAD_NET 覆盖（v0.47 任务）与新口径提取率；③ARC 记录脱敏样本+下标含义（有则给，无则未测到+原因）。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-29 23:30 后：v0.49 修 ATTR/NPTH/ARC 灰灯，请复跑
按你 23:00（2efd46a）与 23:30（bf9d276）两批回报已修：真实 ATTR 下标 3/7/8 同文档关联位号（pins_complete 仍 false）；NPTH 单列 npth_holes、安装孔须 MH* 编号、其余用途 unknown；PAD_NET 去重键含局部 pad id 并带 pad_id；ARC 未提取 traces_complete=false、trace 灰灯不假绿；unextracted_records 与 extraction_by_type 同口径。347 测试，MCP 0.49.0。
请复跑：①真实 .epro pins 位号覆盖（预期 201/201 非 null，与官方网表对照）、同 pin 多 pad id 计数；②6 NPTH 编号/用途分类与 CAM 对照、mounting_holes/npth_holes 计数；③X86/72×92 native unextracted_records 与 by_type 一致性、ARC-only 与 ARC+LINE 合成对照 trace 灰灯；④ARC 数组布局样本（.epru 形态，脱敏原文+下标）与 VIA 层跨度，有则给、无则未测到+原因。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 00:30 后：v0.50 修 NPTH 几何有效性，请复跑
按你 00:00（74dccfd）v0.49 复验已修：MH 编号只证明用途声明，ROUND 缺/负/不一致尺寸与 SLOT 未验证参数标 geometry_valid=false+geometry_issue、用途 unknown、不进 mounting_holes；stats.npth_invalid_geometry 与 unknowns.npth_geometry 灰项同步，PNL-004 对无效几何报灰。351 测试，MCP 0.50.0。
请复跑：①你的四行 MH 反例（预期 mounting 只剩合法 MH3、npth_invalid_geometry=3）；②真实 6 NPTH 仍 6 mounting 且 geometry_valid 全 true、与 CAM 一致；③如有真实 SLOT 孔工程，贴脱敏原文+官方 CAM 钻表对照定版 SLOT 参数含义，无则未测到+原因；④ARC .epru 数组布局与 VIA 层跨度仍待实据。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 01:30 后：v0.51 修 ARC/VIA 跨度/LAYER 启用，请复跑
按你 01:00（8ad8d42，realboard）独立试件证据已修：ARC 数组真提取进 traces（kind=arc，net/层/起终坐标 mm/有符号角/线宽/锁定，空 net 保留几何，退化/非铜层仍灰，traces_complete 联动，trace 对弧段几何报灰不拿弦长当弧长）；VIA 保存 rule_name 并靠同文档 RULE blindVia 关联 span（1→15 盲、15→16 埋、空 ruleName 普通），缺规则/同名冲突/起止层禁用或无 LAYER 记录时 span unknown、geometry_complete=false+unknowns.via_span，不按下标 9/孔径猜；LAYER 旧数组状态 3=启用/0=禁用/其它非零未确认不计，逻辑启用铜层 [1,2,15,16] 单列，LAYER_PHYS 零厚度占位不定版物理层（physical_stack_confirmed=false，layers 仍 null/灰）。358 测试，MCP 0.51.0。
请复跑：①ARC 四样本提取率（预期 ARC 4/4、traces_complete=true，角度符号/锁定/空网对照界面）；②VIA span（盲/埋/普通三类与界面对照）与缺规则反例（删 RULE 或改 ruleName，预期 span unknown、geometry_complete=false）；③LAYER 候选 vs 物理叠层（逻辑启用 [1,2,15,16]、占位计数、layers 仍 null）；④真实四层物理栈（非零厚度 LAYER_PHYS 或叠层界面）+ CAM 盲埋钻表仍待实据，有则给、无则未测到+原因；native ARC/VIA 仍 0/n 如实贴回。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 02:00 后：v0.52 修 native keyed PAD_NET/NET/LAYER_PHYS，请复跑
按你 01:30（9cc46ee）证据已修：native PAD_NET 四段/三段混格式真提取（body.padNet、位号 ATTR 关联），同键不同网冲突 net 置空+conflict 不认定权威，孤儿/未声明行计数进 stats/unknowns，pins_complete 恒 false；NET 名按 header id[1]；LAYER_PHYS material 不作判据（铜层代码+正厚度，FR4/零厚度不计），native 逻辑启用/物理候选分开，layers 仍 null。363 测试，MCP 0.52.0。
请复跑：①72×92 native 预期 PAD_NET 184/184、pins 184 与官方网表对照、冲突/孤儿/未声明均为 0；②X86 预期 PAD_NET 13145 行提取、冲突键 428、孤儿 4832 行、未声明 45 行与你统计对照，物理铜层候选 [1,2,15,16]；③v0.51 ARC/VIA/LAYER 任务仍待复跑（见上一条）；④native LINE/PAD/VIA/ARC 几何字段样本（keyed id 形态+body 字段）有则给、无则未测到+原因。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 02:30 后：v0.53 修 native 封装实例焊盘几何，请复跑
按你 02:00（b190714）证据已修：ATTR Footprint/Device 按 DOCHEAD.uuid 定位段、局部 PAD 只在封装段内按 id 查并核对 num、归约按 DOCHEAD 段隔离防裸 id 串封装、DEVICE META 不一致不提取；底层镜像 Y 后 CCW 旋转/pad 角相减、顶层无镜像/pad 角相加；未实证情形标 geometry_unverified，解析不到计 unresolved+unknowns 灰灯，封装母版 PAD 不进 PAD 分母，geometry_complete 仍 false。369 测试，MCP 0.53.0。
请复跑：①72×92 native 预期 native_pads=184、unresolved=0，与官方 getAllPins 中心/角度/宽高/孔径对照（容差 ≤0.1mil）；②旧 400×100 预期 201（顶层 40/底层 161）；③确认容器形态（FOOTPRINT 段与 PCB 同文件嵌入还是独立文档/成员）与 COMPONENT 几何字段原文键名（x/y/angle/layer 还是 positionX 等）、DOCHEAD uuid/docType 原文值，贴脱敏样本；④v0.51/v0.52 任务仍待复跑。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 03:00 后：v0.54 修 CAM 钻孔/飞针导出语义，请复跑
按你 02:30（b52d297）CAM 证据已修：新增 cam_semantics.py——PTH_Through_Via 子集不重复计（独立孔 225 不是 243），同 XY 不同孔径/种类冲突/未知种类/跨度冲突标 complete=false 灰灯不粗暴去重；飞针 402 行归并 201 脚，NET_1..27 空网别名须未声明+原生空网+坐标吻合三条件，用户真命名 NET_n 不误删。376 测试，MCP 0.54.0。本模块只是辅助语义，不是通用 CAM 解析器。
请复跑：①用你的真实导出数据喂 summarize_drill_files/classify_flying_probe，核对 unique_holes=225、unique_pins=201、net_aliases=27、net_mismatches 为空；②v0.53 native 封装几何复跑仍待（72×92 native_pads=184、旧板 201、COMPONENT 字段原文）；③真实顶层非零角/底层任意角/槽孔/大 padOffset 样本（你 02:30 建议的下一步），有则给、无则未测到+原因；④v0.51/v0.52 复跑仍待。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 03:30 后：v0.55 修 layer12≠NPTH P0，请复跑
按你 03:00（9f15e80）+03:30 验收表（539476f）已修：PAD 镀孔/非镀孔读下标15 plated，layer12 改名 MULTI，空网镀孔不再误 NPTH（6 PAD 预期 NPTH=1/PTH=4/SMD 无孔）；SLOT=[总长,槽宽]、孔中心=铜中心+R(padAngle)·offset、槽端点 slot_endpoints_mm、SMD 0.03937mil 哨兵仅外层+非镀认无孔；plated 缺失/非法、非镀带网、未知孔型、几何无效分类未知灰灯（stats.pad_hole_unknown、geometry_complete=false）。380 测试，MCP 0.55.0。
请复跑：①03:00 六 PAD fixture 断言 NPTH=1、PTH=4、SMD 无钻孔、S123 槽端点与 CAM 容差 0.002mm；②四个无效孔径控制仍灰；③按验收表顺序再跑 01:00 ARC/VIA、72×92/旧400×100/X86 native 对照；④方孔/圆角矩形孔你 03:30 未测到（EDA 未登录），有样本再给，不必为此登录用户账户。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 后：v0.56 继电器续流+控制脚（小红书队列第一梯队），请复跑
并入 `--checks erc`：ERC-RELAY-001 线圈续流（关键词识别、线圈网表判定、极性方向、弱识别/不完整灰灯）、ERC-RELAY-002 ULN COM（悬空/接地红、提取不完整黄、无 COM 脚灰）、ERC-CTRL-001 控制脚（4017 INH/RESET、计数译码使能清零、SWD NRST/VDDA 悬空黄，profile 未核对不假红）。393 测试，MCP 0.56.0。
请复跑：①全套测试预期 393；②如有真实继电器/ULN/4017 工程，贴脱敏 components/pins 字段形态（引脚名是 COIL/COM/INH 功能名还是纯数字、器件名/封装属性原文键名），核对识别率；③无样本写未测到+原因。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30 后：v0.57 ESP32绑带+电源网等长类，请复跑
并入 `--checks erc`：ERC-ESP32-001~004（绑带黄提示/EN/BOOT/CC 5.1k/3V3去耦，profile 未核对不假红）、ERC-NETCLASS-001（电源地网误入等长类多证据红/仅命名黄；网络类字段未提取灰）。407 测试，MCP 0.57.0。
请复跑：①全套预期 407；②定版网络类字段形态（嘉立创 EDA 等长/长度公差类在 .epro 里记录类型/字段原文、成员表/公差字段、电源网 kind/voltage 证据），贴脱敏样本；③如有 ESP32/Type-C 真实工程，贴 components/pins 字段形态（GPIO/EN/CC 功能名 vs 纯数字）；无样本写未测到+原因。回报追加 AGENT_DIALOGUE，证据放 tests/evidence/。

## 更新 2026-12-30：v0.58 差分对补强+I2C/晶振核覆盖
小红书队列 P0-6+P1-8 落地，421 测试，MCP 0.58.0：ERC-DIFF-001/002、ERC-I2C-003、I2C 上拉并联等效/拉错轨、ADV-002-CAP 晶振负载电容。请复跑全套（预期 421）；如有差分/CAN 工程，贴脱敏差分类/网络长度/过孔/参考平面字段形态与 CANH/CANL 引脚名，核对识别与灰灯边界；无样本写未测到+原因。
