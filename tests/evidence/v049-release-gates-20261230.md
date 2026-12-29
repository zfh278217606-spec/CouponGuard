# v0.49 真机回归优先级清单（12/30 03:30）

main f05b69c、HANDOFF 无变化；已修复的 v0.49 基线 347 pytest / 真 DRC nested 4/4，不重复运行相同版本。本页汇总 00:00–03:00 **已实测**证据，便于下一版本一次对照验证，不是产品通过声明。

| 优先级 | 必须满足的回归验收 | 真实证据/基线 |
|---|---|---|
| P0 | 旧格式 PAD 多层 layer=12 **不等于 NPTH**，按镀孔字段 f15 及有效孔数据；SMD null/真实占位区分，缺失/非法/冲突灰。 | [03:00 真机 PAD](handoff-v049-padshape-real-cam-20261230.md)：6独立PAD=4镀孔、1非镀槽、1无孔，v0.49误判4，需 NPTH=1 而非5。32PTH+1NPTH=33个真CAM孔（含28组件脚）。 |
| P0 | native PCB 文档解析真实 NET/LINE/VIA/ARC/PAD_NET，不把库原始PAD、SYMBOL ARC或墓碑当板实体；每项字段缺失保灰。 | [01:30 keyed PAD_NET](handoff-v049-native-keyed-padnet-20261230.md)：72×92板50组件/32NET/466LINE/21VIA/184PAD_NET；产品0/184，独立与官方184/184无差。X86原生实际8PCB ARC、13145 PAD_NET，另库28ARC。 |
| P0 | PAD_NET 以实例、pin、局部pad ID为键，join同PCB COMPONENT、ATTR、FOOTPRINT，不以孤立ID去重；混合三/四段键统一，孤儿和冲突标灰，不猜后者权威。 | [01:30证据](v049-native-keyed-x86-audit.json)：X86 4832孤儿、1794重复、428冲突（427父元件在）；无独立X86官方网表。 |
| P0 | 几何中心/角度/孔形/镀孔/偏移单位与真实CAM匹配；底层先镜像Y再旋转，pad角=comp−local；使用实际0.1mil以内的独立API误差，钻孔匹配0.002mm；不得用记录提取率代替字段完整性。 | [02:00 pad geometry](handoff-v049-native-pad-geometry-20261230.md)：184+201=385真实pad，中心误差≤.1mil；[03:00 arbitrary angle](handoff-v049-padshape-real-cam-20261230.md)：顶37°/底123° 28脚；偏移槽端点误差≤.000005251mm；旧SLOT [长,宽]、API [宽,长]。 |
| P0 | 真实盲埋 via 层跨度与逻辑/物理栈区分；旧 VIA[4] ruleName 查同PCB RULE blindVia.blinds.content，不能按数组 f9 判断盲埋；ARC [4]层/[5:9]坐标/[9]signedAngle/[10]宽度/[11]lock；未提取时 traces_complete=false。 | [01:00真机ARC/VIA](handoff-v049-real-arcspan-20261230.md)：3ARC+4VIA，1→15与15→16；4逻辑层并非实际4层物理铜；产品 .epro ARC 0/3、VIA 4/4但span丢失，native VIA 0/4。 |
| P1 | CAM：全部PTH位置及刀径双射，via子文件是全集子集，不重复计孔；飞针重复行按真实端点去重；空网自动占位只使用已交叉验证的具体映射，不能泛删 NET_n。 | [02:30真CAM](handoff-v049-public-cam-drill-20261230.md)：219 PTH含18via、6NPTH=225；402探针行201端点，174真网相同、27空网被逐个命名；4负例均识别。 |
| P1 | NPTH未知用途、无效孔径、未确认层/工艺/券、真实pins完整性不得假绿；官方DRC原始嵌套叶子数守恒。 | [00:00真实回归](handoff-v049-f05b69c-20261230.md)：旧公共模型201/201位号与网表一致，6×3.2mm机械孔匹配；缺/负/零孔径错误计入安装，需有效性保护；347测试/真DRC nested 4/4。 |

## 下一版回归顺序

1. 检查新 main/HANDOFF，独立 immutable checkout 跑全 pytest 与真正 DRC nested 对照。
2. 先重复 **真实 03:00 6 PAD fixture** 和四个无效孔径控制，断言真实非镀孔数、独立孔及组件脚CAM位置/孔径/槽端点；测试反向（明确PTH、无孔、缺镀层、矛盾网名）。
3. 再重复 **01:00 ARC span**，验证真实坐标、正负角、锁和 layer rule join，以及逻辑层与物理铜层；未证 CAM 的圆弧中心几何不作为已通过。
4. 最后复跑 **72×92、旧公共400×100及官方X86 native**，比较上述真实基准和 by-type/unextracted 口径，报告 false-green / 灰灯；实物及工艺外部条件仍不得臆定。无需重新构建相同 fixture。
5. 03:30尝试新增独立两层圆弧CAM、方孔/圆角矩形试件，当前本机 EDA 创建独立工程返回“尚未登录，请登录后再试”，已正常关闭自建 headless 会话，**未生成新工程或新CAM**，不登录用户账户、不重复创建。公开X86 native 的5358库PAD中1665圆孔、43槽孔、3650无孔；未看到方/圆角矩形孔样本，不推广。该补充验证不是上述已获真实证据和修复的前置条件。

所有已获证据均在反馈分支9f15e80及其祖先；不修改 main、产品实现、生产工程、订单、券，未发起PR。
