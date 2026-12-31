#!/usr/bin/env python3
"""拼板候选防御（v0.89，纯标准库）。

从属性/订单记录防御性提取拼板状态（是否拼板、行列、
款数），作为声明 panelization 的**候选旁证**，不是
工程文件定版：

- 只有调用方显式声明来源完整（source_complete=True）
  且至少一条记录明确自认拼板（属性键
  panelization/is_panel/拼板/是否拼板、panel_rows/
  拼板行数、款数、记录名含 panelization/拼板）并给
  出可识别状态、全部来源一致时才给候选；完整性不明、
  无明确拼板来源（通用 rows/cols/designs 不冒充）、
  状态未知/否定式/荒谬、多来源冲突、模板/禁用/隐藏
  等矛盾标记一律 status="unknown"，不给状态、不挑
  子集；
- 行列/款数只认合理正整数（2 / "2行" / "2x3" /
  "3款" 全角归一），0/负数/小数/区间/约数/超大
  整数一律灰灯，不猜；单维为 1、另一维未知时是否
  拼板仍不明，恒灰灯不冒充单板；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（捷配不支持拼版等券判定只认显式声明
  panelization）；与声明冲突时报黄灯提示核对，不把
  候选升格为红灯定罪，也不洗白声明结论。

拼板属性键的真实字段布局未逐字段定版（拼板通常是
下单选项、未必落盘），待 dot 真机样本；合成样本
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
# 行列/款数合理界（只挡荒谬值，不冒充券/工艺限量）：
# 拼板行列个位数到数十、款数个位数；界外灰灯。
_MIN_DIM = 1
_MAX_DIM = 1_000
_MAX_CELLS = 100_000

_COMPLETE_KEYS = ("source_complete", "panelization_complete",
                  "panel_complete", "records_complete",
                  "geometry_complete")
_RECORDS_KEYS = ("records", "order_records", "attributes",
                 "sources", "entries", "order")
# 明确自认拼板状态的键（键名归一后比对）
_PANEL_KEYS = ("panelization", "panelisation", "panel",
               "is_panel", "ispanel", "panelized",
               "panelised", "is_panelized",
               "拼板", "拼版", "是否拼板", "是否拼版",
               "拼板状态", "拼版状态")
_ROW_KEYS = ("panel_rows", "panel_row_count",
             "panelization_rows", "拼板行数", "拼版行数")
_COL_KEYS = ("panel_cols", "panel_columns",
             "panel_col_count", "panel_column_count",
             "panelization_cols", "拼板列数", "拼版列数")
_DESIGN_KEYS = ("panel_designs", "panel_design_count",
                "panelization_designs", "拼板款数",
                "拼版款数", "款数", "板款数")
_SEP_KEYS = ("panel_separation", "separation",
             "分板方式", "拼板分板方式")
# 通用行列/款数键：只在记录身份自认拼板/订单时才算
# 证据，已有明确证据时已知异值记冲突（不藏冲突）
_GENERIC_ROW_KEYS = ("rows", "row_count", "行数")
_GENERIC_COL_KEYS = ("cols", "columns", "col_count",
                     "column_count", "列数")
_GENERIC_DESIGN_KEYS = ("designs", "design_count",
                        "variants", "variant_count")
_NAME_KEYS = ("name", "title", "label")
_TYPE_KEYS = ("type", "kind", "record_type", "recordtype")
_KEY_KEYS = ("key", "attr_key", "attribute", "property")
_VALUE_KEYS = ("value", "attr_value", "val")
_TEMPLATE_KEYS = ("template", "is_template", "placeholder",
                  "is_placeholder")
_TRUE_IS_BAD_KEYS = ("disabled", "hidden", "removed",
                     "deleted", "panel_disabled",
                     "panelization_disabled",
                     "panel_removed", "no_panel_info",
                     "panel_unknown",
                     "panelization_unknown",
                     "panel_pending",
                     "panelization_pending",
                     "deprecated", "obsolete", "archived",
                     "inactive")
_FALSE_IS_BAD_KEYS = ("visible", "present", "exists",
                      "active", "use",
                      "is_panelization", "panel_present",
                      "panelization_present",
                      "has_panel_info", "panel_exists",
                      "panelization_exists")
_TOP_BAD_KEYS = ("template", "is_template", "placeholder",
                 "is_placeholder", "incomplete", "partial",
                 "disabled", "hidden", "removed", "deleted",
                 "deprecated", "obsolete", "archived",
                 "inactive", "cancelled", "canceled",
                 "void", "invalid",
                 "panel_unknown", "panelization_unknown",
                 "panel_pending", "panelization_pending")
_TOP_FALSE_BAD_KEYS = ("has_panel_info", "panel_exists",
                       "panelization_exists",
                       "is_panelization",
                       "panelization_present")

# 分板方式识别（只认明确分板手段作拼板旁证；none/无
# 不冒充单板证据）
_SEPARATIONS = {
    "vcut": "vcut", "v-cut": "vcut", "v_cut": "vcut",
    "v割": "vcut", "mouse_bites": "mouse_bites",
    "mouse-bites": "mouse_bites",
    "stamp_holes": "mouse_bites", "stamp": "mouse_bites",
    "邮票孔": "mouse_bites", "tab": "tab", "tabs": "tab",
    "bridge": "tab", "桥连": "tab", "连接桥": "tab",
}
_DIM_RE = re.compile(r"^([+-]?\d+)\s*(行|列|款|rows?|cols?|"
                     r"columns?|designs?)?$")
_GRID_RE = re.compile(
    r"^([+-]?\d+)\s*(?:x|×|\*|行)\s*([+-]?\d+)\s*列?$")
_PANEL_WORDS = ("拼板", "拼版", "panelized", "panelised",
                "panelization", "panelisation")
_SINGLE_WORDS = ("单板", "不拼板", "不拼版", "未拼板",
                 "未拼版", "single", "none", "no",
                 "notpanelized", "notpanelised")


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


def _count_fields(obj, limit):
    """容器字段数（含嵌套 dict/list/tuple），数到超过 limit 即停。

    v0.90：record 的嵌套值（如 panelization: {上千键}）曾
    不计入总预算，万级记录绕过 _MAX_TOTAL_FIELDS 逐键扫描
    十余秒；此处把嵌套字段一并计数防绕过。迭代实现，
    计数上限即遍历上限，不递归不爆栈。
    """
    count = 0
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            count += len(cur)
            if count > limit:
                return count
            stack.extend(cur.values())
        elif isinstance(cur, (list, tuple)):
            count += len(cur)
            if count > limit:
                return count
            stack.extend(cur)
    return count


def _parse_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, int) and val in (0, 1):
        return bool(val)
    text = _norm_text(val)
    if text is None:
        return None
    low = text.lower()
    if low in ("true", "yes", "enabled", "enable", "on",
               "是", "有"):
        return True
    if low in ("false", "no", "disabled", "disable", "off",
               "否", "无"):
        return False
    return None


def parse_dimension(val):
    """行列/款数 -> 合理正整数或 None（未知/荒谬/畸形）。"""
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if _MIN_DIM <= val <= _MAX_DIM else None
    if isinstance(val, float):
        if not math.isfinite(val) or val != int(val):
            return None
        dim = int(val)
        return dim if _MIN_DIM <= dim <= _MAX_DIM else None
    text = _norm_text(val)
    if text is None:
        return None
    match = _DIM_RE.match(text.lower())
    if not match or len(match.group(1)) > 10:
        return None
    try:
        dim = int(match.group(1))
    except ValueError:
        return None
    return dim if _MIN_DIM <= dim <= _MAX_DIM else None


def _empty_state():
    return {"is_panel": None, "rows": None,
            "cols": None, "designs": None}


def _merge_state(state, other):
    """合并两份部分状态；已知异值/语义矛盾返回 False。"""
    for field in ("is_panel", "rows", "cols", "designs"):
        val = other.get(field)
        if val is None:
            continue
        if state[field] is not None and state[field] != val:
            return False
        state[field] = val
    return _state_consistent(state)


def _state_consistent(state):
    """状态自洽：单板不得带多行列/多款，拼板不得 1x1。"""
    rows, cols = state.get("rows"), state.get("cols")
    designs = state.get("designs")
    if rows is not None and cols is not None \
            and rows * cols > _MAX_CELLS:
        return False
    multi = (rows is not None and rows > 1) \
        or (cols is not None and cols > 1) \
        or (designs is not None and designs > 1)
    if state.get("is_panel") is False and multi:
        return False
    if state.get("is_panel") is True \
            and rows == 1 and cols == 1:
        return False
    return True


def _derive_is_panel(state):
    """由行列/款数推导是否拼板；推不出返回 None。"""
    if state.get("is_panel") is not None:
        return state["is_panel"]
    rows, cols = state.get("rows"), state.get("cols")
    designs = state.get("designs")
    if (rows is not None and rows > 1) \
            or (cols is not None and cols > 1) \
            or (designs is not None and designs > 1):
        return True
    if rows == 1 and cols == 1:
        return False
    return None


def _parse_panel_value(val):
    """拼板状态值 -> 部分状态 dict 或 None（未知/畸形）。

    bool/单板/拼板词/「2x3」网格串/dict{enabled,rows,
    cols,designs,separation} 均可；空 dict/未知词/荒谬
    行列一律 None，不猜。
    """
    if isinstance(val, bool):
        state = _empty_state()
        state["is_panel"] = val
        return state
    if isinstance(val, dict):
        if len(val) > _MAX_ENTRY_KEYS:
            return None
        data, key_conflict = _norm_dict(val)
        if key_conflict:
            return None
        state = _empty_state()
        seen = False
        enabled_vals, has_enabled = _collect(
            data, ("enabled", "is_panel", "panelized",
                   "是否拼板", "是否拼版"))
        for raw in enabled_vals:
            parsed = _parse_bool(raw)
            if parsed is None:
                return None
            seen = True
            if not _merge_state(
                    state, {"is_panel": parsed}):
                return None
        for field, keys in (
                ("rows", _ROW_KEYS + _GENERIC_ROW_KEYS),
                ("cols", _COL_KEYS + _GENERIC_COL_KEYS),
                ("designs",
                 _DESIGN_KEYS + _GENERIC_DESIGN_KEYS)):
            vals, has = _collect(data, keys)
            for raw in vals:
                dim = parse_dimension(raw)
                if dim is None:
                    return None
                seen = True
                if not _merge_state(state, {field: dim}):
                    return None
        sep_vals, has_sep = _collect(data, _SEP_KEYS)
        for raw in sep_vals:
            text = _norm_text(raw)
            sep = _SEPARATIONS.get(text.lower()) \
                if text is not None else None
            if sep is not None:
                seen = True
                if not _merge_state(
                        state, {"is_panel": True}):
                    return None
            elif text is not None and text.lower() in (
                    "none", "无", "无分板", ""):
                continue  # 无分板不冒充单板/拼板证据
            else:
                return None
        if not seen or not _state_consistent(state):
            return None
        return state
    text = _norm_text(val)
    if text is None or not text:
        return None
    grid = _GRID_RE.match(text.lower())
    if grid:
        rows = parse_dimension(grid.group(1))
        cols = parse_dimension(grid.group(2))
        if rows is None or cols is None:
            return None
        state = _empty_state()
        state["rows"], state["cols"] = rows, cols
        return state if _state_consistent(state) else None
    compact = _compact(text)
    if compact in _SINGLE_WORDS or text in _SINGLE_WORDS:
        state = _empty_state()
        state["is_panel"] = False
        return state
    if compact in _PANEL_WORDS or text in _PANEL_WORDS:
        state = _empty_state()
        state["is_panel"] = True
        return state
    parsed = _parse_bool(text)
    if parsed is not None:
        state = _empty_state()
        state["is_panel"] = parsed
        return state
    return None


def parse_panelization(val):
    """声明 panelization -> 归一状态或 None（未知/畸形）。

    供候选比对：is_panel 由行列/款数推导补齐（推不出
    保持 None，如仅声明 rows=1）；与 coupons 拼版状态
    口径一致（{enabled:false}=单板、带行列=拼板）。
    """
    state = _parse_panel_value(val)
    if state is None:
        return None
    state = dict(state)
    state["is_panel"] = _derive_is_panel(state)
    return state


def _unknown(reasons):
    return {"kind": "panelization_candidate",
            "status": "unknown",
            "is_panel": None, "rows": None, "cols": None,
            "designs": None, "source_count": None,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": sorted(set(reasons))[:12]}


def _identity_negated(text):
    """身份文本是否否定式提及拼板（NotPanelization/
    非拼板记录/PanelizationRemoved 等含子串也不能冒充；
    值级「单板/false」是显式单板证据，不在此列）。"""
    compact = _compact(text)
    if not compact or ("panelization" not in compact
                       and "panelisation" not in compact
                       and "拼板" not in compact
                       and "拼版" not in compact):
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
            "非", "没有", "不存在", "取消", "未定")):
        return True
    if compact.startswith(("not", "non", "no", "never",
                           "without", "anti", "former")):
        return True
    return bool(re.search(
        r"paneli[sz]ation(free|off|na)$", compact))


def _is_panel_identity(text):
    """记录名/类型是否明确自认拼板/订单。"""
    if _identity_negated(text):
        return False
    compact = _compact(text)
    if not compact:
        return False
    if "拼板" in compact or "拼版" in compact:
        return True
    return "panelization" in compact \
        or "panelisation" in compact \
        or compact in ("panel", "order", "订单")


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
    "surfacefinish", "表面处理", "frontpanel", "面板",
    "controlpanel", "displaypanel", "显示屏")


def _identity_contradictory(text):
    """身份文本是否自带状态/领域矛盾（同 v0.88 纪律）。

    explicit 拼板键旁 name/type 写 removed/cancelled/
    template/已取消，或自认元件/BOM/库存/丝印/阻焊/
    面板，曾照常给候选冒充拼板；含矛盾标记不认定。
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
            reasons.append("template_panelization_present")
            return True
    for key in _TRUE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_panelization_flag")
                return True
            if parsed:
                reasons.append(
                    "contradictory_panelization_fields")
                return True
    for key in _FALSE_IS_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None:
                reasons.append("malformed_panelization_flag")
                return True
            if not parsed:
                reasons.append(
                    "contradictory_panelization_fields")
                return True
    return False


def _entry_state(entry, reasons):
    """单条记录 -> 部分状态（None=问题/非证据，见 reasons）。

    明确拼板来源但状态缺失/未知/冲突时记原因并返回
    None；与拼板无关的记录返回空状态不误报。
    """
    if isinstance(entry, (list, tuple)):
        if len(entry) > _MAX_ATTR_LEN:
            reasons.append("malformed_panelization_record")
            return None
        # ATTR 数组真实布局（dot 定版）：下标 7=key、8=value
        if entry and isinstance(entry[0], str) \
                and _compact(entry[0]) == "attr" \
                and len(entry) >= 9:
            key = _norm_key(entry[7]) \
                if isinstance(entry[7], str) else None
            if key in _PANEL_KEYS:
                state = _parse_panel_value(entry[8])
                if state is None:
                    reasons.append("unknown_panelization")
                    return None
                return state
            for field, keys in (("rows", _ROW_KEYS),
                                ("cols", _COL_KEYS),
                                ("designs", _DESIGN_KEYS)):
                if key in keys:
                    dim = parse_dimension(entry[8])
                    if dim is None:
                        reasons.append("unknown_panelization")
                        return None
                    state = _empty_state()
                    state[field] = dim
                    return state
            if key is not None and _identity_negated(key):
                reasons.append(
                    "contradictory_panelization_fields")
                return None
            return _empty_state()
        reasons.append("malformed_panelization_record")
        return None
    if not isinstance(entry, dict):
        reasons.append("malformed_panelization_record")
        return None
    if len(entry) > _MAX_ENTRY_KEYS:
        reasons.append("too_many_panelization_fields")
        return None
    data, key_conflict = _norm_dict(entry)
    if key_conflict:
        reasons.append("conflicting_panelization_fields")
        return None

    explicit, _ = _collect(data, _PANEL_KEYS)
    dim_explicit = {}
    for field, keys in (("rows", _ROW_KEYS),
                        ("cols", _COL_KEYS),
                        ("designs", _DESIGN_KEYS)):
        vals, _ = _collect(data, keys)
        dim_explicit[field] = vals
    identity_texts = []
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        identity_texts.extend(vals)
    is_record = any(_is_panel_identity(v)
                    for v in identity_texts)
    # key/value 属性形态：key 自认拼板才算
    kv_vals = []
    kv_field = None
    key_vals, has_key = _collect(data, _KEY_KEYS)
    if has_key:
        keys_norm = {_norm_key(v) if isinstance(v, str)
                     else None for v in key_vals}
        matched = keys_norm & set(_PANEL_KEYS)
        dim_matched = [f for f, keys in (
            ("rows", _ROW_KEYS), ("cols", _COL_KEYS),
            ("designs", _DESIGN_KEYS))
            if keys_norm & set(keys)]
        if matched or dim_matched:
            if len(keys_norm) > 1:
                reasons.append(
                    "conflicting_panelization_fields")
                return None
            val_vals, has_val = _collect(data, _VALUE_KEYS)
            if not has_val:
                reasons.append("panelization_missing")
                return None
            kv_vals = list(val_vals)
            kv_field = dim_matched[0] if dim_matched \
                and not matched else None
    has_explicit = bool(explicit or kv_vals
                        or any(dim_explicit.values()))
    if any(_identity_negated(v) for v in identity_texts):
        reasons.append("contradictory_panelization_fields")
        return None
    if not has_explicit and not is_record:
        return _empty_state()  # 非拼板记录，通用行列不冒充
    if any(_identity_contradictory(v)
           for v in identity_texts):
        reasons.append("contradictory_panelization_fields")
        return None
    if _flags_bad(data, reasons):
        return None

    state = _empty_state()
    for raw in explicit:
        parsed = _parse_panel_value(raw)
        if parsed is None:
            reasons.append("unknown_panelization")
            return None
        if not _merge_state(state, parsed):
            reasons.append("conflicting_panelization")
            return None
    for raw in kv_vals:
        if kv_field is not None:
            dim = parse_dimension(raw)
            if dim is None:
                reasons.append("unknown_panelization")
                return None
            parsed = _empty_state()
            parsed[kv_field] = dim
        else:
            parsed = _parse_panel_value(raw)
            if parsed is None:
                reasons.append("unknown_panelization")
                return None
        if not _merge_state(state, parsed):
            reasons.append("conflicting_panelization")
            return None
    for field, vals in dim_explicit.items():
        for raw in vals:
            dim = parse_dimension(raw)
            if dim is None:
                reasons.append("unknown_panelization")
                return None
            if not _merge_state(state, {field: dim}):
                reasons.append("conflicting_panelization")
                return None
    # 记录级 enabled：身份自认拼板/订单或已有明确证据
    # 时才算是否拼板证据（{enabled:false}=单板同口径）
    if "enabled" in data and (is_record or has_explicit):
        parsed = _parse_bool(data["enabled"])
        if parsed is None:
            reasons.append("unknown_panelization")
            return None
        if not _merge_state(state, {"is_panel": parsed}):
            reasons.append("conflicting_panelization")
            return None
    # 分板方式：明确分板手段作拼板旁证，未知分板词在
    # 明确拼板记录旁不静默忽略
    sep_vals, has_sep = _collect(data, _SEP_KEYS)
    if has_sep and (is_record or has_explicit):
        for raw in sep_vals:
            text = _norm_text(raw)
            sep = _SEPARATIONS.get(text.lower()) \
                if text is not None else None
            if sep is not None:
                if not _merge_state(
                        state, {"is_panel": True}):
                    reasons.append("conflicting_panelization")
                    return None
            elif text is not None and text.lower() in (
                    "none", "无", "无分板", ""):
                continue
            else:
                reasons.append("unknown_panelization")
                return None
    # 通用行列/款数：身份自认时算证据；已有明确证据
    # 时已知异值记冲突（未知展示值不误报，同 v0.87）
    for field, keys in (("rows", _GENERIC_ROW_KEYS),
                        ("cols", _GENERIC_COL_KEYS),
                        ("designs", _GENERIC_DESIGN_KEYS)):
        vals, has = _collect(data, keys)
        if not has:
            continue
        if is_record and not has_explicit:
            for raw in vals:
                dim = parse_dimension(raw)
                if dim is None:
                    reasons.append("unknown_panelization")
                    return None
                if not _merge_state(state, {field: dim}):
                    reasons.append("conflicting_panelization")
                    return None
        else:
            known = [parse_dimension(v) for v in vals]
            known = [k for k in known if k is not None]
            if known and state[field] is not None \
                    and any(k != state[field] for k in known):
                reasons.append("conflicting_panelization")
                return None
            if known and state[field] is None and has_explicit:
                # 明确证据旁通用行列补齐未知维度（如
                # panel_rows=2 + cols=3），仍须自洽
                for dim in known:
                    if not _merge_state(state, {field: dim}):
                        reasons.append(
                            "conflicting_panelization")
                        return None
    value_vals, has_value = _collect(data, _VALUE_KEYS)
    if has_value and not has_key and is_record \
            and not has_explicit:
        # 身份自认拼板时 value 才算状态证据
        for raw in value_vals:
            parsed = _parse_panel_value(raw)
            if parsed is None:
                reasons.append("unknown_panelization")
                return None
            if not _merge_state(state, parsed):
                reasons.append("conflicting_panelization")
                return None
    if is_record and not has_explicit \
            and all(v is None for v in state.values()):
        reasons.append("panelization_missing")
        return None
    return state


def candidate_from_geometry(data):
    """属性/订单记录 -> 拼板候选或 unknown（永不抛异常）。"""
    try:
        return _candidate(data)
    except Exception:
        return _unknown(["candidate_module_error"])


def _candidate(data):
    if not isinstance(data, dict):
        return _unknown(["malformed_panelization_source"])
    if len(data) > _MAX_ENTRY_KEYS:
        return _unknown(["too_many_panelization_fields"])
    data, key_conflict = _norm_dict(data)
    if key_conflict:
        return _unknown(["conflicting_panelization_fields"])

    reasons = []
    for key in _TOP_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or parsed:
                reasons.append(
                    "contradictory_panelization_fields")
    for key in _TOP_FALSE_BAD_KEYS:
        if key in data:
            parsed = _parse_bool(data[key])
            if parsed is None or not parsed:
                reasons.append(
                    "contradictory_panelization_fields")
    for keys in (_NAME_KEYS, _TYPE_KEYS):
        vals, _ = _collect(data, keys)
        if any(_identity_negated(v)
               or _identity_contradictory(v)
               for v in vals):
            reasons.append(
                "contradictory_panelization_fields")
    complete_vals, has_complete = _collect(
        data, _COMPLETE_KEYS)
    complete = {_parse_bool(v) for v in complete_vals}
    if not has_complete or complete != {True}:
        reasons.append(
            "panelization_source_completeness_unconfirmed")

    record_vals, has_records = _collect(data, _RECORDS_KEYS)
    records = None
    for val in record_vals:
        if records is not None and val != records:
            reasons.append("conflicting_panelization_records")
        records = val
    if not has_records or not isinstance(records, (list, tuple)) \
            or not records:
        reasons.append("panelization_records_missing")
        return _unknown(reasons)
    if len(records) > _MAX_ENTRIES:
        reasons.append("too_many_panelization_records")
        return _unknown(reasons)

    state = _empty_state()
    source_count = 0
    budget = 0
    text_budget = 0
    for entry in records:
        if isinstance(entry, (dict, list, tuple)):
            # v0.90：嵌套值字段计入总预算，防嵌套 dict 绕过
            budget += _count_fields(
                entry, _MAX_TOTAL_FIELDS - budget)
            if budget > _MAX_TOTAL_FIELDS:
                return _unknown(
                    reasons + ["too_many_panelization_fields"])
            # v0.93：文本字符总量计入预算
            text_budget += _count_text(
                entry, _MAX_TOTAL_TEXT - text_budget)
            if text_budget > _MAX_TOTAL_TEXT:
                return _unknown(
                    reasons + ["too_many_panelization_fields"])
        found = _entry_state(entry, reasons)
        if found is None:
            continue
        if any(v is not None for v in found.values()):
            source_count += 1
            if not _merge_state(state, found):
                reasons.append("conflicting_panelization")
    if reasons:
        return _unknown(reasons)
    if source_count == 0:
        return _unknown(["panelization_source_missing"])
    is_panel = _derive_is_panel(state)
    if is_panel is None:
        # 只有单维 1/款数 1 等部分证据，是否拼板不明
        return _unknown(["panelization_state_unconfirmed"])
    return {"kind": "panelization_candidate",
            "status": "candidate",
            "is_panel": is_panel,
            "rows": state["rows"], "cols": state["cols"],
            "designs": state["designs"],
            "source_count": source_count,
            "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """预计算候选自洽复核 -> 状态或 None（伪造不放行）。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("kind") != "panelization_candidate" \
            or candidate.get("status") != "candidate" \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True:
        return None
    reasons = candidate.get("unknown_reasons")
    if reasons not in ([], (), None):
        return None
    if not isinstance(candidate.get("is_panel"), bool):
        return None
    state = _empty_state()
    state["is_panel"] = candidate["is_panel"]
    for field in ("rows", "cols", "designs"):
        val = candidate.get(field)
        if val is not None and (
                isinstance(val, bool)
                or not isinstance(val, int)
                or not _MIN_DIM <= val <= _MAX_DIM):
            return None
        state[field] = val
    if not _state_consistent(state) \
            or _derive_is_panel(state) != state["is_panel"]:
        return None
    count = candidate.get("source_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or not 1 <= count <= _MAX_ENTRIES:
        return None
    return state


def _describe(state):
    if state["is_panel"] is False:
        return "单板（未拼板）"
    parts = []
    if state.get("rows") is not None \
            and state.get("cols") is not None:
        parts.append(
            f"{state['rows']}×{state['cols']} 拼板")
    elif state.get("rows") is not None:
        parts.append(f"{state['rows']} 行拼板")
    elif state.get("cols") is not None:
        parts.append(f"{state['cols']} 列拼板")
    else:
        parts.append("拼板")
    if state.get("designs") is not None:
        parts.append(f"{state['designs']} 款")
    return "、".join(parts)


def _finding(level, detail, advice):
    return {"level": level,
            "rule_id": "BRD-PANEL-CANDIDATE",
            "item": "拼板候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明 panelization 灰灯；
    冲突黄灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown（券只按声明判定）。
    declared 可为原始声明值（bool/str/dict），也可为
    parse_panelization 归一状态。
    """
    state = _validated_candidate(candidate)
    if state is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "拼板候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；来源完整性未显式确认、或无明确拼板"
                   "来源/多来源冲突未定版前不给状态，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整订单/属性来源，"
            "或声明 panelization 后复检")
    if declared is None or (
            isinstance(declared, str)
            and not declared.strip()):
        return _finding(
            "unknown",
            f"拼板候选：{_describe(state)}（属性/订单"
            "旁证，未定版）；无声明 panelization 可比对，"
            "候选不喂券判定，不能据此放行或定罪",
            "在下单页确认是否拼板后声明 panelization 复检")
    if isinstance(declared, dict) and set(declared) <= {
            "is_panel", "rows", "cols", "designs"} \
            and "is_panel" in declared:
        declared_state = _empty_state()
        declared_state.update(declared)
        if not _state_consistent(declared_state) or any(
                v is not None and field != "is_panel"
                and parse_dimension(v) != v
                for field, v in declared_state.items()):
            declared_state = None
    else:
        declared_state = parse_panelization(declared)
    if declared_state is None:
        return _finding(
            "unknown",
            f"声明 panelization 数据非法/荒谬，与拼板"
            f"候选（{_describe(state)}）无法比对，"
            "待确认；候选不喂券判定",
            "把 panelization 声明为 false（单板）或"
            "行列/款数对象后复检")
    conflict = any(
        declared_state.get(field) is not None
        and state.get(field) is not None
        and declared_state[field] != state[field]
        for field in ("is_panel", "rows", "cols", "designs"))
    if conflict:
        return _finding(
            "yellow",
            f"拼板候选（{_describe(state)}）与声明 "
            f"panelization（{_describe(declared_state) if declared_state.get('is_panel') is not None else '部分声明'}）"
            "不一致；候选只是属性/订单旁证（拼板字段"
            "布局未定版），券判定仍只按声明 "
            "panelization，不洗白也不定罪",
            "核对订单记录与下单拼板选项后再投板")
    return None
