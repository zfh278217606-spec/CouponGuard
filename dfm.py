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
    for key in value_keys:
        val = _num(entry.get(key))
        if val is not None and val >= 0:  # 负阈值曾让判定恒绿（v0.9）
            return val
    return None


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
    if any("in_pad" in h or "via_in_pad" in h for h in holes):
        holes = [h for h in holes
                 if h.get("in_pad") is True or h.get("via_in_pad") is True]
    if not holes:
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
    return [_finding(level, rule_id, item, detail, advice,
                     measured_mm=worst)]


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
def _mask_opening_id(op, idx):
    raw = _first(op, "id", "name", "designator", "ref")
    if isinstance(raw, str) and raw.strip() and raw == raw.strip():
        return raw
    return None


def _mask_opening_shape(op, expansion):
    """返回 (shape_dict, error)。shape_dict: (kind, x, y, half_w/half_h or r)。"""
    x, y = _xy(op)
    if x is None or y is None:
        return None, "缺坐标"
    shape = op.get("shape")
    norm = shape.strip().upper() if isinstance(shape, str) else ""
    has_rect = any(k in op for k in ("width_mm", "height_mm",
                                     "rect_width_mm", "rect_height_mm"))
    circle_fields = any(k in op for k in (
        "radius_mm", "pad_radius_mm", "diameter_mm", "pad_diameter_mm"))
    if norm in ("RECT", "RECTANGLE", "SQUARE") or (has_rect and not norm):
        w = _pos(_first(op, "width_mm", "rect_width_mm"))
        h = _pos(_first(op, "height_mm", "rect_height_mm"))
        if w is None or h is None:
            return None, "矩形开窗缺正宽高/形状字段"
        if circle_fields:
            return None, "显式矩形与 radius/diameter 圆字段矛盾"
        angle = _num(_first(op, "rotation_deg", "angle_deg", "angle",
                            "rotation"))
        if angle is not None and abs(angle) > EPS:
            return None, "矩形开窗含旋转角，当前仅支持轴对齐，几何待确认"
        return ("rect", x, y, (w + 2 * expansion, h + 2 * expansion)), None
    if norm in ("", "CIRCLE", "ROUND", "OVAL"):
        if norm == "OVAL":
            return None, "OVAL 开窗形状未支持，几何待确认"
        radius = _pos(_first(op, "radius_mm", "pad_radius_mm"))
        if radius is None:
            dia = _pos(_first(op, "diameter_mm", "pad_diameter_mm"))
            radius = dia / 2 if dia is not None else None
        if radius is None:
            return None, "缺半径/直径"
        return ("circle", x, y, radius + expansion), None
    return None, "未识别开窗形状"


def _mask_pair_gap(s1, s2):
    k1, x1, y1, a1 = s1
    k2, x2, y2, a2 = s2
    if k1 == "circle" and k2 == "circle":
        return math.hypot(x1 - x2, y1 - y2) - a1 - a2
    if k1 == "rect" and k2 == "rect":
        dx = abs(x1 - x2) - (a1[0] + a2[0]) / 2
        dy = abs(y1 - y2) - (a1[1] + a2[1]) / 2
        if dx >= 0 and dy >= 0:
            return math.hypot(dx, dy)
        if dx >= 0:
            return dx
        if dy >= 0:
            return dy
        return max(dx, dy)
    if k1 == "rect":
        k1, x1, y1, a1, k2, x2, y2, a2 = \
            k2, x2, y2, a2, k1, x1, y1, a1
    # k1 circle, k2 rect (expanded sizes a2=[w,h])
    rr = a1
    w, h = a2
    dx = abs(x1 - x2) - w / 2
    dy = abs(y1 - y2) - h / 2
    if dx > 0 or dy > 0:
        return math.hypot(max(dx, 0.0), max(dy, 0.0)) - rr
    return max(dx, dy) - rr


def _check_mask_bridge(ir, thresholds):
    rule_id, item = "DFM-SMB-01", "阻焊桥"
    openings, present, bad = _list_field(ir, "mask_openings",
                                         "solder_mask_openings")
    if not present:
        return [_finding("unknown", rule_id, item,
                         "无 mask_openings 阻焊开窗几何字段，阻焊桥待确认",
                         "解析器提取开窗几何或用 JSON 补齐后复检",
                         reason=REASON_MISSING_MASK)]
    if bad:
        return [_finding("unknown", rule_id, item,
                         f"{bad} 条开窗记录格式非法，未参与检查，阻焊桥待确认",
                         "修复 mask_openings 数据后复检",
                         reason=REASON_MISSING_MASK)]
    if len(openings) > 2000:
        return [_finding("unknown", rule_id, item,
                         f"阻焊开窗 {len(openings)} 个超过两两配对上限，待确认",
                         "分区域拆分后复检", reason=REASON_MISSING_MASK)]

    # v1.85（dot 22:34）：先逐条验证唯一 id、明示板面与真实 shape，
    # 单畸形条目不能因 <2 直接绿“不适用”；未知一律灰。
    parsed = []
    ids = set()
    for idx, op in enumerate(openings):
        if not isinstance(op, dict):
            return [_finding(
                "unknown", rule_id, item,
                f"第 {idx + 1} 条开窗不是对象，阻焊桥待确认",
                "修复开窗记录后复检", reason=REASON_MISSING_MASK)]
        oid = _mask_opening_id(op, idx)
        if oid is None:
            return [_finding(
                "unknown", rule_id, item,
                f"{_label(op, idx, '开窗')} 缺唯一 id/name，不能精确配对",
                "为每个开窗提供唯一 id 后复检", reason=REASON_MISSING_MASK)]
        if oid in ids:
            return [_finding(
                "unknown", rule_id, item,
                f"开窗 id 重复（{oid}），禁止重复 id 自配对/跨条误配",
                "去重并为每个开窗提供唯一 id 后复检",
                reason=REASON_MISSING_MASK)]
        ids.add(oid)
        side_raw = _first(op, "side", "board_side", "layer")
        side = side_raw.strip().lower() if isinstance(side_raw, str) else ""
        if side not in ("top", "bottom"):
            return [_finding(
                "unknown", rule_id, item,
                f"{oid} 板面 side 缺失/未知（{side_raw!r}），"
                "不能跨面或猜测同面比较",
                "明示 side=top/bottom 后复检", reason=REASON_MISSING_MASK)]
        expansion = _num(_first(op, "expansion_mm", "mask_expansion_mm",
                                "opening_expansion_mm"))
        if expansion is None or expansion < 0:
            return [_finding(
                "unknown", rule_id, item,
                f"{oid} 缺开窗外扩量或为负，阻焊桥待确认",
                "补齐合法 expansion_mm 后复检",
                reason=REASON_MISSING_MASK)]
        shape, err = _mask_opening_shape(op, expansion)
        if shape is None:
            return [_finding(
                "unknown", rule_id, item,
                f"{oid} 开窗几何非法/矛盾/未支持：{err}，"
                "不能简化成圆或跳过",
                "提供真实 shape 与唯一几何后复检",
                reason=REASON_MISSING_MASK)]
        parsed.append((side, oid, shape))

    if len(parsed) < 2:
        return [_finding("green", rule_id, item,
                         "阻焊开窗仅 1 个（已验证合法），无同面第二开窗，"
                         "本规则不适用；不代表全板或工艺放行")]

    measured_by_side = {}
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            side1, n1, s1 = parsed[i]
            side2, n2, s2 = parsed[j]
            if side1 != side2:
                continue
            bridge = _mask_pair_gap(s1, s2)
            measured_by_side.setdefault(side1, []).append(
                (bridge, f"{n1}-{n2}"))
    if not measured_by_side:
        return [_finding("green", rule_id, item,
                         "各板面均无同面开窗对（top/bottom 各 ≤1），"
                         "阻焊桥规则不适用；不代表全板或工艺放行")]
    norm_pairs = []
    for side in sorted(measured_by_side):
        pairs = measured_by_side[side]
        # 保留每面最小桥；报告最差面与总同面对数。
        for bridge, label in pairs:
            norm_pairs.append((bridge, f"{side}:{label}"))
    worst, label = _worst(norm_pairs)
    t = _threshold(thresholds, rule_id, "threshold_mm", "value", "min_mm")
    if t is None:
        return [_unverified(rule_id, item,
                            f"同面最小阻焊桥 {worst:.4f}mm（{label}），"
                            f"共 {len(norm_pairs)} 对同面配对", worst)]
    level = _judge(worst, t)
    detail = (f"同面最小阻焊桥 {worst:.4f}mm（{label}，"
              f"共 {len(norm_pairs)} 对同面配对；跨面不比较），"
              f"核对阈值 {t:g}mm")
    advice = "拉开焊盘间距或减小开窗外扩" if level != "green" else ""
    return [_finding(level, rule_id, item, detail, advice,
                     measured_mm=worst)]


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
