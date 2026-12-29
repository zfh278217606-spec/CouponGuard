"""CouponGuard 嘉立创券种目录与匹配（v0.28）。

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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
        "verified": False,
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
    lines = ["嘉立创券种目录（CouponGuard v0.28）",
             "条件为 2026-12 账号/活动记录整理，未逐条官网核对，"
             "下单前以嘉立创当期页面与券面为准。", ""]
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


def match_coupon(board, coupon_type, findings=None) -> dict:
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
    return _finding(coupon, "unknown", "券种判定未实现，待确认",
                    "用 --coupons 查目录", "unknown")
