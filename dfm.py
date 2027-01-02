"""CouponGuard DFM 几何检查（v0.7 原型）。

四条几何规则，公式（坐标原点为板框一角，单位 mm）：
- DFM-VIP-01 盘中孔孔边距：d_edge = min(x, W-x, y, H-y) - r_hole
- DFM-AR-01  过孔环宽：annular = (D_pad - D_hole)/2 - |e|（e 同心偏移）
- DFM-SMB-01 阻焊桥：bridge = dist(c1, c2) - (r1+o1) - (r2+o2)
  （r 为焊盘半径，o 为阻焊开窗外扩量）
- DFM-FID-01 MARK 点：直径 / 板边距 / 数量与对角分布 / 开窗直径四子项

阈值纪律（重要）：本模块不内置任何阈值数字——嘉立创当期工艺阈值
尚未逐条对官网核对，编造阈值会给出假结论。strict 默认模式下，
阈值未核对（thresholds 未传或 verified 不为 True）时输出
⚪ GRAY(UNVERIFIED_RULE) 并阻断绿灯，只报告实测值；调用方显式
传入经核对的阈值后才判定红/黄/绿：

    check_dfm(ir, thresholds={
        "DFM-VIP-01": {"threshold_mm": 0.3, "verified": True,
                       "source": "核对来源说明"},
        "DFM-FID-01": {"verified": True, "diameter_mm": ...,
                       "edge_mm": ..., "min_count": ...,
                       "opening_diameter_mm": ...},
    })

判定（最小净距类）：实测 < T-EPS 红，|实测-T| <= EPS 黄（临界），
实测 > T+EPS 绿。EPS = 1e-6mm，只吸收浮点表示误差。

输入 BoardIR 风格 dict（JSON 输入同构）：
- board: {width_mm, height_mm}（或顶层 width_mm/height_mm）
- holes / vias: [{name, x_mm, y_mm, hole_diameter_mm,
  pad_diameter_mm, eccentricity_mm, in_pad}]；任一孔带 in_pad 字段时
  只查 in_pad 为真的孔（盘中孔），都不带时查全部孔
- pads: [{name, x_mm, y_mm, pad_diameter_mm, hole_diameter_mm,
  eccentricity_mm}]（环宽；holes 中带 pad_diameter_mm 的也参与）
- mask_openings: [{id, side(top/bottom), x_mm, y_mm, shape(CIRCLE/RECT),
  radius_mm/pad_radius_mm 或 width_mm/height_mm, expansion_mm}]
  （v1.85：仅同面配对；唯一 id/明示 side/真实 shape 缺失或矛盾→灰）
- fiducials: [{name, x_mm, y_mm, diameter_mm, opening_diameter_mm}]

字段缺失/非法时对应规则 ⚪ 灰灯，reason 枚举：
MISSING_HOLE_GEOMETRY / MISSING_PAD_DIAMETER /
MISSING_SOLDER_MASK_OPENING / MISSING_FIDUCIAL_DATA，阻断绿灯。
列表显式为空表示该类对象不存在，规则不适用（绿）；键缺失才是灰灯。
当前 .eprj3 解析器尚未提取上述几何字段，工程输入启用 --checks dfm
时报灰灯说明缺什么，绝不假绿。
"""
import math

EPS = 1e-6  # mm，浮点边界容差

REASON_MISSING_HOLE = "MISSING_HOLE_GEOMETRY"
REASON_MISSING_PAD = "MISSING_PAD_DIAMETER"
REASON_MISSING_MASK = "MISSING_SOLDER_MASK_OPENING"
REASON_MISSING_FID = "MISSING_FIDUCIAL_DATA"
REASON_UNVERIFIED = "UNVERIFIED_RULE"


def _finding(level, rule_id, item, detail, advice="", reason=None,
             measured_mm=None):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown" if level == "unknown" else "none",
            "reason": reason, "measured_mm": measured_mm}


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) else None


def _pos(val):
    num = _num(val)
    return num if num is not None and num > 0 else None


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _xy(obj):
    return (_num(_first(obj, "x_mm", "x")), _num(_first(obj, "y_mm", "y")))


def _label(obj, idx, prefix):
    return str(_first(obj, "name", "id", "designator") or f"{prefix}{idx + 1}")


def _board_size(ir):
    board = ir.get("board") if isinstance(ir.get("board"), dict) else {}
    w = _pos(_first(board, "width_mm") or ir.get("width_mm"))
    h = _pos(_first(board, "height_mm") or ir.get("height_mm"))
    return w, h


def _list_field(ir, *keys):
    """返回 (dict 列表, 是否存在该键, 非法条目数)。
    非法条目不再静默丢弃（v0.9：holes=[123] 曾变绿），
    调用方据 bad>0 报灰灯。"""
    for key in keys:
        if key in ir:
            val = ir[key]
            if isinstance(val, list):
                good = [v for v in val if isinstance(v, dict)]
                return good, True, len(val) - len(good)
            return [], False, 0
    return [], False, 0


def _threshold(thresholds, rule_id, *value_keys):
    """取经核对阈值；未传/未 verified/非法一律返回 None（strict 灰灯）。"""
    if not isinstance(thresholds, dict):
        return None
    entry = thresholds.get(rule_id)
    if not isinstance(entry, dict) or entry.get("verified") is not True:
        return None
    vals = []
    for key in value_keys:
        if key not in entry:
            continue
        val = _num(entry.get(key))
        if val is None or val < 0:  # 畸形/负阈值不得回退取下一别名
            return None
        vals.append(val)
    if not vals:
        return None
    # v1.97（dot 00:32）：threshold_mm 与 value 同时 verified 但数值冲突
    # 不得任取首值；权威阈值冲突统一灰，保留原几何实测。
    if len(vals) > 1 and any(abs(v - vals[0]) > EPS for v in vals[1:]):
        return None
    return vals[0]


def _judge(measured, threshold):
    """最小净距类判定：<T 红，=T 临界黄，>T 绿。"""
    if measured < threshold - EPS:
        return "red"
    if measured <= threshold + EPS:
        return "yellow"
    return "green"


def _unverified(rule_id, item, measured_desc, measured_mm=None):
    return _finding(
        "unknown", rule_id, item,
        f"实测{measured_desc}；阈值未经官方核对（strict 模式），"
        "不判定红黄绿，阻断绿灯",
        "对嘉立创官网当期工艺页核对阈值后，以 verified 阈值复检",
        reason=REASON_UNVERIFIED, measured_mm=measured_mm)


def _worst(candidates):
    """candidates: [(实测值, 标签)]，返回最小者。"""
    return min(candidates, key=lambda c: c[0])


# ---------------------------------------------------------------- DFM-VIP-01
def _check_vip(ir, thresholds):
    rule_id, item = "DFM-VIP-01", "盘中孔孔边距"
    holes, present, bad = _list_field(ir, "holes", "vias")
    if not present:
        return [_finding("unknown", rule_id, item,
                         "无 holes/vias 几何字段，盘中孔孔边距待确认",
                         "解析器提取孔位几何或用 JSON 补齐后复检",
                         reason=REASON_MISSING_HOLE)]
    if bad:
        return [_finding("unknown", rule_id, item,
                         f"{bad} 条孔记录格式非法，未参与检查，孔边距待确认",
                         "修复 holes 数据后复检", reason=REASON_MISSING_HOLE)]
    # Nominal source geometry is not evidence that a hole is in a component
    # pad. In particular a native SUTURE with unresolved span is not a VIP.
    # Keep the existing checks on independent legacy/explicit hole records.
    source_only_count = sum(
        h.get("evidence_grade") == "source_nominal_geometry_only" for h in holes)
    if source_only_count:
        holes = [h for h in holes
                 if h.get("evidence_grade") != "source_nominal_geometry_only"]

    def source_only_gray():
        return _finding("unknown", rule_id, item,
            f"{source_only_count} 个孔仅有源名义几何，盘中孔身份/跨度未核实；"
            "不计算其盘中孔边距", "核对实际焊盘与过孔层跨度后复检",
            reason=REASON_MISSING_HOLE)

    if any("in_pad" in h or "via_in_pad" in h for h in holes):
        holes = [h for h in holes
                 if h.get("in_pad") is True or h.get("via_in_pad") is True]
    if not holes:
        if source_only_count:
            return [source_only_gray()]
        return [_finding("green", rule_id, item, "无盘中孔，本规则不适用")]
    w, hgt = _board_size(ir)
    if w is None or hgt is None:
        return [_finding("unknown", rule_id, item,
                         "板框宽高缺失，无法计算孔心到板边净距",
                         "补齐板框尺寸后复检", reason=REASON_MISSING_HOLE)]
    measured = []
    for idx, hole in enumerate(holes):
        x, y = _xy(hole)
        dia = _pos(_first(hole, "hole_diameter_mm", "drill_mm",
                          "diameter_mm", "hole_mm"))
        if x is None or y is None or dia is None:
            return [_finding(
                "unknown", rule_id, item,
                f"{_label(hole, idx, '孔')} 缺坐标或孔径，孔边距待确认",
                "补齐孔位几何后复检", reason=REASON_MISSING_HOLE)]
        d_edge = min(x, w - x, y, hgt - y) - dia / 2
        measured.append((d_edge, _label(hole, idx, "孔")))
    worst, label = _worst(measured)
    t = _threshold(thresholds, rule_id, "threshold_mm", "value", "min_mm")
    if t is None:
        return [_unverified(rule_id, item,
                            f"最小孔边距 {worst:.4f}mm（{label}）", worst)]
    level = _judge(worst, t)
    detail = (f"最小孔边距 {worst:.4f}mm（{label}，共 {len(measured)} 个盘中孔），"
              f"核对阈值 {t:g}mm")
    advice = "盘中孔内移或改走线避开焊盘" if level != "green" else ""
    result = [_finding(level, rule_id, item, detail, advice, measured_mm=worst)]
    # An otherwise green finding may describe only independently supported
    # holes, not the withheld nominal candidates. Keep the former receipt
    # alongside explicit uncertainty, never hide a measured true red.
    if source_only_count and level == "green":
        result.append(source_only_gray())
    return result


# ----------------------------------------------------------------- DFM-AR-01
def _check_annular(ir, thresholds):
    rule_id, item = "DFM-AR-01", "过孔环宽"
    pads, pads_present, pads_bad = _list_field(ir, "pads")
    holes, holes_present, holes_bad = _list_field(ir, "holes", "vias")
    candidates_src = [(p, i, "焊盘") for i, p in enumerate(pads)] + \
                     [(h, i, "孔") for i, h in enumerate(holes)
                      if _first(h, "pad_diameter_mm", "pad_mm") is not None]
    if pads_bad or holes_bad:
        return [_finding("unknown", rule_id, item,
                         f"{pads_bad + holes_bad} 条焊盘/孔记录格式非法，"
                         "未参与检查，环宽待确认",
                         "修复 pads/holes 数据后复检",
                         reason=REASON_MISSING_PAD)]
    if not pads_present and not candidates_src:
        return [_finding("unknown", rule_id, item,
                         "无 pads/holes 焊盘几何字段，环宽待确认",
                         "解析器提取焊盘几何或用 JSON 补齐后复检",
                         reason=REASON_MISSING_PAD)]
    if not candidates_src:
        return [_finding("green", rule_id, item, "无带孔焊盘，本规则不适用")]
    measured = []
    for obj, idx, prefix in candidates_src:
        d_pad = _pos(_first(obj, "pad_diameter_mm", "pad_mm"))
        d_hole = _pos(_first(obj, "hole_diameter_mm", "drill_mm",
                             "diameter_mm", "hole_mm"))
        if d_pad is None or d_hole is None:
            return [_finding(
                "unknown", rule_id, item,
                f"{_label(obj, idx, prefix)} 缺焊盘直径或孔径，环宽待确认",
                "补齐焊盘/孔径后复检", reason=REASON_MISSING_PAD)]
        ecc_raw = _first(obj, "eccentricity_mm", "offset_mm",
                         "eccentricity")
        ecc = _num(ecc_raw)
        if ecc_raw is not None and ecc is None:
            return [_finding(
                "unknown", rule_id, item,
                f"{_label(obj, idx, prefix)} 同心偏移数据非法，环宽待确认",
                "补齐合法 eccentricity_mm 后复检",
                reason=REASON_MISSING_PAD)]
        annular = (d_pad - d_hole) / 2 - abs(ecc or 0.0)
        measured.append((annular, _label(obj, idx, prefix)))
    worst, label = _worst(measured)
    t = _threshold(thresholds, rule_id, "threshold_mm", "value", "min_mm")
    if t is None:
        return [_unverified(rule_id, item,
                            f"最小环宽 {worst:.4f}mm（{label}）", worst)]
    level = _judge(worst, t)
    detail = (f"最小环宽 {worst:.4f}mm（{label}，共 {len(measured)} 个），"
              f"核对阈值 {t:g}mm")
    advice = "加大焊盘或减小钻孔" if level != "green" else ""
    return [_finding(level, rule_id, item, detail, advice,
                     measured_mm=worst)]


# ---------------------------------------------------------------- DFM-SMB-01
_MASK_LIMIT_MM = 1e6


def _mask_alias_num(obj, keys, *, positive=False, nonneg=False):
    """同一语义多个别名：非法/超范围/互相冲突 -> (None, error)。"""
    vals = []
    for key in keys:
        if key in obj and obj[key] is not None:
            val = _num(obj[key])
            if val is None:
                return None, f"{key} 非数值"
            if abs(val) > _MASK_LIMIT_MM:
                return None, f"{key} 超出安全范围"
            if positive and val <= 0:
                return None, f"{key} 非正"
            if nonneg and val < 0:
                return None, f"{key} 为负"
            vals.append((key, val))
    if not vals:
        return None, None
    if len(vals) > 1 and any(abs(v - vals[0][1]) > EPS
                             for _, v in vals[1:]):
        return None, "别名冲突:" + "/".join(k for k, _ in vals)
    return vals[0][1], None


def _mask_opening_id(op):
    vals = []
    for key in ("id", "name", "designator", "ref"):
        if key in op and op[key] is not None:
            raw = op[key]
            if not isinstance(raw, str) or not raw.strip():
                return None, f"{key} 缺失/空白/非字符串"
            vals.append((key, raw))
    if not vals:
        return None, "缺唯一 id/name"
    # v1.99.23（dot 01:33 SMB）：同记录等义 alias（id/name/ref）首尾
    # 空白可规范化全等取 trim 值；单 alias 带空白仍畸形；trim 后不等
    # 仍判别名冲突。
    if any(raw != raw.strip() for _, raw in vals) and len(vals) < 2:
        return None, f"{vals[0][0]} 缺失/空白/非字符串"
    norm = [raw.strip() for _, raw in vals]
    if len(set(norm)) > 1:
        return None, "id/name 别名冲突"
    return norm[0], None


def _mask_side(op):
    vals = []
    for key in ("side", "board_side"):
        if key in op and op[key] is not None:
            raw = op[key]
            if not isinstance(raw, str):
                return None, f"{key} 非字符串"
            norm = " ".join(raw.strip().lower().split())
            if norm not in ("top", "bottom"):
                return None, f"{key} 未知板面"
            vals.append(norm)
    layer_raw = op.get("layer")
    if isinstance(layer_raw, str):
        lraw = layer_raw.strip().lower()
        if lraw in ("top", "bottom"):
            if vals and any(v != lraw for v in vals):
                return None, "side/board_side 与 layer 冲突"
            if not vals:
                vals.append(lraw)
    if not vals:
        return None, "side 缺失/未知"
    if len(set(vals)) > 1:
        return None, "side/board_side 冲突"
    return vals[0], None


def _mask_opening_shape(op, expansion):
    """返回 (shape_dict, error)。shape_dict: (kind, x, y, r or (w,h))。"""
    x, err = _mask_alias_num(op, ("x_mm", "x"))
    if err:
        return None, err
    y, err = _mask_alias_num(op, ("y_mm", "y"))
    if err:
        return None, err
    if x is None or y is None:
        return None, "缺坐标"
    shape = op.get("shape")
    if shape is not None and not isinstance(shape, str):
        return None, "shape 非字符串"
    norm = shape.strip().upper() if isinstance(shape, str) else ""
    rect_fields = ("width_mm", "height_mm",
                   "rect_width_mm", "rect_height_mm")
    circle_fields = ("radius_mm", "pad_radius_mm",
                     "diameter_mm", "pad_diameter_mm")
    has_rect = any(k in op for k in rect_fields)
    has_circle = any(k in op for k in circle_fields)
    if norm in ("RECT", "RECTANGLE", "SQUARE") or (has_rect and not norm):
        if has_circle:
            return None, "显式矩形与 radius/diameter 圆字段矛盾"
        w, err = _mask_alias_num(op, ("width_mm", "rect_width_mm"),
                                 positive=True)
        if err:
            return None, err
        h, err = _mask_alias_num(op, ("height_mm", "rect_height_mm"),
                                 positive=True)
        if err:
            return None, err
        if w is None or h is None:
            return None, "矩形开窗缺正宽高"
        if norm == "SQUARE" and abs(w - h) > EPS:
            return None, "SQUARE 宽高不等，形状声明矛盾"
        rot_present = any(k in op and op[k] is not None for k in (
            "rotation_deg", "angle_deg", "angle", "rotation"))
        if rot_present:
            angle, err = _mask_alias_num(
                op, ("rotation_deg", "angle_deg", "angle", "rotation"))
            if err:
                return None, f"矩形旋转非法:{err}"
            if angle is None:
                return None, "矩形旋转字段非法"
            if abs(angle) > EPS:
                return None, "矩形开窗含旋转角，仅支持轴对齐"
        ew, eh = w + 2 * expansion, h + 2 * expansion
        if not (math.isfinite(ew) and math.isfinite(eh)) \
                or ew > 2 * _MASK_LIMIT_MM or eh > 2 * _MASK_LIMIT_MM:
            return None, "矩形开窗外扩后尺寸溢出/超限"
        return ("rect", x, y, (ew, eh)), None
    if norm in ("", "CIRCLE", "ROUND"):
        if norm in ("CIRCLE", "ROUND") and has_rect:
            return None, "显式圆与矩形尺寸字段矛盾"
        r, err = _mask_alias_num(op, ("radius_mm", "pad_radius_mm"),
                                 positive=True)
        if err:
            return None, err
        d, err = _mask_alias_num(op, ("diameter_mm", "pad_diameter_mm"),
                                 positive=True)
        if err:
            return None, err
        if r is not None and d is not None and abs(2 * r - d) > EPS:
            return None, "radius 与 diameter 矛盾"
        radius = r if r is not None else (d / 2 if d is not None else None)
        if radius is None:
            return None, "缺半径/直径"
        er = radius + expansion
        if not math.isfinite(er) or er > _MASK_LIMIT_MM:
            return None, "圆开窗外扩后半径溢出/超限"
        return ("circle", x, y, er), None
    if norm == "OVAL":
        return None, "OVAL 开窗形状未支持"
    return None, "未识别开窗形状"


def _mask_pair_gap(s1, s2):
    k1, x1, y1, a1 = s1
    k2, x2, y2, a2 = s2
    if k1 == "circle" and k2 == "circle":
        gap = math.hypot(x1 - x2, y1 - y2) - a1 - a2
    elif k1 == "rect" and k2 == "rect":
        dx = abs(x1 - x2) - (a1[0] + a2[0]) / 2
        dy = abs(y1 - y2) - (a1[1] + a2[1]) / 2
        if dx >= 0 and dy >= 0:
            gap = math.hypot(dx, dy)
        elif dx >= 0:
            gap = dx
        elif dy >= 0:
            gap = dy
        else:
            gap = max(dx, dy)
    else:
        if k1 == "rect":
            k1, x1, y1, a1, k2, x2, y2, a2 = \
                k2, x2, y2, a2, k1, x1, y1, a1
        rr = a1
        w, h = a2
        dx = abs(x1 - x2) - w / 2
        dy = abs(y1 - y2) - h / 2
        if dx > 0 or dy > 0:
            gap = math.hypot(max(dx, 0.0), max(dy, 0.0)) - rr
        else:
            gap = max(dx, dy) - rr
    return gap if math.isfinite(gap) else None


def _mask_alias_canonical_map(val):
    """v1.99.35（dot 01:33 SMB）：等义 alias 列表规范化映射。

    仅当全部记录合法、来源内 id 唯一且可得到 (id -> (side, shape))
    时返回值；否则 None（保守保持原 raw 冲突判定）。
    """
    if not isinstance(val, list):
        return None
    out = {}
    for op in val:
        if not isinstance(op, dict):
            return None
        oid, err = _mask_opening_id(op)
        if err or oid is None:
            return None
        side, err = _mask_side(op)
        if err or side is None:
            return None
        expansion, err = _mask_alias_num(
            op, ("expansion_mm", "mask_expansion_mm",
                 "opening_expansion_mm"), nonneg=True)
        if err or expansion is None:
            return None
        shape, err = _mask_opening_shape(op, expansion)
        if shape is None:
            return None
        if oid in out:
            return None
        out[oid] = (side, shape)
    return out


def _check_mask_bridge(ir, thresholds):
    rule_id, item = "DFM-SMB-01", "阻焊桥"
    alias_present = [(k, ir[k]) for k in (
        "mask_openings", "solder_mask_openings") if k in ir]
    if not alias_present:
        return [_finding("unknown", rule_id, item,
                         "无 mask_openings 阻焊开窗几何字段，阻焊桥待确认",
                         "解析器提取开窗几何或用 JSON 补齐后复检",
                         reason=REASON_MISSING_MASK)]
    # v1.91（dot 23:32）：geometry_complete 必须是布尔 true 才算完整；
    # false/字符串 false/缺失声明而非空开窗时不能绿不适用，保灰。
    incomplete = ("geometry_complete" in ir
                  and ir.get("geometry_complete") is not True)
    problems = []
    if incomplete:
        problems.append("geometry_complete 非布尔 true（不完整），不能判不适用/绿")
    alias_conflict = len(alias_present) > 1 and any(
        v != alias_present[0][1] for _, v in alias_present[1:])
    if alias_conflict:
        # v1.99.35：两个等义 alias 仅记录逆序，或仅 id/name 等已支持
        # 别名表达不同，但合法、来源内 id 唯一且规范化
        # (id -> (side, shape)) 集合完全一致时，不再判别名冲突，
        # 保留真实局部测量（如 .40 红）；任一坏项/重复/真实矛盾仍灰。
        _amaps = [_mask_alias_canonical_map(v) for _, v in alias_present]
        if all(_m is not None for _m in _amaps) and all(
                _m == _amaps[0] for _m in _amaps[1:]):
            alias_conflict = False
    if alias_conflict:
        problems.append("mask_openings/solder_mask_openings 别名冲突/不一致")
    lists = []
    for key, val in alias_present:
        if isinstance(val, list):
            lists.append((key, val))
        else:
            problems.append(f"{key} 非列表")
    if not lists:
        return [_finding(
            "unknown", rule_id, item,
            "阻焊桥待确认：" + "；".join(problems[:8]),
            "修复 mask_openings 数据后复检", reason=REASON_MISSING_MASK)]
    if sum(len(v) for _, v in lists) > 4000:
        return [_finding(
            "unknown", rule_id, item,
            "阻焊开窗超过两两配对上限，待确认",
            "分区域拆分后复检", reason=REASON_MISSING_MASK)]

    # 逐来源逐条验证；任何畸形/重复 id 另列 problem，但不 early-return
    # 吞其他来源可证的独立红。
    parsed_sources = []
    malformed_ids = set()
    for key, items in lists:
        parsed = []
        for idx, op in enumerate(items):
            if not isinstance(op, dict):
                problems.append(f"{key}[{idx + 1}] 不是对象")
                continue
            oid, err = _mask_opening_id(op)
            if oid is None:
                problems.append(f"{key}[{idx + 1}] id非法:{err}")
                # 别名冲突也能识别候选 ID：若其他位置重用真 A/X，须归
                # 歧义剔除，不能把冲突几何当可靠红（v1.98 dot 00:32）。
                for alias_key in ("id", "name", "designator", "ref"):
                    raw_id = op.get(alias_key)
                    if isinstance(raw_id, str) and raw_id.strip():
                        # v1.99.6（dot 01:04）：' A ' 这类仅空白差异 ID
                        # 若协议 trim 后与真 A 同物理，须归歧义降灰，
                        # 不能拿冲突/畸形几何当可靠红；真独立 C 不受
                        # 影响（仅当 valid_ids 中确有该 ID 才剔除）。
                        malformed_ids.add(raw_id.strip())
                continue
            side, err = _mask_side(op)
            if side is None:
                problems.append(f"{key}:{oid} side非法:{err}")
                malformed_ids.add(oid)
                continue
            expansion, err = _mask_alias_num(
                op, ("expansion_mm", "mask_expansion_mm",
                     "opening_expansion_mm"), nonneg=True)
            if err or expansion is None:
                problems.append(f"{key}:{oid} expansion非法:{err or '缺失'}")
                malformed_ids.add(oid)
                continue
            shape, err = _mask_opening_shape(op, expansion)
            if shape is None:
                problems.append(f"{key}:{oid} 几何非法:{err}")
                malformed_ids.add(oid)
                continue
            parsed.append((side, oid, shape))
        parsed_sources.append((key, parsed))

    # 同一来源内重复 id：分组消歧，顺序无关；矛盾几何全部剔除。
    cleaned_sources = []
    ambiguous = set()
    for key, parsed in parsed_sources:
        groups = {}
        for entry in parsed:
            groups.setdefault(entry[1], []).append(entry)
        kept = []
        for oid, entries in groups.items():
            if len(entries) > 1:
                geoms = {(e[0], e[2]) for e in entries}
                if len(geoms) > 1:
                    problems.append(
                        f"{key}:{oid} 同来源重复 id 且几何/板面矛盾，"
                        "分组消歧剔除不判红")
                    ambiguous.add(oid)
                    continue
                problems.append(f"{key}:{oid} 同来源重复 id（几何一致，"
                                "去重后仍参与本来源配对）")
            kept.append(entries[0])
        cleaned_sources.append((key, kept))

    # 可识别同 ID 的畸形记录与有效记录并存：该 ID 归歧义灰剔除，
    # 其他独立对仍保留红。
    valid_ids = {e[1] for _, p in cleaned_sources for e in p}
    for oid in malformed_ids & valid_ids:
        ambiguous.add(oid)
    cleaned_sources = [(k, [e for e in p if e[1] not in ambiguous])
                       for k, p in cleaned_sources]

    # 跨别名同 ID：只剔除矛盾；几何一致则各自来源内仍可参与配对。
    seen = {}
    final_sources = []
    for key, parsed in cleaned_sources:
        final = []
        for entry in parsed:
            side, oid, shape = entry
            geom = (side, shape)
            if oid in ambiguous:
                continue
            if oid in seen:
                if seen[oid] != geom:
                    problems.append(
                        f"跨来源同 id={oid} 几何/板面矛盾，不判红")
                    ambiguous.add(oid)
                    continue
                # 一致同 ID 保留在本来源内参与各自配对（不跨源配对）
            else:
                seen[oid] = geom
            final.append(entry)
        final_sources.append((key, final))
    if ambiguous:
        final_sources = [(k, [e for e in p if e[1] not in ambiguous])
                         for k, p in final_sources]

    norm_pairs = []
    seen_physical = set()
    source_pair_count = 0
    for key, parsed in final_sources:
        measured = {}
        for i in range(len(parsed)):
            for j in range(i + 1, len(parsed)):
                side1, n1, s1 = parsed[i]
                side2, n2, s2 = parsed[j]
                if side1 != side2:
                    continue
                bridge = _mask_pair_gap(s1, s2)
                if bridge is None:
                    problems.append(f"{key}:{n1}-{n2} 净距计算非有限")
                    continue
                measured.setdefault(side1, []).append(
                    (bridge, f"{n1}-{n2}", s1, s2))
        for side in sorted(measured):
            for bridge, label, s1, s2 in measured[side]:
                source_pair_count += 1
                def _canon_shape(v):
                    if isinstance(v, float):
                        return 0.0 if v == 0 else v
                    if isinstance(v, tuple):
                        return tuple(_canon_shape(x) for x in v)
                    if isinstance(v, list):
                        return tuple(_canon_shape(x) for x in v)
                    return v
                geom_key = (side, tuple(sorted(
                    (_canon_shape(s1), _canon_shape(s2)), key=repr)))
                if geom_key in seen_physical:
                    continue
                seen_physical.add(geom_key)
                norm_pairs.append((bridge, f"{side}:{label}"))

    def _unknown_problems():
        return _finding(
            "unknown", rule_id, item,
            "阻焊桥待确认：" + "；".join(problems[:8]),
            "明示唯一 id/side/权威 shape/合法范围；修复后复检",
            reason=REASON_MISSING_MASK)

    # geometry_complete 非布尔 true：整体阻断绿；但来源内可证真红
    # 不吞（red+不完整灰），其他情况保持 unknown。
    if incomplete:
        t_incomplete = _threshold(
            thresholds, rule_id, "threshold_mm", "value", "min_mm")
        if norm_pairs and t_incomplete is not None \
                and _judge(_worst(norm_pairs)[0], t_incomplete) == "red":
            pass
        else:
            # v1.99.3（dot 01:04）：几何不完整/阈值冲突/缺 verified 时
            # 不能提前只回问题灰丢掉局部测量；保留实测 .05 等旁证为灰。
            res = [_unknown_problems()]
            if norm_pairs:
                w_inc, l_inc = _worst(norm_pairs)
                if t_incomplete is not None:
                    # v1.99.10（dot 01:33）：阈值 verified 合法时不得误称
                    # 阈值未核对；单独区分几何完整性灰并保局部测量。
                    res.append(_finding(
                        "unknown", rule_id, item,
                        f"同面最小阻焊桥 {w_inc:.4f}mm（{l_inc}），"
                        "几何提取不完整，仅局部测量不下结论",
                        "补齐无歧义几何声明后复检",
                        reason="SMB_GEOMETRY_INCOMPLETE",
                        measured_mm=w_inc))
                else:
                    res.append(_unverified(
                        rule_id, item,
                        f"同面最小阻焊桥 {w_inc:.4f}mm（{l_inc}），"
                        "几何不完整/阈值未核对，仅局部测量不下结论",
                        w_inc))
            return res
    if not norm_pairs:
        if problems:
            return [_unknown_problems()]
        return [_finding("green", rule_id, item,
                         "验证合法但无同面开窗对（单开窗或 top/bottom 各 ≤1），"
                         "阻焊桥规则不适用；不代表全板或工艺放行")]

    worst, label = _worst(norm_pairs)
    t = _threshold(thresholds, rule_id, "threshold_mm", "value", "min_mm")
    if t is None:
        pair_note = (f"共 {len(norm_pairs)} 对同面配对"
                     if source_pair_count == len(norm_pairs)
                     else f"共 {len(norm_pairs)} 对同面唯一物理配对"
                          f"（来源记录对 {source_pair_count}）")
        pair_finding = _unverified(
            rule_id, item,
            f"同面最小阻焊桥 {worst:.4f}mm（{label}），" + pair_note,
            worst)
    else:
        level = _judge(worst, t)
        pair_note = (f"共 {len(norm_pairs)} 对同面配对"
                     if source_pair_count == len(norm_pairs)
                     else f"共 {len(norm_pairs)} 对同面唯一物理配对"
                          f"（来源记录对 {source_pair_count}）")
        detail = (f"同面最小阻焊桥 {worst:.4f}mm（{label}，"
                  f"{pair_note}；跨面不比较），"
                  f"核对阈值 {t:g}mm")
        advice = "拉开焊盘间距或减小开窗外扩" if level != "green" else ""
        pair_finding = _finding(level, rule_id, item, detail, advice,
                                measured_mm=worst)
    if problems:
        if pair_finding["level"] == "red":
            return [pair_finding, _unknown_problems()]
        return [_unknown_problems(), pair_finding] if \
            pair_finding["level"] != "green" else [_unknown_problems()]
    return [pair_finding]


# ---------------------------------------------------------------- DFM-FID-01
def _check_fiducial(ir, thresholds):
    rule_id, item = "DFM-FID-01", "MARK 点"
    fids, present, bad = _list_field(ir, "fiducials", "marks", "fiducial_marks")
    if not present:
        return [_finding("unknown", rule_id, item,
                         "无 fiducials MARK 点几何字段，待确认",
                         "解析器提取 MARK 点或用 JSON 补齐后复检",
                         reason=REASON_MISSING_FID)]
    w, hgt = _board_size(ir)
    out = []
    if bad:
        out.append(_finding("unknown", rule_id, item,
                            f"{bad} 条 MARK 记录格式非法，未参与检查，待确认",
                            "修复 fiducials 数据后复检",
                            reason=REASON_MISSING_FID))

    def sub(name, measured_desc, measured_mm, threshold, level=None,
            advice=""):
        if threshold is None:
            out.append(_unverified(rule_id, f"{item}·{name}",
                                   measured_desc, measured_mm))
        else:
            lvl = level if level is not None else _judge(measured_mm,
                                                         threshold)
            out.append(_finding(
                lvl, rule_id, f"{item}·{name}",
                f"实测{measured_desc}，核对阈值 {threshold:g}",
                advice if lvl != "green" else "",
                measured_mm=measured_mm))

    # 数量与对角分布
    count = len(fids)
    min_count = _threshold(thresholds, rule_id, "min_count")
    coords = [_xy(f) for f in fids]
    coords_ok = all(x is not None and y is not None for x, y in coords)
    if min_count is None:
        out.append(_unverified(rule_id, f"{item}·数量",
                               f"MARK 点 {count} 个", float(count)))
    else:
        level = "red" if count < min_count - EPS else \
            "yellow" if count <= min_count + EPS else "green"
        out.append(_finding(level, rule_id, f"{item}·数量",
                            f"MARK 点 {count} 个，核对阈值 {min_count:g} 个",
                            "补足 MARK 点数量" if level == "red" else "",
                            measured_mm=float(count)))
    if count >= 2:
        if not coords_ok:
            out.append(_finding("unknown", rule_id, f"{item}·对角分布",
                                "MARK 点坐标缺失，对角分布待确认",
                                "补齐坐标后复检", reason=REASON_MISSING_FID))
        else:
            span_x = max(x for x, _ in coords) - min(x for x, _ in coords)
            span_y = max(y for _, y in coords) - min(y for _, y in coords)
            diagonal = span_x > EPS and span_y > EPS
            out.append(_finding(
                "green" if diagonal else "yellow", rule_id,
                f"{item}·对角分布",
                f"分布跨度 x {span_x:.3f}mm / y {span_y:.3f}mm"
                + ("，形成对角分布" if diagonal else "，未形成对角分布"),
                "" if diagonal else "MARK 点改对角布置"))

    if not fids:
        return out
    # 直径
    dias = []
    for idx, fid in enumerate(fids):
        dia = _pos(_first(fid, "diameter_mm", "pad_diameter_mm"))
        if dia is None:
            out.append(_finding(
                "unknown", rule_id, f"{item}·直径",
                f"{_label(fid, idx, 'MARK')} 缺直径，待确认",
                "补齐直径后复检", reason=REASON_MISSING_FID))
            dias = None
            break
        dias.append((dia, _label(fid, idx, "MARK")))
    if dias:
        worst, label = _worst(dias)
        sub("直径", f"最小直径 {worst:.4f}mm（{label}）", worst,
            _threshold(thresholds, rule_id, "diameter_mm"),
            advice="加大 MARK 点直径")
    # 板边距（孔心到板边净距，扣半径）
    if w is None or hgt is None or not coords_ok or not dias:
        out.append(_finding("unknown", rule_id, f"{item}·板边距",
                            "板框尺寸或 MARK 坐标/直径缺失，板边距待确认",
                            "补齐后复检", reason=REASON_MISSING_FID))
    else:
        edges = [(min(x, w - x, y, hgt - y) - dia / 2, label)
                 for (x, y), (dia, label) in zip(coords, dias)]
        worst, label = _worst(edges)
        sub("板边距", f"最小板边距 {worst:.4f}mm（{label}）", worst,
            _threshold(thresholds, rule_id, "edge_mm"),
            advice="MARK 点内移远离板边")
    # 开窗直径
    openings = []
    for idx, fid in enumerate(fids):
        dia = _pos(_first(fid, "opening_diameter_mm",
                          "mask_opening_diameter_mm", "opening_mm"))
        if dia is None:
            out.append(_finding(
                "unknown", rule_id, f"{item}·开窗",
                f"{_label(fid, idx, 'MARK')} 缺阻焊开窗直径，待确认",
                "补齐开窗直径后复检", reason=REASON_MISSING_FID))
            openings = None
            break
        openings.append((dia, _label(fid, idx, "MARK")))
    if openings:
        worst, label = _worst(openings)
        sub("开窗", f"最小开窗直径 {worst:.4f}mm（{label}）", worst,
            _threshold(thresholds, rule_id, "opening_diameter_mm"),
            advice="加大 MARK 点阻焊开窗")
    return out


def check_dfm(ir, thresholds=None) -> list[dict]:
    """DFM 几何检查入口。thresholds 见模块 docstring；默认 strict：
    阈值未核对一律灰灯（UNVERIFIED_RULE），只报实测值。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("dfm_thresholds")
    findings = []
    findings.extend(_check_vip(ir, thresholds))
    findings.extend(_check_annular(ir, thresholds))
    findings.extend(_check_mask_bridge(ir, thresholds))
    findings.extend(_check_fiducial(ir, thresholds))
    if ir.get("geometry_complete") is False:
        findings.append(_finding(
            "unknown", "DFM-GEOMETRY-INCOMPLETE", "DFM 几何提取",
            "焊盘/过孔几何提取不完整（字段布局未识别），"
            "以上结论只覆盖已提取几何，待确认",
            "待字段布局确认后复检", reason=REASON_MISSING_HOLE))
    return findings
