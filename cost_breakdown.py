"""CouponGuard 不能白嫖的部分（v0.20）。

把 findings 里的费用结论结构化，给 AI / 脚本直接判断：
- free_possible：True 可纯白嫖 / False 不能纯白嫖 /
  None 能否白嫖待确认（有灰灯或无结果，绝不假绿）；
- non_free_items：已确认的废券级（voucher_void）与加钱项
  （surcharge），逐项给 rule_id/item/reason/category/price/
  price_source/fix_hint/ai_decision_hint；
- unknown_items：可能影响免费与否的待确认项（灰灯、或
  红/黄但券影响未知）；
- summary_for_ai：中文一句话，AI 读完就知道下一步判断什么。

价格纪律：价格未与所选平台官网当期下单页核对时一律
price={"kind": "unknown", ...}，不编造金额、不拿 0 冒充
免费；只有 billing 价格快照 verified 且未过期、且账单行
给了 money/range 时才透传数字（区间保持区间）。金额到底
加多少，由 AI / 用户拿 non_free_items 去所选平台（嘉立创/
捷配随 coupon_type）官网计价器按当期选项核——本模块只
负责把「不能白嫖的部分」列准。官方 DRC/电路红灯是可制造
性问题，不等于废券或必须付费，摘要中与费用结论分开说。

电路通问题（ERC/电源/官方 DRC 等 coupon_impact=none 的
红/黄）不进费用清单：纯白嫖判定只管打样费用，电路是否
通另看 findings，两部分互不洗白。
"""

_CATEGORIES = ("voucher_void", "surcharge", "unknown")
_CATEGORY_ZH = {"voucher_void": "废券级", "surcharge": "加钱项",
                "unknown": "待确认"}
def _platform_name(coupon_type):
    """摘要平台名随所选券：捷配券说捷配，其余/未选说嘉立创。"""
    return "捷配" if str(coupon_type or "").startswith("jiepei") \
        else "嘉立创"


def _ai_hint(category, platform):
    hints = {
        "voucher_void": "免费券失效：AI 先判断改版消除（见 fix_hint）"
                        f"还是接受付费；接受付费则去{platform}官网计价器"
                        "按板框/层数/工艺核整单价，不要估算金额",
        "surcharge": "有额外自付项待确认：AI 结合券面与实际结算页核对，"
                     "不预判券可用或金额；改下单选项则去"
                     f"{platform}官网计价器按当期选项核价",
        "unknown": "先补数据或核对下单选项后再判断是否影响免费，"
                   "确认前不要当免费",
    }
    return hints[category]
# 参数级改板建议（v0.22）：改哪个参数、改到什么范围、副作用、
# 改完怎么复检。不保证改完必免费——复检仍以报告与下单页为准。
_RECHECK = "python3 couponguard.py <输入> --json（看该 rule_id 是否消失）"
_FIX_DETAIL = {
    "BRD-SIZE-100": {
        "target_param": "board_width_mm/board_height_mm（板框）",
        "suggested": "长宽均 ≤100mm（免费券上限，待官网核对）",
        "side_effects": "缩板可能挤压布局/散热/接口位置；"
                        "拼板拆分需另核拼板规则",
        "recheck_command": _RECHECK},
    "PCB-BLK-2L": {
        "target_param": "solder_mask（阻焊颜色）/ layers（层数）",
        "suggested": "单/四/六层板改绿油（官网核对：仅绿油免费）；"
                     "双面板支持杂色免费",
        "side_effects": "改绿油损失外观；调层数牵动布线、"
                        "电源完整性",
        "recheck_command": _RECHECK + " --solder-mask green"},
    "PCB-THICK-FREE": {
        "target_param": "board_thickness_mm（板厚）/ layers（层数）",
        "suggested": "2 层可 0.8–1.6mm；4/6 层只能 1.6mm"
                     "（官网核对免费打样板厚范围）",
        "side_effects": "改板厚牵动阻抗/结构配合；改层数牵动布线",
        "recheck_command": _RECHECK + " --board-thickness 1.6"},
    "BRD-SIZE-MIN": {
        "target_param": "width_mm/height_mm（板框）",
        "suggested": "长宽均 ≥10mm（且 ≤100mm）（官网核对："
                     "长或宽小于 1cm 不在免费范围）",
        "side_effects": "放大板框可能超 100mm 上限，需两头兼顾",
        "recheck_command": _RECHECK},
    "PCB-LAYERS-6": {
        "target_param": "layers（层数）",
        "suggested": "降到 6 层以内（官网核对：免费打样 1–6 层 FR-4）",
        "side_effects": "降层数牵动布线密度/电源完整性/阻抗",
        "recheck_command": _RECHECK + " --layers 2"},
    "PCB-IMPEDANCE": {
        "target_param": "impedance（阻抗要求）",
        "suggested": "取消阻抗控制（官网核对：免费打样不支持阻抗），"
                     "按普通板下单",
        "side_effects": "需要阻抗的射频/高速信号需改按付费阻抗板"
                        "或另选工艺",
        "recheck_command": _RECHECK},
    "PCB-ENIG-AREA": {
        "target_param": "enig_area_ratio（沉金面积占比）/ layers",
        "suggested": "沉金面积压到整板 ≤20%（官网核对），或改 OSP "
                     "用 OSP 券；单面板改双面或 OSP",
        "side_effects": "缩小露金面积影响焊接/接触可靠性；改 OSP "
                        "失去沉金平整度",
        "recheck_command": _RECHECK + " --surface-finish OSP"},
    "PCB-ENIG-FEE": {
        "target_param": "surface_finish（表面处理）",
        "suggested": "沉金改 OSP（免费券支持；喷锡按官网 Q6 明确"
                     "不在免费券范围，不要选）；或仍用沉金，在结算页"
                     "核对是否抵扣至 0 元（官网政策：符合限定沉金券"
                     "范围应抵 0；记录口径 2 层 ¥30/4 层 ¥40/6 层 ¥50"
                     "未找到官网页面出处）",
        "side_effects": "改 OSP 失去沉金平整度，焊接/接触可靠性"
                        "需评估；继续沉金需接受结算页实收待核",
        "recheck_command": _RECHECK
        + " --surface-finish OSP --coupon osp"},
    "PCB-VIA-IN-PAD": {
        "target_param": "via_in_pad（盘中孔/填孔）",
        "suggested": "双面/四层板过孔移出焊盘，或改 6 层板"
                     "（官网核对 2026-12-16：6 层及以上盘中孔"
                     "为出厂标配且免费；双面/四层为收费服务项，"
                     "2026-12-22 通知暂停接单）",
        "side_effects": "移孔可能拉长走线/占布线通道；"
                        "不填孔有漏锡虚焊风险",
        "recheck_command": _RECHECK},
    "SMT-BGA-04": {
        "target_param": "bga_pitch_mm（BGA 球距/器件选型）",
        "suggested": "如需经济型，核实球距 ≥0.5mm 的合适器件，或另核标准型/其他方案与券面"
                     "（官网核对 2026-12-31：经济型 "
                     "BGA 球径间距 <0.5mm 不支持）",
        "side_effects": "换器件牵动原理图/封装/驱动；"
                        "实际扇出/盘中孔/HDI 需求只能依据真实几何与工艺另证",
        "recheck_command": _RECHECK},
    "SMT-PIN-04": {
        "target_param": "pin_pitch_mm（引脚间距/封装）",
        "suggested": "如需经济型，核实引脚间距 ≥0.4mm 的合适封装，另核标准型/其他方案与券面"
                     "（官网核对 2026-12-31：经济型 "
                     "IC pin 间距 <0.4mm 不支持）",
        "side_effects": "封装变大占板面积，可能牵动选型",
        "recheck_command": _RECHECK},
    "SMT-PKG-MICRO": {
        "target_param": "package（最小封装，如 0402 以下）",
        "suggested": "如需经济型，核实 0402 及以上合适封装，另核标准型/其他方案与券面"
                     "（官网核对 2026-12-31：经济型 片式元件"
                     "＜0402 不支持）",
        "side_effects": "占板面积变大，布局需重排",
        "recheck_command": _RECHECK},
    "ORDER-PARAMS": {
        "target_param": "下单参数（阻焊/表面处理/层数/板厚）",
        "suggested": "用 --solder-mask/--surface-finish/"
                     "--layers/--board-thickness 或 "
                     "--order-config 补齐，不静默默认",
        "side_effects": "无；补齐后相关规则才有判定",
        "recheck_command": _RECHECK + " --solder-mask <颜色> "
                           "--surface-finish <工艺> --layers <层数>"},
}


def _fix_detail(rule_id, advice, finish_scope=None):
    if rule_id == "PCB-ENIG-FEE" and finish_scope != "enig":
        # 原规则ID同时承载其它处理与未知声明；仅真正ENIG才用
        # 原沉金专属改OSP建议，无工艺证据使用本条自身建议。
        return {"target_param": "surface_finish（表面处理）",
                "suggested": advice or "核对实际下单表面处理选项后复检",
                "side_effects": "先核实原工艺、电气与制造要求，不假定特定表面处理",
                "recheck_command": _RECHECK + " --surface-finish <实际工艺>"}
    detail = _FIX_DETAIL.get(rule_id)
    if detail:
        return dict(detail)
    return {"target_param": "见 fix_hint（该规则暂无参数级映射）",
            "suggested": advice or "按 fix_hint 处理后复检",
            "side_effects": "未知，改前评估对布局/电气的影响",
            "recheck_command": _RECHECK}


def _price_unknown_reason(platform):
    return f"价格未与{platform}官网当期下单页核对"


def _price_source_unverified(platform):
    return f"未官方核对，需 AI/用户去{platform}官网计价器按当期选项核"


def _safe(val) -> str:
    """终端安全单行文本（与 couponguard.safe_text 同口径）。"""
    text = ("" if val is None else str(val)).encode(
        "utf-8", "replace").decode("utf-8")
    return "".join(
        " " if ch in "\t\r\n" else
        "�" if (ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                or 0x202A <= ord(ch) <= 0x202E
                or 0x2066 <= ord(ch) <= 0x2069
                or ord(ch) == 0xFEFF) else ch
        for ch in text)


def _verified_bill_prices(bill, platform="嘉立创"):
    """从账单取可透传的价格：快照 verified 且未过期才算数。

    返回 ({rule_id: price_dict}, price_source)。未核对/过期/
    无账单时返回 ({}, 未核对说明)，价格一律 unknown。
    """
    if not isinstance(bill, dict):
        return {}, _price_source_unverified(platform)
    snapshot = bill.get("snapshot") or {}
    status = bill.get("snapshot_status") or {}
    if snapshot.get("verified") is not True or status.get("expired"):
        return {}, _price_source_unverified(platform)
    prices = {}
    from surface_finish import aggregate_fee_scope
    bill_lines = bill.get("lines") or []
    fee_scope, fee_conflict = aggregate_fee_scope(bill_lines)
    fee_prices = [row.get("price") for row in bill_lines
                  if isinstance(row, dict) and row.get("rule_id") == "PCB-ENIG-FEE"]
    fee_price_conflict = any(value != fee_prices[0] for value in fee_prices[1:])
    for line in bill_lines:
        if not isinstance(line, dict):
            continue
        if line.get("rule_id") == "PCB-ENIG-FEE" and (
                fee_scope != "enig" or fee_conflict or fee_price_conflict):
            # Old/mixed/contradictory/unscoped bills cannot authorize ENIG money.
            continue
        price = line.get("price")
        if isinstance(price, dict) and price.get("kind") in (
                "money", "range"):
            # 同 rule_id 多行时保留第一行，不叠加猜测
            prices.setdefault(line.get("rule_id"), dict(price))
    source = snapshot.get("source") or "已核对价格快照"
    if snapshot.get("verified_date"):
        source = f"{source}（核对日期 {snapshot['verified_date']}）"
    return prices, source


def _item(finding, category, prices, price_source,
          platform="嘉立创", finish_scope_conflict=False):
    rule_id = finding.get("rule_id") or "UNKNOWN"
    price = prices.get(rule_id)
    if rule_id == "PCB-ENIG-FEE" and (
            finding.get("surface_finish_scope") != "enig" or finish_scope_conflict):
        # 即使调用者混入旧ENIG价快照，非ENIG/未知范围绝不透传。
        price = None
    if price is None:
        price = {"kind": "unknown",
                 "reason": _price_unknown_reason(platform)}
        source = _price_source_unverified(platform)
    else:
        source = price_source
    scope = finding.get("surface_finish_scope")
    advice = finding.get("advice") or ""
    if rule_id == "PCB-ENIG-FEE" and finish_scope_conflict:
        scope = None
        advice = "同一表面处理结果含互斥或未确认工艺范围，核实唯一实际工艺后复检"
    return {
        "rule_id": rule_id,
        "item": finding.get("item") or "",
        "reason": finding.get("detail") or "",
        "category": category,
        "price": price,
        "price_source": source,
        "fix_hint": advice,
        "fix_detail": _fix_detail(rule_id, advice, scope),
        "ai_decision_hint": _ai_hint(category, platform),
    }


def build_cost_breakdown(findings, bill=None, coupon_type=None) -> dict:
    """findings（check() 及各检查模块结果）-> cost_breakdown dict。

    bill 可选（billing.assess_smt 结果）：仅当其价格快照已
    官方核对时透传账单行价格，否则价格保持 unknown。
    coupon_type 可选（v0.28 所选券种 id，如 osp/enig/general）：
    原样带进结果，AI 据此知道这份清单是按哪种券判的；
    未选券时为 None，不猜默认券种。
    """
    # v0.62 对抗猎杀：畸形 findings 条目（非 dict/level 非法）
    # 曾被静默丢弃后 free_possible=True 假免费；畸形条目
    # 计入 unknown，费用结论待确认不假绿。
    raw_findings = findings if isinstance(findings, list) else []
    findings = [f for f in raw_findings if isinstance(f, dict)
                and f.get("level") in ("red", "yellow", "green",
                                       "unknown")]
    malformed_n = len(raw_findings) - len(findings) \
        if isinstance(findings, list) else 0
    platform = _platform_name(coupon_type)
    prices, price_source = _verified_bill_prices(bill, platform)
    from surface_finish import aggregate_fee_scope
    fee_scope, fee_scope_conflict = aggregate_fee_scope(raw_findings)
    if fee_scope != "enig" or fee_scope_conflict:
        prices.pop("PCB-ENIG-FEE", None)
    non_free, unknown_items = [], []
    if malformed_n:
        unknown_items.append(_item(
            {"rule_id": "FINDINGS-MALFORMED", "level": "unknown",
             "item": "检查结果形态",
             "detail": f"{malformed_n} 条 findings 条目形态非法"
                       "（非 dict 或 level 非法），费用结论待确认",
             "advice": "修复检查结果数据后复检"},
            "unknown", prices, price_source, platform))
    circuit_problems = 0
    drc_problems = 0
    for f in findings:
        level = f.get("level")
        impact = f.get("coupon_impact")
        if level in ("red", "yellow") and impact in (
                "voucher_void", "surcharge"):
            non_free.append(_item(f, impact, prices, price_source,
                                  platform, finish_scope_conflict=fee_scope_conflict))
        elif level == "unknown" and impact == "unknown":
            unknown_items.append(_item(f, "unknown", prices,
                                       price_source, platform,
                                       finish_scope_conflict=fee_scope_conflict))
        elif level in ("red", "yellow") and impact == "unknown":
            # 已检出问题但券影响未知（如过孔咬焊盘）：费用待确认，
            # 不能算免费，也不能冒充已确认加钱项
            unknown_items.append(_item(f, "unknown", prices,
                                       price_source, platform,
                                       finish_scope_conflict=fee_scope_conflict))
        elif level in ("red", "yellow"):
            circuit_problems += 1  # 电路通部分，不影响打样费用
            if str(f.get("rule_id") or "").startswith("OFFICIAL-"):
                drc_problems += 1
    # 废券级排前面，AI 先看最贵的
    non_free.sort(key=lambda i: _CATEGORIES.index(i["category"]))
    void_n = sum(1 for i in non_free
                  if i["category"] == "voucher_void")
    surcharge_n = len(non_free) - void_n
    if non_free:
        free_possible = False
    elif unknown_items or not findings:
        free_possible = None
    else:
        free_possible = True
    price_verified = bool(prices) or (
        isinstance(bill, dict)
        and (bill.get("snapshot") or {}).get("verified") is True
        and not (bill.get("snapshot_status") or {}).get("expired"))
    summary = _summary(free_possible, non_free, unknown_items,
                       void_n, surcharge_n, circuit_problems,
                       price_verified, platform, drc_problems)
    return {
        "coupon_type": coupon_type,
        "free_possible": free_possible,
        "non_free_items": non_free,
        "unknown_items": unknown_items,
        "summary_for_ai": summary,
        "voucher_void_count": void_n,
        "surcharge_count": surcharge_n,
        "unknown_count": len(unknown_items),
        "price_status": "verified_snapshot" if price_verified
                        else "unverified_official",
        "platform": platform,
        "circuit_problem_count": circuit_problems,
        "drc_problem_count": drc_problems,
        "next_step_for_ai": (
            "拿 non_free_items 逐项判断改版消除还是接受付费，"
            f"接受付费的去{platform}官网计价器核金额"
            if non_free else
            "先补齐 unknown_items 的数据/下单选项后复检"
            if unknown_items else
            "先改版消除官方 DRC/电路红黄灯并复检；这是可制造性"
            "问题，不等于废券或必须付费，费用结论不等于可下单"
            if circuit_problems else
            f"已检费用项未见废券/加钱，实际券资格与结算以{platform}下单页审核为准；不等于整单/生产放行"),
    }


def _summary(free_possible, non_free, unknown_items, void_n,
             surcharge_n, circuit_problems, price_verified,
             platform="嘉立创", drc_problems=0):
    if drc_problems:
        circuit = (f"另有 {drc_problems} 项官方 DRC 可制造性问题"
                   "（不等于废券或必须付费，改版复检前不要下单，"
                   "见 findings）")
        if circuit_problems > drc_problems:
            circuit += (f"，及 {circuit_problems - drc_problems} 项"
                        "其他电路问题")
    else:
        circuit = (f"另有 {circuit_problems} 项电路问题（不影响"
                   "打样费用，见 findings）"
                   if circuit_problems else "")
    if free_possible is True:
        base = ("已检费用项未见废券级/加钱项且无待确认项；"
                f"实际券资格与结算以{platform}下单页审核为准")
        return base + (f"；{circuit}。" if circuit else "。")
    if free_possible is False:
        ids = "、".join(dict.fromkeys(
            i["rule_id"] for i in non_free))
        price_note = ("价格为已核对快照" if price_verified else
                      "价格未官方核对保持 unknown")
        base = (f"不能纯白嫖：{void_n} 项废券级、{surcharge_n} 项"
                f"加钱（{ids}），{price_note}，AI 需逐项判断改版"
                f"消除还是去{platform}官网计价器核要加多少钱")
        if unknown_items:
            base += f"；另有 {len(unknown_items)} 项待确认"
        return base + (f"；{circuit}。" if circuit else "。")
    if unknown_items:
        ids = "、".join(dict.fromkeys(
            i["rule_id"] for i in unknown_items))
        base = (f"能否纯白嫖待确认：无已确认废券/加钱项，但 "
                f"{len(unknown_items)} 项待确认（{ids}），补齐"
                "数据/下单选项后复检，确认前不要当免费")
    else:
        base = "能否纯白嫖待确认：无检查结果，补齐数据后复检"
    return base + (f"；{circuit}。" if circuit else "。")


def _price_text(price, platform="嘉立创") -> str:
    if isinstance(price, dict) and price.get("kind") == "money":
        return f"¥{price['amount']:.2f}" \
            if price.get("currency", "CNY") == "CNY" \
            else f"{price['amount']:.2f} {price.get('currency')}"
    if isinstance(price, dict) and price.get("kind") == "range":
        return f"¥{price['low']:.2f}–¥{price['high']:.2f}" \
            if price.get("currency", "CNY") == "CNY" \
            else (f"{price['low']:.2f}–{price['high']:.2f} "
                  f"{price.get('currency')}")
    return f"待确认（未官方核对，需去{platform}官网计价器核）"


def format_cost_breakdown(breakdown: dict) -> str:
    """CLI 报告「不能白嫖的部分」节文本。"""
    if not isinstance(breakdown, dict):
        breakdown = build_cost_breakdown([])
    free = breakdown.get("free_possible")
    verdict = {True: "🟢 已检费用项未见废券/加钱（实际券资格与结算以下单页为准）",
               False: "🔴 不能纯白嫖",
               None: "⚪ 能否纯白嫖待确认"}[free]
    lines = ["", "不能白嫖的部分", f"纯白嫖判定：{verdict}"]
    if breakdown.get("coupon_type"):
        lines.append(f"所选券种：{_safe(breakdown['coupon_type'])}"
                     "（--coupons 看券种目录）")
    for i in breakdown.get("non_free_items") or []:
        lines.append(
            f"- [{_safe(i['rule_id'])}] {_safe(i['item'])}"
            f"（{_CATEGORY_ZH[i['category']]}）：{_safe(i['reason'])}")
        lines.append(f"  价格：{_price_text(i['price'], _platform_name(breakdown.get('coupon_type')))}"
                     f"（{_safe(i['price_source'])}）")
        if i.get("fix_hint"):
            lines.append(f"  修复：{_safe(i['fix_hint'])}")
        fd = i.get("fix_detail") or {}
        if fd:
            lines.append(
                f"  参数级：改 {_safe(fd.get('target_param'))} → "
                f"{_safe(fd.get('suggested'))}；副作用："
                f"{_safe(fd.get('side_effects'))}；复检："
                f"{_safe(fd.get('recheck_command'))}")
        lines.append(f"  AI 判断：{_safe(i['ai_decision_hint'])}")
    if breakdown.get("unknown_items"):
        lines.append("待确认项（可能影响免费，确认前不要当免费）：")
        for i in breakdown["unknown_items"]:
            lines.append(
                f"- [{_safe(i['rule_id'])}] {_safe(i['item'])}："
                f"{_safe(i['reason'])}")
            if i.get("fix_hint"):
                lines.append(f"  补齐：{_safe(i['fix_hint'])}")
    lines.append(f"给 AI 的一句话：{_safe(breakdown['summary_for_ai'])}")
    return "\n".join(lines)
