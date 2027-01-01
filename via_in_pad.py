"""CouponGuard 盘中孔几何判定（v0.13）。

此前盘中孔只有用户自报 via_in_pad 布尔，工程输入恒 ⚪ 灰灯。
本模块用 IR 的 pads/vias 坐标和尺寸判定。圆形焊盘按圆心距判断，
旧工程已核对的 90° 实例矩形按四条边和最近点判断，仅配对明确贯穿的过孔：

- 完全落入：圆形满足 d + r <= R + EPS，矩形满足孔到四边的净距均不小于 -EPS。
  检出的盘中孔按声明层数分档，未声明时保留灰灯。
- 部分重叠：d < R + r - EPS 且非完全落入（孔咬到焊盘边缘）
  -> 🟡 警告：孔破坏焊盘完整性，焊接/工艺风险，下单前确认。
- 相切（d == R + r）：不重叠，不报。
- 填孔状态：过孔记录带 filled/plugged/via_filled 显式字段才认；
  检出盘中孔但填孔状态未知时附加 ⚪ 灰灯提示（填孔与否影响
  工艺路线与费用，本工具不猜）。填孔为真仍报盘中孔——填孔
  本身就是特殊工艺，不因填了就当普通板。

数据纪律：pads/vias 键缺失、非列表、条目非法、任一缺坐标/半径、
geometry_complete 为 False（解析提取不完整）时结论 ⚪ 灰灯，
绝不凭残缺几何给绿灯；已检出的重叠照常报红/黄（检出是事实，
残缺只影响「没检出」的完备性）。显式空列表 = 无焊盘/无过孔，
几何完整时可绿。

半径字段（mm）：焊盘认 radius_mm/pad_radius_mm 或
pad_diameter_mm/diameter_mm；过孔认 hole_radius_mm/radius_mm/
via_radius_mm 或 hole_diameter_mm/drill_mm/diameter_mm。
过孔的 pad_diameter_mm 是其环焊盘径，不是孔径，不拿来冒充。
坐标认 x_mm/y_mm（或 x/y）。图层：双方都有具体层且不同则不配对；
MultiLayer（layer_code 11/12）与有效 through span 视为贯穿；盲/埋
span 按明示铜层序限层，unknown span/无效层/矛盾层降灰不配对。

复杂度：均匀空间网格。格宽 = 最大 (R+r)，矩形以较大半边长为 R。
任何相交对的 X、Y 单轴距离都不超过格宽，只查自身及相邻 8 格。
"""
import math
import re
import unicodedata

EPS = 1e-6  # mm，浮点边界容差（与 dfm.py 一致）

_MULTILAYER_CODES = {11, 12}  # 12 = EPCB MULTI（dot 21:07 真实通孔）
_MULTILAYER_NAMES = {"multilayer", "multi", "multi(多层,dot实测)"}
# 已知层名 -> 层代码（与 eprj3_parser EPRU_LAYER_NAMES
# 同口径；top/bottom 为通用写法）。层名与 layer_code
# 同时给出且对不上时是冲突，不取先到者（v0.76）。
_LAYER_NAME_CODES = {
    "toplayer": 1, "top": 1,
    "bottomlayer": 2, "bottom": 2,
    "topsilkscreen": 3, "boardoutline": 7,
    "multilayer": 11,
    # v1.76（dot 21:35）：EPCB LayerId 12 为 MULTI；与 Top1 并存
    # 是矛盾而不是 Top-only，必须走冲突灰灯；与 MultiLayer(11)
    # 并存仍按既有冲突灰灯处理（code12+MultiLayer 不假绿）。
    "multi": 12, "multi(多层,dot实测)": 12,
}
_KNOWN_LAYER_CODES = {1, 2, 3, 7, 11, 12} | set(range(15, 47))
# 几何合理性上限（v0.76）：坐标/半径荒谬值（1e308mm
# 焊盘、1e-320mm 孔径）曾判红或让网格除法溢出崩溃，
# 一律按数据不全灰灯，不冒充判定。
_COORD_LIMIT_MM = 1e6
_RADIUS_LIMIT_MM = 100.0
_RADIUS_MIN_MM = 1e-4
# 配对审查预算（组对检查次数）：密集几何（万级焊盘/
# 过孔挤在同一格）两两配对曾 O(n²) 卡死（5000×5000
# 同点 31s）；同几何先分组乘计数，异几何密集超预算
# 降灰灯/报「至少」，不假装查完（v0.76）。
_PAIR_BUDGET = 1_500_000


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int) and abs(val) >= 10 ** 15:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) else None


def _norm_layer_name(name):
    text = unicodedata.normalize("NFKC", name).strip().lower()
    return re.sub(r"[\s_\-]+", "", text)


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _radius(obj, radius_keys, diameter_keys):
    for key in radius_keys:
        r = _num(obj.get(key))
        if r is not None:
            return r if r > 0 else None
    for key in diameter_keys:
        d = _num(obj.get(key))
        if d is not None:
            return d / 2 if d > 0 else None
    return None


def _layer(obj):
    """具体图层标识或 None（未知/MultiLayer 视为贯穿）。
    已知层名归一到层代码（TopLayer 与 layer_code=1、
    全角 ＭｕｌｔｉＬａｙｅｒ 与 MultiLayer 同口径）。"""
    code = obj.get("layer_code")
    if isinstance(code, int) and not isinstance(code, bool):
        return None if code in _MULTILAYER_CODES else ("code", code)
    name = obj.get("layer")
    if isinstance(name, str) and name.strip():
        norm = _norm_layer_name(name)
        if norm in _MULTILAYER_NAMES:
            return None
        if norm in _LAYER_NAME_CODES:
            return ("code", _LAYER_NAME_CODES[norm])
        return ("name", norm)
    return None


_COPPER_LAYER_CODES = {1, 2, 11, 12} | set(range(15, 47))


def _invalid_layer(obj, layer_count=None):
    """v1.76/v1.79/v1.84（dot 21:35/22:02/22:36）：无效/未识别/非铜/超
    出明示叠层的显式层不是任意贯穿层。code 99、畸形 code、丝印/板框
    (3/7)、四层板上的 46/carrier、未知自定义层名均不得参与配对，按
    数据不全降灰；缺失 layer_code/layer 保持旧兼容。"""
    allowed = _COPPER_LAYER_CODES
    order = _copper_order(layer_count) if layer_count is not None else None
    if order is not None:
        # MultiLayer 11/12 是贯穿语义，任何层数都允许；但 46 等只在
        # 明示叠层实际包含该铜层代码时才允许（四层板拒绝 46/carrier）。
        allowed = set(order) | {11, 12}
    code = obj.get("layer_code")
    if code is not None:
        if isinstance(code, bool) or not isinstance(code, int) \
                or code not in allowed:
            return True
    name = obj.get("layer")
    if isinstance(name, str) and name.strip():
        norm = _norm_layer_name(name)
        if norm not in _MULTILAYER_NAMES and (
                norm not in _LAYER_NAME_CODES
                or _LAYER_NAME_CODES[norm] not in allowed):
            return True
        if norm in _MULTILAYER_NAMES and order is not None:
            # MultiLayer 名称仍允许作为贯穿/多层语义；但具体 layer_code
            # 若为 46 等越界已被上面 code 检查拒绝。
            pass
    return False


def _copper_order(layer_count):
    """明示铜层数 -> 物理层序（Top1, Inner15.., Bottom2）。"""
    if isinstance(layer_count, bool) or not isinstance(layer_count, int) \
            or not 2 <= layer_count <= 32:
        return None
    if layer_count == 2:
        return [1, 2]
    return [1] + list(range(15, 15 + layer_count - 2)) + [2]


def _via_span_profile(obj, layer_count=None):
    """v1.76/v1.79：过孔物理 span 与孔目的分开权威。

    - through：仅端点缺失或恰好为物理 Top/Bottom 两端且端点齐全/
      合法；显式异常端点（如 15/16）不冒充贯穿，降灰；
    - blind/buried：须 declared==kind，端点均在明示铜层序内且不同；
      按真实层序取覆盖层段（4 层 bottom 2→15 必含 Inner16）；
    - unknown：span_unknown/端点矛盾/非铜/同端/层序未知，不配对降灰；
    - legacy：无 via_span 字段维持旧输入行为。
    """
    if "via_span" not in obj:
        return {"state": "legacy"}
    span = obj.get("via_span")
    if not isinstance(span, dict):
        return {"state": "unknown"}
    kind = span.get("via_kind")
    declared = span.get("declared")
    # span_unknown 必须显式为布尔 False；非布尔/缺失不得当已知。
    # v1.88（dot 23:05）：declared/kind 非字符串（如 []/{}）不得进入
    # set 成员判断触发 TypeError，一律降灰。
    # v1.93（dot 23:05）：lookup_failed/span_issue 与声明已定版互斥；
    # 即使 span_unknown=false 也不得当已知 through/blind/buried。
    source_val = span.get("source")
    if source_val is not None and not isinstance(source_val, str):
        return {"state": "unknown"}
    if "lookup_failed" in span and span.get("lookup_failed") is not False:
        return {"state": "unknown"}
    if isinstance(source_val, str) and source_val.strip().lower() \
            in ("rule_lookup_failed",):
        return {"state": "unknown"}
    if isinstance(source_val, str) and source_val.strip().lower() \
            == "rule_blind_via" and (
            declared == "through" or kind == "through"):
        return {"state": "unknown"}
    if span.get("span_issue") not in (None, ""):
        return {"state": "unknown"}
    if span.get("span_unknown") is not False \
            or not isinstance(kind, str) or not isinstance(declared, str) \
            or kind not in ("through", "blind", "buried") \
            or declared == "unknown":
        return {"state": "unknown"}
    # v1.83（dot 22:33）：真实 eprj3 parser 对 RULE blindVia 关联的盲/埋孔
    # 写 declared="blind_via_rule"、via_kind=blind/buried；二者兼容。
    # 合成 declared="through" 而 kind="blind" 仍视为矛盾降灰。
    compatible = {
        "through": {"through"},
        "blind": {"blind", "blind_via_rule"},
        "buried": {"buried", "blind_via_rule"},
    }
    if declared not in compatible[kind]:
        return {"state": "unknown"}
    start = span.get("start_layer_code")
    end = span.get("end_layer_code")
    if kind == "through":
        if start is None and end is None:
            return {"state": "through", "through": True, "allowed": None}
        if not (isinstance(start, int) and not isinstance(start, bool)
                and isinstance(end, int) and not isinstance(end, bool)):
            return {"state": "unknown"}
        order = _copper_order(layer_count)
        top_bottom = {1, 2} if order is None else {order[0], order[-1]}
        if start == end or {start, end} != top_bottom:
            return {"state": "unknown"}
        return {"state": "through", "through": True, "allowed": None}
    order = _copper_order(layer_count)
    if order is None:
        return {"state": "unknown"}
    if not (isinstance(start, int) and not isinstance(start, bool)
            and isinstance(end, int) and not isinstance(end, bool)):
        return {"state": "unknown"}
    if start == end or start not in order or end not in order:
        return {"state": "unknown"}
    outer = {order[0], order[-1]}
    inner = set(order[1:-1])
    if kind == "blind":
        # 盲孔必须恰一外层端点 + 一内层端点；1↔2/15↔16 等均矛盾。
        if not inner or not ((start in outer) ^ (end in outer)):
            return {"state": "unknown"}
    elif kind == "buried":
        # 埋孔两端都必须在内层；1↔15/1↔2 等均矛盾。
        if start in outer or end in outer or start not in inner \
                or end not in inner:
            return {"state": "unknown"}
    ia, ib = sorted((order.index(start), order.index(end)))
    allowed = set(order[ia:ib + 1])
    return {"state": kind, "through": False, "allowed": allowed}


def _via_pad_layer_ok(via, pad):
    if via.get("span_unknown"):
        return False
    if via.get("through"):
        return True
    allowed = via.get("span_allowed")
    if allowed is not None:
        p_layer = pad.get("layer")
        if p_layer is None:
            return True  # 多层/贯穿焊盘与任一层盲埋孔在孔铜接触
        if isinstance(p_layer, tuple) and p_layer[0] == "code":
            return p_layer[1] in allowed
        return False
    if via.get("layer") and pad.get("layer") \
            and via["layer"] != pad["layer"]:
        return False
    return True


def _layer_conflict(obj):
    """layer_code 与已知层名对不上（含 MultiLayer 与
    具体层并存）即冲突（v0.76：曾静默取 code，
    pad layer_code=1/layer=bottom 与 via 2 层不配对
    假装无盘中孔）。未知自定义层名不判冲突。"""
    code = obj.get("layer_code")
    name = obj.get("layer")
    if not isinstance(code, int) or isinstance(code, bool) \
            or not isinstance(name, str) or not name.strip():
        return False
    known = _LAYER_NAME_CODES.get(_norm_layer_name(name))
    return known is not None and known != code


def _label(obj, idx, prefix):
    raw = _first(obj, "name", "id", "designator")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()[:200]
    if isinstance(raw, int) and not isinstance(raw, bool) \
            and abs(raw) < 10 ** 15:
        return str(raw)
    if isinstance(raw, float) and math.isfinite(raw):
        return str(raw)[:200]
    return f"{prefix}{idx + 1}"


def _instance_half_extents(obj):
    """仅支持解析器已核对的顶层 90° 中心矩形，局部宽高交换成板面轴。"""
    w, h = (_strict_num(obj.get(k)) for k in ("pad_width_mm", "pad_height_mm"))
    if obj.get("shape") != "RECT" or _strict_num(obj.get("angle")) != 90 \
            or _strict_num(obj.get("layer_code")) != 1 \
            or any(obj.get(k) is not None for k in (
                "radius_mm", "pad_radius_mm", "diameter_mm", "pad_diameter_mm")) \
            or any(n is None or not _RADIUS_MIN_MM <= n / 2 <= _RADIUS_LIMIT_MM
                   for n in (w, h)):
        return None
    return h / 2, w / 2


def _parse_shapes(items, kind, *, allow_instance_rects=False, layer_count=None):
    """返回 (shapes, incomplete_count)。矩形的 r 只用于网格索引。"""
    shapes, incomplete = [], 0
    for idx, obj in enumerate(items):
        if not isinstance(obj, dict):
            incomplete += 1
            continue
        x = _num(_first(obj, "x_mm", "x"))
        y = _num(_first(obj, "y_mm", "y"))
        rect = None
        if kind == "pad" and obj.get("layout") == "epro-footprint-rect":
            rect = _instance_half_extents(obj) if allow_instance_rects else None
            r = max(rect) if rect else None
        elif kind == "pad":
            r = _radius(obj, ("radius_mm", "pad_radius_mm"),
                        ("pad_diameter_mm", "diameter_mm"))
        else:
            r = _radius(obj, ("hole_radius_mm", "radius_mm",
                              "via_radius_mm"),
                        ("hole_diameter_mm", "drill_mm", "diameter_mm"))
        if x is None or y is None or r is None \
                or abs(x) > _COORD_LIMIT_MM \
                or abs(y) > _COORD_LIMIT_MM \
                or not _RADIUS_MIN_MM <= r <= _RADIUS_LIMIT_MM \
                or _layer_conflict(obj) \
                or _invalid_layer(obj, layer_count):
            incomplete += 1
            continue
        hole_r = None
        hole_shape = None
        hole_cx = hole_cy = None
        slot_p1 = slot_p2 = None
        hole_unknown = False
        if kind == "pad":
            hole_type = str(obj.get("hole_type", "") or "").upper()
            raw_hole = _first(obj, "hole_diameter_mm", "hole_diameter",
                              "drill_mm")
            hd = _num(raw_hole)
            if hd is not None and 0 < hd <= 2 * _RADIUS_LIMIT_MM:
                hole_r = hd / 2
            hr = _num(_first(obj, "hole_radius_mm", "hole_radius"))
            if hole_r is None and hr is not None and 0 < hr <= _RADIUS_LIMIT_MM:
                hole_r = hr
            hole_geo_keys = ("hole_diameter_mm", "hole_diameter",
                             "drill_mm", "hole_radius_mm", "hole_radius",
                             "slot_width_mm", "slot_length_mm",
                             "slot_endpoints_mm")
            slot_present = any(k in obj for k in (
                "slot_width_mm", "slot_length_mm",
                "slot_endpoints_mm"))
            # v1.94（dot 00:03 P0）：任何孔径/半径/槽几何字段（含负、
            # 0、坏首 alias 遮蔽后正 alias）都算真实孔声明，不允许
            # 哨兵静默清钻；仅完全无孔几何且声明一致才可 no-hole。
            explicit_hole = bool(
                any(obj.get(k) is not None for k in hole_geo_keys)
                or hole_type == "SLOT")
            sentinel_claim = (obj.get("no_hole_sentinel") is True
                              or obj.get("hole_present") is False)
            # v1.90（dot 23:33 P0）：只有字段一致、无真实孔几何且
            # 非 UNKNOWN 的合法 native SMD 无孔 ROUND 哨兵才可按无孔；
            # 非法哨兵（plated=1/2/null）、hole_present=false+正孔径、
            # sentinel=true+hole_present=true+正孔/槽孔均属物理矛盾，
            # 必须保持 HOLE-UNKNOWN 灰，不得清钻误红。
            layer_code = obj.get("layer_code")
            plated_flag = obj.get("plated")
            pth_flag = obj.get("pth")
            npth_flag = obj.get("npth")
            geometry_ok = ("geometry_valid" not in obj
                           or obj.get("geometry_valid") is True)
            class_ok = ("hole_classification_unknown" not in obj
                        or obj.get("hole_classification_unknown") is False)
            layer_name = obj.get("layer")
            if layer_name is None:
                layer_name_ok = True
            elif isinstance(layer_name, str) and layer_name.strip():
                _lnorm = _norm_layer_name(layer_name)
                _lcode = _LAYER_NAME_CODES.get(_lnorm)
                layer_name_ok = (
                    _lnorm not in _MULTILAYER_NAMES
                    and _lcode in (1, 2)
                    and (layer_code is None or layer_code == _lcode))
            else:
                layer_name_ok = False
            flags_ok = (
                ("plated" not in obj or plated_flag is False)
                and ("pth" not in obj or pth_flag is False)
                and ("npth" not in obj or npth_flag is False)
                and layer_name_ok
                and (layer_code is None or (
                    not isinstance(layer_code, bool)
                    and layer_code in (1, 2))))
            valid_no_hole = bool(
                obj.get("no_hole_sentinel") is True
                and obj.get("hole_present") is False
                and class_ok and geometry_ok and flags_ok
                and hole_type in ("ROUND", "")
                and not explicit_hole)
            if valid_no_hole:
                hole_shape = None
                hole_r = None
                hole_unknown = False
            elif sentinel_claim:
                hole_shape = "unknown"
                hole_r = None
                hole_unknown = True
            elif hole_type == "SLOT":
                # 槽孔 capsule：槽宽/2 为半径，slot_endpoints_mm 为刀心端点；
                # 缺端点/槽宽/总长等几何不全保持灰，不按旧单点孔误红。
                sw = _num(obj.get("slot_width_mm"))
                sl = _num(obj.get("slot_length_mm"))
                if sw is not None and 0 < sw <= 2 * _RADIUS_LIMIT_MM:
                    hole_r = sw / 2
                eps = obj.get("slot_endpoints_mm")
                pts = []
                if isinstance(eps, (list, tuple)) and len(eps) == 2:
                    for pt in eps:
                        if isinstance(pt, (list, tuple)) and len(pt) == 2:
                            px, py = _num(pt[0]), _num(pt[1])
                            if px is not None and py is not None \
                                    and abs(px) <= _COORD_LIMIT_MM \
                                    and abs(py) <= _COORD_LIMIT_MM:
                                pts.append((px, py))
                hx = _num(obj.get("hole_x_mm"))
                hy = _num(obj.get("hole_y_mm"))
                if len(pts) == 2 and hole_r is not None and hole_r > 0 \
                        and (sl is None or sl + 1e-9 >= 2 * hole_r):
                    hole_shape = "slot"
                    slot_p1, slot_p2 = pts
                else:
                    hole_shape = "unknown"
                    hole_unknown = True
            elif hole_type == "ROUND" or hd is not None or hr is not None:
                hx = _num(obj.get("hole_x_mm"))
                hy = _num(obj.get("hole_y_mm"))
                off_present = "hole_x_mm" in obj or "hole_y_mm" in obj
                if off_present:
                    if hx is None or hy is None \
                            or abs(hx) > _COORD_LIMIT_MM \
                            or abs(hy) > _COORD_LIMIT_MM:
                        hole_shape = "unknown"
                        hole_unknown = True
                    else:
                        hole_cx, hole_cy = hx, hy
                else:
                    hole_cx, hole_cy = x, y
                if hole_r is not None and 0 < hole_r <= _RADIUS_LIMIT_MM \
                        and not hole_unknown:
                    hole_shape = "round"
                elif not hole_unknown:
                    hole_shape = "unknown"
                    hole_unknown = True
        filled = None
        if kind == "via":
            raw = _first(obj, "filled", "plugged", "via_filled",
                         "filled_via")
            if isinstance(raw, bool):
                filled = raw
            elif isinstance(raw, str) and raw.strip().lower() in (
                    "true", "false", "yes", "no"):
                filled = raw.strip().lower() in ("true", "yes")
        span_unknown = False
        span_allowed = None
        if kind == "via":
            profile = _via_span_profile(obj, layer_count)
            state = profile.get("state")
            if state == "unknown":
                span_unknown = True
                layer = None
                through = False
            elif state == "through":
                layer = None
                through = True
            elif state in ("blind", "buried"):
                layer = None
                through = False
                span_allowed = profile.get("allowed")
            else:  # legacy
                layer = _layer(obj)
                through = (isinstance(obj.get("via_span"), dict)
                           and obj["via_span"].get("declared")
                           == obj["via_span"].get("via_kind") == "through"
                           and obj["via_span"].get("span_unknown") is False)
        else:
            layer = _layer(obj)
            through = False
        shapes.append({"x": x, "y": y, "r": r, "layer": layer,
                       "label": _label(obj, idx, "焊盘" if kind == "pad" else "过孔"),
                       "rect": rect, "through": through, "filled": filled,
                       "span_unknown": span_unknown,
                       "span_allowed": span_allowed,
                       "hole_r": hole_r, "hole_shape": hole_shape,
                       "hole_cx": hole_cx, "hole_cy": hole_cy,
                       "slot_p1": slot_p1, "slot_p2": slot_p2,
                       "hole_unknown": hole_unknown})
    return shapes, incomplete


def _finding(level, rule_id, item, detail, advice="", impact="none",
             **extra):
    out = {"level": level, "rule_id": rule_id, "item": item,
           "detail": detail, "advice": advice, "coupon_impact": impact}
    out.update(extra)
    return out


def _group_shapes(shapes, with_filled):
    """同几何（坐标/半径/层[/填孔]）分组乘计数：
    万级同点焊盘/过孔不再两两枚举（v0.76）。每组
    保留至多 20 个标签供报告举例。"""
    groups = {}
    for c in shapes:
        key = (c["x"], c["y"], c["r"], c["layer"], c.get("rect"), c.get("through"),
               c.get("filled") if with_filled else None,
               c.get("span_unknown"),
               tuple(sorted(c.get("span_allowed") or ())),
               c.get("hole_r"), c.get("hole_shape"),
               c.get("hole_cx"), c.get("hole_cy"),
               c.get("slot_p1"), c.get("slot_p2"),
               c.get("hole_unknown"))
        group = groups.get(key)
        if group is None:
            group = groups[key] = {**c, "count": 0, "labels": []}
        group["count"] += 1
        if len(group["labels"]) < 20:
            group["labels"].append(c["label"])
    return list(groups.values())


def _overlap_summary(pads, vias):
    """空间网格求完全落入/部分重叠计数与举例。

    格宽 = 最大可达圆心距（下限防极小半径除法溢出），
    3x3 邻格必覆盖全部候选。组对检查超 _PAIR_BUDGET
    时 truncated=True：已检出计数是下限，调用方必须
    降灰/报「至少」，不得假装查完。"""
    summary = {"full_count": 0, "partial_count": 0,
               "full_examples": [], "partial_examples": [],
               "full_filled_unknown": 0, "full_filled_known": 0,
               "duplicate_hole_count": 0, "duplicate_hole_examples": [],
               "hole_overlap_count": 0,
               "hole_overlap_examples": [],
               "hole_unknown_count": 0,
               "hole_unknown_examples": [],
               "truncated": False}
    if not pads or not vias:
        return summary
    pad_groups = _group_shapes(pads, with_filled=False)
    via_groups = _group_shapes(vias, with_filled=True)
    cell = max(max(p["r"] for p in pad_groups)
               + max(v["r"] for v in via_groups), 1e-6)
    grid = {}
    for pad in pad_groups:
        key = (math.floor(pad["x"] / cell),
               math.floor(pad["y"] / cell))
        grid.setdefault(key, []).append(pad)
    checks = 0
    for via in via_groups:
        cx = math.floor(via["x"] / cell)
        cy = math.floor(via["y"] / cell)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for pad in grid.get((gx, gy), ()):
                    checks += 1
                    if checks > _PAIR_BUDGET:
                        summary["truncated"] = True
                        return summary
                    if not _via_pad_layer_ok(via, pad):
                        continue
                    dx, dy = abs(via["x"] - pad["x"]), abs(via["y"] - pad["y"])
                    d = math.hypot(dx, dy)
                    # v1.78/v1.84（dot 21:35/22:36）：按真实孔心/孔形（圆孔
                    # 偏置、槽孔 capsule）判：
                    # - 钻完全落在原孔内 → 重复钻灰灯，不判 VIP；
                    # - 内边相交/部分咬边 → 孔边界几何灰灯，不判红；
                    # - 孔形/孔心缺失/矛盾 → 灰灯，避免错红/错灰。
                    hole_shape = pad.get("hole_shape")
                    if pad.get("hole_unknown") or hole_shape == "unknown":
                        pairs = via["count"] * pad["count"]
                        summary["hole_unknown_count"] += pairs
                        _add_examples(summary["hole_unknown_examples"],
                                      via, pad, d)
                        continue
                    if hole_shape in ("round", "slot") \
                            and pad.get("hole_r") is not None:
                        hd = _hole_distance(via, pad)
                        pairs = via["count"] * pad["count"]
                        if hd + via["r"] <= pad["hole_r"] + EPS:
                            summary["duplicate_hole_count"] += pairs
                            _add_examples(
                                summary["duplicate_hole_examples"],
                                via, pad, hd)
                            continue
                        if hd < pad["hole_r"] + via["r"] - EPS:
                            summary["hole_overlap_count"] += pairs
                            _add_examples(
                                summary["hole_overlap_examples"],
                                via, pad, hd)
                            continue
                    if pad.get("rect"):
                        if not via.get("through"):
                            continue
                        hx, hy = pad["rect"]
                        full = max(dx - hx, dy - hy) + via["r"] <= EPS
                        # 圆心到矩形最近点的距离，角部不能按扩大的外包框判相交。
                        overlaps = math.hypot(max(dx - hx, 0), max(dy - hy, 0)) < via["r"] - EPS
                    else:
                        full = d + via["r"] <= pad["r"] + EPS
                        overlaps = d < pad["r"] + via["r"] - EPS
                    pairs = via["count"] * pad["count"]
                    if full:
                        summary["full_count"] += pairs
                        if via.get("filled") is None:
                            summary["full_filled_unknown"] += pairs
                        elif via.get("filled"):
                            summary["full_filled_known"] += pairs
                        _add_examples(summary["full_examples"],
                                      via, pad, d)
                    elif overlaps:
                        summary["partial_count"] += pairs
                        _add_examples(summary["partial_examples"],
                                      via, pad, d)
    return summary


def _hole_distance(via, pad):
    """via 圆心到孔形（圆孔/槽孔 capsule 中线）的距离。"""
    if pad.get("hole_shape") == "slot":
        x1, y1 = pad["slot_p1"]
        x2, y2 = pad["slot_p2"]
        px, py = via["x"], via["y"]
        vx, vy = x2 - x1, y2 - y1
        denom = vx * vx + vy * vy
        if denom <= 0:
            return math.hypot(px - x1, py - y1)
        u = ((px - x1) * vx + (py - y1) * vy) / denom
        u = max(0.0, min(1.0, u))
        return math.hypot(px - (x1 + u * vx), py - (y1 + u * vy))
    return math.hypot(via["x"] - pad.get("hole_cx", pad["x"]),
                      via["y"] - pad.get("hole_cy", pad["y"]))


def _add_examples(examples, via, pad, d):
    for via_label in via["labels"]:
        for pad_label in pad["labels"]:
            if len(examples) >= 20:
                return
            examples.append((via_label, pad_label, d))


def _via_layers_state(layers):
    """盘中孔层数口径（v1.02 官网核对 2026-12-16 / 2026-12-22）。

    - "free6"：6 层及以上。官网 2026-12-16 通知「嘉立创在 6 层及以上
      的所有板子中全部采用盘中孔制作」「6 层板沉金+盘中孔免费打样」，
      2026-05-16 页「6 层板含沉金+盘中孔工艺」「盘中孔（树脂塞孔+
      电镀盖帽）免费」→ 盘中孔是标配，不构成废券项；
    - "charged"：双面/四层。官网 2026-12-22 通知称
      「双面、四层板树脂塞孔+电镀盖帽盘中孔」为收费服务项并暂停
      接单 → 免费券失效（废券级）；
    - "unknown"：单层、3/5 层、>32、非法/缺失层数，口径未核对。
    """
    val = None
    if isinstance(layers, bool) or layers is None:
        return "unknown"
    if isinstance(layers, int):
        val = layers
    elif isinstance(layers, float) and math.isfinite(layers) \
            and layers.is_integer():
        val = int(layers)
    elif isinstance(layers, str) and layers.strip().isdigit():
        val = int(layers.strip())
    if val is None or val < 1 or val > 32:
        return "unknown"
    if val >= 6:
        return "free6"
    if val in (2, 4):
        return "charged"
    return "unknown"


def check_via_in_pad(data, layers=None) -> list[dict]:
    """对含 pads/vias 的 IR/JSON dict 做盘中孔几何判定。

    返回 findings 列表；data 无 pads 且无 vias 键时返回 []
    （无几何输入，不表态——调用方保留原有灰灯/自报语义）。
    v1.02：完全落入焊盘的结论按层数分档（_via_layers_state）：
    6 层及以上 green（标配免费）、双面/四层 red（收费项、暂停接单）、
    其它灰灯待确认；layers 参数由调用方传板子层数，缺省读
    data["layers"]。
    """
    if not isinstance(data, dict) or ("pads" not in data
                                      and "vias" not in data):
        return []
    layer_src = layers if layers is not None else data.get("layers")
    layers_state = _via_layers_state(layer_src)
    pads_raw, vias_raw = data.get("pads"), data.get("vias")
    problems = []
    if not isinstance(pads_raw, list):
        problems.append("无 pads 焊盘几何")
        pads_raw = []
    if not isinstance(vias_raw, list):
        problems.append("无 vias 过孔几何")
        vias_raw = []
    layer_count = None
    if isinstance(layer_src, bool):
        layer_count = None
    elif isinstance(layer_src, int):
        layer_count = layer_src
    elif isinstance(layer_src, float) and math.isfinite(layer_src) \
            and layer_src.is_integer():
        layer_count = int(layer_src)
    elif isinstance(layer_src, str) and layer_src.strip().isdigit():
        layer_count = int(layer_src.strip())
    pads, pad_bad = _parse_shapes(
        pads_raw, "pad",
        allow_instance_rects=data.get("geometry_complete") is False,
        layer_count=layer_count)
    vias, via_bad = _parse_shapes(vias_raw, "via", layer_count=layer_count)
    if pad_bad:
        problems.append(f"{pad_bad} 个焊盘缺坐标/半径")
    if via_bad:
        problems.append(f"{via_bad} 个过孔缺坐标/孔半径")
    if data.get("geometry_complete") is False:
        problems.append("几何提取不完整（geometry_complete=false）")
    span_unknown_count = sum(1 for v in vias if v.get("span_unknown"))
    if span_unknown_count:
        problems.append(
            f"{span_unknown_count} 个过孔 span 未知/未定版，未按贯穿层配对")

    findings = []
    if pads and vias:
        summary = _overlap_summary(pads, vias)
        full_count = summary["full_count"]
        partial_count = summary["partial_count"]
        at_least = "至少 " if summary["truncated"] or any(p["rect"] for p in pads) else ""
        if summary["truncated"]:
            problems.append(
                "几何配对规模超审查预算，未查完（计数为下限）")
        if full_count:
            examples = "、".join(
                f"{v}∈{p}" for v, p, _
                in summary["full_examples"][:5])
            if layers_state == "free6":
                findings.append(_finding(
                    "green", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
                    f"检出 {at_least}{full_count} 处过孔完全落入焊盘"
                    f"（{examples}）：{layer_src if isinstance(layer_src, (int, str)) else '≥6'} "
                    "层板免费打样标配沉金+盘中孔，盘中孔（树脂塞孔+"
                    "电镀盖帽）免费，不构成废券项"
                    "（官网核对 2026-12-16 / 2026-05-16）",
                    "无需改板；按 6 层券条件（1.6mm、绿油、≤10cm、"
                    "5 片、不拼板、沉金面积 ≤20%）下单",
                    "none",
                    via_in_pad_count=full_count))
            elif layers_state == "charged":
                findings.append(_finding(
                    "red", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
                    f"检出 {at_least}{full_count} 处过孔完全落入焊盘"
                    f"（{examples}）；双面/四层板盘中孔属收费服务项"
                    "（官网 2026-12-22 通知暂停接单），"
                    "免费券失效【废券级】",
                    "改走线把过孔移出焊盘，或改 6 层板（盘中孔免费"
                    "标配）/接受付费",
                    "voucher_void",
                    via_in_pad_count=full_count,
                    via_in_pad_pairs=[{"via": v, "pad": p,
                                       "center_distance_mm": round(d, 6)}
                                      for v, p, d
                                      in summary["full_examples"][:20]]))
            else:
                findings.append(_finding(
                    "unknown", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
                    f"检出 {at_least}{full_count} 处过孔完全落入焊盘"
                    f"（{examples}），但层数口径待确认（仅 6 层及以上"
                    "免费标配、双面/四层收费已核对；当前 "
                    f"layers={layer_src!r}），不判红不假绿",
                    "声明板子层数（layers）后复检",
                    "unknown", via_in_pad_count=full_count))
            if layers_state == "charged":
                if summary["full_filled_unknown"]:
                    findings.append(_finding(
                        "unknown", "PCB-VIA-IN-PAD-FILL", "盘中孔填孔状态",
                        f"{summary['full_filled_unknown']} 处盘中孔的"
                        "填孔/塞孔状态未知（工程数据未标注 filled），"
                        "工艺路线与费用待确认",
                        "在 EDA/下单页确认是否填孔（树脂塞孔/电镀填平）",
                        "unknown"))
                elif summary["full_filled_known"] == full_count:
                    findings.append(_finding(
                        "yellow", "PCB-VIA-IN-PAD-FILL", "盘中孔填孔状态",
                        "盘中孔均标注已填孔；填孔本身是特殊工艺，"
                        "免费券口径以当期下单页为准",
                        "下单页确认填孔工艺费用", "surcharge"))
        if summary["duplicate_hole_count"]:
            examples = "、".join(
                f"{v}∈{p}原孔" for v, p, _ in
                summary["duplicate_hole_examples"][:5])
            findings.append(_finding(
                "unknown", "PCB-VIA-IN-PAD-DUPLICATE-DRILL",
                "盘中孔（与 PTH 原孔重合）",
                f"检出 {summary['duplicate_hole_count']} 处过孔钻位于 "
                f"PTH 焊盘原孔内（{examples}）：钻孔重合不等于盘中铜接触，"
                "不能按盘中孔判 VIP，需确认孔用途/工艺",
                "核对该孔是否为独立过孔或 PTH 原孔重复钻后复检",
                "unknown",
                via_duplicate_hole_count=summary["duplicate_hole_count"]))
        if summary["hole_overlap_count"]:
            examples = "、".join(
                f"{v}∩{p}孔边" for v, p, _ in
                summary["hole_overlap_examples"][:5])
            findings.append(_finding(
                "unknown", "PCB-VIA-IN-PAD-HOLE-OVERLAP",
                "盘中孔（孔边界相交）",
                f"检出 {summary['hole_overlap_count']} 处过孔钻与 PTH "
                f"原孔边界相交/部分咬边（{examples}），"
                "不能按完整重复钻或盘中铜接触判红/绿，需实际孔形/工艺确认",
                "核对孔形、孔心与是否允许孔边相接后复检", "unknown",
                via_hole_overlap_count=summary["hole_overlap_count"]))
        if summary["hole_unknown_count"]:
            examples = "、".join(
                f"{v}∈{p}孔形未知" for v, p, _ in
                summary["hole_unknown_examples"][:5])
            findings.append(_finding(
                "unknown", "PCB-VIA-IN-PAD-HOLE-UNKNOWN",
                "盘中孔（PTH 原孔几何不全）",
                f"检出 {summary['hole_unknown_count']} 处过孔与 PTH 焊盘"
                f"原孔形/孔心/端点/槽宽缺失或矛盾（{examples}），"
                "不能判定重复钻还是盘中铜接触，保持灰灯不假红不假绿",
                "补齐真实孔心、孔形、槽端点和有效铜环后复检", "unknown",
                via_hole_unknown_count=summary["hole_unknown_count"]))
        if partial_count:
            examples = "、".join(
                f"{v}∩{p}" for v, p, _
                in summary["partial_examples"][:5])
            findings.append(_finding(
                "yellow", "PCB-VIA-PAD-OVERLAP", "过孔与焊盘部分重叠",
                f"检出 {at_least}{partial_count} 处过孔与焊盘"
                f"部分重叠（{examples}），孔咬入焊盘边缘，"
                "焊接与工艺风险",
                "把过孔移出焊盘或拉开间距后复检", "unknown",
                overlap_count=partial_count))
    if problems:
        findings.append(_finding(
            "unknown", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
            "盘中孔几何判定数据不全：" + "；".join(problems) +
            "，未检出不等于没有，结论待确认",
            "补齐 pads/vias 坐标与半径（或待解析器字段定版）后复检",
            "unknown"))
    elif not findings:
        findings.append(_finding(
            "green", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
            f"几何判定完成：{len(vias)} 个过孔与 {len(pads)} 个焊盘"
            "无完全落入/部分重叠，无盘中孔"))
    return findings


def merge_via_findings(results, geometry):
    """把几何判定并入 check() 结果。

    geometry 为空（无几何输入）原样返回。几何有结论时去掉
    check() 的「盘中孔状态无法确认」占位灰灯；但用户自报
    via_in_pad=true 的红灯保留——自报与几何不一致时两边都摆
    在报告里，不互相洗白。
    """
    if not geometry:
        return results
    kept = [r for r in results
            if not (r.get("rule_id") == "PCB-VIA-IN-PAD"
                    and r.get("level") == "unknown")]
    return kept + geometry


# ---------------------------------------------------------- v0.75 候选层
# 盘中孔几何候选（旁证）：与上面 check_via_in_pad 的显式
# 几何判定分开。候选来自焊盘/过孔坐标的防御性推断，
# 字段布局未逐字段定版（待 dot 真机样本），所以：
# - 只有调用方显式声明 geometry_complete=True 且坐标
#   单位明确（mm/mil）时才计算；完整性/单位不明、任一
#   条目畸形/别名冲突/标识重复一律 status="unknown"，
#   不给计数、不挑子集算一个好看的数；
# - 候选恒 candidate_only=True、feeds_coupon=False，
#   永不直接喂券判定（不产生红灯/voucher_void）；
# - 与声明 via_in_pad 冲突报黄灯提示核对，一致不另报，
#   无声明报灰灯（候选不能拿来放行或定罪）。

_UNIT_TO_MM = {
    "mm": 1.0, "millimeter": 1.0, "millimeters": 1.0,
    "millimetre": 1.0, "millimetres": 1.0, "毫米": 1.0,
    "mil": 0.0254, "mils": 0.0254, "密耳": 0.0254,
}


def normalize_unit(val):
    """坐标单位归一（NFKC 全角 ㎜/ｍｍ/ＭＩＬ 同口径）；
    只认 mm/mil 系，未知返回 None 不猜。"""
    if not isinstance(val, str):
        return None
    text = unicodedata.normalize("NFKC", val).strip().lower()
    return text if text in _UNIT_TO_MM else None


def _strict_num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, int) and abs(val) >= 10 ** 15:
        return None
    num = float(val)
    return num if math.isfinite(num) else None


def _canonical_label(val):
    text = unicodedata.normalize("NFKC", str(val))
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    text = text.strip().upper()
    if text.startswith("+"):
        text = text[1:]
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".")[0]
    return re.sub(r"\d+", lambda m: m.group(0).lstrip("0") or "0",
                  text)


def _alias_values(obj, plain_keys, mm_keys, factor):
    """收集同一量的全部别名写法并换算 mm；plain 键按声明
    单位、*_mm 键恒 mm。任一写法畸形或多写法不一致
    返回 None（不取先到者冒充）。"""
    values = []
    for key in plain_keys:
        if key in obj and obj[key] is not None:
            num = _strict_num(obj[key])
            if num is None:
                return None
            values.append(num * factor)
    for key in mm_keys:
        if key in obj and obj[key] is not None:
            num = _strict_num(obj[key])
            if num is None:
                return None
            values.append(num)
    if not values:
        return None
    if max(values) - min(values) > EPS + 1e-9 * max(
            abs(v) for v in values):
        return None
    return values[0]


def _alias_state(obj, plain_keys, mm_keys, factor):
    """(值, 是否出现过任一别名)：区分缺失与畸形——
    半径合法但直径写成垃圾时曾把畸形直径当缺失、
    照常给候选计数（v0.76）。"""
    present = any(k in obj and obj[k] is not None
                  for k in plain_keys + mm_keys)
    return _alias_values(obj, plain_keys, mm_keys, factor), present


def _strict_circles(items, kind, factor):
    """严格解析候选几何；返回 (circles, reasons)。任一
    条目畸形即记 reason，调用方整体降 unknown。"""
    circles, reasons, labels = [], [], {}
    explicit_keys = set()
    for obj in items:
        if isinstance(obj, dict):
            raw = _first(obj, "name", "id", "designator")
            if isinstance(raw, str) and raw.strip() \
                    and len(raw) <= 200:
                explicit_keys.add(_canonical_label(raw))
    for idx, obj in enumerate(items):
        if not isinstance(obj, dict):
            reasons.append(f"malformed_{kind}_entry")
            continue
        x = _alias_values(obj, ("x",), ("x_mm",), factor)
        y = _alias_values(obj, ("y",), ("y_mm",), factor)
        if kind == "pad":
            r, r_present = _alias_state(
                obj, ("radius", "pad_radius"),
                ("radius_mm", "pad_radius_mm"), factor)
            d, d_present = _alias_state(
                obj, ("diameter", "pad_diameter"),
                ("diameter_mm", "pad_diameter_mm"), factor)
        else:
            r, r_present = _alias_state(
                obj, ("hole_radius", "radius", "via_radius"),
                ("hole_radius_mm", "radius_mm", "via_radius_mm"),
                factor)
            d, d_present = _alias_state(
                obj, ("hole_diameter", "drill", "diameter"),
                ("hole_diameter_mm", "drill_mm", "diameter_mm"),
                factor)
        if (r_present and r is None) or (d_present and d is None):
            reasons.append(f"malformed_{kind}_size")
            continue
        if d is not None:
            if r is not None and abs(2 * r - d) > EPS:
                reasons.append(f"conflicting_{kind}_size")
                continue
            r = d / 2
        if x is None or y is None or r is None:
            reasons.append(f"missing_or_conflicting_{kind}_geometry")
            continue
        if abs(x) > _COORD_LIMIT_MM or abs(y) > _COORD_LIMIT_MM \
                or not _RADIUS_MIN_MM <= r <= _RADIUS_LIMIT_MM:
            reasons.append(f"absurd_{kind}_geometry")
            continue
        code = obj.get("layer_code")
        if code is not None and (isinstance(code, bool)
                                 or not isinstance(code, int)):
            reasons.append(f"malformed_{kind}_layer")
            continue
        name = obj.get("layer")
        if name is not None and not isinstance(name, str):
            reasons.append(f"malformed_{kind}_layer")
            continue
        if _layer_conflict(obj):
            reasons.append(f"conflicting_{kind}_layer")
            continue
        if _invalid_layer(obj):
            reasons.append(f"invalid_{kind}_layer")
            continue
        # v1.86（dot 22:36）：候选旁证不得在 span/孔形证据未明时
        # 一律 True/full1；未知 span、PTH/槽孔几何未完整核验一律
        # 保持 unknown，明确证据灰（候选本就 feeds_coupon=False）。
        if kind == "via" and "via_span" in obj:
            if _via_span_profile(obj, None).get("state") == "unknown":
                reasons.append("via_span_unknown")
                continue
        if kind == "pad":
            hole_keys = ("hole_type", "hole_diameter", "hole_diameter_mm",
                         "hole_radius", "hole_radius_mm", "drill_mm",
                         "slot_length_mm", "slot_width_mm",
                         "slot_endpoints_mm", "hole_x_mm", "hole_y_mm")
            if any(k in obj for k in hole_keys):
                reasons.append("pad_hole_geometry_requires_full_check")
                continue
        label = _first(obj, "name", "id", "designator")
        if label is not None:
            # 超大整数 str() 曾崩溃、NaN/inf 曾当标识给
            # 候选（v0.76）；超长标识同样畸形不进报告
            if isinstance(label, bool) \
                    or not isinstance(label, (str, int, float)) \
                    or (isinstance(label, int)
                        and abs(label) >= 10 ** 15) \
                    or (isinstance(label, float)
                        and not math.isfinite(label)) \
                    or (isinstance(label, str)
                        and (not label.strip() or len(label) > 200)):
                reasons.append(f"malformed_{kind}_label")
                continue
            key = _canonical_label(label)
            if key in labels:
                reasons.append(f"duplicate_{kind}_label")
                continue
            labels[key] = idx
            label_text = str(label).strip()
        else:
            # 生成标签避开显式标识（曾与显式「焊盘2」
            # 撞名，pairs 举例分不清谁是谁）
            prefix = "焊盘" if kind == "pad" else "过孔"
            label_text = f"{prefix}{idx + 1}"
            suffix = 1
            while _canonical_label(label_text) in explicit_keys \
                    or _canonical_label(label_text) in labels:
                suffix += 1
                label_text = f"{prefix}{idx + 1}-{suffix}"
            labels[_canonical_label(label_text)] = idx
        circles.append({"x": x, "y": y, "r": r,
                        "layer": _layer(obj),
                        "label": label_text,
                        "filled": None})
    return circles, reasons


def candidate_from_geometry(data):
    """从 pads/vias 坐标防御计算盘中孔候选。

    data 须显式带 geometry_complete=True 与
    coordinate_unit（mm/mil）；缺一即 unknown 不给计数。
    返回候选 dict（恒 candidate_only、feeds_coupon=False、
    layout_unverified=True，待 dot 定版）。"""
    reasons = []
    if not isinstance(data, dict):
        data, reasons = {}, ["geometry_not_object"]
    complete = data.get("geometry_complete")
    if complete is not True:
        reasons.append("geometry_complete_not_declared")
    unit_values = [normalize_unit(data[key])
                   for key in ("coordinate_unit", "unit")
                   if data.get(key) is not None]
    unit = unit_values[0] if unit_values else None
    if unit is None:
        reasons.append("coordinate_unit_unknown")
    elif any(u is None or _UNIT_TO_MM[u] != _UNIT_TO_MM[unit]
             for u in unit_values):
        # coordinate_unit=mm 与 unit=mil 并存曾静默取
        # 先到者，坐标按错单位换算给候选（v0.76）
        reasons.append("coordinate_unit_conflict")
        unit = None
    pads_raw, vias_raw = data.get("pads"), data.get("vias")
    if not isinstance(pads_raw, list):
        reasons.append("pads_missing")
        pads_raw = []
    if not isinstance(vias_raw, list):
        reasons.append("vias_missing")
        vias_raw = []
    pads = vias = []
    if unit is not None:
        factor = _UNIT_TO_MM[unit]
        pads, pad_reasons = _strict_circles(pads_raw, "pad", factor)
        vias, via_reasons = _strict_circles(vias_raw, "via", factor)
        reasons.extend(pad_reasons + via_reasons)
    base = {"kind": "via_in_pad_candidate",
            "geometry_complete": complete is True,
            "coordinate_unit": unit,
            "pad_count": len(pads_raw), "via_count": len(vias_raw),
            "candidate_only": True, "feeds_coupon": False,
            "layout_unverified": True}
    if reasons:
        return {**base, "status": "unknown", "via_in_pad": None,
                "full_count": None, "partial_count": None,
                "pairs": [], "unknown_reasons": sorted(set(reasons))}
    summary = _overlap_summary(pads, vias)
    if summary["truncated"]:
        return {**base, "status": "unknown", "via_in_pad": None,
                "full_count": None, "partial_count": None,
                "pairs": [],
                "unknown_reasons": ["geometry_pair_budget_exceeded"]}
    return {**base, "status": "candidate",
            "via_in_pad": summary["full_count"] > 0,
            "full_count": summary["full_count"],
            "partial_count": summary["partial_count"],
            "pairs": [{"via": v, "pad": p,
                       "center_distance_mm": round(d, 6)}
                      for v, p, d in summary["full_examples"][:20]],
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """复核候选 dict 自洽性（不信任 status 自称）；
    齐全自洽返回 (via_bool, full, partial)，否则 None。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("status") != "candidate" \
            or candidate.get("kind") != "via_in_pad_candidate" \
            or candidate.get("geometry_complete") is not True \
            or normalize_unit(candidate.get("coordinate_unit")) is None \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True \
            or candidate.get("unknown_reasons") not in ([], ()):
        return None
    counts = {}
    for key in ("pad_count", "via_count", "full_count",
                "partial_count"):
        val = candidate.get(key)
        if isinstance(val, bool) or not isinstance(val, int) \
                or val < 0 or val > 100_000_000:
            return None
        counts[key] = val
    # 计数不得超过焊盘×过孔总对数：1×1 几何伪造
    # full_count=100/partial=999999 曾复核通过、与
    # 声明一致时静默放行（v0.76）
    if counts["full_count"] + counts["partial_count"] \
            > counts["pad_count"] * counts["via_count"]:
        return None
    via = candidate.get("via_in_pad")
    if not isinstance(via, bool) \
            or via != (counts["full_count"] > 0):
        return None
    if counts["full_count"] and (not counts["pad_count"]
                                 or not counts["via_count"]):
        return None
    pairs = candidate.get("pairs")
    if not isinstance(pairs, list) \
            or len(pairs) != min(counts["full_count"], 20):
        return None
    seen_pairs = set()
    for pair in pairs:
        if not isinstance(pair, dict) \
                or not isinstance(pair.get("via"), str) \
                or not pair["via"].strip() \
                or len(pair["via"]) > 200 \
                or not isinstance(pair.get("pad"), str) \
                or not pair["pad"].strip() \
                or len(pair["pad"]) > 200:
            return None
        pair_key = (_canonical_label(pair["via"]),
                    _canonical_label(pair["pad"]))
        if pair_key in seen_pairs:
            return None
        seen_pairs.add(pair_key)
        dist = _strict_num(pair.get("center_distance_mm"))
        if dist is None or dist < 0 \
                or dist > 2 * _RADIUS_LIMIT_MM:
            return None
    return via, counts["full_count"], counts["partial_count"]


def candidate_finding(candidate, declared=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；与声明 via_in_pad 冲突黄灯；
    无声明灰灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown。"""
    item = "盘中孔几何候选"
    validated = _validated_candidate(candidate)
    if validated is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "盘中孔几何候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；几何完整性/坐标单位未显式确认前不计算"
                   "候选，候选不喂券判定")
        return _finding("unknown", "PCB-VIA-IN-PAD-CANDIDATE",
                        item, detail,
                        "补齐显式完整焊盘/过孔几何与坐标单位，"
                        "或声明 via_in_pad 后复检", "unknown")
    via, full, partial = validated
    if declared is not None and not isinstance(declared, bool):
        return _finding(
            "unknown", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"声明 via_in_pad 数据非法（{type(declared).__name__}），与几何"
            f"候选（完全落入 {full} 处）无法比对，待确认；"
            "候选不喂券判定",
            "把 via_in_pad 声明为 true/false 后复检", "unknown")
    if declared is None:
        return _finding(
            "unknown", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"几何候选：过孔完全落入焊盘 {full} 处、部分重叠 "
            f"{partial} 处（旁证，未定版）；无声明 via_in_pad "
            "可比对，候选不喂券判定，不能据此放行或定罪",
            "在 EDA 里确认盘中孔后声明 via_in_pad 复检",
            "unknown")
    if via != declared:
        return _finding(
            "yellow", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"几何候选与声明不一致：候选完全落入 {full} 处"
            f"（via_in_pad 候选={str(via).lower()}），声明 "
            f"via_in_pad={str(declared).lower()}；候选只是"
            "几何旁证（焊盘形状/层跨度/字段布局未定版都"
            "可能让候选不等于真实盘中孔），不取候选冒充"
            "声明，券判定仍只按声明值",
            "核对 EDA 盘中孔与声明后再投板", "unknown")
    return None
