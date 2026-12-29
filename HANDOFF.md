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
