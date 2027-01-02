#!/usr/bin/env python3
"""表面处理候选防御（v0.83，纯标准库）。

从属性/层记录防御性提取表面处理，作为下单表面处理的
**候选旁证**，不是工程文件定版：

- 只有调用方显式声明来源完整（source_complete=True）
  且至少一条记录明确自认是表面处理（属性键
  surface_finish/表面处理、记录名含 surface finish/
  表面处理 等）并给出可识别处理、全部来源归一后一致
  时才给候选；完整性不明、无明确表面处理来源、处理
  未知/否定式/复合写法、多来源冲突、模板/禁用/隐藏
  等矛盾标记一律 status="unknown"，不给出处理、
  不挑子集；
- 沉金/ENIG/化金归一为 enig，OSP/抗氧化归一为 osp；
  有铅喷锡、无铅喷锡与泛称喷锡/HASL 是不同下单选项，
  归一后不合并（hasl_lead != hasl_leadfree != hasl），
  来源不一致即冲突灰灯；镀金/电金与沉金也不合并；
  通用 finish 字段挂在非表面处理记录上不算证据；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（沉金工艺费/OSP·沉金券只认显式声明
  surface_finish）；与声明 surface_finish 冲突时报
  黄灯提示核对，不把候选升格为红灯定版，也不洗白
  声明的付费结论。

表面处理属性键的真实字段布局未逐字段定版（工程文件
里表面处理通常是下单选项、未必落盘），待 dot 真机
样本；合成样本验证不等于真实工程证据。
"""
import re
import unicodedata

_MAX_ENTRIES = 10_000
_MAX_ENTRY_KEYS = 1_000
_MAX_ATTR_LEN = 1_000  # ATTR 数组长度上限（v0.92 补齐）
_MAX_TEXT = 10_000
_MAX_TOTAL_FIELDS = 200_000  # 全部记录字段总预算（性能设界）
_MAX_TOTAL_TEXT = 2_000_000  # 全部记录文本字符总预算（v0.93）

_COMPLETE_KEYS = ("source_complete", "finish_complete",
                  "surface_finish_complete",
                  "records_complete", "geometry_complete")
_RECORDS_KEYS = ("records", "layers", "layer_records",
                 "attributes", "sources", "entries")
# 明确自认表面处理的键（键名归一后比对）
_FINISH_KEYS = ("surface_finish", "surfacefinish",
                "surface_finish_type", "surfacefinishtype",
                "finish_type", "finishtype",
                "表面处理", "表面处理工艺", "表面工艺",
                "焊盘表面处理")
_GENERIC_FINISH_KEYS = ("finish",)
_NAME_KEYS = ("name", "layer_name", "layername", "title",
              "label")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_KEY_KEYS = ("key", "attr_key", "attribute", "property")
_VALUE_KEYS = ("value", "attr_value", "val")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted", "finish_disabled",
                     "surface_finish_disabled",
                     "finish_removed",
                     "surface_finish_removed",
                     "no_surface_finish", "without_finish",
                     "finish_none", "deprecated",
                     "obsolete", "archived", "inactive")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "enabled", "use",
                      "is_surface_finish", "is_finish",
                      "finish_present",
                      "surface_finish_present",
                      "has_surface_finish", "finish_exists",
                      "surface_finish_exists")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial",
                 "disabled", "hidden", "removed", "deleted",
                 "deprecated", "obsolete", "archived",
                 "inactive", "cancelled", "canceled",
                 "void", "invalid")

# 归一别名 -> 规范处理。有铅/无铅/泛称喷锡是不同下单
# 选项，不合并；镀金（电金）与沉金也不合并。
_FINISH_ALIASES = {
    "enig": "enig", "沉金": "enig", "化金": "enig",
    "沉镍金": "enig", "化镍金": "enig",
    "immersiongold": "enig",
    "electrolessnickelimmersiongold": "enig",
    "osp": "osp", "抗氧化": "osp", "抗氧化处理": "osp",
    "hasl": "hasl", "喷锡": "hasl",
    "hotairsolderleveling": "hasl",
    "hotairsolderlevelling": "hasl",
    "有铅喷锡": "hasl_lead", "leadedhasl": "hasl_lead",
    "hasllead": "hasl_lead", "haslpb": "hasl_lead",
    "无铅喷锡": "hasl_leadfree",
    "leadfreehasl": "hasl_leadfree",
    "haslleadfree": "hasl_leadfree",
    "lfhasl": "hasl_leadfree",
    "enepig": "enepig", "化镍钯金": "enepig",
    "沉镍钯金": "enepig",
    "沉银": "immersion_silver", "化银": "immersion_silver",
    "immersionsilver": "immersion_silver",
    "沉锡": "immersion_tin", "化锡": "immersion_tin",
    "immersiontin": "immersion_tin",
    "电金": "hard_gold", "镀金": "hard_gold",
    "hardgold": "hard_gold",
    "electrolyticgold": "hard_gold",
    "裸铜": "bare_copper", "barecopper": "bare_copper",
}
CANONICAL_FINISHES = frozenset(_FINISH_ALIASES.values())
_FINISH_LABELS = {
    "enig": "沉金（ENIG）", "osp": "OSP（抗氧化）",
    "hasl": "喷锡（未注明有铅/无铅）",
    "hasl_lead": "有铅喷锡",
    "hasl_leadfree": "无铅喷锡",
    "enepig": "化镍钯金（ENEPIG）",
    "immersion_silver": "沉银",
    "immersion_tin": "沉锡",
    "hard_gold": "镀金（电金）",
    "bare_copper": "裸铜",
}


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


def normalize_finish(val):
    """表面处理别名 -> 规范处理或 None（未知/否定/复合/
    畸形）。只认别名表精确命中：not ENIG / 非沉金 /
    沉金或OSP 等含处理子串也不能放行；无铅喷锡是
    别名表精确项，不被「无」字误伤。"""
    compact = _compact(val)
    if not compact:
        return None
    return _FINISH_ALIASES.get(compact)


# Explicit order declarations are deliberately stricter than extracted
# candidate-layer names. Preserve the old exact useful labels, but normal
# spacing/hyphenation is allowed only in specifically listed aliases.
_DECLARED_FINISH_ALIASES = {
    "osp": "osp", "抗氧化": "osp", "抗氧化处理": "osp",
    "enig": "enig", "沉金": "enig", "化金": "enig", "沉镍金": "enig",
    "electroless nickel immersion gold": "enig",
    "electrolessnickelimmersiongold": "enig",
    "hasl": "hasl", "喷锡": "hasl",
    "hot air solder leveling": "hasl", "hot air solder levelling": "hasl",
    "hotairsolderleveling": "hasl", "hotairsolderlevelling": "hasl",
    "有铅喷锡": "hasl_lead", "leaded hasl": "hasl_lead",
    "leadedhasl": "hasl_lead", "hasl lead": "hasl_lead",
    "hasl-lead": "hasl_lead", "hasllead": "hasl_lead",
    "hasl pb": "hasl_lead", "hasl-pb": "hasl_lead", "haslpb": "hasl_lead",
    "无铅喷锡": "hasl_leadfree", "lead-free hasl": "hasl_leadfree",
    "lead free hasl": "hasl_leadfree", "leadfree hasl": "hasl_leadfree",
    "leadfreehasl": "hasl_leadfree", "hasl leadfree": "hasl_leadfree",
    "hasl lead-free": "hasl_leadfree", "hasl-leadfree": "hasl_leadfree",
    "haslleadfree": "hasl_leadfree", "lfhasl": "hasl_leadfree",
    "enepig": "enepig", "化镍钯金": "enepig", "沉镍钯金": "enepig",
    "沉银": "immersion_silver", "化银": "immersion_silver",
    "immersion silver": "immersion_silver", "immersionsilver": "immersion_silver",
    "沉锡": "immersion_tin", "化锡": "immersion_tin",
    "immersion tin": "immersion_tin", "immersiontin": "immersion_tin",
    "电金": "hard_gold", "镀金": "hard_gold",
    "hard gold": "hard_gold", "hardgold": "hard_gold",
    "electrolytic gold": "hard_gold", "electrolyticgold": "hard_gold",
    "裸铜": "bare_copper", "bare copper": "bare_copper", "barecopper": "bare_copper",
}


def normalize_declared_finish(val):
    """Explicit order finish only; precise normalized alias matching.

    No arbitrary punctuation/letter joining, ambiguous nickel/gold shorthand,
    bare immersion gold, source geometry or candidate records can promote
    a declared value. NFKC, case, trimmed/collapsed ordinary spaces only.
    """
    txt = _norm_text(val)
    if txt is None:
        return None
    return _DECLARED_FINISH_ALIASES.get(re.sub(r"[ ]+", " ", txt.lower()))


def aggregate_fee_scope(rows):
    """One shared PCB-ENIG-FEE ID is not proof of one finish.

    Aggregate explicit finish scopes across all rows, old/malformed scope as
    lack of evidence. A mixture is conflict even when a known scope comes
    first; same-scope repetitions are allowed. No geometry inference.
    """
    scopes = []
    for row in rows or []:
        if not isinstance(row, dict) or row.get("rule_id") != "PCB-ENIG-FEE":
            continue
        value = row.get("surface_finish_scope")
        scopes.append(value if value in ("enig", "hasl", "enepig") else None)
    if not scopes:
        return None, False
    if any(value != scopes[0] for value in scopes[1:]):
        return None, True
    return scopes[0], False


def _unknown(reasons):
    return {"kind": "surface_finish_candidate",
            "status": "unknown",
            "finish": None,
            "source_count": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _identity_negated(text):
    """身份文本是否否定式提及表面处理（NotSurfaceFinish/
    非表面处理/SurfaceFinishRemoved 等含子串也不能冒充）。"""
    compact = _compact(text)
    if not compact or ("surfacefinish" not in compact
                       and "表面处理" not in compact
                       and "表面工艺" not in compact):
        return False
    # 无铅是处理选项不是否定，先剔除再查「无」
    zh = compact.replace("无铅", "")
    if any(m in zh for m in ("removed", "deleted", "none",
                             "absent", "disabled",
                             "cancelled", "canceled",
                             "invalid", "deprecated",
                             "删除", "已删", "非", "没有",
                             "不存在", "取消", "未做",
                             "未定", "无")):
        return True
    if compact.startswith(("not", "non", "no", "never",
                           "without", "anti", "former")):
        return True
    # SurfaceFinishFree/Off/NA 等后缀否定（v0.84 探针）
    return bool(re.search(
        r"surfacefinish(free|off|na)$", compact))


def _is_finish_identity(text):
    """记录名/类型是否明确自认表面处理。"""
    if _identity_negated(text):
        return False
    compact = _compact(text)
    if not compact:
        return False
    if "表面处理" in compact or "表面工艺" in compact:
        return True
    return "surfacefinish" in compact or compact in (
        "finish", "finishlayer", "surfacefinishlayer")


def _entry_finishes(entry, reasons):
    """单条记录 -> 规范处理集合（空集=非表面处理证据）。

    明确表面处理来源但处理缺失/未知/冲突时记原因并
    返回 None；与表面处理无关的记录返回空集不误报。
    """
    if isinstance(entry, (list, tuple)):
        if len(entry) > _MAX_ATTR_LEN:
            # v0.92：超长 ATTR 数组直接判畸形，不整数组复制
            reasons.append("malformed_finish_record")
            return None
        entry = list(entry)
        # ATTR 数组真实布局（dot 定版）：下标 7=key、8=value
        if entry and isinstance(entry[0], str) \
                and _compact(entry[0]) == "attr" \
                and len(entry) >= 9:
            key = _norm_key(entry[7]) \
                if isinstance(entry[7], str) else None
            if key in _FINISH_KEYS:
                finish = normalize_finish(entry[8])
                if finish is None:
                    reasons.append("unknown_surface_finish")
                    return None
                return {finish}
            return set()
        reasons.append("malformed_finish_record")
        return None
    if not isinstance(entry, dict):
        reasons.append("malformed_finish_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        reasons.append("too_many_finish_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_finish_fields")
        return None

    finish_vals, has_finish_key = _collect(data, _FINISH_KEYS)
    identity_texts = []
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        identity_texts.extend(vals)
    is_finish_record = any(_is_finish_identity(v)
                           for v in identity_texts)
    # key/value 属性形态：key 自认表面处理才算
    kv_vals = []
    key_vals, has_key = _collect(data, _KEY_KEYS)
    if has_key:
        keys_norm = {_norm_key(v) if isinstance(v, str)
                     else None for v in key_vals}
        if keys_norm & set(_FINISH_KEYS):
            if len(keys_norm) > 1:
                # key 别名互相矛盾曾静默取一侧（v0.82 同类）
                reasons.append("conflicting_finish_fields")
                return None
            val_vals, has_val = _collect(data, _VALUE_KEYS)
            if not has_val:
                reasons.append("surface_finish_missing")
                return None
            kv_vals = val_vals
            has_finish_key = True
    if not has_finish_key and not is_finish_record:
        return set()  # 非表面处理记录，通用 finish 不冒充
    if any(_identity_negated(v) for v in identity_texts):
        reasons.append("contradictory_finish_fields")
        return None
    if is_finish_record and any(
            marker in (_compact(v) or "")
            for v in identity_texts
            for marker in ("silk", "丝印", "soldermask",
                           "阻焊")):
        # 身份同时自认丝印/阻焊与表面处理（带明确
        # surface_finish 键也不例外，v0.84 探针）：
        # 丝印/阻焊记录不能冒充表面处理
        reasons.append("contradictory_finish_fields")
        return None

    # 自认表面处理：矛盾标记/模板/禁用一律灰灯
    tmpl_vals, _ = _collect(data, _TEMPLATE_KEYS)
    for val in tmpl_vals:
        parsed = _parse_bool(val)
        if parsed is None:
            reasons.append("malformed_template_flag")
            return None
        if parsed:
            reasons.append("template_finish_present")
            return None
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_finish_flag")
                return None
            if parsed:
                reasons.append("contradictory_finish_fields")
                return None
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_finish_flag")
                return None
            if not parsed:
                reasons.append("contradictory_finish_fields")
                return None

    raw_vals = list(finish_vals) + list(kv_vals)
    generic_vals, has_generic = _collect(
        data, _GENERIC_FINISH_KEYS)
    value_vals, has_value = _collect(data, _VALUE_KEYS)
    if is_finish_record and not has_finish_key:
        # 身份自认表面处理时，通用 finish/value 才算证据
        extra = list(generic_vals)
        if has_value and not has_key:
            extra.extend(value_vals)
        if not extra:
            reasons.append("surface_finish_missing")
            return None
        raw_vals.extend(extra)
    elif has_generic or (has_value and not has_key):
        # 已有明确处理时，通用 finish / 无 key 归属的
        # value 已知异值曾被静默忽略藏冲突（v0.82
        # 通用色同类，value 为 v0.84 探针）；未知
        # 展示值不作证据不误报。value 带 key 归属
        # （如 key=color）时不算表面处理证据
        side_vals = list(generic_vals)
        if has_value and not has_key:
            side_vals.extend(value_vals)
        known = {normalize_finish(v) for v in side_vals}
        known.discard(None)
        explicit = {normalize_finish(v) for v in raw_vals}
        explicit.discard(None)
        if known and explicit and known != explicit:
            reasons.append("conflicting_surface_finish")
            return None
    finishes = set()
    for val in raw_vals:
        finish = normalize_finish(val)
        if finish is None:
            reasons.append("unknown_surface_finish")
            return None
        finishes.add(finish)
    if len(finishes) > 1:
        reasons.append("conflicting_surface_finish")
        return None
    return finishes


def candidate_from_geometry(data):
    """属性/层记录 -> 表面处理候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_finish_source"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_finish_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_finish_fields"])

    reasons = []
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append("contradictory_finish_fields")
    complete_vals, has_complete = _collect(data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append("finish_source_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_finish_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("finish_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_finish_records")
        return _unknown(reasons)

    finishes = set()
    source_count = 0
    total_fields = 0
    total_text = 0
    for entry in records:
        if isinstance(entry, (dict, list, tuple)):
            # v0.92：list/tuple 记录同样计入总预算（曾只计
            # dict，万级×百万元素 ATTR 数组复制 30 秒）
            total_fields += len(entry)
            if total_fields > _MAX_TOTAL_FIELDS:
                return _unknown(
                    reasons + ["too_many_finish_fields"])
            # v0.93：文本字符总量计入预算
            total_text += _count_text(
                entry, _MAX_TOTAL_TEXT - total_text)
            if total_text > _MAX_TOTAL_TEXT:
                return _unknown(
                    reasons + ["too_many_finish_fields"])
        found = _entry_finishes(entry, reasons)
        if found is None:
            continue
        if found:
            source_count += 1
            finishes |= found
    if reasons:
        return _unknown(reasons)
    if not finishes or source_count == 0:
        return _unknown(["surface_finish_source_missing"])
    if len(finishes) > 1:
        return _unknown(["conflicting_surface_finish"])
    return {"kind": "surface_finish_candidate",
            "status": "candidate",
            "finish": finishes.pop(),
            "source_count": source_count,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> 规范处理或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "surface_finish_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    finish = candidate.get("finish")
    if not isinstance(finish, str) \
            or finish not in CANONICAL_FINISHES:
        return None
    count = candidate.get("source_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_ENTRIES:
        return None
    return finish


def _finding(level, detail, advice):
    return {"level": level, "rule_id": "BRD-FINISH-CANDIDATE",
            "item": "表面处理候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared_finish=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 surface_finish 灰灯；
    冲突黄灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown（沉金费/券只按声明判定）。
    """
    finish = _validated_candidate(candidate)
    if finish is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "表面处理候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；来源完整性未显式确认、或无明确表面"
                   "处理来源/多来源冲突未定版前不给处理，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整表面处理来源，"
            "或声明 surface_finish 后复检")
    label = _FINISH_LABELS[finish]
    if declared_finish is None or (
            isinstance(declared_finish, str)
            and not declared_finish.strip()):
        return _finding(
            "unknown",
            f"表面处理候选 {label}（属性/层记录旁证，未定版）；"
            "无声明 surface_finish 可比对，候选不喂券判定，"
            "不能据此放行或定罪",
            "在下单页确认表面处理后声明 surface_finish 复检")
    declared = normalize_finish(declared_finish)
    if declared is None:
        return _finding(
            "unknown",
            f"声明 surface_finish 数据非法/未知，与表面处理"
            f"候选 {label} 无法比对，待确认；候选不喂券判定",
            "把 surface_finish 声明为已知处理后复检")
    if declared != finish:
        return _finding(
            "yellow",
            f"表面处理候选 {label} 与声明 surface_finish="
            f"{_FINISH_LABELS[declared]} 不一致；候选只是"
            "属性/层记录旁证（处理字段布局未定版、有铅/"
            "无铅/泛称喷锡是不同下单选项），券判定仍只按"
            "声明 surface_finish，不洗白也不定罪",
            "核对 EDA 属性与下单表面处理后再投板")
    return None
