"""CouponGuard SMT 准入与费用账单（v0.6 原型）。

三项元件红线筛查：未触线 / 经济型不支持 / 数据不足灰灯，理由关联 rule_id。
保留历史 admission 枚举；不等于标准型或实际整单已准入。
费用用 Money / PriceRange / UnknownPrice 三种类型表达：价格未知
就是 Unknown，禁止用 0 冒充免费；区间合计做区间传播，任一行
未知则合计未知（不给假精度总价）。

当前没有任何经核对的价格数字：默认价格快照是占位
（verified=False），账单金额一律「待确认（以下单页为准）」。
后续从嘉立创官网当期下单页核对后，把价格与快照字段
（source/verified/verified_date/currency/unit/effective_from/
effective_to/snapshot_id）填入 prices 参数即可；快照过期时
价格自动降级 Unknown 并报灰灯，不拿过期价算账。
"""
import math
from dataclasses import dataclass
from datetime import date

# 经济型 SMT 红线 rule_id（与 rules.toml 对应）
_SMT_RED_RULES = {"SMT-BGA-04", "SMT-PIN-04", "SMT-PKG-MICRO"}

DEFAULT_SNAPSHOT = {
    "source": "待与嘉立创官网当期下单页核对（占位，尚无价格数字）",
    "verified": False,
    "verified_date": "",
    "currency": "CNY",
    "unit": "每单",
    "effective_from": "",
    "effective_to": "",
    "snapshot_id": "placeholder-2026-12-29",
}


@dataclass(frozen=True)
class Money:
    amount: float
    currency: str = "CNY"

    def to_dict(self):
        return {"kind": "money", "amount": self.amount,
                "currency": self.currency}


@dataclass(frozen=True)
class PriceRange:
    low: float
    high: float
    currency: str = "CNY"

    def to_dict(self):
        return {"kind": "range", "low": self.low, "high": self.high,
                "currency": self.currency}


@dataclass(frozen=True)
class UnknownPrice:
    reason: str = "以下单页为准"

    def to_dict(self):
        return {"kind": "unknown", "reason": self.reason}


def _valid_amount(val):
    """价格金额：有限且非负（负价/NaN 曾直接进账单，v0.9 修）。"""
    return isinstance(val, (int, float)) and not isinstance(val, bool) \
        and math.isfinite(val) and val >= 0


def _as_price(val, currency="CNY"):
    """把 prices 参数里的值归一成价格类型；非法一律 Unknown。"""
    if isinstance(val, UnknownPrice):
        return val
    if isinstance(val, Money):
        return val if _valid_amount(val.amount) else UnknownPrice()
    if isinstance(val, PriceRange):
        return val if _valid_amount(val.low) and _valid_amount(val.high) \
            and val.low <= val.high else UnknownPrice()
    if isinstance(val, bool) or val is None:
        return UnknownPrice()
    if isinstance(val, (int, float)):
        return Money(float(val), currency) if _valid_amount(val) \
            else UnknownPrice()
    if isinstance(val, dict):
        kind = val.get("kind")
        cur = val.get("currency") or currency
        try:
            if kind == "money":
                amount = float(val["amount"])
                return Money(amount, cur) if _valid_amount(amount) \
                    else UnknownPrice()
            if kind == "range":
                low, high = float(val["low"]), float(val["high"])
                if not (_valid_amount(low) and _valid_amount(high)):
                    return UnknownPrice()
                return PriceRange(min(low, high), max(low, high), cur)
        except (KeyError, TypeError, ValueError):
            return UnknownPrice()
    if isinstance(val, (list, tuple)) and len(val) == 2:
        try:
            low, high = float(val[0]), float(val[1])
        except (TypeError, ValueError):
            return UnknownPrice()
        if not (_valid_amount(low) and _valid_amount(high)):
            return UnknownPrice()
        return PriceRange(min(low, high), max(low, high), currency)
    return UnknownPrice()


def add_prices(prices):
    """区间传播求和：任一 Unknown -> Unknown；币种不一致 -> Unknown。"""
    total_low = total_high = 0.0
    currency = None
    for price in prices:
        if isinstance(price, UnknownPrice):
            return UnknownPrice("含待确认价格行，合计以下单页为准")
        if currency is None:
            currency = price.currency
        elif price.currency != currency:
            return UnknownPrice(f"币种不一致（{currency} 与 {price.currency}），合计待确认")
        if isinstance(price, Money):
            total_low += price.amount
            total_high += price.amount
        else:  # PriceRange
            total_low += price.low
            total_high += price.high
    if currency is None:
        return UnknownPrice("无账单行，合计待确认")
    if total_low == total_high:
        return Money(total_low, currency)
    return PriceRange(total_low, total_high, currency)


def format_price(price) -> str:
    """价格人读格式；接受价格对象或 to_dict() 后的 dict。"""
    if isinstance(price, dict):
        price = _as_price(price, price.get("currency") or "CNY") \
            if price.get("kind") != "unknown" else \
            UnknownPrice(price.get("reason") or "价格待确认（以下单页为准）")
    if isinstance(price, Money):
        return f"¥{price.amount:.2f}" if price.currency == "CNY" \
            else f"{price.amount:.2f} {price.currency}"
    if isinstance(price, PriceRange):
        if price.currency == "CNY":
            return f"¥{price.low:.2f}–¥{price.high:.2f}"
        return f"{price.low:.2f}–{price.high:.2f} {price.currency}"
    return f"待确认（{price.reason}）" if price.reason else "待确认"


def _snapshot_status(snapshot, today):
    """快照状态：过期/未核对报灰灯（unknown），核对且在有效期内绿。"""
    today = today or date.today()
    if isinstance(today, str):
        try:
            today = date.fromisoformat(today)
        except ValueError:
            today = date.today()
    eff_from = str(snapshot.get("effective_from") or "")
    if eff_from:
        try:
            if date.fromisoformat(eff_from) > today:
                return {"level": "unknown", "expired": True,
                        "detail": f"价格快照 {snapshot.get('snapshot_id', '')} "
                                  f"尚未生效（{eff_from} 起），价格待确认"}
        except ValueError:
            return {"level": "unknown", "expired": True,
                    "detail": f"价格快照 effective_from 非法（{eff_from}），"
                              "价格降级待确认"}
    eff_to = str(snapshot.get("effective_to") or "")
    if eff_to:
        try:
            if date.fromisoformat(eff_to) < today:
                return {"level": "unknown", "expired": True,
                        "detail": f"价格快照 {snapshot.get('snapshot_id', '')} "
                                  f"已于 {eff_to} 过期，价格降级待确认，"
                                  "请按当期下单页重新核对"}
        except ValueError:
            return {"level": "unknown", "expired": True,
                    "detail": f"价格快照 effective_to 非法（{eff_to}），"
                              "价格降级待确认"}
    if snapshot.get("verified") is not True:  # "false" 字符串不得算已核对
        return {"level": "unknown", "expired": False,
                "detail": "价格快照尚未与官网当期下单页核对，金额待确认"}
    return {"level": "green", "expired": False,
            "detail": f"价格快照 {snapshot.get('snapshot_id', '')} 已核对"
                      f"（{snapshot.get('verified_date', '')}）"}


def _board_smt_reasons(board, rules=None):
    """独立账单复用正式三项服务检查，不再保留旧球距阈值副本。"""
    import couponguard as _cg
    rows = _cg.smt_service_findings(board, rules=rules)
    def compact(f):
        return {k: f[k] for k in ("rule_id", "level", "detail")}
    return ([compact(f) for f in rows if f["level"] == "red"],
            [compact(f) for f in rows if f["level"] == "unknown"])


def assess_smt(board=None, findings=None, prices=None, today=None, rules=None) -> dict:
    """SMT 三态准入 + 费用账单。

    board：板子参数 dict（可为 None）；findings：check() 结果列表
    （可为 None，此时从 board 元件兜底推导）。board 传 list 时
    视为 findings。prices：{账单行 key: 价格, "_snapshot": {...}}，
    key 可用 smt_economic / smt_standard / enig_fee /
    black_mask_fee / pcb_base；不传则全部待确认，不编造价格。

    返回 dict：admission（economic=三项元件未触线、standard=经济型不支持，
    不证明标准型准入；unknown=待确认）、
    admission_zh、reasons（关联 rule_id）、lines（账单行，含
    rule_id 与价格 dict）、total（价格 dict）、snapshot 与
    snapshot_status（过期/未核对为灰灯 unknown）。
    """
    if isinstance(board, list) and findings is None:
        board, findings = None, board
    prices = prices if isinstance(prices, dict) else {}
    snapshot = dict(DEFAULT_SNAPSHOT)
    if isinstance(prices.get("_snapshot"), dict):
        snapshot.update(prices["_snapshot"])
    snap_status = _snapshot_status(snapshot, today)
    currency = snapshot.get("currency") or "CNY"

    def price_for(key):
        if snap_status["expired"]:
            return UnknownPrice("价格快照已过期，待按当期下单页重新核对")
        if key not in prices:
            return UnknownPrice()
        return _as_price(prices[key], currency)

    reasons = []
    findings = [f for f in findings if isinstance(f, dict)] \
        if isinstance(findings, list) else None
    if findings is not None:
        for f in findings:
            if f.get("rule_id") in _SMT_RED_RULES and f.get("level") == "red":
                reasons.append({"rule_id": f["rule_id"], "level": "red",
                                "detail": f.get("detail", "")})
            elif f.get("level") == "unknown" and f.get("rule_id") in (
                    "IR-COMP-UNKNOWN", "RULES-LOAD-ERR") + tuple(_SMT_RED_RULES):
                reasons.append({"rule_id": f["rule_id"], "level": "unknown",
                                "detail": f.get("detail", "")})
        if not reasons and board is not None:
            # findings 里没有 SMT 结论时（如 pcb_only 模式）用板子兜底
            reds, unknowns = _board_smt_reasons(board, rules=rules)
            reasons = reds or unknowns
        elif not reasons:
            reasons = [{"rule_id": "SMT-ADMISSION", "level": "unknown",
                        "detail": "无元件信息，无法确认经济型 SMT 准入"}]
    else:
        reds, unknowns = _board_smt_reasons(board or {}, rules=rules)
        reasons = reds or unknowns

    if any(r["level"] == "red" for r in reasons):
        admission, admission_zh = ("standard",
                                  "经济型 SMT 不支持；标准型或其他工艺待确认")
    elif any(r["level"] == "unknown" for r in reasons):
        admission, admission_zh = "unknown", "数据不足，SMT 准入待确认"
    else:
        admission, admission_zh = ("economic",
                                  "可经济型 SMT（仅三项元件红线筛查，整单准入待核）")
        reasons = [{"rule_id": "SMT-ADMISSION", "level": "green",
                    "detail": "三项元件封装/间距未触及经济型 SMT 红线；其余工艺条件待确认"}]

    lines = []
    smt_key = {"economic": "smt_economic", "standard": "smt_standard"}.get(admission)
    lines.append({
        "item": {"economic": "经济型 SMT", "standard": "标准型 SMT",
                 "unknown": "SMT（准入待确认）"}[admission],
        "rule_id": reasons[0]["rule_id"] if reasons else "SMT-ADMISSION",
        "detail": admission_zh,
        "price": price_for(smt_key).to_dict() if smt_key
                 else UnknownPrice("SMT 准入待确认，费用待确认").to_dict(),
    })
    if findings:
        from surface_finish import aggregate_fee_scope, normalize_declared_finish
        fee_scope, fee_scope_conflict = aggregate_fee_scope(findings)
        seen = set()
        for f in findings:
            rid = f.get("rule_id")
            if rid in seen:
                continue
            if rid == "PCB-ENIG-FEE" and f.get("level") == "yellow":
                seen.add(rid)
                raw_finish = board.get("surface_finish") if isinstance(board, dict) else None
                declared_finish = normalize_declared_finish(raw_finish)
                scope = fee_scope
                # 新 finding 明示ENIG，或旧finding同时携带明确ENIG下单
                # 声明时才可取ENIG价；相互冲突/缺失证据不套费率。
                if (not fee_scope_conflict and scope in (None, "enig") and
                        (declared_finish == "enig" or
                         (raw_finish is None and scope == "enig"))):
                    lines.append({"item": "沉金工艺费（待结算页核实是否抵 0 元）", "rule_id": rid,
                                  "detail": f.get("detail", ""),
                                  "surface_finish_scope": "enig",
                                  "price": price_for("enig_fee").to_dict()})
                else:
                    known_hasl = (not fee_scope_conflict and scope in (None, "hasl") and
                                  (declared_finish in ("hasl", "hasl_lead", "hasl_leadfree")
                                   or (raw_finish is None and scope == "hasl")))
                    item = ("喷锡订单表面处理报价待核（非沉金费）" if known_hasl
                            else "表面处理报价待核（工艺范围未证或冲突）")
                    lines.append({"item": item, "rule_id": rid,
                                  "detail": ("同一表面处理结果包含互斥或未确认范围；核实唯一实际工艺后复检"
                                             if fee_scope_conflict else f.get("detail", "")),
                                  "surface_finish_scope": "hasl" if known_hasl else "unknown",
                                  "price": UnknownPrice("缺对应表面处理当期报价，不能套用沉金费率").to_dict()})
            elif rid == "PCB-BLK-2L" and f.get("level") == "yellow":
                seen.add(rid)
                lines.append({"item": "黑色阻焊付费差价", "rule_id": rid,
                              "detail": f.get("detail", ""),
                              "price": price_for("black_mask_fee").to_dict()})
            elif rid in ("BRD-SIZE-100", "BRD-SIZE-MIN", "PCB-VIA-IN-PAD",
                         "PCB-BLK-2L", "PCB-THICK-FREE", "PCB-LAYERS-6",
                         "PCB-IMPEDANCE", "PCB-ENIG-AREA") \
                    and f.get("level") == "red":
                seen.add(rid)
                lines.append({"item": "PCB 打样（免费券失效）", "rule_id": rid,
                              "detail": f.get("detail", ""),
                              "price": price_for("pcb_base").to_dict()})

    total = add_prices([_as_price(line["price"], currency)
                        if line["price"].get("kind") != "unknown"
                        else UnknownPrice(line["price"].get("reason", ""))
                        for line in lines])
    return {
        "admission": admission,
        "admission_zh": admission_zh,
        "admission_scope": "component_rule_screen_only",
        "standard_service_admission": "unknown",
        "reasons": reasons,
        "lines": lines,
        "total": total.to_dict(),
        "snapshot": snapshot,
        "snapshot_status": snap_status,
    }


def _safe(val) -> str:
    """终端安全单行文本（v0.18，与 couponguard.safe_text 同口径）。"""
    text = ("" if val is None else str(val)).encode(
        "utf-8", "replace").decode("utf-8")
    return "".join(
        " " if ch in "\t\r\n" else
        "�" if (ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                or 0x202A <= ord(ch) <= 0x202E
                or 0x2066 <= ord(ch) <= 0x2069
                or ord(ch) == 0xFEFF) else ch
        for ch in text)


def format_bill(bill: dict) -> str:
    """账单文本版（CLI --bill 附在报告后）。"""
    icon = {"economic": "🟢", "standard": "🔴", "unknown": "⚪"}
    lines = ["", "费用账单（SMT 准入 + 加钱项）",
             f"SMT 准入：{icon.get(bill['admission'], '⚪')} "
             f"{_safe(bill['admission_zh'])}"]
    for r in bill["reasons"]:
        lines.append(f"  - [{_safe(r['rule_id'])}] {_safe(r['detail'])}")
    for line in bill["lines"]:
        lines.append(f"  [{_safe(line['rule_id'])}] {_safe(line['item'])}："
                     f"{format_price(line['price'])}")
    lines.append(f"  合计：{format_price(bill['total'])}")
    snap = bill["snapshot_status"]
    snap_icon = "🟢" if snap["level"] == "green" else "⚪"
    lines.append(f"  {snap_icon} 价格快照：{_safe(snap['detail'])}"
                 f"（来源：{_safe(bill['snapshot'].get('source', ''))}）")
    return "\n".join(lines)
