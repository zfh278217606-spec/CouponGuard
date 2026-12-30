#!/usr/bin/env python3
"""板框尺寸几何候选（v0.77，纯标准库）。

从板框多边形点列防御性计算包围盒宽高，作为板框尺寸的
**候选旁证**，不是板框定版：

- 只有调用方显式声明几何完整（geometry_complete=True）
  且坐标单位明确（mm/mil）时才计算；单位或完整性不明
  一律 status="unknown"，不给出宽高数值；
- 弧线段（arc/bulge/半径/扫角标记、路径串里的 A/C/Q
  命令）、自交/自触多边形、重复顶点、共线退化、坐标
  畸形/别名冲突、宽高荒谬一律 unknown，不挑子集、不把
  弧线弦长包围盒冒充板框（圆角/异形板包围盒本就可能
  与下单宽高口径不同）；
- 候选恒 candidate_only=True、feeds_coupon=False，永不
  喂券判定（BRD-SIZE-100 只认显式声明 width_mm/
  height_mm）；与声明宽高冲突时报黄灯提示核对，不取
  较小者冒充声明值，也不把候选升格为红灯定版；
  宽高互换（板子转 90°）视为一致不误报。

板框 POLY 字段形态（弧线段编码、线宽口径）未逐字段
定版，待 dot 真机样本；合成样本验证不等于真实工程证据。
"""
import math
import re
import unicodedata

try:
    from package_pitch import normalize_unit
except Exception:  # 单文件拷贝等极端场景：本地同口径兜底
    def normalize_unit(val):
        if not isinstance(val, str):
            return None
        key = unicodedata.normalize("NFKC", val)
        key = "".join(ch for ch in key
                      if ch not in "\u200b\u200c\u200d\ufeff")
        key = key.strip().lower().replace(" ", "") \
            .replace("_", "").replace("-", "")
        return {"mm": "mm", "millimeter": "mm",
                "millimeters": "mm", "millimetre": "mm",
                "millimetres": "mm", "毫米": "mm",
                "mil": "mil", "mils": "mil",
                "密耳": "mil"}.get(key)

_UNIT_TO_MM = {"mm": 1.0, "mil": 0.0254}
_POINTS_KEYS = ("points", "polygon", "outline_points",
                "outline", "vertices", "path_points")
_X_KEYS = ("x", "center_x", "centerx", "position_x",
           "positionx", "pos_x", "posx")
_Y_KEYS = ("y", "center_y", "centery", "position_y",
           "positiony", "pos_y", "posy")
# 弧线标记键：任一在场且非空即弧线段未定版，恒 unknown
#（弦包围盒会低估圆弧外扩，不冒充板框宽高）。
_ARC_KEYS = ("arc", "bulge", "radius", "sweep_angle",
             "sweepangle", "start_angle", "end_angle",
             "center", "curved", "is_arc")
# 候选与声明的比对容差：mil 量化 + 解析器 0.001mm 取整
# 不应误报冲突；容差本身未经下单页核对，只决定是否
# 提示核对（与 package_pitch 同纪律）。
_CONFLICT_ABS_MM = 0.1
_CONFLICT_REL = 0.002
_MAX_DIM_MM = 10000.0
_COORD_LIMIT = 10 ** 15
# 自交审查预算（线段对检查次数）：万级顶点异形板框
# 两两枚举曾 O(n²)；扫描线预筛 + 超预算降灰，不给
# 未查完自交的宽高候选冒充完整判定。
_PAIR_BUDGET = 2_000_000


def _safe_num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, int):
        return float(val) if abs(val) < _COORD_LIMIT else None
    return float(val) if math.isfinite(val) \
        and abs(val) < _COORD_LIMIT else None


def _field_values(obj, keys):
    lowered = {}
    for key, raw in obj.items():
        if isinstance(key, str):
            lowered.setdefault(key.lower(), []).append(raw)
    out = []
    for key in keys:
        for raw in lowered.get(key, []):
            if raw is None or (isinstance(raw, str)
                               and not raw.strip()):
                continue
            out.append(raw)
    return out


def _has_arc_marker(obj):
    if not isinstance(obj, dict):
        return False
    for key, raw in obj.items():
        if not isinstance(key, str):
            continue
        name = unicodedata.normalize("NFKC", key).strip().lower() \
            .replace("_", "").replace("-", "").replace(" ", "")
        if name in {k.replace("_", "") for k in _ARC_KEYS} \
                and raw not in (None, "", False, 0, 0.0):
            return True
        if name in ("type", "segmenttype", "kind") \
                and isinstance(raw, str) \
                and unicodedata.normalize("NFKC", raw) \
                .strip().lower() in ("arc", "curve", "圆弧", "弧线"):
            return True
    return False


def _point(raw):
    """单个顶点 -> ((x, y) 或 None, 原因列表)。"""
    if isinstance(raw, (list, tuple)):
        if len(raw) != 2:
            return None, ["malformed_point"]
        x, y = _safe_num(raw[0]), _safe_num(raw[1])
        if x is None or y is None:
            return None, ["malformed_point"]
        return (x, y), []
    if isinstance(raw, dict):
        if _has_arc_marker(raw):
            return None, ["arc_segment_unverified"]
        coords, reasons = [], []
        for axis, keys in (("x", _X_KEYS), ("y", _Y_KEYS)):
            values = [_safe_num(v)
                      for v in _field_values(raw, keys)]
            if not values:
                reasons.append(f"missing_point_{axis}")
                coords.append(None)
            elif any(v is None for v in values):
                reasons.append(f"malformed_point_{axis}")
                coords.append(None)
            elif max(values) - min(values) > 1e-9:
                reasons.append(f"conflicting_point_{axis}")
                coords.append(None)
            else:
                coords.append(values[0])
        if reasons:
            return None, reasons
        return (coords[0], coords[1]), []
    return None, ["malformed_point"]


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) \
        - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a, b, c):
    """b 在线段 ac 上（共线前提下含端点）。"""
    return min(a[0], c[0]) - 1e-12 <= b[0] \
        <= max(a[0], c[0]) + 1e-12 \
        and min(a[1], c[1]) - 1e-12 <= b[1] \
        <= max(a[1], c[1]) + 1e-12


def _segments_touch(p1, p2, p3, p4):
    d1, d2 = _orient(p3, p4, p1), _orient(p3, p4, p2)
    d3, d4 = _orient(p1, p2, p3), _orient(p1, p2, p4)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) \
            and d1 and d2 and d3 and d4:
        return True
    return (d1 == 0 and _on_segment(p3, p1, p4)) \
        or (d2 == 0 and _on_segment(p3, p2, p4)) \
        or (d3 == 0 and _on_segment(p1, p3, p2)) \
        or (d4 == 0 and _on_segment(p1, p4, p2))


def _self_intersects(points):
    """自交/自触检查：True/False，超预算返回 None。

    相邻边只共享端点合法；相邻边共线折返（重叠）或
    非相邻边相交/相触一律自交。扫描线按 min_x 预筛，
    不做无界 O(n²)。"""
    n = len(points)
    segments = [(points[i], points[(i + 1) % n], i)
                for i in range(n)]
    # 相邻折返：方向共线且点积为负 = 沿原路退回重叠
    for i in range(n):
        a, b, c = points[i - 1], points[i], points[(i + 1) % n]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        if v1[0] * v2[1] - v1[1] * v2[0] == 0 \
                and v1[0] * v2[0] + v1[1] * v2[1] < 0:
            return True
    ordered = sorted(segments,
                     key=lambda s: min(s[0][0], s[1][0]))
    active, checks = [], 0
    for seg in ordered:
        min_x = min(seg[0][0], seg[1][0])
        active = [s for s in active
                  if max(s[0][0], s[1][0]) >= min_x]
        for other in active:
            i, j = seg[2], other[2]
            if abs(i - j) == 1 or {i, j} == {0, n - 1}:
                continue
            checks += 1
            if checks > _PAIR_BUDGET:
                return None
            if max(min(seg[0][1], seg[1][1]),
                   min(other[0][1], other[1][1])) \
                    > min(max(seg[0][1], seg[1][1]),
                          max(other[0][1], other[1][1])):
                continue
            if _segments_touch(seg[0], seg[1],
                               other[0], other[1]):
                return True
        active.append(seg)
    return False


def _declared_dim(val):
    num = _safe_num(val)
    if num is None or num <= 0 or num > _MAX_DIM_MM:
        return None
    return num


def dims_conflict(cand_w, cand_h, declared_w, declared_h):
    """候选宽高与声明是否冲突：True/False，任一非法
    返回 None。宽高互换（转 90°）视为一致。"""
    dims = [_declared_dim(v) for v in
            (cand_w, cand_h, declared_w, declared_h)]
    if any(d is None for d in dims):
        return None
    cw, ch, dw, dh = dims

    def close(a, b):
        return abs(a - b) <= max(_CONFLICT_ABS_MM,
                                 b * _CONFLICT_REL)
    if (close(cw, dw) and close(ch, dh)) \
            or (close(cw, dh) and close(ch, dw)):
        return False
    return True


def candidate_from_geometry(data):
    """从板框点列防御计算宽高候选。

    data: {points/polygon/outline_points: [[x,y]|{x,y}...],
    geometry_complete: True, coordinate_unit: "mm"|"mil"}。
    缺一即 unknown 不给宽高。返回候选 dict（恒
    candidate_only、feeds_coupon=False、
    layout_unverified=True，待 dot 定版）。"""
    reasons = []
    if not isinstance(data, dict):
        data, reasons = {}, ["geometry_not_object"]
    complete = data.get("geometry_complete")
    if complete is not True:
        reasons.append(
            "geometry_completeness_unverified"
            if complete is None or isinstance(complete, bool)
            else "malformed_geometry_complete")
    unit_values = []
    for key in ("coordinate_unit", "unit"):
        raw = data.get(key)
        if raw is None or (isinstance(raw, str)
                           and not raw.strip()):
            continue
        unit_values.append(normalize_unit(raw))
    unit = unit_values[0] if unit_values else None
    if not unit_values:
        reasons.append("missing_coordinate_unit")
    elif unit is None:
        reasons.append("unknown_coordinate_unit")
    elif any(u is None or _UNIT_TO_MM[u] != _UNIT_TO_MM[unit]
             for u in unit_values):
        # coordinate_unit=mm 与 unit=mil 并存不取先到者
        # 按错单位换算（与 via_in_pad v0.76 同纪律）
        reasons.append("coordinate_unit_conflict")
        unit = None
    if _has_arc_marker(data) or data.get("has_arc") is True \
            or data.get("has_arcs") is True:
        reasons.append("arc_segment_unverified")
    raw_points = None
    for key in _POINTS_KEYS:
        if key in data and data[key] is not None:
            if raw_points is not None and data[key] != raw_points:
                reasons.append("conflicting_points_source")
            raw_points = data[key]
    points = []
    point_count = 0
    if isinstance(raw_points, str):
        # 路径命令串未定版：含弧线命令报弧线，其余形态
        # 不猜解析（M/L 串的坐标口径待 dot 样本）
        if re.search(r"[AaCcQqSsTt]", raw_points):
            reasons.append("arc_segment_unverified")
        else:
            reasons.append("malformed_points")
    elif not isinstance(raw_points, (list, tuple)):
        reasons.append("points_missing")
    else:
        point_count = len(raw_points)
        for raw in raw_points:
            point, point_reasons = _point(raw)
            for reason in point_reasons:
                if reason not in reasons:
                    reasons.append(reason)
            if point is not None:
                points.append(point)
    width_mm = height_mm = area_mm2 = perimeter_mm = None
    bbox = None
    if not reasons and unit is not None:
        factor = _UNIT_TO_MM[unit]
        pts = [(x * factor, y * factor) for x, y in points]
        # 闭合重复首点只剥一层；其余重复顶点=自触
        if len(pts) >= 2 and pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            reasons.append("insufficient_points")
        elif len(set(pts)) != len(pts):
            reasons.append("duplicate_vertex")
        else:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            width = max(xs) - min(xs)
            height = max(ys) - min(ys)
            area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                        - pts[(i + 1) % len(pts)][0] * pts[i][1]
                        for i in range(len(pts)))
            if width <= 0 or height <= 0:
                reasons.append("degenerate_outline")
            elif width > _MAX_DIM_MM or height > _MAX_DIM_MM:
                reasons.append("outline_out_of_range")
            else:
                # 自交先于面积退化判定：对称蝴蝶形面积为 0，
                # 报自交比报退化更准确（两者都恒 unknown）
                intersects = _self_intersects(pts)
                if intersects is None:
                    reasons.append(
                        "self_intersection_budget_exceeded")
                elif intersects:
                    reasons.append("self_intersecting_outline")
                elif area2 == 0:
                    reasons.append("degenerate_outline")
                else:
                    width_mm = round(width, 6)
                    height_mm = round(height, 6)
                    if width_mm <= 0 or height_mm <= 0:
                        # 亚微米宽高四舍五入成 0.0 不报候选
                        reasons.append("outline_out_of_range")
                        width_mm = height_mm = None
                    else:
                        area_mm2 = round(abs(area2) / 2, 6)
                        perimeter_mm = round(sum(
                            math.hypot(
                                pts[(i + 1) % len(pts)][0]
                                - pts[i][0],
                                pts[(i + 1) % len(pts)][1]
                                - pts[i][1])
                            for i in range(len(pts))), 6)
                        bbox = {"min_x_mm": round(min(xs), 6),
                                "min_y_mm": round(min(ys), 6),
                                "max_x_mm": round(max(xs), 6),
                                "max_y_mm": round(max(ys), 6)}
                        point_count = len(pts)
    status = "candidate" if width_mm is not None else "unknown"
    if status != "candidate":
        width_mm = height_mm = area_mm2 = perimeter_mm = None
        bbox = None
    return {
        "kind": "board_outline_candidate",
        "status": status,
        "width_mm": width_mm,
        "height_mm": height_mm,
        "area_mm2": area_mm2,
        "perimeter_mm": perimeter_mm,
        "bbox": bbox,
        "point_count": point_count,
        "coordinate_unit": unit,
        "geometry_complete": complete is True,
        "unknown_reasons": sorted(set(reasons)),
        "candidate_only": True,
        "feeds_coupon": False,
        "layout_unverified": True,
    }


def _validated_candidate(candidate):
    """复核候选 dict 自洽性（不信任 status 自称）；
    齐全自洽返回 (宽, 高)，否则 None。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("status") != "candidate" \
            or candidate.get("kind") != "board_outline_candidate" \
            or candidate.get("geometry_complete") is not True \
            or normalize_unit(candidate.get("coordinate_unit")) \
            is None \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True \
            or candidate.get("unknown_reasons") not in ([], ()):
        return None
    width = _declared_dim(candidate.get("width_mm"))
    height = _declared_dim(candidate.get("height_mm"))
    if width is None or height is None:
        return None
    count = candidate.get("point_count")
    if isinstance(count, bool) or not isinstance(count, int) \
            or count < 3 or count > 10_000_000:
        return None
    area = _safe_num(candidate.get("area_mm2"))
    if area is None or area <= 0 \
            or area > width * height * (1 + 1e-6):
        return None
    perimeter = _safe_num(candidate.get("perimeter_mm"))
    diag = math.hypot(width, height)
    if perimeter is None or perimeter <= 0 \
            or perimeter > count * diag:
        return None
    bbox = candidate.get("bbox")
    if not isinstance(bbox, dict):
        return None
    vals = [_safe_num(bbox.get(k)) for k in
            ("min_x_mm", "min_y_mm", "max_x_mm", "max_y_mm")]
    if any(v is None for v in vals):
        return None
    if abs((vals[2] - vals[0]) - width) > 1e-3 \
            or abs((vals[3] - vals[1]) - height) > 1e-3:
        return None
    return width, height


def _finding(level, detail, advice):
    return {"level": level, "rule_id": "BRD-OUTLINE-CANDIDATE",
            "item": "板框尺寸几何候选", "detail": detail,
            "advice": advice, "coupon_impact": "unknown"}


def candidate_finding(candidate, declared_width_mm=None,
                      declared_height_mm=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；无声明宽高灰灯；冲突黄灯。
    候选永不产生红灯、不喂券判定，coupon_impact 恒
    unknown（BRD-SIZE-100 只按声明宽高判定）。"""
    validated = _validated_candidate(candidate)
    if validated is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [r[:80] for r in raw[:50]
                           if isinstance(r, str)][:6]
        detail = "板框尺寸几何候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；几何完整性/坐标单位未显式确认、或"
                   "板框含弧线/自交未定版前不计算宽高，"
                   "候选不喂券判定")
        return _finding(
            "unknown", detail,
            "补齐显式完整板框点列与坐标单位，"
            "或声明 width_mm/height_mm 后复检")
    width, height = validated
    if declared_width_mm is None and declared_height_mm is None:
        return _finding(
            "unknown",
            f"板框包围盒候选 {width:g}x{height:g}mm"
            "（几何旁证，未定版）；无声明宽高可比对，"
            "候选不喂券判定，不能据此放行或定罪",
            "在 EDA 里确认板框尺寸后声明宽高复检")
    conflict = dims_conflict(width, height,
                             declared_width_mm,
                             declared_height_mm)
    if conflict is None:
        return _finding(
            "unknown",
            "声明宽高数据非法/不全，与板框包围盒候选 "
            f"{width:g}x{height:g}mm 无法比对，待确认；"
            "候选不喂券判定",
            "把 width_mm/height_mm 声明为合法数值（mm）"
            "后复检")
    if conflict:
        return _finding(
            "yellow",
            f"板框包围盒候选 {width:g}x{height:g}mm 与声明 "
            f"{_declared_dim(declared_width_mm):g}x"
            f"{_declared_dim(declared_height_mm):g}mm "
            "不一致；候选只是几何旁证（线宽口径/异形板/"
            "字段布局未定版都可能让包围盒不等于下单宽高），"
            "不取较小者冒充声明值，券判定仍只按声明宽高",
            "核对 EDA 板框与下单宽高后再投板")
    return None
