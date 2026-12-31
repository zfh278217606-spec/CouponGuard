"""CouponGuard SMT 准入与费用账单（v0.6 原型）。

三态准入：可经济型 / 须标准型 / 数据不足灰灯，理由关联 rule_id。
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
import unicodedata
from dataclasses import dataclass
from datetime import date

# 经济型 SMT 红线 rule_id（与 rules.toml 对应）
_SMT_RED_RULES = {"SMT-BGA-04", "SMT-PIN-04", "SMT-PKG-MICRO"}
_MICRO_PKGS = {"0201", "01005"}
_EPS = 1e-9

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


def _board_smt_reasons(board):
    """无 findings 时直接看板子元件，推导 SMT 准入理由。
    返回 (red_reasons, unknown_reasons)。阈值与 rules.toml 一致，
    仅作账单准入的兜底推导，正式结论以 check() 的 findings 为准。"""
    reds, unknowns = [], []
    comps = board.get("components") if isinstance(board, dict) else None
    if not isinstance(comps, list) or not comps:
        unknowns.append({"rule_id": "SMT-ADMISSION", "level": "unknown",
                         "detail": "无元件信息，无法确认经济型 SMT 准入"})
        return reds, unknowns
    unchecked = []
    for comp in comps:
        if not isinstance(comp, dict):
            unchecked.append("非法元件记录")
            continue
        name = comp.get("name") or comp.get("designator") or "未命名元件"
        seen = False
        for key, rule_id, label in (
                ("bga_pitch_mm", "SMT-BGA-04", "BGA 球距"),
                ("pin_pitch_mm", "SMT-PIN-04", "引脚间距")):
            if key in comp:
                seen = True
                val = comp.get(key)
                if not (isinstance(val, (int, float))
                        and not isinstance(val, bool)
                        and math.isfinite(val) and 0 < val <= 10):
                    unknowns.append(
                        {"rule_id": rule_id, "level": "unknown",
                         "detail": f"{name} {label} 数据非法（{val!r}），"
                                   "经济型 SMT 准入待确认"})
                    continue
                hit = val <= 0.4 + _EPS if key == "bga_pitch_mm" \
                    else val < 0.4 - _EPS
                if hit:
                    reds.append({"rule_id": rule_id, "level": "red",
                                 "detail": f"{name} {label} {val:g}mm，"
                                           "经济型 SMT 不支持"})
        pkg_raw = comp.get("package")
        # v0.74：全角 ＢＧＡ/０２０１ 归一后同口径判定
        pkg = unicodedata.normalize("NFKC", pkg_raw).strip() \
            .upper() if isinstance(pkg_raw, str) else ""
        if pkg_raw not in (None, "") and not pkg:
            seen = True
            unchecked.append(str(name))
        if pkg:
            seen = True
            norm = pkg[1:] if len(pkg) > 1 and pkg[0] in "CRL" \
                and pkg[1:].isdigit() else pkg
            if norm in _MICRO_PKGS:
                reds.append({"rule_id": "SMT-PKG-MICRO", "level": "red",
                             "detail": f"{name} 封装 {norm} 小于 0402，"
                                       "经济型 SMT 不支持"})
            elif ("BGA" in pkg or "WLCSP" in pkg) \
                    and "bga_pitch_mm" not in comp:
                # v0.74：BGA 无球距曾在账单兜底判经济型准入
                unknowns.append(
                    {"rule_id": "SMT-BGA-04", "level": "unknown",
                     "detail": f"{name} 封装 {pkg} 缺球距数据，"
                               "经济型 SMT 准入待确认"})
        if not seen:
            unchecked.append(str(name))
    if unchecked:
        unknowns.append({"rule_id": "IR-COMP-UNKNOWN", "level": "unknown",
                         "detail": f"{len(unchecked)} 个元件无封装/间距信息"
                                   f"（{', '.join(unchecked[:5])}），"
                                   "经济型 SMT 准入待确认"})
    return reds, unknowns


def assess_smt(board=None, findings=None, prices=None, today=None) -> dict:
    """SMT 三态准入 + 费用账单。

    board：板子参数 dict（可为 None）；findings：check() 结果列表
    （可为 None，此时从 board 元件兜底推导）。board 传 list 时
    视为 findings。prices：{账单行 key: 价格, "_snapshot": {...}}，
    key 可用 smt_economic / smt_standard / enig_fee /
    black_mask_fee / pcb_base；不传则全部待确认，不编造价格。

    返回 dict：admission（economic/standard/unknown）、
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
            reds, unknowns = _board_smt_reasons(board)
            reasons = reds or unknowns
        elif not reasons:
            reasons = [{"rule_id": "SMT-ADMISSION", "level": "unknown",
                        "detail": "无元件信息，无法确认经济型 SMT 准入"}]
    else:
        reds, unknowns = _board_smt_reasons(board or {})
        reasons = reds or unknowns

    if any(r["level"] == "red" for r in reasons):
        admission, admission_zh = "standard", "须标准型 SMT"
    elif any(r["level"] == "unknown" for r in reasons):
        admission, admission_zh = "unknown", "数据不足，SMT 准入待确认"
    else:
        admission, admission_zh = "economic", "可经济型 SMT"
        reasons = [{"rule_id": "SMT-ADMISSION", "level": "green",
                    "detail": "元件封装/间距均在经济型 SMT 支持范围内"}]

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
        seen = set()
        for f in findings:
            rid = f.get("rule_id")
            if rid in seen:
                continue
            if rid == "PCB-ENIG-FEE" and f.get("level") == "yellow":
                seen.add(rid)
                lines.append({"item": "沉金工艺费（记录口径：券不覆盖，待结算页核实）", "rule_id": rid,
                              "detail": f.get("detail", ""),
                              "price": price_for("enig_fee").to_dict()})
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
