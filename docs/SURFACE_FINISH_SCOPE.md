# 表面处理范围与账单送料分开（v1.99.97 后续）

核对日期：2027-01-02。基座 v1.99.97 已将 HASL 判黄与 ENEPIG 判灰，避免未选券输出假免费。本增量保留同一 PCB-ENIG-FEE 规则 ID、颜色、coupon_impact 和退出语义；仅更精确核对显式工艺、所选券及价快照作用域，避免喷锡黄灯自动读取沉金价。

- [嘉立创 2026-08-07 公告 62511](https://www.jlc.com/portal/q7i62511.html) 和 [2026-11-17 指引 65083 Q6](https://www.jlc.com/portal/server_guide_65083.html)：普通免费打样券不再支持有铅/无铅喷锡；需要该工艺时按付费订单。不能外推其它活动券、账户资格、实际订单总价或制造放行。
- [65083 Q7](https://www.jlc.com/portal/server_guide_65083.html) 原有普通沉金券限定面积、层数以及实收仍待核；不修改其费用来源、价格或面积上限。
- [2026-05-06 中国站官网精选回复](https://m.jlc.com/portal/q1i60974.html)将下单沉金称为 ENIG（沉镍金），回复作者身份未单独确认；[原厂表面处理指南](https://jlcpcb.com/help/article/jlcpcb-surface-finish)佐证化学镍/沉金组成；[ENEPIG vs ENIG](https://jlcpcb.com/blog/enepig-vs-enig-surface-finishes)说明二者工艺不同；技术说明不能证明当前中国站 ENEPIG 可下单、免费或售价。
- 工艺范围绿不证明实际领券/成交。只有精确、已认识的显式工艺别名用于普通券匹配；未知/否定/混合值仍待确认，工程候选仍是旁证。对于未确认表面处理的通用券，两个普通券方向均有已确认硬拒时保留红；一方向拒绝不能据此认全部拒绝。
- 新 machine finding 可带 surface_finish_scope=enig/hasl/enepig。在旧 PCB-ENIG-FEE ID 下真正显式 ENIG 才可用沉金专属费用/建议。HASL 黄行只列自身报价待核（无金额）；ENEPIG 及未知灰工艺无沉金费；任意已验证 ENIG 快照也不得串到非ENIG或未知范围。无标记旧finding且无明确实际工艺时，只能做中性未知报价；已有明确ENIG的旧finding仍可按原独立billing API提供ENIG行，新流水会携带正确信息。
- 所有改工艺须先核实原制造、电气、焊接和接触要求；结算以当期券面/下单页为准。此次不实际下单、报价或改动设计。

同ID多份finding/账单行须先聚合明确工艺证据；互斥或新旧未标记混合、无结构scope、同工艺却有不同报价对象，都不按首行取价。真实ENIG账单行明确surface_finish_scope=enig；只有新同工艺finding和有明确且一致价行的核实快照可用于费用清单。一致的同scope同金额重复不改变原价，独立红灯不被吞。
