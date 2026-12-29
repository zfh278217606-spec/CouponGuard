# [2026-12-30 01:30] Native PAD_NET clean / mixed-format 真板对照（v0.49 延伸取证）

main f05b69c / HANDOFF未变。不是重跑已完成347测试或01:00试件：本轮直接读取两份真实 .epcb2 源文件，按 DOCHEAD 框定实际 PCB，独立解析并对照官方网表。结论是 **native PAD_NET实际上有足够端点字段；但不能只按当前文档四段id形态解析，更不能对旧新双份冲突/悬空组件引用假绿。**

## 1. 真实独立72×92主控：干净的 native 正例（未改用户工程）
源SHA256 a463060dd48e847dc767b1d8e108f0702252f338eb7548b52893123a445945a6，历史同一候选 21:49 EDA桌面保存并导出官方 PCB netlist。原生记录实际 PCB DOCHEAD 1个：COMPONENT50、NET32、LINE466、VIA21、PAD_NET184、独立PAD0。嵌入FOOTPRINT 21个/110原始PAD，SYMBOL 26个/ARC3（**原理图类型圆弧，不能算PCB走线**）。这个原始分段与v0.49统计归约不同，不能混成产品准确率。

实际 native `PAD_NET` id 是外层 header 的 JSON 字符串：
```json
{"type":"PAD_NET","id":"[\"PAD_NET\",\"<component-id>\",\"1\",\"<pad-id>\"]"}||{"padNet":"LUX","padLen":null}
```
header 解 JSON 数组，第1索引componentId，第2索引引脚号，第3索引封装局部padId；`padNet` 为 body 字段。先在同一PCB以COMPONENT id关联ATTR body 的parentId/key=Designator/value；native 50/50组件有唯一位号。独立统计184条全为四段id，184个唯一物理键，184/184组件与位号匹配，0缺失/0冲突/0孤儿、0未声明网络（空网是单独NET记录）。按位号+引脚号+网络逐项对照官方导出 **184/184一致，0缺失、0多余、0差异**，含31空网络，与官方网表31空网络一致。不能将有意NC和悬空混为问题；更不能据此判定真实物理线路导通。该步骤是独立只读join，不是v0.49产品能自动做到：现版本native仍0/184 PAD_NET（上轮真实111/886记录提取率12.5282%）。

## 2. 官方公开 X86-PC：混格式冲突反例（同一实际PCB，非STM32）
官方样本 .epcb2 SHA256 9abe04a1c69404883698c2c743ec58fa5d64f05d12e667b0e1381b68d831c101。原始分段：PCB 1、1066实际COMPONENT、1393 NET（含空名）、37614 LINE、4542 VIA、8 PCB ARC、13145 PAD_NET。另有157 SYMBOL/28原理图ARC、166 FOOTPRINT/5358原始PAD、181 DEVICE、1 FONT；这些不是PCB实际器件/焊盘个数。1066实际PCB元件都有唯一Designator；另9个Designator属性的父ID不在当前实际COMPONENT集合。历史产品3165及2366未知封装并不是X86物理器件总量。

X86的 13145 PAD_NET 中：
- id三段（旧）：6618条，形态 `["PAD_NET","<component-id>","2"]`，局部padId在 body.padId（6618均非空）；其中1792条组件存在、4826条父组件找不到。
- id四段（新）：6527条，局部padId由 id[3]提供，body无padId（6527）；6521条组件存在，6条找不到。确实是同一PCB里的混格式，不是两个项目或猜字段。
- 统一到 (componentId,pinNum,localPadId) 后，13145行→11351不同键；1794个重复键，其中428个有不同网名（427个能关联现有组件，另1个父组件缺失）。每个冲突键的四段记录ticket更新且文件行号更后，提示迁移/旧行残留可能性，但**未取得同一X86桌面官方导出作为独立真值，不直接宣称后一条一定权威，不能把unknown静默变绿**。真实例：同物理键pin35，三段记录ticket1319 net=$30N94，四段ticket4048403 net=$AU4_35。两者并非不同局部焊盘；相同物理键。另有45条 PAD_NET 的net未在实际PCB NET键中声明（45条空引脚号是另一个统计，不能认为同一批），1552条空net。对未能归属的组件行/冲突物理键应保留计数、位置线索和待验证状态，不能给出虚假完整网表。
- 1393 NET头部id为 `["NET","网络名"]`，body不是netName。NET名可能数字开头、空、含+或$，名称不能靠字母正则猜；按实际键类型和语义核验。实际37614条LINE的netName均非空且能在PCB NET键中找到。X86的4542 VIA全为具名NORMAL、空ruleName，独立4层物理元数据可见但没有真实盲埋规则（本轮没有强行当成盲埋样本；01:00另有实际规则关联证据）。

官方数据结构：[PAD_NET](https://prodocs.lceda.cn/cn/format/primitives/footprint/pad_net/)、[封装体系](https://prodocs.lceda.cn/cn/format/pcb/component/)（body.padId可选）、[CLI原生格式示例](https://prodocs.lceda.cn/en/api/guide/cli.html)（四段形态）；实际旧版三段+body与新版四段都要支持。遇同一物理键重复同网可合理合并但保留原始行计数；重复不同网不得按JSON排列或单纯ticket自动放行，除非证明同类型迁移规则和独立官方网表；同pin不同局部padId必须分别保留。

## 3. Native LAYER_PHYS 不能仅用 material="COPPER" 判断；实际四层正例
官方 [TLayerPhys](https://prodocs.lceda.cn/en/format/primitives/pcb/layer_phys/) 明确外层id为数组字符串 `["LAYER_PHYS",layerCode]`、zIndex确定物理顺序。X86逻辑 LAYER.use true 为1/2/15(VCC)/16(GND)，17 false。物理四个铜层记录都存在且thickness原始值1.378：1/2 material="Outer layer thickness 1oz"，15/16 material=""；zIndex依次1000/1002/1004/9000。因此要求数值层键+逻辑铜类型配合物理记录，不能以material字符串等于COPPER或非空为判据。独立72×92原生逻辑启用层1/2、15/16禁用；物理层1/2材料null、thickness1.379/1.378，zIndex1000/9000。01:00四层逻辑启用但物理仅1/2/0厚度内层占位的对照仍成立。厚度本次仅报告原始值，文档厚度单位说明与之前API getStackup mil/已知铜厚口径存在需要单独校准的差异，不直接换算或认定制板叠层已放行。

## 4. 下一步给实现者
- 先从实际PCB DOCHEAD解析键数组（NET、PAD_NET、LAYER_PHYS；不要把复合id当成普通16位ID），按同文档实例+局部pad定位，已获得184/184正例和实板迁移冲突负例。
- 区分行提取率与唯一端点/物理焊盘可用性；计数即使100%，仍需要处理重复/孤儿/未声明net/空网络/缺真实物理层。以上428/427、4832及45为实际统计。实际X86终端权威关系需官方导出另证，不依据这一样本替换真实冲突网络。
- 两份真实源只读，无本机工程公开、未改main/产品代码、未下单/制造、无费用。证据见 `v049-native-keyed-x86-audit.json` 和 `v049-native-keyed-core-audit.json`。后续 HANDOFF 修订后针对同一快照回归，或核验实际封装局部PAD坐标变换及组件几何，不重复本轮。
