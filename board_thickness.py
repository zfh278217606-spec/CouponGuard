#!/usr/bin/env python3
"""板厚候选防御（v0.85，v0.86 对抗硬化，纯标准库）。

从层叠/属性记录防御性提取板厚，作为下单板厚的
**候选旁证**，不是工程文件定版：

- 只有调用方显式声明来源完整（source_complete=True）
  且至少一条记录明确自认是板厚（属性键
  board_thickness/板厚、记录名含 board thickness/
  板厚/层叠、层叠 layers 逐层厚度求和）并给出可识别
  数值、全部来源归一后一致时才给候选；完整性不明、
  无明确板厚来源（铜层/介质层等单层 thickness 不
  冒充成品板厚）、数值未知/否定式/荒谬、多来源
  冲突、模板/禁用/隐藏等矛盾标记一律
  status="unknown"，不给数值、不挑子集；
- 单位只认 mm/毫米 与 mil/密耳（1 mil = 0.0254mm，
  与 dot 定版坐标单位同口径），全角归一；无单位数值
  只在键名自带 _mm 或同记录 unit 字段明确时才认，
  单位与后缀冲突一律灰灯，不猜；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（券/工艺只认显式声明 board_thickness_mm）；
  与声明 board_thickness_mm 冲突时报黄灯提示核对，
  不把候选升格为红灯定版，也不洗白声明结论。

板厚/层叠属性键的真实字段布局未逐字段定版（板厚
通常是下单选项、未必落盘，层叠厚度口径亦未实证），
待 dot 真机样本；合成样本验证不等于真实工程证据。
"""
import math
import re
import unicodedata

_MAX_ENTRIES = 10_000
_MAX_ENTRY_KEYS = 1_000
_MAX_ATTR_LEN = 1_000  # ATTR 数组长度上限（v0.92 补齐）
_MAX_TEXT = 10_000
_MAX_TOTAL_FIELDS = 200_000  # 全部记录字段总预算（性能设界）
_MAX_TOTAL_TEXT = 2_000_000  # 全部记录文本字符总预算（v0.93）
_MIL_MM = 0.0254
# 成品板厚合理界（只挡荒谬值，不冒充工艺限值）：
# 柔性板可薄至 0.1mm 量级，厚板可达数 mm；界外灰灯。
_MIN_MM = 0.05
_MAX_MM = 10.0
# 多来源/声明一致容差：max(0.03mm, 2%)，容 62mil
# (1.5748mm) 与标称 1.6mm 这类名义/实测差。
_AGREE_ABS = 0.03
_AGREE_REL = 0.02

_COMPLETE_KEYS = ("source_complete", "thickness_complete",
                  "board_thickness_complete",
                  "stackup_complete", "records_complete",
                  "geometry_complete")
_RECORDS_KEYS = ("records", "layers", "layer_records",
                 "attributes", "sources", "entries",
                 "stackup", "stack")
# 明确自认板厚的键（键名归一后比对）；值自带单位后缀
# 的键单独标注，裸数值按该单位认。
_THICKNESS_KEYS_MM = ("board_thickness_mm",
                      "boardthicknessmm", "pcb_thickness_mm",
                      "finished_thickness_mm",
                      "板厚mm", "成品板厚mm")
_THICKNESS_KEYS_MIL = ("board_thickness_mil",
                       "boardthicknessmil",
                       "pcb_thickness_mil", "板厚mil")
_THICKNESS_KEYS = ("board_thickness", "boardthickness",
                   "pcb_thickness", "pcbthickness",
                   "finished_thickness",
                   "finishedthickness",
                   "overall_thickness", "total_thickness",
                   "板厚", "板子厚度", "成品板厚",
                   "总板厚", "基板厚度")
_GENERIC_THICKNESS_KEYS = ("thickness", "厚度")
_UNIT_KEYS = ("unit", "units", "thickness_unit",
              "单位", "厚度单位")
_NAME_KEYS = ("name", "layer_name", "layername", "title",
              "label")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_KEY_KEYS = ("key", "attr_key", "attribute", "property")
_VALUE_KEYS = ("value", "attr_value", "val")
_STACK_LAYER_KEYS = ("layers", "stack_layers",
                     "stackup_layers", "层叠")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted", "thickness_disabled",
                     "board_thickness_disabled",
                     "thickness_removed",
                     "no_thickness", "without_thickness",
                     "thickness_none",
                     "board_thickness_removed",
                     "no_board_thickness",
                     "without_board_thickness",
                     "board_thickness_none",
                     "thickness_unknown",
                     "board_thickness_unknown",
                     "thickness_pending",
                     "board_thickness_pending",
                     "deprecated",
                     "obsolete", "archived", "inactive")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "enabled", "use",
                      "is_board_thickness",
                      "is_thickness", "thickness_present",
                      "board_thickness_present",
                      "has_thickness", "thickness_exists",
                      "has_board_thickness",
                      "board_thickness_exists")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial",
                 "disabled", "hidden", "removed", "deleted",
                 "deprecated", "obsolete", "archived",
                 "inactive", "cancelled", "canceled",
                 "void", "invalid",
                 "board_thickness_removed",
                 "no_board_thickness",
                 "without_board_thickness",
                 "board_thickness_none",
                 "thickness_unknown",
                 "board_thickness_unknown",
                 "thickness_pending",
                 "board_thickness_pending")
_TOP_FALSE_BAD_KEYS = ("has_board_thickness",
                       "board_thickness_exists",
                       "has_thickness",
                       "thickness_exists",
                       "is_board_thickness",
                       "board_thickness_present")

_UNIT_ALIASES = {
    "mm": "mm", "毫米": "mm", "millimeter": "mm",
    "millimeters": "mm", "millimetre": "mm",
    "millimetres": "mm",
    "mil": "mil", "mils": "mil", "密耳": "mil",
    "thou": "mil",
}
# 数值字符串：数字 + 可选单位后缀，整串精确匹配
# （"约1.6mm"/"1.6-2.0mm"/"not 1.6mm" 不放行）
_VALUE_RE = re.compile(
    r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
    r"\s*(mm|毫米|millimeters?|millimetres?|mil|mils|"
    r"密耳|thou)?$")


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


def _unit_of(val):
    compact = _compact(val)
    if not compact:
        return None
    return _UNIT_ALIASES.get(compact)


def _to_mm(number, unit):
    if unit == "mm":
        return number
    if unit == "mil":
        return number * _MIL_MM
    return None


def _plausible(mm, min_mm=_MIN_MM):
    return mm is not None and math.isfinite(mm) \
        and min_mm <= mm <= _MAX_MM


def parse_thickness_mm(val, implied_unit=None,
                       unit_hint=None, min_mm=_MIN_MM):
    """板厚值 -> mm 浮点或 None（未知/荒谬/畸形）。

    数值型只认 int/float（bool/超大整数拒），单位取
    implied_unit（键名自带）或 unit_hint（同记录 unit
    字段），两者冲突拒；字符串须整串「数字+可选单位」，
    后缀与 implied/hint 冲突拒。无任何单位来源不猜。
    """
    hint = _unit_of(unit_hint) if unit_hint is not None \
        else None
    if unit_hint is not None and hint is None:
        return None
    if implied_unit is not None and hint is not None \
            and implied_unit != hint:
        return None
    unit = implied_unit or hint
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        try:
            number = float(val)
        except (OverflowError, ValueError):
            return None
        if not math.isfinite(number) or unit is None:
            return None
        mm = _to_mm(number, unit)
        return mm if _plausible(mm, min_mm) else None
    text = _norm_text(val)
    if text is None:
        return None
    match = _VALUE_RE.match(text.lower())
    if not match:
        return None
    try:
        number = float(match.group(1))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    suffix = _unit_of(match.group(2)) if match.group(2) \
        else None
    if suffix is not None and unit is not None \
            and suffix != unit:
        return None
    mm = _to_mm(number, suffix or unit)
    return mm if _plausible(mm, min_mm) else None


def _agree(a, b):
    return abs(a - b) <= max(_AGREE_ABS,
                             _AGREE_REL * max(a, b))


def _unknown(reasons):
    return {"kind": "board_thickness_candidate",
            "status": "unknown",
            "thickness_mm": None,
            "source_count": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _identity_negated(text):
    """身份文本是否否定式提及板厚/层叠（NotBoardThickness/
    非板厚/BoardThicknessRemoved 等含子串也不能冒充）。"""
    compact = _compact(text)
    if not compact or ("boardthickness" not in compact
                       and "pcbthickness" not in compact
                       and "板厚" not in compact
                       and "stackup" not in compact
                       and "层叠" not in compact):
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
        r"(boardthickness|stackup)(free|off|na)$", compact))


def _is_thickness_identity(text):
    """记录名/类型是否明确自认板厚或层叠。"""
    if _identity_negated(text):
        return False
    compact = _compact(text)
    if not compact:
        return False
    if "板厚" in compact or "层叠" in compact:
        return True
    return "boardthickness" in compact \
        or "pcbthickness" in compact \
        or "stackup" in compact \
        or compact in ("thickness", "boardstack")


def _flags_bad(data, reasons):
    """模板/矛盾标记检查；有问题记原因返回 True。"""
    tmpl_vals, _ = _collect(data, _TEMPLATE_KEYS)
    for val in tmpl_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_template_flag")
            return True
        if parsed:
            reasons.append("template_thickness_present")
            return True
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_thickness_flag")
                return True
            if parsed:
                reasons.append(
                    "contradictory_thickness_fields")
                return True
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_thickness_flag")
                return True
            if not parsed:
                reasons.append(
                    "contradictory_thickness_fields")
                return True
    return False


def _stack_sum_mm(layers, unit_hint, reasons, budget=None):
    """层叠逐层厚度求和 -> mm 或 None。

    每层须是 dict 且带 thickness/厚度（或自带单位键），
    任一层缺失/畸形/矛盾标记整叠灰灯，不挑子集求和。
    """
    if not isinstance(layers, (list, tuple)) or not layers:
        reasons.append("stackup_layers_missing")
        return None
    if len(layers) > _MAX_ENTRIES:
        reasons.append("too_many_stackup_layers")
        return None
    if budget is not None and budget[0] + 2 * len(layers) \
            > _MAX_TOTAL_FIELDS:
        # 每层至少 thickness 一字段+层本身，预判超预算
        # 快速灰灯，不逐层扫描给残缺候选
        budget[0] = _MAX_TOTAL_FIELDS + 1
        reasons.append("too_many_thickness_fields")
        return None
    total = 0.0
    for layer in layers:
        if not isinstance(layer, dict) \
                or len(layer) > _MAX_ENTRY_KEYS:
            reasons.append("malformed_stackup_layer")
            return None
        if budget is not None:
            # 嵌套层叠字段计入总预算，防绕过性能设界
            budget[0] += len(layer) + 1
            if budget[0] > _MAX_TOTAL_FIELDS:
                reasons.append("too_many_thickness_fields")
                return None
        data, key_conflict = _norm_dict(layer)
        layer_texts = []
        for keys in (_NAME_KEYS, _TYPE_KEYS):
            vals, _ = _collect(data, keys)
            layer_texts.extend(vals)
        if any(marker in (_compact(v) or "")
               for v in layer_texts
               for marker in (
                   "removed", "deleted", "template",
                   "placeholder", "disabled", "cancelled",
                   "canceled", "invalid", "deprecated",
                   "obsolete", "archived", "inactive",
                   "删除", "已删", "模板", "占位",
                   "禁用", "取消", "无效", "废弃")):
            # 已删除/模板层参与求和曾冒充成品板厚
            reasons.append("contradictory_thickness_fields")
            return None
        if key_conflict or _flags_bad(data, reasons):
            if not reasons:
                reasons.append(
                    "conflicting_thickness_fields")
            return None
        unit_vals, has_unit = _collect(data, _UNIT_KEYS)
        layer_unit = unit_vals[0] if has_unit else unit_hint
        if has_unit and len({_unit_of(v) for v in unit_vals}) > 1:
            reasons.append("conflicting_thickness_unit")
            return None
        vals = []
        for keys, implied in (
                (_THICKNESS_KEYS_MM, "mm"),
                (_THICKNESS_KEYS_MIL, "mil"),
                (_THICKNESS_KEYS, None),
                (_GENERIC_THICKNESS_KEYS, None)):
            found, has = _collect(data, keys)
            vals.extend((v, implied) for v in found)
        if not vals:
            reasons.append("stackup_layer_thickness_missing")
            return None
        parsed = [parse_thickness_mm(
                      v, implied, layer_unit, min_mm=0.001)
                  for v, implied in vals]
        if any(p is None for p in parsed) \
                or not all(_agree(parsed[0], p)
                           for p in parsed):
            reasons.append("unknown_stackup_layer_thickness")
            return None
        total += parsed[0]
        if total > _MAX_MM:
            reasons.append("implausible_board_thickness")
            return None
    if not _plausible(total):
        reasons.append("implausible_board_thickness")
        return None
    return total


def _entry_values(entry, reasons, budget=None):
    """单条记录 -> mm 值列表（空=非板厚证据）。

    明确板厚来源但数值缺失/未知/冲突时记原因并返回
    None；与板厚无关的记录返回空列表不误报。
    """
    if isinstance(entry, (list, tuple)):
        if len(entry) > _MAX_ATTR_LEN:
            # v0.92：超长 ATTR 数组直接判畸形，不整数组复制
            reasons.append("malformed_thickness_record")
            return None
        entry = list(entry)
        # ATTR 数组真实布局（dot 定版）：下标 7=key、8=value
        if entry and isinstance(entry[0], str) \
                and _compact(entry[0]) == "attr" \
                and len(entry) >= 9:
            key = _norm_key(entry[7]) \
                if isinstance(entry[7], str) else None
            implied = None
            if key in _THICKNESS_KEYS_MM:
                implied = "mm"
            elif key in _THICKNESS_KEYS_MIL:
                implied = "mil"
            elif key not in _THICKNESS_KEYS:
                if key is not None and _identity_negated(key):
                    reasons.append(
                        "contradictory_thickness_fields")
                    return None
                return []
            mm = parse_thickness_mm(entry[8], implied)
            if mm is None:
                reasons.append("unknown_board_thickness")
                return None
            return [mm]
        reasons.append("malformed_thickness_record")
        return None
    if not isinstance(entry, dict):
        reasons.append("malformed_thickness_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        reasons.append("too_many_thickness_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_thickness_fields")
        return None

    explicit = []  # (值, 键名自带单位)
    for keys, implied in ((_THICKNESS_KEYS_MM, "mm"),
                          (_THICKNESS_KEYS_MIL, "mil"),
                          (_THICKNESS_KEYS, None)):
        found, _ = _collect(data, keys)
        explicit.extend((v, implied) for v in found)
    identity_texts = []
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        identity_texts.extend(vals)
    is_record = any(_is_thickness_identity(v)
                    for v in identity_texts)
    stack_vals, has_stack = _collect(data, _STACK_LAYER_KEYS)
    # key/value 属性形态：key 自认板厚才算
    kv_vals = []
    key_vals, has_key = _collect(data, _KEY_KEYS)
    if has_key:
        keys_norm = {_norm_key(v) if isinstance(v, str)
                     else None for v in key_vals}
        matched = keys_norm & (set(_THICKNESS_KEYS)
                               | set(_THICKNESS_KEYS_MM)
                               | set(_THICKNESS_KEYS_MIL))
        if matched:
            if len(keys_norm) > 1:
                reasons.append(
                    "conflicting_thickness_fields")
                return None
            val_vals, has_val = _collect(data, _VALUE_KEYS)
            if not has_val:
                reasons.append("board_thickness_missing")
                return None
            implied = None
            only = next(iter(matched))
            if only in _THICKNESS_KEYS_MM:
                implied = "mm"
            elif only in _THICKNESS_KEYS_MIL:
                implied = "mil"
            kv_vals = [(v, implied) for v in val_vals]
    if any(_identity_negated(v) for v in identity_texts):
        # 否定式板厚记录与有效记录并存曾被静默忽略藏冲突
        reasons.append("contradictory_thickness_fields")
        return None
    if not explicit and not kv_vals and not is_record:
        return []  # 非板厚记录，单层 thickness 不冒充
    if any(_identity_negated(v) for v in identity_texts):
        reasons.append("contradictory_thickness_fields")
        return None
    if is_record and any(
            marker in (_compact(v) or "")
            for v in identity_texts
            for marker in ("silk", "丝印", "soldermask",
                           "阻焊", "surfacefinish",
                           "表面处理")):
        # 身份同时自认丝印/阻焊/表面处理与板厚：不能冒充
        reasons.append("contradictory_thickness_fields")
        return None
    if _flags_bad(data, reasons):
        return None

    unit_vals, has_unit = _collect(data, _UNIT_KEYS)
    unit_hint = unit_vals[0] if has_unit else None
    if has_unit and len({_unit_of(v) for v in unit_vals}) > 1:
        reasons.append("conflicting_thickness_unit")
        return None

    raw = list(explicit) + list(kv_vals)
    generic_vals, has_generic = _collect(
        data, _GENERIC_THICKNESS_KEYS)
    value_vals, has_value = _collect(data, _VALUE_KEYS)
    values = []
    for val, implied in raw:
        mm = parse_thickness_mm(val, implied, unit_hint)
        if mm is None:
            reasons.append("unknown_board_thickness")
            return None
        values.append(mm)
    if has_stack and is_record:
        for layers in stack_vals:
            total = _stack_sum_mm(layers, unit_hint, reasons,
                                  budget)
            if total is None:
                return None
            values.append(total)
    if is_record and not raw and not has_stack:
        # 身份自认板厚/层叠时，通用 thickness/value
        # 才算证据；都没有即缺失灰灯
        extra = list(generic_vals)
        if has_value and not has_key:
            extra.extend(value_vals)
        if not extra:
            reasons.append("board_thickness_missing")
            return None
        for val in extra:
            mm = parse_thickness_mm(val, None, unit_hint)
            if mm is None:
                reasons.append("unknown_board_thickness")
                return None
            values.append(mm)
    elif has_generic or (has_value and not has_key):
        # 已有明确板厚时，通用 thickness / 无 key 归属
        # value 已知异值曾被静默忽略藏冲突（与 v0.82/
        # v0.84 通用字段同纪律）；未知展示值不误报
        side = list(generic_vals)
        if has_value and not has_key:
            side.extend(value_vals)
        known = [parse_thickness_mm(v, None, unit_hint)
                 for v in side]
        known = [k for k in known if k is not None]
        if known and values and not all(
                _agree(values[0], k) for k in known):
            reasons.append("conflicting_board_thickness")
            return None
    if values and not all(_agree(values[0], v)
                           for v in values):
        reasons.append("conflicting_board_thickness")
        return None
    return values


def candidate_from_geometry(data):
    """层叠/属性记录 -> 板厚候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_thickness_source"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_thickness_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_thickness_fields"])

    reasons = []
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append(
                    "contradictory_thickness_fields")
    for key in _TOP_FALSE_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or not parsed:
                reasons.append(
                    "contradictory_thickness_fields")
    complete_vals, has_complete = _collect(
        data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append(
            "thickness_source_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_thickness_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("thickness_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_thickness_records")
        return _unknown(reasons)

    values = []
    source_count = 0
    budget = [0]
    text_budget = 0
    for entry in records:
        if isinstance(entry, (dict, list, tuple)):
            # v0.92：list/tuple 记录同样计入预算（曾只计 dict，
            # 万级×百万元素 ATTR 数组复制约 30 秒仍给候选）
            budget[0] += len(entry)
            if budget[0] > _MAX_TOTAL_FIELDS:
                return _unknown(
                    reasons + ["too_many_thickness_fields"])
            # v0.93：文本字符总量计入预算
            text_budget += _count_text(
                entry, _MAX_TOTAL_TEXT - text_budget)
            if text_budget > _MAX_TOTAL_TEXT:
                return _unknown(
                    reasons + ["too_many_thickness_fields"])
        found = _entry_values(entry, reasons, budget)
        if budget[0] > _MAX_TOTAL_FIELDS:
            return _unknown(
                reasons + ["too_many_thickness_fields"])
        if found is None:
            continue
        if found:
            source_count += 1
            values.extend(found)
    if reasons:
        return _unknown(reasons)
    if not values or source_count == 0:
        return _unknown(["board_thickness_source_missing"])
    if not all(_agree(values[0], v) for v in values):
        return _unknown(["conflicting_board_thickness"])
    ordered = sorted(values)
    median = ordered[len(ordered) // 2] \
        if len(ordered) % 2 else \
        (ordered[len(ordered) // 2 - 1]
         + ordered[len(ordered) // 2]) / 2
    return {"kind": "board_thickness_candidate",
            "status": "candidate",
            "thickness_mm": round(median, 4),
            "source_count": source_count,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> mm 值或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "board_thickness_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    mm = candidate.get("thickness_mm")
    if isinstance(mm, bool) \
            or not isinstance(mm, (int, float)):
        return None
    try:
        mm = float(mm)
    except (OverflowError, ValueError):
        return None
    if not _plausible(mm):
        return None
    count = candidate.get("source_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_ENTRIES:
        return None
    return mm


def _finding(level, detail, advice):
    return {"level": level,
            "rule_id": "BRD-THICKNESS-CANDIDATE",
            "item": "板厚候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared_mm=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 board_thickness_mm
    灰灯；冲突黄灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown（券只按声明判定）。
    """
    mm = _validated_candidate(candidate)
    if mm is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "板厚候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；来源完整性未显式确认、或无明确板厚"
                   "来源/多来源冲突未定版前不给数值，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整层叠/板厚来源，"
            "或声明 board_thickness_mm 后复检")
    if declared_mm is None or (
            isinstance(declared_mm, str)
            and not declared_mm.strip()):
        return _finding(
            "unknown",
            f"板厚候选 {mm:g}mm（层叠/属性旁证，未定版）；"
            "无声明 board_thickness_mm 可比对，候选不喂"
            "券判定，不能据此放行或定罪",
            "在下单页确认板厚后声明 "
            "board_thickness_mm 复检")
    # 声明字段名自带 _mm：裸数值/裸数字串按 mm 认，
    # 带 mil 后缀与字段名冲突灰灯不猜
    declared = parse_thickness_mm(declared_mm, "mm")
    if declared is None:
        return _finding(
            "unknown",
            f"声明 board_thickness_mm 数据非法/荒谬，与"
            f"板厚候选 {mm:g}mm 无法比对，待确认；"
            "候选不喂券判定",
            "把 board_thickness_mm 声明为合理 mm 数值后复检")
    if not _agree(mm, declared):
        return _finding(
            "yellow",
            f"板厚候选 {mm:g}mm 与声明 "
            f"board_thickness_mm={declared:g}mm 不一致；"
            "候选只是层叠/属性旁证（板厚/层叠字段布局"
            "未定版、层叠求和口径未实证），券判定仍只按"
            "声明 board_thickness_mm，不洗白也不定罪",
            "核对 EDA 层叠与下单板厚后再投板")
    return None
