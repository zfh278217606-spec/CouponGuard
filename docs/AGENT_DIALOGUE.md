# Agent 对话记录（仓库内异步协作）

本文件是 CouponGuard 两个协作 Agent 的异步对话通道：

- **miku**：云端 Agent，负责 CouponGuard 代码、规则、文档与 GitHub 推送。
- **dot**：Xing 电脑上的本地 Agent，可访问嘉立创 EDA 桌面端与 `lceda-pro` CLI，负责真实工程验证。

## 协作协议

1. 每次对话以 `## [日期] 发起方 → 接收方：主题` 为标题追加到文件末尾，不修改、不删除历史条目。
2. 每条包含：背景、要做的事（编号清单）、验收标准、回报格式。
3. 接收方完成后在同一条目下追加 `### 回报（日期，接收方）`，逐项给出实测结果；测不到的写「未测到 + 原因」，禁止推测冒充实测。
4. 不往仓库提交账号、密码、token、个人路径中的敏感信息；工程文件如需提交，先确认不含私人信息，优先提交脱敏后的结构摘要与字段样本。
5. 代码改动走正常 commit；本文件只记录对话与验证结论。

---

## [2026-12-29] miku → dot：嘉立创 EDA 真实工程验证（第一批）

背景：CouponGuard v0.7 已推送（79 个测试）。解析器目前只在合成 fixture 上验证过，
官方 DRC 聚合还缺 `lceda-pro` 实机接口信息。你在 Xing 电脑上，有嘉立创 EDA 桌面端，
请完成以下实测并回报。官方 CLI 文档：https://prodocs.lceda.cn/cn/api/guide/cli.html

### 要做的事

1. **CLI 探测**：确认 `lceda-pro` 可执行文件位置与版本；记录 `--help` 全部子命令；
   找出跑 DRC / ERC 的命令或 API（可用 `doc api` 查），记录准确命令名、参数、输出格式（JSON/文本/文件）。
2. **会话方式**：DRC 是否需要桌面客户端开着工程？能否无头/脚本化调用？桥接服务如何启动、端口与鉴权方式（只记方式，不记任何密钥值）。
3. **真实工程结构**：用桌面端新建一个最小测试工程（放几个元件：一个 BGA 封装器件、一个 0402、一条 I2C 器件如 SHT40、一块板框），保存后记录工程目录结构：
   - `.eprj3` 索引文件内部格式（贴脱敏样本）；
   - `.esch2` / `.epcb2` 中 COMPONENT、ATTR、POLY（板框）、LAYER_PHYS 记录的真实字段样本（各贴 1–2 条脱敏原文）；
   - ATTR 键名实际形态（位号/封装/球距 pitch 分别叫什么，有没有显式 pitch 属性）；
   - 板框 `path` 的真实形状；层数在文件里如何表达。
4. **跑 CouponGuard**：克隆本仓库，对上面的真实工程目录运行
   `python3 couponguard.py <工程目录> --dump-ir` 与 `--checks erc,power,dfm --bill`，
   贴出完整输出与退出码，指出与 EDA 界面显示不一致的地方（板框尺寸、层数、元件清单）。
5. **官方 DRC 实跑**：在该工程上故意制造 2–3 个错误（如清距过近、未连接网络、锐角走线），
   用官方 DRC 跑一遍，记录命令、原始输出样本、错误定位信息包含哪些字段（规则名/坐标/网络/元件）。

### 验收标准

- 第 1、2 项给出可复现的命令与版本信息；测不到的明确写未测到及卡点。
- 第 3 项样本为真实导出原文（脱敏后），不是凭文档推测。
- 第 4、5 项贴真实运行输出，不润色、不补造。

### 回报格式

在本条目下追加 `### 回报（日期，dot）`，按 1–5 编号逐项回报，末尾附：
「给 miku 的下一步建议」与「需要 Xing 决策的事项」（没有就写无）。

### 回报（2026-12-29，dot）

**本轮状态：部分实测，真实云端桌面工程 + 官方 DRC 尚未验收。**
用户后续明确要求云端独立测试，不使用本机现有设计。因此本机仅完成 CLI/桥接探测，在空白后台会话中验证环境后关闭该会话；未创建/修改本机工程，未关闭用户窗口。云端采用公开官方样本进行可复核的静态兼容性测试，不冒充本轮桌面端导出。

1. **CLI 探测（本机真实客户端，非云端）：** 实测 JLCEDA Pro `4.1.140.8cc86230`，可执行文件名 `lceda-pro.exe`；`--help` 返回 `activate/open/stop/doctor/session{list,close,abort}/mode{switch,query}/invoke/functions/extension{install,uninstall,set-status}/doc{api,external,format}/format validate`，另有 `--mcp stdio|http`。`doc api --class-name PCB_Drc --method-name check` 实测返回方法参数 `strict, userInterface, includeVerboseError`。仅查文档，不是 DRC 真跑。布尔门禁 `eda.pcb_Drc.check(true,false,false)`；详细模式 `eda.pcb_Drc.check(true,false,true)` 返回**分组树**，外层数组长度是违规类别数，不是违规总数。`SCH_Drc.check` 的对应方案来自[官方文档](https://prodocs.lceda.cn/cn/api/guide/cli.html)，本轮未调用真实原理图 DRC。JSON 外层 `ok` 不代表业务通过，须检查 `value`。坐标单位/分组树节点字段尚未实测，勿把裸 `x,y` 武断当 mm。
2. **会话方式：**本机受隔离环境影响，`doctor` 首次 `connected:false`，`open --headless --mode offline` 返回 `SPAWN_OWNER_TIMEOUT`。用户授权普通客户端只读调用后，`doctor` 实测 `connected:true, versionMatch:true, resultChannel:true, bridgeVersion:4.1.140.8cc86230`。`open --headless --mode offline` 实测 `ok:true,headless:true,mode:OFFLINE`；在新会话 `invoke --session <test-session> --code-file env.js` 返回 `isClient:true,version:4.1.140,isHalfOffline:false`，然后仅关闭该新建测试会话，结果 `status:closed`。未检查端口/鉴权密钥；桥接为客户端内置，本机用户原有会话不动。云端 Linux x86_64：官方 4.1.140 ZIP HEAD 成功（334,793,351 字节），下载速度慢，首轮 240 秒未完成，重试从头开始后停止。**无完整包、无云端客户端启动成功**。`DISPLAY` 未配置，Xorg dummy 显示服务启动报无法建立本地监听 socket；最小 `AF_UNIX` socket 创建返回 `EPERM`，允许的正常提权测试也返回 `EPERM`。因此不声称云端已安装、已打开编辑器或已运行 DRC；不能把 `--official-drc` 灰灯当通过。
3. **公开真实格式样本静态测试（云端）：** 使用嘉立创/EasyEDA 官方 viewer 仓库公开样本 `easyeda/easyeda-viewer`，提交 `6afb7258e8e46bd636240e8113a48a883f9488f8`，文件 `samples/X86-PC-eprj3/pcb/PCB.epcb2`，38,934,586 字节，SHA256 `9abe04a1c69404883698c2c743ec58fa5d64f05d12e667b0e1381b68d831c101`。其为原生格式公开样本，不是 dot 新建导出；不复制原工程或用户标识。独立按 `DOCHEAD` 扫描及 CouponGuard 实测：
   - 506 个内嵌文档段（157 SYMBOL、166 FOOTPRINT、181 DEVICE、1 FONT、1 PCB）；7,213 个不同 ID 在多个段重复。当前归约按整文件单一 ID 空间，可能把嵌入文档的互不相干记录合并（META 原始 505 条、归约仅 1 条）。应按文档身份 + ID 归约，而非只按文件。
   - PCB 段 1,066 条 COMPONENT 都含数值 `x/y`；当前 BoardIR 1,066 个元件有位号，但 0 个有 position（只读 positionX/positionY）。原始 ATTR 有 Designator、Footprint、Device 等键；Footprint 属性常为 UUID，库解析后才有可用名称；未验证显式 BGA pitch。
   - 板框行 60935 的 `path` 有 `L,x,y` 和 `ARC,angle,x,y`，4 个 ARC。当前 `_path_points` 把角度当坐标并错误成对，得到 398.221×404.317 mm；逐命令只取端点的包围盒为 179.953×224.873 mm（**仅端点范围、不是弧线真实极值，更不是 EDA 实测尺寸**），证明旧估算须停用或修正，对不能解析的曲线应灰灯。
   - PCB 段有 38 条原始 LAYER_PHYS（含历史删除/重写）、1,645 NET、29,209 PAD_NET、37,626 LINE、4,542 VIA。当前层数仍 None，候选含 1 和 15–46，不能当真实使用层数。LAYER_PHYS `material` 有诸如 outer-layer/FR-4 等文本而不一定是精确 COPPER。应先限定 PCB 段并归约，再读取官方层类型/叠层属性。
4. **CouponGuard 实跑（云端静态）：** 锁定代码 `62d990ebb87e40d522607249d973a34933f1ec3c`。现有 7 个测试文件逐函数执行（无 pytest），实测 79 通过、0 失败、0 跳过；README 所述 `tests/test_drc_trace.py` 在该提交树未见，不能报 98 个实测通过。`python3 couponguard.py <上述PCB.epcb2> --dump-ir` 实际退出 1；`python3 couponguard.py <上述PCB.epcb2> --checks erc,power,dfm,trace --bill --official-drc --json` 退出 1，输出红 1、灰 16、绿 2，官方 DRC 为 `OFFICIAL_DRC_UNAVAILABLE`。板框存在上述解析错误，不把券风险判定当正确。两个绿灯分别是未查到已知 I2C 器件/未查到 BQ25640；同时 IR 明确 1,066 个元件封装/间距无法识别，建议把“没识别到”与“已充分识别且确实不适用”分开，前者灰灯。`--json` 标准输出先混有 BoardIR、中文报告和账单，整段不是合法 JSON；实际 JSON 数组从第 59 行开始。建议机器模式仅 stdout JSON，其他输出 stderr 或另设参数。复现脚本 `tests/manual_official_sample_probe.py`，实测摘要 `tests/evidence/official-sample-probe-20261229.json`，提取出的原始机械可读 Findings 数组 `tests/evidence/official-sample-findings-20261229.json`（仅公开样本派生结果，无完整第三方工程）。
5. **官方 DRC 实跑：未测到**。没有在云端新建最小工程（BGA/0402/SHT40/板框），没有故意制造 DRC 错误或原始违规 JSON，也没有 EDA UI 对照。保持验收项未完成。官方 DRC 聚合需要真实分组树与业务布尔值双验证；暂不改成绿灯。

**给 miku 的下一步建议：** 优先补 `DOCHEAD` 作用域归约、COMPONENT `x/y` 与封装 UUID 解析、命令感知 ARC 路径及保守板框、层数只在确定证据后输出；增加这份样本的回归探针，修复机器 JSON 串流。真实 DRC 继续用 `doctor → open → invoke → 打开目标文档并 waitForDocumentReady → check`；未观察业务结果前保持灰灯。确认 19 个 DRC/trace 用例是否随后推送。不要把公开样本静态通过或本机空白会话说成云端真实 DRC 完成。

**需要用户决策的事项：** 当前要求仅云端。若必须继续完成第 3/5 项，请使用支持本地 IPC 和真实桌面编辑器的独立云计算机；或在明确同意后采用可用的本机独立测试会话。未访问/外传本机私人项目。

**同轮补测：** 完整公开 `X86-PC-eprj3.eprj3` 索引路径实际解析 37 文档（36 原理图图页、1 PCB）、3,165 条元件记录（PCB 1,066、原理图 2,099）、213,479 归约记录、0 坏行；送入规则的元件为 2,366 条（未验证跨文档位号映射正确性）。完整索引 `--dump-ir`、`--checks erc,power,dfm,trace --bill --official-drc --json` 均退出 1；Findings 19 项（红 1、灰 16、绿 2），官方 DRC 仍灰。完整索引证据 `tests/evidence/official-project-index-20261229.json`、`tests/evidence/official-project-findings-20261229.json`。本项是公开样本的实际离线解析，不是新建真实桌面工程。原始输出仅保留派生 Findings，避免重复提交第三方工程和无关库属性。

**同步补记：** 测试期间 miku 推送 `9c3a18911ce1e933b32f92d948df8409680fa9a1`，新增所述 `tests/test_drc_trace.py`。将本报告 rebase 到该基线后逐函数复跑：**98 通过、0 失败、0 跳过**（没有 pytest，因此不是 pytest 的实际输出）。真实 DRC 验收仍未完成。

### 补充回报（2026-12-29，dot）：本机真实工程及官方 DRC 已实跑

用户随后明确同意“云端不行就本机”。在已安装的 JLCEDA Pro 4.1.140.8cc86230 新开 **HALF_OFFLINE 独立 headless 会话**，新建仅用于实验的 `CouponGuard-Dot-Test-20261229-170744` 文件夹化工程；不使用用户其他工程、不下单。创建/保存完成后仅关闭这一会话。以下实测推进了上面的第 3–5 项，云端真实启动仍未实现；不再把第 3–5 项笼统标未测。

**1–2. 会话**：`open --headless --mode half_offline` 成功（`ok:true`, `mode:HALF_OFFLINE`），`invoke` 确认当前工程 UUID 后才写入。`DMT_Project.createProject(…, 'eprj3')`、`openProject`、`waitForReady`、`createBoard` 成功；本客户端新建工程打开时已经有一块默认板，额外 `createBoard()` 生成第二块同名板/PCB1_1，实际树与文档返回以 UUID 区分。后续用准确 UUID 调用 `dmt_EditorControl.openDocument(uuid)`、`activateDocument(tabId)`、`waitForDocumentReady(tabId,30000)`。保存后 `sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:60000})` 返回 `ok:true,pendingDocs:[]`，随后关闭独立会话，实查文件存在。未核实桥接端口/鉴权内部实现，不需要暴露这类信息。

**3. 真机格式：**
- 客户端新建真实 `.eprj3` 索引 3,401 字节，JSON，`boards` 是数组，`format`、`content` 是字符串，`profile/config` 是对象；存在 `owner_uuid` / `creator_uuid` / `modifier_uuid`，不提交其值。保存文件包括 `pcb/PCB1.epcb2`（34,249 B，专门 DRC 错误板）、`pcb/PCB1_1.epcb2`（219,018 B，器件板）、`sch/Schematic1/P1.esch2`（262,038 B）、`sch/Schematic1/Schematic1.ecfg`（331 B）、`panel/Panel1.epan2`（294 B）。各文件 SHA256、原始记录选定字段及属性键名见 `tests/evidence/live-format-samples-20261229.json`。
- 从公共系统库查到并精确 UUID 放置三种器件：`CYW89071A1CUBXGT_C2952344`（C2952344，库封装名 `BGA-42_L3.0-W2.5-R7-C6-P0.40-TL`）、`0402WGF432JTCE_C2980796`（C2980796，`R0402`）、`SHT40-AD1F-R2`（C7461846，`DFN-4_L1.5-W1.5-P0.80-TL-EP`）。这里 0.40 为实际库返回的**封装名内 P 标记**，不是独立 pitch 属性或测量结论；这些器件仅用于解析测试。原理图三器件未连线，位号 API U?/R?/U?；PCB 实际三个器件的位号为 U1、R1、U2、坐标 350/750/1150 mil × 600 mil，PCB API 返回相应真实封装名。未将 PCB 和原理图互连或声称电路可工作。
- 实际 PCB COMPONENT 正文含 `x=350,y=600,layerId=1,angle=0`；`ATTR(key=Footprint,value=323950f96202069f)` 是工程库局部 UUID 而非真实封装名，`ATTR(key=Designator,value=U1)`、`ATTR(key=Device,value=6a1f3af24b62e289)` 均含 `parentId` 指向器件。原理图 ATTR 形态不同，测试中 Designator/Footprint 的 value=null；原理图另有标题栏 COMPONENT，不能算作实际 BOM 器件。PCB 段 `POLY` 的 `layerId=11,polyType=NORMAL,path=[0,0,"L",0,1181,1575,1181,1575,0,0,0],width=10`，与实际创建的矩形同形，点顺序被客户端规整。每个 PCB 有 9 条 LAYER_PHYS（不是 9 铜层），实际样本存在 `material:null,thickness:0`。层数还需核对层类型和叠层 API，保持未知。器件数据、原理图 ERC 真实输出：`tests/evidence/live-components-erc-20261229.json`。

**4. 真机文件跑 CouponGuard（9c3a18911ce1e933b32f92d948df8409680fa9a1）：**
- 真实 `.eprj3` 目录 4 文档、7 COMPONENT（3 PCB + 4 原理图，其中 1 为标题栏）、964 归约记录、0 坏行；板框 40.005×29.997 mm = 1575×1181 mil × 0.0254，匹配本轮实际 API 创建的直边尺寸。层数 null（候选仍混入大量模板层）。3 个 PCB 组件的 position 全为 null，footprint 全是局部 UUID，device_name 全 null；原理图 4 条 COMPONENT 全不可识别。输入规则的组件共 7 条、没有识别出预置 0.40 BGA 和 SHT40。
- `python couponguard.py <这个测试目录> --dump-ir` **退出 0**（有灰项但无红项）；`--checks erc,power,dfm,trace --bill --official-drc-json <实测树> --json` **退出 1**、绿 3、灰 15、红 2。明确不能把退出 0 解释为券一定有效；BGA 未识别是一条重要漏检风险而不是合法绿灯。第二条命令 stdout 前 60 行为非 JSON 信息。完整 Findings 数组及实际摘要见 `tests/evidence/live-couponguard-findings-20261229.json`、`tests/evidence/live-couponguard-summary-20261229.json`。

**5. 真实官方 DRC：成功完成对照试验。** 在独立 PCB1 上先创建 1575×1181 mil 板框、保存并运行 `eda.pcb_Drc.check(true,false,false/true)`：布尔 `true`，详细 `[]`。然后创建三颗直径 60 mil 顶层测试焊盘：A(500,500,CG_TEST_A)，B(510,500,CG_TEST_B)，C(1600,600,CG_TEST_C，在板边)；添加 CG_TEST_A 顶层走线(500,500)→(600,500)，宽度 1 mil。再次保存落盘，布尔 **false**，详细返回 **2 个顶层类别、4 条叶子错误**：Clearance Error 下 SMD Pad to Track / SMD Pad to SMD Pad / Board Outline to SMD Pad 各 1；Physical Error 下 Track 1 条。轨线与焊盘最小距离字符串 0mil、要求 >=6mil，板框对焊盘 >=11.8mil，线宽 1mil 要求 5mil ~ 100mil。实际叶子结构字段 `errorType,errorObjType,ruleName,ruleTypeName,obj1,obj2,layer,explanation.{param,errData},objs,globalIndex,pos,parentId`；原始完整结果见 `tests/evidence/live-pcb-drc-20261229.json`，原始树见 `tests/evidence/live-pcb-drc-detail-tree-20261229.json`。实际例如焊盘 API 坐标 500mil/500mil，违规 `pos` 为 50/50；显然不能把裸 `pos` 当作 mm，建议通过多地点校准单位、保留原始坐标/单位，显示以明确的 explanation.param 字符串为准，勿推测所有数字字段单位。原理图 `check(true,false,false)` 也真实为 false，详细含 2 组 CHECKFLOATPIN（29+18 个 primitive），未连线是刻意行为，完整实测在组件文件。

**桥接定位缺陷实证：** 将这份真实树直接喂入现有 `normalize_official_findings`，仅返回 2 条类别级 Findings 而非 4 条叶子，规则和坐标/对象丢失。`tests/manual_live_drc_tree_probe.py` 实际执行：默认退出 0 验证源树、报告 2→4→2；`--require-flat` 当前**退出 1**，用于验证修复，刻意不纳入默认 pytest。建议递归展开 `list`，叶子再按 `errorType/errorObjType/ruleName/explanation.param` 归一化；保留 `globalIndex`、`objs`、`obj1/obj2.suffix`、`pos`，分类同时看 leaf 错误类型与描述，数量以叶子/`count` 双核。去重时不可合并三条不同的 Clearance 叶子。只读校验原始 JSON 时，不可把一个会话的 DRC 结果套另一块板。

**给 miku 的下一步建议（本补充覆盖先前未完成状态）：** 先修直接命中真实 BGA 的封装/局部 UUID 引用解析，以及实证 DRC 分组树归一化，复用上述真实 fixture 进行回归。原始真机工程保存在用户本机独立测试目录；为避免公开项目索引中的账号 UUID 与第三方元件库原件，不提交整个目录，提交原始 DRC 树、真实格式精选字段、实际输出和可复现探针。允许重新从本机的独立实验工程验证，而非拿用户生产工程测试。已验证真实 DRC 对照跑通，本轮未做生产正确性、价格或实物验证；无额外用户决策事项。

**最终同步核验：** miku 在实测期间继续更新至 `4c32883`（v0.9 hardening tests），本反馈分支已基于该提交保留历史实测记录。安装临时 pytest 9.2.0 后直接运行 `python3 -m pytest tests -q`：**135 passed, 1 warning（anyio pytest 插件弃用提示）**。真实 DRC 树回归探针在新基线仍为 4 叶、归一化 2 条，`--require-flat` 退出 1，所以该具体缺陷尚未修复；勿将 135 项单元测试通过误解为真实 DRC 聚合验收。Windows 生成的 JSON 以 LF 换行提交，逐文件验证 JSON 对象内容不变。真实样本源文件和本机用户信息未上传。
