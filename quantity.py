#!/usr/bin/env python3
"""下单数量候选防御（v0.87，纯标准库）。

从属性/订单记录防御性提取下单数量（片数），作为声明
quantity 的**候选旁证**，不是工程文件定版：

- 只有调用方显式声明来源完整（source_complete=True）
  且至少一条记录明确自认是下单数量（属性键
  order_quantity/下单数量/片数、记录名含 order
  quantity/下单数量）并给出可识别整数、全部来源
  一致时才给候选；完整性不明、无明确下单数量来源
  （元件数量/库存等通用 quantity/count 不冒充）、
  数值未知/否定式/荒谬、多来源冲突、模板/禁用/
  隐藏等矛盾标记一律 status="unknown"，不给数值、
  不挑子集；
- 数量只认正整数（5 / "5片" / "5 pcs" 全角归一），
  0/负数/小数/区间/约数/超大整数一律灰灯，不猜；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（券/样板限量只认显式声明 quantity）；
  与声明 quantity 冲突时报黄灯提示核对，不把候选
  升格为红灯定罪，也不洗白声明结论。

下单数量属性键的真实字段布局未逐字段定版（数量通常
是下单选项、未必落盘），待 dot 真机样本；合成样本
验证不等于真实工程证据。
"""
import math
import re
import unicodedata

_MAX_ENTRIES = 10_000
_MAX_ENTRY_KEYS = 1_000
_MAX_TEXT = 10_000
_MAX_TOTAL_FIELDS = 200_000  # 全部记录字段总预算（性能设界）
_MAX_TOTAL_TEXT = 2_000_000  # 全部记录文本字符总预算（v0.93）
_MAX_ATTR_LEN = 1_000  # ATTR 数组长度上限（真实布局下标 7/8）
# 下单片数合理界（只挡荒谬值，不冒充样板/券限量）：
# 样板个位数、量产可达万级；界外灰灯。
_MIN_QTY = 1
_MAX_QTY = 1_000_000

_COMPLETE_KEYS = ("source_complete", "quantity_complete",
                  "order_quantity_complete",
                  "records_complete", "geometry_complete")
_RECORDS_KEYS = ("records", "order_records", "attributes",
                 "sources", "entries", "order")
# 明确自认下单数量的键（键名归一后比对）
_QUANTITY_KEYS = ("order_quantity", "orderquantity",
                  "pcb_quantity", "pcbquantity",
                  "board_quantity", "boardquantity",
                  "order_qty", "orderqty",
                  "pcb_qty", "board_qty",
                  "pieces", "order_pieces", "board_pieces",
                  "board_count", "pcb_count", "order_count",
                  "下单数量", "打板数量", "板子数量",
                  "下单片数", "打板片数", "板子片数",
                  "片数", "订单数量", "订购数量")
# 通用数量键：只在记录身份自认下单数量时才算证据，
# 已有明确证据时已知异值记冲突（不静默忽略藏冲突）
_GENERIC_KEYS = ("quantity", "qty", "count", "amount",
                 "数量", "件数", "个数")
_UNIT_KEYS = ("unit", "units", "quantity_unit",
              "单位", "数量单位")
_NAME_KEYS = ("name", "title", "label")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_KEY_KEYS = ("key", "attr_key", "attribute", "property")
_VALUE_KEYS = ("value", "attr_value", "val")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted", "quantity_disabled",
                     "order_quantity_disabled",
                     "quantity_removed", "no_quantity",
                     "without_quantity", "quantity_none",
                     "order_quantity_removed",
                     "no_order_quantity",
                     "without_order_quantity",
                     "order_quantity_none",
                     "quantity_unknown",
                     "order_quantity_unknown",
                     "quantity_pending",
                     "order_quantity_pending",
                     "deprecated", "obsolete", "archived",
                     "inactive")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "enabled", "use",
                      "is_order_quantity", "is_quantity",
                      "quantity_present",
                      "order_quantity_present",
                      "has_quantity", "quantity_exists",
                      "has_order_quantity",
                      "order_quantity_exists")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial",
                 "disabled", "hidden", "removed", "deleted",
                 "deprecated", "obsolete", "archived",
                 "inactive", "cancelled", "canceled",
                 "void", "invalid",
                 "order_quantity_removed", "no_order_quantity",
                 "without_order_quantity",
                 "order_quantity_none", "quantity_unknown",
                 "order_quantity_unknown", "quantity_pending",
                 "order_quantity_pending")
_TOP_FALSE_BAD_KEYS = ("has_order_quantity",
                       "order_quantity_exists",
                       "has_quantity", "quantity_exists",
                       "is_order_quantity",
                       "order_quantity_present")

_UNIT_ALIASES = {
    "片": "pcs", "pcs": "pcs", "pc": "pcs",
    "piece": "pcs", "pieces": "pcs", "块": "pcs",
    "boards": "pcs", "board": "pcs", "个": "pcs",
}
# 数值字符串：整数 + 可选单位后缀，整串精确匹配
# （"约5片"/"5-10片"/"not 5"/"5.0" 不放行）
_VALUE_RE = re.compile(
    r"^([+-]?\d+)\s*(片|块|个|pcs|pc|pieces?|boards?)?$")


def _norm_text(val):
    if not isinstance(val, str) or len(val) > _MAX_TEXT:
        return None
    text = unicodedata.normalize("NFKC", val)
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    return text.strip()


def _compact(val):
    text = _norm_text(val)
    if text is None:
        return None
    return re.sub(r"[\s\-_]+", "", text).lower()


def _norm_key(key):
    text = _norm_text(key)
    return text.lower() if text is not None else None


def _norm_dict(data):
    """键名 NFKC 归一；归一后同键不同值记冲突哨兵。"""
    out = {}
    conflict = False
    for key, val in data.items():
        nkey = _norm_key(key)
        if nkey is None:
            conflict = True
            continue
        if nkey in out and out[nkey] != val:
            conflict = True
        out.setdefault(nkey, val)
    return out, conflict


def _collect(data, keys):
    values = [data[k] for k in keys if k in data]
    return values, bool(values)


def _count_text(obj, limit):
    """字符串字符总数（含嵌套与 dict 键），超过 limit 即停。

    v0.93：总预算只计字段数，10000 条 × 10000 字符值（都在
    _MAX_TEXT 内）仍可让规范化/正则跑 7–19 秒；文本总量也计入
    预算，超限快速灰灯。
    """
    total = 0
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, str):
            total += len(cur)
        elif isinstance(cur, dict):
            for k, v in cur.items():
                if isinstance(k, str):
                    total += len(k)
                if isinstance(v, (dict, list, tuple)):
                    stack.append(v)
                elif isinstance(v, str):
                    total += len(v)
                if total > limit:
                    return total
        elif isinstance(cur, (list, tuple)):
            for v in cur:
                if isinstance(v, (dict, list, tuple)):
                    stack.append(v)
                elif isinstance(v, str):
                    total += len(v)
                if total > limit:
                    return total
        if total > limit:
            return total
    return total


def _parse_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, int) and val in (0, 1):
        return bool(val)
    text = _norm_text(val)
    if text is None:
        return None
    low = text.lower()
    if low in ("true", "yes", "enabled", "enable", "on"):
        return True
    if low in ("false", "no", "disabled", "disable", "off"):
        return False
    return None


def parse_quantity(val, unit_hint=None):
    """下单数量值 -> 正整数或 None（未知/荒谬/畸形）。

    数值型只认 int 与整数值 float（bool/超大整数拒）；
    字符串须整串「整数+可选片/pcs 后缀」；同记录 unit
    字段在场时须是片/pcs 类单位，后缀与之冲突拒。
    """
    hint = None
    if unit_hint is not None:
        compact = _compact(unit_hint)
        hint = _UNIT_ALIASES.get(compact) if compact else None
        if hint is None:
            return None
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if _MIN_QTY <= val <= _MAX_QTY else None
    if isinstance(val, float):
        if not math.isfinite(val) or val != int(val):
            return None
        qty = int(val)
        return qty if _MIN_QTY <= qty <= _MAX_QTY else None
    text = _norm_text(val)
    if text is None:
        return None
    match = _VALUE_RE.match(text.lower())
    if not match or len(match.group(1)) > 10:
        return None
    suffix = match.group(2)
    if suffix is not None and hint is not None \
            and _UNIT_ALIASES.get(suffix) != hint:
        return None
    try:
        qty = int(match.group(1))
    except ValueError:
        return None
    return qty if _MIN_QTY <= qty <= _MAX_QTY else None


def _unknown(reasons):
    return {"kind": "quantity_candidate",
            "status": "unknown",
            "quantity": None,
            "source_count": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _identity_negated(text):
    """身份文本是否否定式提及下单数量（NotOrderQuantity/
    非下单数量/OrderQuantityRemoved 等含子串也不能冒充）。"""
    compact = _compact(text)
    if not compact or ("orderquantity" not in compact
                       and "pcbquantity" not in compact
                       and "boardquantity" not in compact
                       and "下单数量" not in compact
                       and "打板数量" not in compact
                       and "片数" not in compact):
        return False
    if any(m in compact for m in (
            "removed", "deleted", "none", "absent",
            "disabled", "cancelled", "canceled",
            "invalid", "deprecated", "unknown",
            "pending", "missing", "empty",
            "unconfirmed", "unspecified",
            "notspecified", "tbd",
            "删除", "已删", "待定", "未知", "未确认",
            "缺失", "为空", "待确认", "未做", "暂定",
            "非", "没有", "不存在", "取消", "未定",
            "无")):
        return True
    if compact.startswith(("not", "non", "no", "never",
                           "without", "anti", "former")):
        return True
    return bool(re.search(
        r"(orderquantity|pcbquantity)(free|off|na)$",
        compact))


def _is_quantity_identity(text):
    """记录名/类型是否明确自认下单数量。"""
    if _identity_negated(text):
        return False
    compact = _compact(text)
    if not compact:
        return False
    if "下单数量" in compact or "打板数量" in compact \
            or "下单片数" in compact:
        return True
    return "orderquantity" in compact \
        or "pcbquantity" in compact \
        or "boardquantity" in compact \
        or compact in ("order", "订单")


_STATUS_MARKERS = (
    "removed", "deleted", "cancelled", "canceled",
    "disabled", "invalid", "deprecated", "obsolete",
    "archived", "inactive", "template", "placeholder",
    "void", "unknown", "pending", "missing", "tbd",
    "已取消", "取消", "已删除", "删除", "作废", "失效",
    "禁用", "归档", "模板", "占位", "待定", "未确认",
    "待确认", "未知", "缺失")
_DOMAIN_MARKERS = (
    "component", "元件", "bom", "库存", "inventory",
    "stock", "silk", "丝印", "soldermask", "阻焊",
    "surfacefinish", "表面处理")


def _identity_contradictory(text):
    """身份文本是否自带状态/领域矛盾（v0.88 对抗）。

    explicit order_quantity 键旁 name/type 写
    removed/deleted/cancelled/template/已取消，或自认
    元件/BOM/库存/丝印/阻焊，曾照常给候选冒充下单
    数量；含矛盾标记一律不认定（正常身份不误伤）。
    """
    compact = _compact(text)
    if not compact:
        return False
    return any(m in compact for m in _STATUS_MARKERS) \
        or any(m in compact for m in _DOMAIN_MARKERS)


def _flags_bad(data, reasons):
    """模板/矛盾标记检查；有问题记原因返回 True。"""
    tmpl_vals, _ = _collect(data, _TEMPLATE_KEYS)
    for val in tmpl_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_template_flag")
            return True
        if parsed:
            reasons.append("template_quantity_present")
            return True
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_quantity_flag")
                return True
            if parsed:
                reasons.append(
                    "contradictory_quantity_fields")
                return True
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_quantity_flag")
                return True
            if not parsed:
                reasons.append(
                    "contradictory_quantity_fields")
                return True
    return False


def _entry_values(entry, reasons):
    """单条记录 -> 数量值列表（空=非下单数量证据）。

    明确下单数量来源但数值缺失/未知/冲突时记原因并
    返回 None；与下单数量无关的记录返回空列表不误报。
    """
    if isinstance(entry, (list, tuple)):
        # v0.88：超长数组曾整表拷贝且不计字段预算，
        # 万级记录可绕过性能设界；超上限灰灯不扫描
        if len(entry) > _MAX_ATTR_LEN:
            reasons.append("malformed_quantity_record")
            return None
        # ATTR 数组真实布局（dot 定版）：下标 7=key、8=value
        if entry and isinstance(entry[0], str) \
                and _compact(entry[0]) == "attr" \
                and len(entry) >= 9:
            key = _norm_key(entry[7]) \
                if isinstance(entry[7], str) else None
            if key not in _QUANTITY_KEYS:
                if key is not None and _identity_negated(key):
                    reasons.append(
                        "contradictory_quantity_fields")
                    return None
                return []
            qty = parse_quantity(entry[8])
            if qty is None:
                reasons.append("unknown_order_quantity")
                return None
            return [qty]
        reasons.append("malformed_quantity_record")
        return None
    if not isinstance(entry, dict):
        reasons.append("malformed_quantity_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        reasons.append("too_many_quantity_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_quantity_fields")
        return None

    explicit, _ = _collect(data, _QUANTITY_KEYS)
    identity_texts = []
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        identity_texts.extend(vals)
    is_record = any(_is_quantity_identity(v)
                    for v in identity_texts)
    # key/value 属性形态：key 自认下单数量才算
    kv_vals = []
    key_vals, has_key = _collect(data, _KEY_KEYS)
    if has_key:
        keys_norm = {_norm_key(v) if isinstance(v, str)
                     else None for v in key_vals}
        matched = keys_norm & set(_QUANTITY_KEYS)
        if matched:
            if len(keys_norm) > 1:
                reasons.append(
                    "conflicting_quantity_fields")
                return None
            val_vals, has_val = _collect(data, _VALUE_KEYS)
            if not has_val:
                reasons.append("order_quantity_missing")
                return None
            kv_vals = list(val_vals)
    if any(_identity_negated(v) for v in identity_texts):
        # 否定式下单数量记录与有效记录并存曾被静默
        # 忽略藏冲突
        reasons.append("contradictory_quantity_fields")
        return None
    if not explicit and not kv_vals and not is_record:
        return []  # 非下单数量记录，通用数量不冒充
    if any(_identity_contradictory(v)
           for v in identity_texts):
        # v0.88：身份同时自认元件/BOM/库存/丝印/阻焊，
        # 或自带 removed/cancelled/template/已取消等
        # 状态矛盾，曾靠 explicit 键照常给候选冒充
        reasons.append("contradictory_quantity_fields")
        return None
    if _flags_bad(data, reasons):
        return None

    unit_vals, has_unit = _collect(data, _UNIT_KEYS)
    unit_hint = unit_vals[0] if has_unit else None
    if has_unit and len({_compact(v) for v in unit_vals}) > 1:
        reasons.append("conflicting_quantity_unit")
        return None

    raw = list(explicit) + list(kv_vals)
    generic_vals, has_generic = _collect(data, _GENERIC_KEYS)
    value_vals, has_value = _collect(data, _VALUE_KEYS)
    values = []
    for val in raw:
        qty = parse_quantity(val, unit_hint)
        if qty is None:
            reasons.append("unknown_order_quantity")
            return None
        values.append(qty)
    if is_record and not raw:
        # 身份自认下单数量/订单时，通用 quantity/value
        # 才算证据；都没有即缺失灰灯
        extra = list(generic_vals)
        if has_value and not has_key:
            extra.extend(value_vals)
        if not extra:
            reasons.append("order_quantity_missing")
            return None
        for val in extra:
            qty = parse_quantity(val, unit_hint)
            if qty is None:
                reasons.append("unknown_order_quantity")
                return None
            values.append(qty)
    elif has_generic or (has_value and not has_key):
        # 已有明确下单数量时，通用 quantity / 无 key
        # 归属 value 已知异值曾被静默忽略藏冲突（与
        # v0.82/v0.84/v0.85 通用字段同纪律）；
        # 未知展示值不误报
        side = list(generic_vals)
        if has_value and not has_key:
            side.extend(value_vals)
        known = [parse_quantity(v, unit_hint) for v in side]
        known = [k for k in known if k is not None]
        if known and values and any(k != values[0]
                                     for k in known):
            reasons.append("conflicting_order_quantity")
            return None
    if values and any(v != values[0] for v in values):
        reasons.append("conflicting_order_quantity")
        return None
    return values


def candidate_from_geometry(data):
    """属性/订单记录 -> 下单数量候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_quantity_source"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_quantity_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_quantity_fields"])

    reasons = []
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append(
                    "contradictory_quantity_fields")
    for key in _TOP_FALSE_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or not parsed:
                reasons.append(
                    "contradictory_quantity_fields")
    # v0.88：顶层 name/type 自认否定/取消/元件等矛盾
    # 身份曾被静默忽略照常给候选
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        if any(_identity_negated(v)
               or _identity_contradictory(v)
               for v in vals):
            reasons.append(
                "contradictory_quantity_fields")
    complete_vals, has_complete = _collect(
        data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append(
            "quantity_source_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_quantity_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("quantity_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_quantity_records")
        return _unknown(reasons)

    values = []
    source_count = 0
    budget = 0
    text_budget = 0
    for entry in records:
        if isinstance(entry, (dict, list, tuple)):
            budget += len(entry)
            if budget > _MAX_TOTAL_FIELDS:
                return _unknown(
                    reasons + ["too_many_quantity_fields"])
            # v0.93：文本字符总量计入预算
            text_budget += _count_text(
                entry, _MAX_TOTAL_TEXT - text_budget)
            if text_budget > _MAX_TOTAL_TEXT:
                return _unknown(
                    reasons + ["too_many_quantity_fields"])
        found = _entry_values(entry, reasons)
        if found is None:
            continue
        if found:
            source_count += 1
            values.extend(found)
    if reasons:
        return _unknown(reasons)
    if not values or source_count == 0:
        return _unknown(["order_quantity_source_missing"])
    if any(v != values[0] for v in values):
        return _unknown(["conflicting_order_quantity"])
    return {"kind": "quantity_candidate",
            "status": "candidate",
            "quantity": values[0],
            "source_count": source_count,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> 数量或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "quantity_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    qty = candidate.get("quantity")
    if isinstance(qty, bool) or not isinstance(qty, int) \
            or not _MIN_QTY <= qty <= _MAX_QTY:
        return None
    count = candidate.get("source_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_ENTRIES:
        return None
    return qty


def _finding(level, detail, advice):
    return {"level": level,
            "rule_id": "BRD-QUANTITY-CANDIDATE",
            "item": "下单数量候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 quantity 灰灯；
    冲突黄灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown（券只按声明判定）。
    """
    qty = _validated_candidate(candidate)
    if qty is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "下单数量候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；来源完整性未显式确认、或无明确下单"
                   "数量来源/多来源冲突未定版前不给数值，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整订单/属性来源，"
            "或声明 quantity 后复检")
    if declared is None or (
            isinstance(declared, str)
            and not declared.strip()):
        return _finding(
            "unknown",
            f"下单数量候选 {qty} 片（属性/订单旁证，"
            "未定版）；无声明 quantity 可比对，候选不喂"
            "券判定，不能据此放行或定罪",
            "在下单页确认片数后声明 quantity 复检")
    declared_qty = parse_quantity(declared)
    if declared_qty is None:
        return _finding(
            "unknown",
            f"声明 quantity 数据非法/荒谬，与下单数量"
            f"候选 {qty} 片无法比对，待确认；"
            "候选不喂券判定",
            "把 quantity 声明为合理正整数片数后复检")
    if declared_qty != qty:
        return _finding(
            "yellow",
            f"下单数量候选 {qty} 片与声明 "
            f"quantity={declared_qty} 片不一致；候选只是"
            "属性/订单旁证（下单数量字段布局未定版），"
            "券判定仍只按声明 quantity，不洗白也不定罪",
            "核对订单记录与下单片数后再投板")
    return None
