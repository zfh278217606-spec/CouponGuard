#!/usr/bin/env python3
"""阻焊颜色候选防御（v0.81，纯标准库；v0.82 对抗硬化）。

从层记录/属性防御性提取阻焊颜色，作为下单颜色的
**候选旁证**，不是工程文件定版：

- 只有调用方显式声明来源完整（source_complete=True）
  且至少一条记录明确自认是阻焊（属性键 solder_mask/
  阻焊颜色、层名含 solder mask/阻焊 等）并给出可识别
  颜色、全部阻焊来源归一后一致时才给候选；完整性
  不明、无明确阻焊来源、颜色未知/否定式/复合色、
  多来源冲突、模板/禁用/隐藏等矛盾标记一律
  status="unknown"，不给出颜色、不挑子集；
- 哑黑与黑是不同下单选项，归一后不合并
  （matte_black != black），来源一哑一亮即冲突灰灯；
  通用 color 字段挂在非阻焊记录上不算阻焊证据
  （铜层/丝印颜色不能冒充阻焊颜色）；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（黑板层数/券颜色只认显式声明 solder_mask）；
  与声明 solder_mask 冲突时报黄灯提示核对，不把候选
  升格为红灯定版，也不洗白声明的付费结论。

阻焊层代码/颜色属性键的真实字段布局未逐字段定版
（工程文件里阻焊颜色通常是下单选项、未必落盘），
待 dot 真机样本；合成样本验证不等于真实工程证据。
"""
import re
import unicodedata

_MAX_ENTRIES = 10_000
_MAX_ENTRY_KEYS = 1_000
_MAX_ATTR_LEN = 1_000  # ATTR 数组长度上限（v0.92 补齐）
_MAX_TEXT = 10_000
_MAX_TOTAL_FIELDS = 200_000  # 全部记录字段总预算（性能设界）
_MAX_TOTAL_TEXT = 2_000_000  # 全部记录文本字符总预算（v0.93）

_COMPLETE_KEYS = ("source_complete", "mask_complete",
                  "solder_mask_complete", "geometry_complete",
                  "records_complete")
_RECORDS_KEYS = ("records", "layers", "layer_records",
                 "attributes", "sources", "entries")
# 明确自认阻焊的颜色键（键名归一后比对）
_MASK_COLOR_KEYS = ("solder_mask", "soldermask",
                    "solder_mask_color", "soldermaskcolor",
                    "mask_color", "maskcolor",
                    "阻焊", "阻焊颜色", "阻焊层颜色")
_GENERIC_COLOR_KEYS = ("color", "colour", "颜色")
_NAME_KEYS = ("name", "layer_name", "layername", "title",
              "label")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_KEY_KEYS = ("key", "attr_key", "attribute", "property")
_VALUE_KEYS = ("value", "attr_value", "val")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "enabled", "use",
                      "is_solder_mask", "is_soldermask",
                      "is_mask", "mask_present",
                      "solder_mask_present")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial",
                 "disabled", "hidden", "removed", "deleted")

# 归一别名 -> 规范色。哑光与亮面是不同下单选项，不合并。
_COLOR_ALIASES = {
    "green": "green", "绿": "green", "绿色": "green",
    "black": "black", "黑": "black", "黑色": "black",
    "matteblack": "matte_black", "mattblack": "matte_black",
    "哑黑": "matte_black", "哑黑色": "matte_black",
    "哑光黑": "matte_black", "哑光黑色": "matte_black",
    "mattegreen": "matte_green", "mattgreen": "matte_green",
    "哑绿": "matte_green", "哑绿色": "matte_green",
    "哑光绿": "matte_green", "哑光绿色": "matte_green",
    "red": "red", "红": "red", "红色": "red",
    "blue": "blue", "蓝": "blue", "蓝色": "blue",
    "yellow": "yellow", "黄": "yellow", "黄色": "yellow",
    "white": "white", "白": "white", "白色": "white",
    "purple": "purple", "紫": "purple", "紫色": "purple",
}
CANONICAL_COLORS = frozenset(_COLOR_ALIASES.values())
_COLOR_LABELS = {
    "green": "绿色", "black": "黑色",
    "matte_black": "哑黑色", "matte_green": "哑绿色",
    "red": "红色", "blue": "蓝色", "yellow": "黄色",
    "white": "白色", "purple": "紫色",
}
# 否定/不确定标记：含颜色子串也不能放行
_NEGATION_MARKERS = ("not", "non", "no", "none", "never",
                     "removed", "无", "非", "去", "?", "？",
                     "/", "、", "或", "or")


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


def normalize_color(val):
    """颜色别名 -> 规范色或 None（未知/否定/复合/畸形）。"""
    compact = _compact(val)
    if not compact:
        return None
    if compact in _COLOR_ALIASES:
        return _COLOR_ALIASES[compact]
    # 否定式/复合色含颜色子串也不能放行（not black /
    # 黑/绿 / 无阻焊 等一律待确认）
    if any(m in compact for m in _NEGATION_MARKERS):
        return None
    return None


def _unknown(reasons):
    return {"kind": "solder_mask_candidate",
            "status": "unknown",
            "color": None,
            "source_count": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _identity_negated(text):
    """身份文本是否否定式提及阻焊（NotSolderMask/非阻焊层/
    SolderMaskRemoved 等含阻焊子串也不能冒充阻焊层）。"""
    compact = _compact(text)
    if not compact or ("soldermask" not in compact
                       and "阻焊" not in compact
                       and "mask" not in compact):
        return False
    if any(m in compact for m in ("removed", "deleted",
                                  "删除", "已删", "非", "无阻焊")):
        return True
    return compact.startswith(("not", "non", "no", "never",
                               "without"))


def _is_mask_identity(text):
    """记录名/类型是否明确自认阻焊层。"""
    if _identity_negated(text):
        return False
    compact = _compact(text)
    if not compact:
        return False
    if "阻焊" in compact:
        return True
    return "soldermask" in compact or compact in (
        "mask", "soldermasklayer", "topmask", "bottommask",
        "topsoldermask", "bottomsoldermask")


def _entry_colors(entry, reasons):
    """单条记录 -> 规范色集合（空集=非阻焊证据）。

    明确阻焊来源但颜色缺失/未知/冲突时记原因并返回
    None；与阻焊无关的记录返回空集不误报。
    """
    if isinstance(entry, (list, tuple)):
        if len(entry) > _MAX_ATTR_LEN:
            # v0.92：超长 ATTR 数组直接判畸形，不整数组复制
            reasons.append("malformed_mask_record")
            return None
        entry = list(entry)
        # ATTR 数组真实布局（dot 定版）：下标 7=key、8=value
        if entry and isinstance(entry[0], str) \
                and _compact(entry[0]) == "attr" \
                and len(entry) >= 9:
            key = _norm_key(entry[7]) \
                if isinstance(entry[7], str) else None
            if key in _MASK_COLOR_KEYS:
                color = normalize_color(entry[8])
                if color is None:
                    reasons.append("unknown_mask_color")
                    return None
                return {color}
            return set()
        reasons.append("malformed_mask_record")
        return None
    if not isinstance(entry, dict):
        reasons.append("malformed_mask_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        reasons.append("too_many_mask_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_mask_fields")
        return None

    # 矛盾语义键只对自认阻焊的记录设防（见下方判定后
    # 再查）；先收集身份与颜色证据。
    mask_vals, has_mask_key = _collect(data, _MASK_COLOR_KEYS)
    identity_texts = []
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        identity_texts.extend(vals)
    is_mask_layer = any(_is_mask_identity(v)
                        for v in identity_texts)
    # key/value 属性形态：key 自认阻焊才算
    kv_colors = []
    key_vals, has_key = _collect(data, _KEY_KEYS)
    if has_key:
        keys_norm = {_norm_key(v) if isinstance(v, str)
                     else None for v in key_vals}
        if keys_norm & set(_MASK_COLOR_KEYS):
            if len(keys_norm) > 1:
                # key 别名互相矛盾（key=solder_mask 而
                # attr_key=color）曾静默取阻焊一侧
                reasons.append("conflicting_mask_fields")
                return None
            val_vals, has_val = _collect(data, _VALUE_KEYS)
            if not has_val:
                reasons.append("mask_color_missing")
                return None
            kv_colors = val_vals
            has_mask_key = True
    if not has_mask_key and not is_mask_layer:
        return set()  # 非阻焊记录，通用 color 不冒充
    if any(_identity_negated(v) for v in identity_texts):
        # 名字否定阻焊却带阻焊颜色键：证据自相矛盾
        reasons.append("contradictory_mask_fields")
        return None
    if is_mask_layer and not has_mask_key and any(
            "silk" in (_compact(v) or "")
            or "丝印" in (_compact(v) or "")
            for v in identity_texts):
        # 身份同时自认丝印与阻焊、靠通用 color 给色：
        # 丝印颜色不能冒充阻焊颜色
        reasons.append("contradictory_mask_fields")
        return None

    # 自认阻焊：矛盾标记/模板/禁用一律灰灯
    tmpl_vals, _ = _collect(data, _TEMPLATE_KEYS)
    for val in tmpl_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_template_flag")
            return None
        if parsed:
            reasons.append("template_mask_present")
            return None
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_mask_flag")
                return None
            if parsed:
                reasons.append("contradictory_mask_fields")
                return None
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_mask_flag")
                return None
            if not parsed:
                reasons.append("contradictory_mask_fields")
                return None

    raw_colors = list(mask_vals) + list(kv_colors)
    generic_vals, has_generic = _collect(
        data, _GENERIC_COLOR_KEYS)
    if is_mask_layer and not has_mask_key:
        if not has_generic:
            reasons.append("mask_color_missing")
            return None
        raw_colors.extend(generic_vals)
    elif has_generic:
        # 已有明确阻焊色时，通用 color 若是已知颜色且
        # 不同曾被静默忽略藏冲突；未知展示色（如十六
        # 进制）不作证据不误报
        known = {normalize_color(v) for v in generic_vals}
        known.discard(None)
        explicit = {normalize_color(v) for v in raw_colors}
        explicit.discard(None)
        if known and explicit and known != explicit:
            reasons.append("conflicting_mask_color")
            return None
    colors = set()
    for val in raw_colors:
        color = normalize_color(val)
        if color is None:
            reasons.append("unknown_mask_color")
            return None
        colors.add(color)
    if len(colors) > 1:
        reasons.append("conflicting_mask_color")
        return None
    return colors


def candidate_from_geometry(data):
    """层记录/属性 -> 阻焊颜色候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_mask_source"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_mask_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_mask_fields"])

    reasons = []
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append("contradictory_mask_fields")
    complete_vals, has_complete = _collect(data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append("mask_source_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_mask_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("mask_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_mask_records")
        return _unknown(reasons)

    colors = set()
    source_count = 0
    total_fields = 0
    total_text = 0
    for entry in records:
        if isinstance(entry, (dict, list, tuple)):
            # v0.92：list/tuple 记录同样计入总预算（曾只计
            # dict，万级×百万元素 ATTR 数组复制 30 秒）
            total_fields += len(entry)
            if total_fields > _MAX_TOTAL_FIELDS:
                # 万级记录×千字段曾逐键扫描数秒；超总
                # 预算灰灯不给残缺候选
                return _unknown(
                    reasons + ["too_many_mask_fields"])
            # v0.93：文本字符总量计入预算
            total_text += _count_text(
                entry, _MAX_TOTAL_TEXT - total_text)
            if total_text > _MAX_TOTAL_TEXT:
                return _unknown(
                    reasons + ["too_many_mask_fields"])
        found = _entry_colors(entry, reasons)
        if found is None:
            continue
        if found:
            source_count += 1
            colors |= found
    if reasons:
        return _unknown(reasons)
    if not colors or source_count == 0:
        return _unknown(["mask_color_source_missing"])
    if len(colors) > 1:
        return _unknown(["conflicting_mask_color"])
    return {"kind": "solder_mask_candidate",
            "status": "candidate",
            "color": colors.pop(),
            "source_count": source_count,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> 规范色或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "solder_mask_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    color = candidate.get("color")
    if not isinstance(color, str) \
            or color not in CANONICAL_COLORS:
        return None
    count = candidate.get("source_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_ENTRIES:
        return None
    return color


def _finding(level, detail, advice):
    return {"level": level, "rule_id": "BRD-MASK-CANDIDATE",
            "item": "阻焊颜色候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared_mask=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 solder_mask 灰灯；
    冲突黄灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown（黑板/券颜色只按声明判定）。
    """
    color = _validated_candidate(candidate)
    if color is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "阻焊颜色候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；来源完整性未显式确认、或无明确阻焊"
                   "颜色来源/多来源冲突未定版前不给颜色，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整阻焊来源，"
            "或声明 solder_mask 后复检")
    label = _COLOR_LABELS[color]
    if declared_mask is None or (
            isinstance(declared_mask, str)
            and not declared_mask.strip()):
        return _finding(
            "unknown",
            f"阻焊颜色候选 {label}（层记录/属性旁证，未定版）；"
            "无声明 solder_mask 可比对，候选不喂券判定，"
            "不能据此放行或定罪",
            "在下单页确认阻焊颜色后声明 solder_mask 复检")
    declared = normalize_color(declared_mask)
    if declared is None:
        return _finding(
            "unknown",
            f"声明 solder_mask 数据非法/未知，与阻焊颜色"
            f"候选 {label} 无法比对，待确认；候选不喂券判定",
            "把 solder_mask 声明为已知颜色后复检")
    if declared != color:
        return _finding(
            "yellow",
            f"阻焊颜色候选 {label} 与声明 solder_mask="
            f"{_COLOR_LABELS[declared]} 不一致；候选只是"
            "层记录/属性旁证（颜色字段布局未定版、哑光与"
            "亮面是不同下单选项），券判定仍只按声明 "
            "solder_mask，不洗白也不定罪",
            "核对 EDA 层记录与下单阻焊颜色后再投板")
    return None
