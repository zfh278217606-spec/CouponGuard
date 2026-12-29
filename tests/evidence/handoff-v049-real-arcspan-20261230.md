# [2026-12-30 01:00] 真机 ARC 与 blind/buried VIA 字段定版证据
冻结 main f05b69c (v0.49)，本轮 HANDOFF 无更新，但继续推进上一轮未测到的 ARC .epru 数组与实际 VIA 层跨度。嘉立创专业版 4.1.140 桌面端新建独立一次性工程（不是真实产品板，未下单、未生产，无实际导通/实物电气证明）。在自开 headless 会话由官方 API 创建已知参数、保存后官方导出 .epro/.epro2，直接读取 ZIP 实际 PCB 数组和 .epcb2 具名记录；自建会话最后已关闭。两个 PCB 文档分别是空的两层控制文档与四层启用测试文档，必须分文档看数据。所有图元ID与私有路径均去掉。

## 1. 真机 ARC 数组（此前缺真实样本，已解）
初始冻结导出 SHA256 60b7ba510f15f6d2ed6330062a2da79e36602e57f796de6a13c2a86b0bfdddb5，共3条。官方 API getState 实际返回与导出逐项对上：
```json
["ARC","<id>",0,"CG_ARC_POS",1,100,100,300,220,90.00000000000006,10,0]
["ARC","<id>",0,"CG_ARC_NEG",2,500,100,700,220,-89.99999999999999,12,0]
["ARC","<id>",0,"",15,100,400,300,520,45,8,0]
```
再另存第二份独立导出，API 创建 locked=true 120°，实际数组
```json
["ARC","<id>",0,"CG_ARC_LOCK",16,300,800,500,920,119.99999999999994,14,1]
```
位置（零基下标）0类型、1图元ID、2=0（未分组候选，不以此验证其他含义）、3网络名、4铜层ID、5/6起点x/y、7/8终点x/y、9有符号角（度）、10线宽、11锁定 0/1（真机正/负样本与锁定对照）。坐标/宽度 1mil=.0254mm，100 mil=2.54mm，10mil=.254mm；末位浮点误差不能按整数严格比较。具名 native 记录有 `startX,startY,endX,endY,angle,width,arcType:"DOT"`，原始样本前三条 +90/-90/45，与 API 一致。官方 [TPcbArc](https://prodocs.lceda.cn/cn/format/primitives/pcb/arc/) 指明逆时针正、顺时针负；本轮验证符号存储而非独立CAM圆心/G02/G03。不要把两个端点的直线当弧长；中心圆弧 CENT 未做实控，退化值/未知模式保留灰。净名空亦仍有几何（不擅删）。

## 2. 真实组织的过孔规则跨度：关键旧数组反例
同一实际导出 4 个 VIA：两个普通通孔（含空网络），两个引用盲埋规则，其 API 实际 viaType=1（具名 native viaType="BLIND" 两者），起止层由规则名区分。关键旧数组：
```json
["VIA","<id>",0,"CG_VIA_TH","",400,400,12,24,0,null,null,0,[]]
["VIA","<id>",0,"CG_BLIND","CG_TOP_INNER1",800,400,12,24,0,null,null,0,[]]
["VIA","<id>",0,"CG_BURIED","CG_INNER1_INNER2",900,400,12,24,0,null,null,0,[]]
["RULE","4","blindVia",1,{"blinds":{"content":[{"name":"CG_TOP_INNER1","staLayerId":1,"endLayerId":15},{"name":"CG_INNER1_INNER2","staLayerId":15,"endLayerId":16}]}}]
```
实际旧数组下标3 net、4 ruleName、5/6 x/y、7孔径、8外径，与普通原值12/24mil=0.3048/0.6096mm。**下标9对普通/盲/埋均为0，不能把0直接认定通孔，更不能从该下标推层跨度。** native `ruleName` 与 `RULE.ruleContext.blinds.content`同文档名字关联得 1→15（盲）、15→16（埋）。官方API初次用文件字段 staLayerId/endLayerId 写入API规则层表得到 null；实际API需要 startLayer/endLayer，第二次写入且读回正确，创建后两条规则 `used:true`，到旧导出变回文件字段；native ruleContext 追加 `viaSizeRule:"viaSize"`，旧 export不带此键。官方 [原生规则结构](https://prodocs.lceda.cn/cn/format/schemas/t-rule-context/) 和 [VIA 字段](https://prodocs.lceda.cn/cn/format/primitives/footprint/via/)与真实证据一致。规则缺名/重复冲突/起止层在另一PCB或禁用须未知；禁止按一层或孔径猜跨度。规则的1→15/15→16仅是实际编辑器导出关联，**不等于制造可交付或实际物理接通**。

## 3. 层数：独立双 PCB 真机控制及物理不一致
四层设置接口返回true，实际 getAllLayers layerStatus 1 的铜层是1/2/15/16，17为0，native LAYER.use同样启用/禁用。两份 PCB 分别：
- 空PCB: `["LAYER",1,"TOP","Top Layer",3,...]`，2同，15、16、17的下标4 = 0。
- 控制PCB: 1、2、15、16的下标4 = 3，17 = 0。旧数组位置1=层ID，2=类型，3=显示名称，4=启用/状态候选（真机相比已确认0 vs 3，未覆盖所有隐藏状态，不将其它非零状态一刀切）。
- **getStackup 仅报告物理铜1/2**，native LAYER_PHYS仅保存9条、无15/16真实物理叠层；旧 .epro导出额外得到 `["LAYER_PHYS",15,"",0,0,0,0]` 和16同样零厚度。即逻辑启用4层及规则跨度与物理堆叠不完整共存。产品应将两个来源分开报告，不能将零厚度占位当已定版物理层，不能把铜层下界1或未定物理层当真实一层板；按 selected PCB 处理，不合并空 PCB 和试验 PCB。

## 4. v0.49 本轮实际复跑
初始3 ARC +4 VIA冻结 .epro（后加锁定弧的独立导出不混读）：
- .epro extraction 204/213 = 95.7746%，ARC 0/3，VIA 4/4，NET5/5；未提取ARC3/LAYER4/LAYER_PHYS2；via记录中仅坐标、孔/外径有结果，**CG_BLIND/CG_BURIED ruleName及起止层完全丢失而 geometry_complete=true**（该标志当前只按PAD/VIA记录提取计）。traces_complete=false、DFM-TRC-000 unknown，exit3，灰灯规则正确、不假绿。旧 layer candidate仅[1]、lower_bound=1，对照实际逻辑控制PCB 4层启用错误；文档范围需单独处理。
- 同阶段 native PCB（加锁定弧前）60/82=73.1707%，ARC0/3、VIA0/4、NET0/6、LAYER_PHYS0/9（NET6为原生记录口径，不等于实际5个非空网），逻辑 layer candidate [1,2,15,16]；exit3。native四层候选与旧数组[1]不一致，原生实际物理堆叠仍缺内层。新追加锁弧仅用于字段11，未混入上面 v0.49 数值。

## 优先修订与复验条件
1. ARC 解析真实阵列位置并保存有符号角，保留原始曲线而非直线；正/负/空net/锁定/内层及范围边界作为独立回归。先按 DOT证据支持；非支持模式保灰。
2. VIA 规则名按文档作用域关联，区分 through/declared blind/buried/unknown；普通、同规则名字在不同PCB、缺规则和禁用起止层反例。将 via字段完整性与记录提取率分开，未证实跨度/物理叠层不把检查判绿。
3. 旧 LAYER 类型1、2、15、16及字段4逻辑启用实控，区分物理 LAYER_PHYS、占位；多PCB分开。真实四层物理栈与CAM盲埋钻孔文件仍没获得完整证据；不得把本试件当制成板。后续再验证真实物理四层规则和 CAM；没有证据时继续灰。

证据：`v049-real-arcspan-raw.json`、`v049-real-arcspan-parser.json`。无需重复整套347测试（main未变，上一轮已通过）；本轮是真机独立新增测试。
