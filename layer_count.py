#!/usr/bin/env python3
"""铜层计数几何候选（v0.79，纯标准库；v0.80 对抗硬化）。

从 LAYER / LAYER_PHYS 记录防御性计算铜层数，作为层数的
**候选旁证**，不是物理叠层定版：

- 只有调用方显式声明层叠完整（stack_complete=True）且
  每层启用状态明确时才给数；完整性/状态不明一律
  status="unknown"，不给出层数；
- 每个计入的铜层代码必须同时有 LAYER 启用确认与
  LAYER_PHYS 正厚度记录（零厚度是占位、不是物理层）；
  模板层、禁用层、零厚度占位、状态未确认、双来源
  冲突、代码缺口/荒谬一律 unknown，不挑子集计数
  （模板预定义内层与真实内层在字段未定版前分不清，
  宁可灰灯也不把逻辑层数冒充物理层数）；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（黑板/沉金/券层数只认显式声明 layers）；
  与声明 layers 冲突时报黄灯提示核对，不取较小者
  冒充声明值，也不把候选升格为红灯定版。

LAYER_PHYS 厚度原始值单位/材料字段语义未逐字段定版
（dot 证据：零厚度占位、material 非判据），待 dot
真机样本；合成样本验证不等于真实工程证据。
"""
import math
import re
import unicodedata

COPPER_CODES = {1, 2} | set(range(15, 47))
# 已知非铜层代码（丝印/板框/多层等）：出现不计铜层，
# 也不单独判 unknown；未知代码形态畸形才灰灯。
_NON_COPPER_CODES = {3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}
_MAX_ENTRIES = 10_000
_MAX_ENTRY_KEYS = 1_000
_MAX_TEXT = 10_000
_MAX_COUNT = 34  # 1/2 + 内层 15..46 的代码空间上限

_COMPLETE_KEYS = ("stack_complete", "layer_stack_complete",
                  "geometry_complete", "stackup_complete")
_RECORDS_KEYS = ("layers", "layer_records", "stack", "stackup",
                 "records")
_CODE_KEYS = ("code", "layer_id", "layerid", "layer_code",
              "layer", "id")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_ENABLED_KEYS = ("enabled", "use", "used", "is_enabled")
_STATUS_KEYS = ("status", "state")
_THICKNESS_KEYS = ("thickness", "thickness_mm", "copper_thickness")
_MATERIAL_KEYS = ("material", "material_name")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
# v0.80：与启用/铜层语义矛盾的键曾被静默忽略照常给
# 候选（disabled=True / visible=False / is_copper=False
# 等）。真值方向矛盾或形态畸形一律 unknown。
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "is_copper")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial")

_LAYER_NAMES = {
    "toplayer": 1, "top": 1, "topcopper": 1,
    "bottomlayer": 2, "bottom": 2, "bottomcopper": 2,
}
_INNER_NAME_RE = re.compile(
    r"^(?:inner|mid|middle|internal)(?:layer)?(\d{1,2})$")
_INT_TEXT_RE = re.compile(r"^[+-]?\d{1,6}$")


def _norm_text(val):
    if not isinstance(val, str) or len(val) > _MAX_TEXT:
        return None
    text = unicodedata.normalize("NFKC", val)
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    return text.strip()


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
    """多别名收集：返回 (values, present)。"""
    values = [data[k] for k in keys if k in data]
    return values, bool(values)


def _unknown(reasons):
    return {"kind": "layer_count_candidate",
            "status": "unknown",
            "copper_layer_count": None,
            "copper_layer_codes": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _expected_codes(count):
    if count == 1:
        return {1}
    if count == 2:
        return {1, 2}
    return {1, 2} | set(range(15, 15 + count - 2))


def _parse_code(val):
    """层代码：int / 数字串 / 层名 -> int 或 None（畸形）。"""
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if abs(val) < 10 ** 6 else None
    if isinstance(val, float):
        if math.isfinite(val) and val.is_integer() \
                and abs(val) < 10 ** 6:
            return int(val)
        return None
    text = _norm_text(val)
    if text is None or not text:
        return None
    if _INT_TEXT_RE.match(text):
        return int(text)
    key = text.lower().replace(" ", "").replace("_", "") \
        .replace("-", "")
    if key in _LAYER_NAMES:
        return _LAYER_NAMES[key]
    m = _INNER_NAME_RE.match(key)
    if m:
        n = int(m.group(1))
        # Inner1=15（dot 定版）；Inner0 不是内层，曾映射
        # 到 14 被当已知非铜层静默忽略（v0.80）
        return 14 + n if n >= 1 else None
    return None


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


def _entry_from_array(entry):
    """数组记录 -> 归一 dict 或 None。

    ["LAYER",1,"TOP","Top Layer",3,...] 状态 3=启用确认、
    0=禁用、其它未确认（v0.51 dot 定版）；
    ["LAYER_PHYS",15,"",0,0,0,0] 其后数值全零=零厚度
    占位，非零数值含义未定版——数组形态 LAYER_PHYS
    一律厚度未确认，不计物理层。
    """
    if not entry or not isinstance(entry[0], str):
        return None
    rtype = _norm_text(entry[0]).upper()
    if rtype == "LAYER" and len(entry) >= 5:
        status_raw = entry[4]
        if isinstance(status_raw, bool) \
                or not isinstance(status_raw, (int, float)) \
                or (isinstance(status_raw, float)
                    and not math.isfinite(status_raw)):
            status = "unconfirmed"
        elif status_raw == 3:
            status = "enabled"
        elif status_raw == 0:
            status = "disabled"
        else:
            status = "unconfirmed"
        return {"type": "LAYER", "code": entry[1],
                "_status": status}
    if rtype == "LAYER_PHYS" and len(entry) >= 2:
        return {"type": "LAYER_PHYS", "code": entry[1],
                "_thickness_unconfirmed": True}
    return None


def _parse_entry(entry, reasons):
    """单条记录 -> (rtype, code, info) 或 None（已记原因）。

    info: {status: enabled|disabled|unconfirmed,
           thickness: float|None, template: bool}
    非铜层已知代码返回 ("non_copper", code, info)。
    """
    if isinstance(entry, (list, tuple)):
        entry = _entry_from_array(list(entry))
        if entry is None:
            reasons.append("malformed_layer_record")
            return None
    if not isinstance(entry, dict):
        reasons.append("malformed_layer_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        # v0.80：单条记录塞几十万键曾照常解析给候选，
        # 设界灰灯不逐键扫描
        reasons.append("too_many_layer_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_layer_fields")
        return None

    type_vals, _ = _collect(data, _TYPE_KEYS)
    rtypes = set()
    for val in type_vals:
        text = _norm_text(val)
        if text is None:
            rtypes.add(None)
        else:
            rtypes.add(text.upper().replace("-", "_")
                       .replace(" ", "_"))
    if len(rtypes) > 1 or None in rtypes:
        reasons.append("conflicting_layer_fields")
        return None
    rtype = rtypes.pop() if rtypes else None
    if rtype is not None and rtype not in ("LAYER", "LAYER_PHYS"):
        reasons.append("unknown_layer_record_type")
        return None

    code_vals, has_code = _collect(data, _CODE_KEYS)
    codes = {_parse_code(v) for v in code_vals}
    if not has_code or None in codes or len(codes) > 1:
        reasons.append("malformed_layer_code")
        return None
    code = codes.pop()
    if code in _NON_COPPER_CODES:
        return ("non_copper", code, {})
    if code not in COPPER_CODES:
        reasons.append("unknown_layer_code")
        return None
    if rtype is None:
        # 无记录类型分不清逻辑/物理层，不猜
        reasons.append("layer_record_type_missing")
        return None

    template = False
    tmpl_vals, _ = _collect(data, _TEMPLATE_KEYS)
    for val in tmpl_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_template_flag")
            return None
        template = template or parsed

    # v0.80：矛盾语义键不静默忽略
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_layer_flag")
                return None
            if parsed:
                reasons.append("contradictory_layer_fields")
                return None
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_layer_flag")
                return None
            if not parsed:
                reasons.append("contradictory_layer_fields")
                return None
    if data.get("copper") is False:
        reasons.append("contradictory_layer_fields")
        return None

    # 启用状态：enabled 别名与 status 别名须一致
    states = set()
    enabled_vals, _ = _collect(data, _ENABLED_KEYS)
    for val in enabled_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_enabled_flag")
            return None
        states.add("enabled" if parsed else "disabled")
    status_vals, _ = _collect(data, _STATUS_KEYS)
    for val in status_vals:
        if isinstance(val, bool):
            states.add("enabled" if val else "disabled")
        elif isinstance(val, (int, float)) \
                and not (isinstance(val, float)
                         and not math.isfinite(val)):
            states.add("enabled" if val == 3 else
                       "disabled" if val == 0 else "unconfirmed")
        else:
            text = _norm_text(val)
            low = text.lower() if text is not None else ""
            if low in ("enabled", "enable", "on", "true"):
                states.add("enabled")
            elif low in ("disabled", "disable", "off", "false"):
                states.add("disabled")
            else:
                states.add("unconfirmed")
    if "_status" in data:
        states.add(data["_status"])
    if len(states) > 1:
        reasons.append("conflicting_enabled_status")
        return None
    status = states.pop() if states else None

    thickness = None
    thick_vals, has_thick = _collect(data, _THICKNESS_KEYS)
    if has_thick:
        parsed_vals = set()
        for val in thick_vals:
            # v0.80：超大整数曾在 isfinite 处 OverflowError
            # 只剩 candidate_module_error；荒谬厚度（1e14 /
            # 亚微米下溢 1e-320）曾照常给候选。单位未定版
            # （mm/mil/um/oz 都可能），只设宽界不猜单位。
            if isinstance(val, bool) \
                    or not isinstance(val, (int, float)) \
                    or (isinstance(val, float)
                        and not math.isfinite(val)) \
                    or abs(val) >= 10 ** 4 \
                    or (val != 0 and abs(val) < 10 ** -6):
                reasons.append("malformed_thickness")
                return None
            parsed_vals.add(float(val))
        if len(parsed_vals) > 1:
            reasons.append("conflicting_thickness")
            return None
        thickness = parsed_vals.pop()

    material_vals, _ = _collect(data, _MATERIAL_KEYS)
    for val in material_vals:
        text = _norm_text(val)
        if text is None:
            reasons.append("malformed_material")
            return None
        low = text.lower().replace("-", "").replace(" ", "")
        if not low:
            continue
        if any(k in low for k in ("fr4", "prepreg", "dielectric",
                                  "soldermask", "silkscreen")):
            reasons.append("non_copper_material_on_copper_layer")
            return None
        # v0.80：否定式材料曾因含 copper/铜 子串被放行
        # （not copper / copper-free / 无铜 照常给候选）
        compact = low.replace("-", "").replace("_", "")
        if any(k in compact for k in (
                "notcopper", "nocopper", "noncopper",
                "copperfree", "copperless", "copperremoved",
                "removed", "无铜", "非铜", "去铜")) \
                or "?" in low or "？" in low:
            reasons.append("non_copper_material_on_copper_layer")
            return None
        if not any(k in low for k in ("copper", "铜", "oz")):
            reasons.append("unverified_material")
            return None

    return (rtype, code, {
        "status": status, "thickness": thickness,
        "template": template,
        "thickness_unconfirmed":
            bool(data.get("_thickness_unconfirmed"))})


def candidate_from_geometry(data):
    """层叠记录 -> 铜层数候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_layer_stack"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_layer_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_layer_fields"])

    reasons = []
    # v0.80：顶层 template/incomplete/partial=True 曾被
    # 静默忽略照常给候选
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append("contradictory_layer_fields")
    complete_vals, has_complete = _collect(data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append("stack_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_layer_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("layer_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_layer_records")
        return _unknown(reasons)

    logical, physical = {}, {}
    for entry in records:
        parsed = _parse_entry(entry, reasons)
        if parsed is None:
            continue
        rtype, code, info = parsed
        if rtype == "non_copper":
            continue
        if info["template"]:
            reasons.append("template_layer_present")
            continue
        if info["status"] == "disabled":
            reasons.append("disabled_layer_present")
            continue
        if info["status"] == "unconfirmed":
            reasons.append("layer_status_unconfirmed")
            continue
        bucket = logical if rtype == "LAYER" else physical
        if code in bucket and bucket[code] != info:
            reasons.append("conflicting_layer_records")
            continue
        bucket[code] = info

    if reasons:
        return _unknown(reasons)
    if not logical or not physical:
        return _unknown(["layer_stack_incomplete"])
    if set(logical) != set(physical):
        return _unknown(["logical_physical_layer_mismatch"])
    for code, info in logical.items():
        if info["status"] != "enabled":
            return _unknown(["layer_status_unconfirmed"])
        if info["thickness"] is not None \
                and info["thickness"] <= 0:
            # 逻辑层自带零/负厚度与物理层矛盾（v0.80：
            # 曾只查物理层，逻辑层 thickness=0 照常候选）
            return _unknown(["malformed_thickness"])
    for code, info in physical.items():
        if info["thickness_unconfirmed"] \
                or info["thickness"] is None:
            return _unknown(["layer_thickness_unconfirmed"])
        if info["thickness"] == 0:
            return _unknown(["zero_thickness_placeholder"])
        if info["thickness"] < 0:
            return _unknown(["malformed_thickness"])
    codes = sorted(logical)
    count = len(codes)
    if count > _MAX_COUNT or set(codes) != _expected_codes(count):
        return _unknown(["copper_layer_code_gap"])
    return {"kind": "layer_count_candidate",
            "status": "candidate",
            "copper_layer_count": count,
            "copper_layer_codes": codes,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> count 或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "layer_count_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    count = candidate.get("copper_layer_count")
    codes = candidate.get("copper_layer_codes")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_COUNT:
        return None
    if not isinstance(codes, (list, tuple)) \
            or len(codes) != count \
            or any(isinstance(c, bool) or not isinstance(c, int)
                   for c in codes) \
            or set(codes) != _expected_codes(count):
        return None
    return count


def _declared_layers(val):
    """声明 layers -> int 或 None（畸形）。"""
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        parsed = val
    elif isinstance(val, float) and math.isfinite(val) \
            and val.is_integer():
        parsed = int(val)
    else:
        text = _norm_text(val)
        if text is None or not _INT_TEXT_RE.match(text):
            return None
        parsed = int(text)
    return parsed if 1 <= parsed <= _MAX_COUNT else None


def _finding(level, detail, advice):
    return {"level": level, "rule_id": "BRD-LAYER-CANDIDATE",
            "item": "铜层计数几何候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared_layers=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 layers 灰灯；冲突黄灯。
    候选永不产生红灯、不喂券判定，coupon_impact 恒
    unknown（券层数只按声明 layers 判定）。"""
    count = _validated_candidate(candidate)
    if count is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "铜层计数几何候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；层叠完整性/启用状态未显式确认、或含"
                   "模板/禁用/零厚度占位层未定版前不计数，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整层叠与启用状态，"
            "或声明 layers 后复检")
    if declared_layers is None:
        return _finding(
            "unknown",
            f"铜层数候选 {count} 层（层叠旁证，未定版）；"
            "无声明 layers 可比对，候选不喂券判定，"
            "不能据此放行或定罪",
            "在 EDA 里确认层数后声明 layers 复检")
    declared = _declared_layers(declared_layers)
    if declared is None:
        return _finding(
            "unknown",
            f"声明 layers 数据非法，与铜层数候选 {count} 层"
            "无法比对，待确认；候选不喂券判定",
            "把 layers 声明为合法整数后复检")
    if declared != count:
        return _finding(
            "yellow",
            f"铜层数候选 {count} 层与声明 layers={declared} "
            "不一致；候选只是层叠旁证（模板层/物理叠层"
            "字段布局未定版都可能让计数不等于下单层数），"
            "不取较小者冒充声明值，券判定仍只按声明 layers",
            "核对 EDA 层叠与下单层数后再投板")
    return None
