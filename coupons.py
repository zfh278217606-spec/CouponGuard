"""CouponGuard 券种目录与匹配（v0.28 嘉立创，v0.30 捷配+到期）。

嘉立创的券不止一种：OSP 券、沉金券、通用券、彩色丝印券、
元器件（LCSC）券、SMT 券、3D 打印券、CNC 券、活动券各有
适用对象与门槛，拿错券判定就会误报。本模块把券种目录外置
成数据，CLI ``--coupons`` 列目录、``--coupon <type>`` 按所选
券判定适用 / 不适用 / 待确认，cost_breakdown 同步带
coupon_type，AI 拿着结论判断换券、改版还是接受付费。

条件纪律（与 rules.toml / 阈值 strict 模式同口径）：
- 已知条件标注来源与日期（2026-12 实际账号领券/活动页
  记录），但尚未逐条与官网当期页面核对，``verified`` 一律
  False，报告里如实标注「待官网核对」；
- 未知条件（额度、有效期、叠加规则等）只写「待官网核对」，
  不编造金额/日期/链接；
- 判定缺数据时报灰灯（unknown）待确认，绝不假绿；
  已知条件明确不满足时报红灯「此券不适用」并给换券建议；
  沉金券即使适用也报黄灯——券不抵沉金工艺费，仍有自付项。
"""

# 来源说明：2026-12-26/27 实际账号领券记录与 2026-12-29
# 活动页记录整理，未逐条官网核对。
_SRC_ACCOUNT = "2026-12 实际账号领券记录整理，待官网当期页面核对"
_SRC_EVENT = "2026-12-29 活动页记录整理，待官网当期页面核对"
_SRC_UNKNOWN = "条件未核对，待官网当期页面核对"
_SRC_JIEPEI = "2026-12-28 捷配账号注册/领券记录整理，待官网当期页面核对"
_JIEPEI_BANS = ("捷配禁用类目：开源/复刻板、键盘板、工艺品板、"
                "洞洞板、无电气连接板，违规有撤券风险")

COUPON_CATALOG = [
    {
        "id": "osp",
        "name_zh": "OSP 免费打样券",
        "aliases": ["osp券", "喷锡券", "打样券", "pcb券"],
        "category": "pcb",
        "applies_to": "PCB 打样（表面处理 OSP）",
        "known_conditions": [
            "适用层数 1-6 层",
            "仅嘉立创 EDA 原生设计工程可用（导入工程不适用）",
            "板框/阻焊等免费范围另见 rules.toml 规则",
        ],
        "unknown_conditions": ["当期额度/有效期/每月张数待官网核对"],
        "source": _SRC_ACCOUNT, "source_date": "2026-12-26",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "enig",
        "name_zh": "沉金免费打样券",
        "aliases": ["沉金券", "enig券"],
        "category": "pcb",
        "applies_to": "PCB 打样（表面处理沉金 ENIG）",
        "known_conditions": [
            "适用层数 2-4 层",
            "仅嘉立创 EDA 原生设计工程可用（导入工程不适用）",
            "券不覆盖沉金工艺费，工艺费仍自付（随面积/层数浮动）",
        ],
        "unknown_conditions": ["当期额度/有效期/工艺费金额待官网核对"],
        "source": _SRC_ACCOUNT, "source_date": "2026-12-26",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "general",
        "name_zh": "通用券",
        "aliases": ["通用", "通用打样券"],
        "category": "pcb",
        "applies_to": "PCB 打样（通用抵扣）",
        "known_conditions": [
            "领取/使用有上月付费消费门槛（记录为上月付费 ≥¥20）",
        ],
        "unknown_conditions": [
            "门槛金额/抵扣额度/适用工艺范围待官网核对"],
        "source": _SRC_ACCOUNT, "source_date": "2026-12-26",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "color_silkscreen",
        "name_zh": "彩色丝印券",
        "aliases": ["彩印券", "彩色丝印", "丝印券"],
        "category": "pcb",
        "applies_to": "PCB 彩色丝印工艺",
        "known_conditions": ["仅用于下单选了彩色丝印的板子"],
        "unknown_conditions": ["额度/层数与板框限制/有效期等全部待官网核对"],
        "source": _SRC_UNKNOWN, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "lcsc",
        "name_zh": "元器件券（LCSC/立创商城）",
        "aliases": ["元器件券", "器件券", "lcsc券", "商城券"],
        "category": "components",
        "applies_to": "立创商城元器件订单抵扣",
        "known_conditions": [
            "账号曾见 ¥15 券、订单满 ¥16 可用（当期面额/门槛以券面为准）",
        ],
        "unknown_conditions": ["当期面额/门槛/适用品类/有效期待官网核对"],
        "source": _SRC_ACCOUNT, "source_date": "2026-12-27",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "smt",
        "name_zh": "SMT 贴片券",
        "aliases": ["smt券", "贴片券"],
        "category": "smt",
        "applies_to": "SMT 贴片订单抵扣",
        "known_conditions": [
            "经济型 SMT 准入另有红线：BGA 球距 ≤0.4mm、"
            "引脚间距 <0.4mm、0402 以下封装不支持"
            "（见 rules.toml SMT-* 规则）",
        ],
        "unknown_conditions": ["额度/经济型与标准型适用范围/有效期待官网核对"],
        "source": _SRC_UNKNOWN, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "3d_print",
        "name_zh": "3D 打印券",
        "aliases": ["3d券", "打印券", "3d打印"],
        "category": "3d_print",
        "applies_to": "3D 打印订单抵扣（外壳/结构件）",
        "known_conditions": ["适用于 3D 打印订单，不适用于 PCB 打样"],
        "unknown_conditions": ["额度/材料与尺寸限制/有效期等全部待官网核对"],
        "source": _SRC_UNKNOWN, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "cnc",
        "name_zh": "CNC 券",
        "aliases": ["cnc券", "机加工券"],
        "category": "cnc",
        "applies_to": "CNC 机加工订单抵扣（外壳/面板）",
        "known_conditions": ["适用于 CNC 机加工订单，不适用于 PCB 打样"],
        "unknown_conditions": ["额度/材料与尺寸限制/有效期等全部待官网核对"],
        "source": _SRC_UNKNOWN, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "event",
        "name_zh": "活动券（桌面有灵等活动）",
        "aliases": ["活动券", "桌面有灵券", "活动"],
        "category": "event",
        "applies_to": "活动参赛项目的 PCB/元器件/彩色丝印抵扣",
        "known_conditions": [
            "桌面有灵活动记录：PCB 券 ¥20/¥50、元器件券 "
            "¥30/¥50、彩色丝印券 ¥50（档位以活动页当期为准）",
            "须先报名活动并按活动要求提交项目/审核后领取",
        ],
        "unknown_conditions": ["各档触发条件/有效期/叠加规则待官网核对"],
        "source": _SRC_EVENT, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "jiepei240",
        "name_zh": "捷配免费样板券 240 档",
        "aliases": ["捷配240", "jiepei240券", "捷配券", "240档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（1-2 层/铝基板）",
        "known_conditions": [
            "1-2 层/铝基板 5 片，样板费上限 ¥240 免除",
            "每月可领 2 张，非企业会员每月可用 1 张，"
            "领取与使用须同月",
            "无板框尺寸/阻焊颜色/EDA 原生锁定（记录口径）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": ["当期额度/有效期/超额计费方式待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-28",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "jiepei400",
        "name_zh": "捷配免费样板券 400 档",
        "aliases": ["捷配400", "jiepei400券", "400档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（中档，层数上限待核对）",
        "known_conditions": [
            "样板费上限 ¥400 免除（档位金额记录口径）",
            "4 层档权益记录为企业会员专享，400 档与层数"
            "对应关系待官网核对",
            "领取与使用须同月（记录口径）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": [
            "适用层数/片数/企业门槛/有效期待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-28",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "jiepei600",
        "name_zh": "捷配免费样板券 600 档",
        "aliases": ["捷配600", "jiepei600券", "600档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（6 层）",
        "known_conditions": [
            "6 层样板，样板费上限 ¥600 免除（档位记录口径）",
            "6 层权益记录为企业会员专享，非企业用不了",
            "领取与使用须同月（记录口径）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": ["片数/企业认证口径/有效期待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-28",
        "verified": False, "expiry_date": None,
    },
]

_BY_ID = {c["id"]: c for c in COUPON_CATALOG}
_ALIASES = {}
for _c in COUPON_CATALOG:
    _ALIASES[_c["id"]] = _c["id"]
    _ALIASES[_c["name_zh"]] = _c["id"]
    for _a in _c["aliases"]:
        _ALIASES[_a.lower()] = _c["id"]


def resolve_coupon_type(value):
    """券种 id/中文名/别名 -> 标准 id；不认识返回 None。"""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def coupon_ids():
    return [c["id"] for c in COUPON_CATALOG]


def get_coupon(coupon_type):
    cid = resolve_coupon_type(coupon_type)
    return _BY_ID.get(cid) if cid else None


def format_catalog() -> str:
    """--coupons 目录文本：券种/适用对象/已知与未知条件/来源。"""
    lines = ["券种目录（CouponGuard v0.30，嘉立创+捷配）",
             "条件为 2026-12 账号/活动记录整理，未逐条官网核对，"
             "下单前以各平台当期页面与券面为准。", ""]
    for c in COUPON_CATALOG:
        lines.append(f"[{c['id']}] {c['name_zh']} — {c['applies_to']}")
        for cond in c["known_conditions"]:
            lines.append(f"  已知：{cond}")
        for cond in c["unknown_conditions"]:
            lines.append(f"  未知：{cond}")
        lines.append(f"  来源：{c['source']}（{c['source_date']}）")
    lines.append("")
    lines.append("用法：python3 couponguard.py <输入> --coupon <券种 id>")
    return "\n".join(lines)


def _num(board, *keys):
    for k in keys:
        v = board.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)) and v == v \
                and v not in (float("inf"), float("-inf")):
            return float(v)
    return None


def _finish(board):
    v = board.get("surface_finish")
    if not isinstance(v, str) or not v.strip():
        return None
    v = v.strip().upper()
    if v in ("ENIG", "沉金"):
        return "ENIG"
    if v in ("OSP",):
        return "OSP"
    return v


def _finding(coupon, level, detail, advice, impact):
    return {"level": level,
            "rule_id": f"COUPON-{coupon['id'].upper()}",
            "item": f"券种匹配：{coupon['name_zh']}",
            "detail": detail, "advice": advice,
            "coupon_impact": impact}


def _match_pcb_finish(board, coupon, want_finish, layer_lo, layer_hi):
    """OSP/沉金券：表面处理 + 层数 + EDA 原生三条件判定。"""
    finish = _finish(board)
    layers = _num(board, "layers")
    native = board.get("eda_native")
    name = coupon["name_zh"]
    if finish is not None and finish != want_finish:
        other = "沉金券（--coupon enig）" if want_finish == "OSP" \
            else "OSP 券（--coupon osp）"
        return _finding(
            coupon, "red",
            f"表面处理是 {finish}，{name} 只适用于 {want_finish}，"
            "此券不适用",
            f"改表面处理为 {want_finish}，或换用{other}",
            "voucher_void")
    if layers is not None and not (layer_lo <= layers <= layer_hi):
        return _finding(
            coupon, "red",
            f"{layers:g} 层不在{name}适用层数 "
            f"{layer_lo}-{layer_hi} 层内，此券不适用",
            "改层数到适用范围内，或换其他券种/接受付费",
            "voucher_void")
    if native is False:
        return _finding(
            coupon, "red",
            f"{name} 仅嘉立创 EDA 原生设计工程可用，"
            "本工程标记为非原生导入，此券不适用",
            "在嘉立创 EDA 原生重绘/另存为原生工程，或换其他券种",
            "voucher_void")
    missing = []
    if finish is None:
        missing.append("表面处理（--surface-finish）")
    if layers is None:
        missing.append("层数（--layers）")
    if native is not True:
        missing.append("是否嘉立创 EDA 原生设计（JSON 字段 "
                       "eda_native: true）")
    if missing:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺 {'、'.join(missing)}，"
            "补齐后复检，确认前不要当可用",
            "补齐下单参数后用 --coupon 复检", "unknown")
    if coupon["id"] == "enig":
        return _finding(
            coupon, "yellow",
            f"{name}适用（{layers:g} 层沉金、EDA 原生），但券不"
            "覆盖沉金工艺费，工艺费仍自付（金额待官网计价器核）",
            "接受工艺费自付，或改 OSP 用 OSP 券", "surcharge")
    return _finding(
        coupon, "green",
        f"{name}适用（{layers:g} 层 OSP、EDA 原生）；板框/阻焊"
        "等免费范围另看其余规则，额度/有效期待官网核对",
        "下单前核对券面有效期与当期规则", "none")



_BANNED_FIELDS = {
    "is_keyboard": "键盘板", "keyboard": "键盘板",
    "open_source_replica": "开源/复刻板", "replica": "开源/复刻板",
    "craft_board": "工艺品板", "perfboard": "洞洞板",
    "no_electrical_connection": "无电气连接板",
}
_BANNED_CATEGORIES = {"keyboard": "键盘板", "键盘": "键盘板",
                      "craft": "工艺品板", "工艺品": "工艺品板",
                      "perfboard": "洞洞板", "洞洞板": "洞洞板",
                      "replica": "开源/复刻板", "复刻": "开源/复刻板"}


def _banned_category(board):
    for field, label in _BANNED_FIELDS.items():
        if board.get(field) is True:
            return label
    cat = board.get("board_category")
    if isinstance(cat, str):
        return _BANNED_CATEGORIES.get(cat.strip().lower())
    return None


def _match_jiepei(board, coupon, cap_cny, layer_hi, enterprise_req):
    name = coupon["name_zh"]
    banned = _banned_category(board)
    if banned:
        return _finding(
            coupon, "red",
            f"本板标记为{banned}，属捷配禁用类目（开源/复刻、"
            "键盘、工艺品、洞洞板、无电气连接板），此券不适用"
            "且违规有撤券风险",
            "换嘉立创券种，或改自研有电气连接的常规板",
            "voucher_void")
    layers = _num(board, "layers")
    if layers is not None and layer_hi is not None \
            and layers > layer_hi:
        return _finding(
            coupon, "red",
            f"{layers:g} 层超过{name}记录适用上限 {layer_hi} 层"
            "（待官网核对），此券不适用",
            "升更高档捷配券（400/600 档），或换嘉立创券种",
            "voucher_void")
    enterprise = board.get("enterprise")
    if enterprise_req and enterprise is False:
        return _finding(
            coupon, "red",
            f"{name}记录为企业会员专享权益，当前标记非企业，"
            "此券用不了",
            "完成企业认证后复检，或用 240 档/嘉立创券种",
            "voucher_void")
    amount = _num(board, "order_amount_cny", "board_amount_cny")
    qty = _num(board, "quantity", "pieces")
    missing = []
    if layers is None:
        missing.append("层数（--layers）")
    if enterprise_req and enterprise is not True:
        missing.append("是否企业会员（JSON 字段 enterprise: true）")
    if amount is None:
        missing.append("样板金额（JSON 字段 order_amount_cny）")
    if missing:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺 {'、'.join(missing)}；"
            f"记录上限 ¥{cap_cny:g}，禁用类目与同月领用规则"
            "待官网核对",
            "补齐参数后复检，确认前不要当可用", "unknown")
    over = []
    if amount > cap_cny:
        over.append(f"样板 ¥{amount:g} 超上限 ¥{cap_cny:g}，"
                    "超出部分大概率自付（计费方式待官网核对）")
    if coupon["id"] == "jiepei240" and qty is not None and qty > 5:
        over.append(f"{qty:g} 片超记录 5 片范围，超出大概率自付")
    if over:
        return _finding(
            coupon, "yellow",
            f"{name}方向适用但有自付项：" + "；".join(over),
            "接受超出自付，或减片数/降规格到上限内",
            "surcharge")
    return _finding(
        coupon, "green",
        f"{name}适用（{layers:g} 层、样板 ¥{amount:g} "
        f"≤ ¥{cap_cny:g}）；领取与使用须同月、有效期与"
        "当期规则待官网核对",
        "下单前核对券面有效期与企业权益状态", "none")


def apply_expiry(finding, board, coupon, today=None):
    """券到期判定：expiry_date 过期红、7 天内临期黄。

    board 字段 expiry_date / coupon_expiry_date（ISO 日期）；
    无字段不判定（目录 expiry_date 为 None，不编造日期）；
    日期格式非法报灰灯。today 可注入便于测试。
    """
    import datetime
    raw = board.get("expiry_date", board.get("coupon_expiry_date"))
    if raw is None:
        return finding
    try:
        expiry = datetime.date.fromisoformat(str(raw).strip())
    except ValueError:
        return _finding(
            coupon, "unknown",
            f"券到期日 {raw!r} 不是 ISO 日期（YYYY-MM-DD），"
            "是否过期待确认",
            "按券面有效期填 expiry_date 后复检", "unknown")
    today = today or datetime.date.today()
    days = (expiry - today).days
    if days < 0:
        return _finding(
            coupon, "red",
            f"券已于 {expiry.isoformat()} 过期（{-days} 天前），"
            "此券用不了",
            "领新券或换其他券种，不要按免费规划下单",
            "voucher_void")
    if days <= 7 and finding["level"] in ("green", "yellow"):
        finding = dict(finding)
        finding["level"] = "yellow"
        if finding["coupon_impact"] == "none":
            finding["coupon_impact"] = "surcharge"
        finding["detail"] += (f"；券 {expiry.isoformat()} 到期，"
                               f"仅剩 {days} 天，临期尽快下单")
        finding["advice"] = "临期券优先安排下单，过期即失效"
    return finding


def _match_coupon_inner(board, coupon_type, findings=None) -> dict:
    """按所选券判定适用/不适用/待确认，返回 finding dict。

    board 为板子参数 dict（可含 prior_month_paid_cny /
    order_amount_cny / color_silkscreen / eda_native /
    event_registered 等可选字段）；findings 可选（SMT 券借
    SMT-* 红线判定）。不认识的券种返回灰灯，不假绿。
    """
    coupon = get_coupon(coupon_type)
    if coupon is None:
        return {"level": "unknown", "rule_id": "COUPON-UNKNOWN",
                "item": "券种匹配",
                "detail": f"不认识的券种 {coupon_type!r}，可用券种："
                          f"{', '.join(coupon_ids())}（--coupons 看目录）",
                "advice": "用 --coupons 查目录后选券种复检",
                "coupon_impact": "unknown"}
    board = board if isinstance(board, dict) else {}
    cid = coupon["id"]
    if cid == "osp":
        return _match_pcb_finish(board, coupon, "OSP", 1, 6)
    if cid == "enig":
        return _match_pcb_finish(board, coupon, "ENIG", 2, 4)
    if cid == "general":
        paid = _num(board, "prior_month_paid_cny")
        if paid is None:
            return _finding(
                coupon, "unknown",
                "通用券适用性待确认：缺上月付费消费金额"
                "（JSON 字段 prior_month_paid_cny），记录门槛为"
                "上月付费 ≥¥20（待官网核对）",
                "核对账号上月付费消费后复检", "unknown")
        if paid < 20:
            return _finding(
                coupon, "red",
                f"上月付费 ¥{paid:g} 未达通用券记录门槛 ¥20"
                "（待官网核对），此券大概率领不到/用不了",
                "改用 OSP/沉金等打样券，或等消费达标后领取",
                "voucher_void")
        return _finding(
            coupon, "green",
            f"上月付费 ¥{paid:g} 达到通用券记录门槛 ¥20；"
            "抵扣额度/适用工艺待官网核对",
            "下单前核对券面额度与适用范围", "none")
    if cid == "color_silkscreen":
        flag = board.get("color_silkscreen")
        if flag is False:
            return _finding(
                coupon, "red",
                "本板未选彩色丝印，彩色丝印券不适用",
                "下单勾选彩色丝印，或此券留待彩印板使用",
                "voucher_void")
        if flag is not True:
            return _finding(
                coupon, "unknown",
                "彩色丝印券适用性待确认：缺是否选彩色丝印"
                "（JSON 字段 color_silkscreen: true）",
                "确认下单工艺后复检", "unknown")
        return _finding(
            coupon, "green",
            "已选彩色丝印，彩色丝印券方向适用；额度/层数与"
            "板框限制待官网核对",
            "下单前核对券面条件", "none")
    if cid == "lcsc":
        amount = _num(board, "order_amount_cny",
                      "components_amount_cny")
        if amount is None:
            return _finding(
                coupon, "unknown",
                "元器件券适用性待确认：缺元器件订单金额"
                "（JSON 字段 order_amount_cny）；账号曾见 "
                "¥15 券满 ¥16 可用，当期以券面为准",
                "凑单金额确认后复检", "unknown")
        if amount < 16:
            return _finding(
                coupon, "red",
                f"订单 ¥{amount:g} 未达记录门槛 ¥16"
                "（¥15 券，当期以券面为准），此券用不了",
                "凑单到门槛以上，或留待大额订单", "voucher_void")
        return _finding(
            coupon, "green",
            f"订单 ¥{amount:g} 达到记录门槛 ¥16；当期面额/"
            "适用品类待官网核对",
            "下单前核对券面面额与品类限制", "none")
    if cid == "smt":
        smt_reds = [f for f in (findings or [])
                    if isinstance(f, dict)
                    and str(f.get("rule_id", "")).startswith("SMT-")
                    and f.get("level") == "red"]
        if smt_reds:
            ids = "、".join(sorted({f["rule_id"] for f in smt_reds}))
            return _finding(
                coupon, "red",
                f"检出经济型 SMT 红线（{ids}），SMT 券若只适用"
                "经济型则用不了（适用范围待官网核对）",
                "换大间距封装/升标准型 SMT 前先核对券面范围",
                "voucher_void")
        if not board.get("components"):
            return _finding(
                coupon, "unknown",
                "SMT 券适用性待确认：缺元件清单，无法判断经济型"
                " SMT 准入；额度/适用范围待官网核对",
                "补齐 components 后复检", "unknown")
        return _finding(
            coupon, "green",
            "未检出经济型 SMT 红线，SMT 券方向适用；额度/"
            "经济型与标准型适用范围待官网核对",
            "下单前核对券面范围", "none")
    if cid in ("3d_print", "cnc"):
        field = "print_model" if cid == "3d_print" else "cnc_model"
        if board.get(field):
            return _finding(
                coupon, "green",
                f"已提供{coupon['applies_to']}参数，"
                f"{coupon['name_zh']}方向适用；额度/材料与尺寸"
                "限制待官网核对",
                "下单前核对券面条件", "none")
        return _finding(
            coupon, "unknown",
            f"{coupon['name_zh']}适用于{coupon['applies_to']}，"
            f"当前输入是 PCB 参数、缺模型参数（JSON 字段 "
            f"{field}），适用性待确认，不要拿它抵 PCB 打样",
            "用外壳/结构件模型参数另行核对", "unknown")
    if cid == "event":
        reg = board.get("event_registered")
        if reg is False:
            return _finding(
                coupon, "red",
                "未报名对应活动，活动券领不到/用不了",
                "先报名活动并按要求提交项目/审核", "voucher_void")
        if reg is not True:
            return _finding(
                coupon, "unknown",
                "活动券适用性待确认：缺是否已报名活动"
                "（JSON 字段 event_registered: true）；桌面有灵"
                "记录档位 PCB ¥20/¥50、元器件 ¥30/¥50、"
                "彩印 ¥50，触发条件待官网核对",
                "确认报名与审核状态后复检", "unknown")
        return _finding(
            coupon, "green",
            "已报名活动，活动券方向适用；各档触发条件/有效期"
            "待官网核对",
            "按活动页要求提交后领取，下单前核对券面", "none")
    if cid == "jiepei240":
        return _match_jiepei(board, coupon, 240, 2, False)
    if cid == "jiepei400":
        return _match_jiepei(board, coupon, 400, 4, True)
    if cid == "jiepei600":
        return _match_jiepei(board, coupon, 600, 6, True)
    return _finding(coupon, "unknown", "券种判定未实现，待确认",
                    "用 --coupons 查目录", "unknown")


def match_coupon(board, coupon_type, findings=None, today=None) -> dict:
    """券种匹配 + 到期判定（v0.30 expiry_date）。"""
    finding = _match_coupon_inner(board, coupon_type, findings=findings)
    coupon = get_coupon(coupon_type)
    if coupon is None or not isinstance(board, dict):
        return finding
    return apply_expiry(finding, board, coupon, today=today)
