# [2026-12-30 02:00] Native FOOTPRINT → 实例焊盘几何的真实正反例（v0.49延伸）

main f05b69c / HANDOFF 未变。继续未支持的 native 几何提取，**并非重复01:30 PAD_NET网名join**：在同一真实72×92主控的原生文件中定位封装局部PAD，对独立官方桌面已回读的184个实际焊盘逐一比较绝对中心、角度、宽高、孔径、形状、镀层。额外检查早期已公开400×100旧候选的顶层坐标。两份真实工程只读，未重新开EDA、未改产品代码/主分支/制造。

## 1. 关联键与局部坐标不是全局坐标
72×92源SHA256 a463060dd48e847dc767b1d8e108f0702252f338eb7548b52893123a445945a6，实际PCB 50 COMPONENT、184 PAD_NET，嵌入21个FOOTPRINT/110局部PAD。实际定位：
1. PCB内先解PAD_NET header id数组，取component id、pin num、local pad id（01:30已有新/旧混格式与正例）。同PCB COMPONENT ID对应ATTR.parentId，ATTR.key=Footprint的value指向FOOTPRINT DOCHEAD.uuid；ATTR.key=Device指向DEVICE DOCHEAD.uuid，其META.attributes.Footprint做独立一致性检查。
2. **在指定FOOTPRINT文档内**以PAD header id查局部pad，核对PAD body.num与pin num。不要以局部id跨全项目查找，或将库内PAD当板上物理PAD。实际局部PAD字段：centerX, centerY, padAngle, defaultPad.{padType,width,height}, hole.{holeType,width,height}, plated, padOffsetX/Y，层号12=本例全通孔。单位mil（1mil=.0254mm）；尺寸是宽高而非半径。
3. 同一真实候选：184/184 Footprint doc找到、184/184 Device doc及其META Footprint引用与实例一致，184/184局部PAD ID及num找到，184/184官方API `getAllPins` primitiveId后缀相符、网名相符。21种封装使用110个(封装,local id)组合，但仅59个不带封装的local id；其中26个跨封装复用（最多6种封装同id），32个(封装,local id)被多个实例复用（最多17个实例）。物理焊盘必须按PCB文档、实例、局部pad识别，不能用裸ID或仅封装+ID做全局去重。

## 2. 底层中心/角度变换的真实证据
本候选全部50元件在底层。以记录COMPONENT(x,y,angle)、FOOTPRINT局部PAD中心(u,v)、padAngle=β，角度为度：
```text
底层： (dx,dy) = R_CCW(angle) · (u,-v)
       (x_board,y_board)=(x+dx, y+dy)
       pad_angle_board=(angle-β) mod 360
顶层： (dx,dy) = R_CCW(angle) · (u,v)
       pad_angle_board=(angle+β) mod 360
```
例如底层U3 pin1 angle90，local(-300,-150)mil → mirrorY(-300,+150) → rotateCCW(-150,-300)mil；API相对实际中心(-150.0157,-299.9764)，误差0.02835mil。C1 pin1 angle0（-162.6,0）→（-162.6,0）；J1 pin16 angle270局部(+750,0)→(0,-750)；Q1 pin1 angle90、padAngle270 → 180°，API实际180°。全部真实底层184个PAD（组件角0°76、90°76、270°32）：

| 检验方案 | ≤0.1mil中心误差 | 最大误差（mil） |
|---|---:|---:|
| **先镜像Y，再逆时针旋转（上式）** | **184/184** | **0.070074**（约0.00178mm） |
| 逆时针旋转不镜像 | 124/184 | 700.0329 |
| 先镜像X再逆时针转 | 6/184 | 1500.010201 |
| 顺时针旋转不镜像 | 36/184 | 1500.010201 |
| 逆时针转后镜像Y | 80/184 | 1500.010201 |

说明0.070074mil量化差来自API与写盘精度差候选，不是制造精度承诺。pad角度184/184全等mod360，defaultPad宽高最大差0.05mil，184/184 ROUND孔径与API一致（0差），形状ELLIPSE142、RECT11、OVAL31逐一匹配，184/184 plated=true与API metallization=true。没有specialPad，最大本地hole offset仅0.01mil，因此不能靠这种样本确定大偏移/槽型孔/slot角度的变换规则。尚未验证任意复杂焊盘、多层特殊pad、非0/90/270°底层角或覆盖封装的局部修改。

## 3. 顶层独立对照：旧公开400×100（历史参考，不是正式新年板）
历史同一旧候选 native PCB SHA256 051ad3c7a34b06741c39bea97165b571079313095c4d0766f1d26752cad03c2e；与其原官方桌面放置后的getAllPins快照逐个核对实际组件位置/层/角（允许0.15mil量化容差，未发现位置变更）。54件201pad中顶层40、底层161，顶层全0°，底层0°129及270°32。顶层 **无镜像40/40 ≤0.1mil**（max0.055546mil，角度差0），底层161/161（max0.064342mil，角度差0），201个官方primitiveId后缀全部匹配局部id。LDR1顶层两pad局部(0,-66.93)/(0,+66.93)实际坐标方向未翻转，是真机无镜像正例。顶层非零角度仍需实际独立对照；不要把理论式当全场景验证。旧板仅为已公开历史参考。

## 4. 对CouponGuard下一版的具体验收
- 实现只读原生 Master/Instance 解析。按PCB选择文档及引用，不依赖attrs里一定有Footprint字段（真实是ATTR相关行；DEVICE META用于核对），局部PAD在FOOTPRINT DOCHEAD。实例覆盖亦可能存在，出现冲突/找不到/未知复杂形状则按字段完整性灰灯而非继续猜。
- 两真实原生控制分别从184/201个局部映射得到全局焊盘几何，layer/angle处理、center及宽高、孔径字段必须与API回读容差一致；至少保留当前样本的错误镜像对照（不镜像会让60/184实际焊盘坐标错，最大约17.78mm）。同时保留01:30官方X86新旧混格式428冲突案例；不因干净正例通过就把冲突行当完整。
- footprint局部统计不能代替实际PCB焊盘；物理层已单独报告，不以前述数据声称全部电路导通/板厂免单。后续可用独立真实 top rotated / bottom 任意角 / pad offset slot 控制验证缺余项；未核时灰灯。完整公开脱敏汇总 `v049-native-pad-geometry-audit.json`、`v049-native-pad-top-control.json`；实际原件及全部全局坐标不公开。

参考原厂格式 [Footprint System](https://prodocs.lceda.cn/en/format/pcb/component/)、[COMPONENT](https://prodocs.lceda.cn/en/format/primitives/pcb/component/)、[PAD](https://prodocs.lceda.cn/en/format/primitives/pcb/pad/)，本报告的变换实证不以文档推测代替实际API比较。v0.49仍未自动解析这些native数据，不重复新代码未改的完整pytest。
