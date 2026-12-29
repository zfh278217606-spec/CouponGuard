# v0.49 P0：真机多层焊盘金属化、偏移槽孔及任意角 CAM 定版（12/30 03:00）

main f05b69c/HANDOFF 不变。本轮不是旧样本重复：使用 EDA Pro 4.1.140 独立隐藏半离线一次性试件，不修改用户现有工程。创建矩形板框、6个独立PAD、2个同库DIP14（顶层37°、底层123°），API回读、落盘 native、旧 .epro、正式官方CAM导出与独立计算核对。自建会话已关闭；未制造、无订单。

## P0 真机反例：layer=12不是NPTH

安装版API枚举 EPCB_LayerId.MULTI=12（多层），TPCB_LayersOfPad取1/2/12。空网的镀孔仍是镀孔，不能以 layer12+空net 推出NPTH。实际6独立PAD：

|编号|真实原生/UI API|官方CAM|v0.49旧 .epro|
|---|---|---|---|
|R0|多层圆孔Φ40mil，镀孔|PTH，Φ1.016mm|误NPTH/非镀|
|R37|多层圆孔Φ40mil，37°，镀孔|PTH，Φ1.016mm|误NPTH/非镀|
|S37|多层槽宽25/长80mil，镀孔|PTH，G85，刀径0.635mm|误NPTH/非镀，槽尺寸未提取|
|S123|多层槽宽30/长90mil，镀孔|PTH，G85，刀径0.762mm|误NPTH/非镀，槽尺寸未提取|
|NP|多层槽宽35/长100mil，非镀|NPTH，G85，刀径0.889mm|NPTH/用途unknown正确，槽尺寸漏|
|SMD|顶层，API/native无孔|无钻孔|PAD无孔分类正确（旧数组却有极小占位）|

**4个真实镀孔全部被产品错判 NPTH**，真实独立NPTH=1，产品5，mounting_holes=0；旧格式 PAD6/6、整体232/236=98.3051% 且 geometry_complete=true。真实 native 63/121=52.0661%，PAD_NET 0/28、PAD 0/20、NET 0/1（20个PAD为14库+6板）；不是几何精度或真实物理数量。原产品 CLI 全检查 exit3，MECH-001/002/003均unknown；不声称总体全绿，但几何标志掩盖了错误。优先修正分类：**读取 plated 位，不能再把 layer12 直接命名 NPTHLayer**；如缺/非法/矛盾标志则保灰；若非镀但带网同样需要明确矛盾，不正常归类。

## 真机旧数组字段 / 单位

S123 脱敏原文（其他完整6记录见JSON）：

`["PAD","<pad-id>",0,"",12,"S123",1450,250,123,["SLOT",90,30],["ELLIPSE",160,180],[],-9,14,25,1,0,null,null,null,null,0]`

按从0起算：4 layer、5 pin number、6/7 铜焊盘中心XY（mil）、8 padAngle、9 hole数组、10 铜形数组、11 specialPad 数组、12/13 孔相对中心偏移、14 相对孔角、15 plated（实测1真/0假）、16 padType。WORLD X/Y不是实际偏移后的孔中心。Native 对应 `centerX/centerY/padAngle/hole/defaultPad/padOffsetX/padOffsetY/relativeAngle/plated`。API槽孔 `["SLOT",槽宽,总长]`，而文件旧数组 `["SLOT",总长,槽宽]`、native.hole.width=长 / height=宽（本试件实测）；不能将数组第一数用作钻刀直径。

**无孔哨兵**：SMD API/null、native hole:null，旧数组却为 `["ROUND",0.03937,0.03937]`，折合约0.001mm，官方无DRL条目，layer1无镀。仅在已证据匹配的外层无孔表示识别，不能推断所有0.001mm都无孔，不应把非法孔径统计成实际钻孔。另有旧记录负/零/缺字段需单独校验。

## 几何与独立CAM

孔中心 = pad中心 + R_CCW(padAngle)·(offsetX,offsetY)。槽方向θ=padAngle+relativeAngle，本试件槽长沿局部X；G85两圆心端点=孔中心 ± ((总长−槽宽)/2)·(cosθ,sinθ)。其中G85坐标为刀具中心线端点而不是实际外包络边界。全部转换1mil=.0254mm，与官方DRL G90显式小数逐一匹配（端点可交换），容差0.002mm。R0/R37/S37不处理偏移误差0.352868mm，S123误差0.422740mm。

|编号|官方钻孔/槽端点 (mm)|最大端点误差|
|---|---|---:|
|R0|(6.6548,6.1722)|0|
|R37|(16.86043,6.39144)|0.000005251mm|
|S37|(27.57827,6.81180) ↔ (26.46258,5.97107)|0.000005189mm|
|S123|(36.01006,6.36840) ↔ (37.30249,5.56081)|0.000004782mm|
|NP|(47.76572,6.63234) ↔ (46.21428,6.06766)|0.000004430mm|

CAM全量 PTH32条（30圆孔=28元件脚+2独立圆孔，2槽孔），NPTH1槽，全部一对一匹配无重复或漏项。纯SMD没有额外钻孔。尚未验证方孔/圆角矩形孔、复杂多角度槽型内嵌封装、底层有大偏移/局部非零padAngle的组合，不泛化。

## Arbitrary angle 真实元件对照（补齐02:00的缺口）

同库 DIP14 SN74AHCT125N、顶层37°、底层123°。实例各14脚，根据PCB ATTR.Footprint → 同库局部PAD → PAD_NET → 同实例坐标计算。顶层 R_CCW(a)(u,v)；底层 R_CCW(a)(u,−v)（前镜像y再旋转）；随后+元件中心。局部padAngle这份DIP均0。

- XTOP @ (550,1000) mil, 37°：14/14 API中心误差≤0.061601mil，飞针精确最大5.77e−5mil，角正确；CAM位置误差最大0.000004935mm。
- XBOT @ (1450,1000) mil, 123°：14/14 API中心误差≤0.052164mil，飞针最大4.72e−5mil，角正确；不镜像误差最大300.014mil；CAM位置误差最大0.000006780mm。
- 28/28 CAM孔径差≤0.000002mm，说明任意角亦适用已证中心公式。API仅一位小数取整，官方飞针与CAM精细坐标已校验。飞针56行=28脚各2行，独立PAD不在飞针文件中；**飞针并非全物理孔权威**。实际独立圆/槽/NPTH需要原生/PAD和DRL。

证据 `v049-padshape-sanitized.json` 包含全部6个脱敏数组、native字段、实际CAM端点、比较误差、产品结果及三源SHA，非私有原件。最小新回归：PTH空网layer12 plated1，NPTH layer12 plated0；显式缺孔、槽长宽、非零偏移和非零relativeAngle、SMD占位及非法孔；geometry_complete或细分字段完整性不能仅依记录提取率。下一步新版优先复跑这个实际反例。
