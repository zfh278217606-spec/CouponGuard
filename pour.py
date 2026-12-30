"""CouponGuard 铺铜孤岛+地回流检查骨架（v0.69）。

三条规则（--checks pour / MCP checks=["pour"]）：
- ERC-POUR-001 铺铜几何完整性：POUR/FILL/REGION 记录
  字段布局尚未逐字段定版（待 dot 真机样本），解析器
  防御性提取的铺铜几何一律视为未完整——恒 ⚪ 灰灯，
  如实说明孤岛判定尚未对真实工程实现，不假绿。
- ERC-POUR-002 孤岛铜皮连通判定：仅当输入显式声明
  几何完整（顶层 pours_complete=true，或每块铺铜
  geometry_complete=true）且 pads/vias 锚点齐全时，
  才做连通图判定——同网焊盘/过孔落在铺铜多边形内
  （含边界、不在挖空内）、同网走线与多边形相交、
  同网同层铺铜互相搭接，构成连通分量；无任何
  焊盘/过孔锚点的分量判孤岛 🟡 黄灯（孤岛铜皮
  可能是有意散热/屏蔽，不假红）。锚点层跨度未知
  （盲埋孔 span 未确认、焊盘层未知）时该块降灰灯，
  不猜连通。REGION（禁止铺铜/挖空区）不做孤岛
  判定，只参与几何完整性。
- ERC-POUR-003 地回流瓶颈：同样仅显式完整几何
  判定，几何不完整恒 ⚪ 灰灯。黄灯只判三类实证
  问题：同名地网（GND/AGND/DGND/PGND/0V 等）
  铺铜被分割成多个带锚点的互不连通分量（同层
  分离、跨层无缝合过孔连接）；挖空/REGION 把
  一块地铺铜切断、两侧地锚点在铜内不连通
  （栅格连通判定，分辨率随 measured 报出）；
  有信号走线却无地铺铜（参考平面缺失）或地
  铺铜无地焊盘/过孔/走线落点（悬浮）。AGND 与
  DGND 等不同地网名互不连通不判黄（可能是有意
  分地/星形接地）。缝合过孔数、密度（个/cm²）、
  平均间距估算与挖空窄颈宽度估算只报实测
  measured——密度/颈宽阈值未经数据手册/官方
  核对，不判定是否足够，不内置阈值。绿灯范围
  仅「未检出上述分割/切断/缺失」，不宣称回流
  路径良好（层叠邻接、阻抗未核对）。

输入形态（JSON 板参或 BoardIR 同构，坐标 mm）：
    {
      "pours_complete": true,
      "pours": [{"id": "p1", "record_type": "POUR",
                 "net": "GND", "layer_code": 1,
                 "points_mm": [[0,0],[10,0],[10,10],[0,10]],
                 "holes_mm": [[[2,2],[4,2],[4,4],[2,4]]]}],
      "pads": [{"net": "GND", "x_mm": 5, "y_mm": 5,
                "layer_code": 1}],
      "vias": [{"net": "GND", "x_mm": 6, "y_mm": 6}],
      "traces": [{"net": "GND", "layer_code": 1,
                  "points": [[5,5],[20,5]]}]
    }
字段缺失/畸形一律灰灯。孤岛问题对免费券的影响未经
官网核对，coupon_impact 一律 unknown。
"""
import heapq
import math
import re
from collections import deque

EPS = 1e-9
_MAX_POURS = 20000
_MAX_POINTS = 10000
_MAX_ANCHORS = 200000

_COPPER_LAYERS = {1, 2} | set(range(15, 47))
_MULTI_LAYER = 12  # PAD layer12=MULTI 多层（v0.55 定版）


def _finding(level, rule_id, item, detail, advice="", reason=None,
             pour_id=None, net=None, measured=None):
    finding = {"level": level, "rule_id": rule_id, "item": item,
               "detail": detail, "advice": advice,
               "coupon_impact": "unknown", "reason": reason,
               "pour_id": pour_id, "net": net}
    if measured is not None:
        finding["measured"] = measured
    return finding


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        try:
            num = float(val)
        except OverflowError:
            return None  # v0.70：超大整数坐标不崩、按畸形灰灯
        return num if math.isfinite(num) else None
    return None


def _layer_code(val):
    num = _num(val)
    return int(num) if num is not None and num == int(num) else None


def _points(raw):
    """点列归一化 [[x,y],...]（mm）；形态不符返回 None。"""
    if not isinstance(raw, (list, tuple)) or not raw \
            or len(raw) > _MAX_POINTS:
        return None
    pts = []
    for p in raw:
        if isinstance(p, dict):
            x, y = _num(p.get("x")), _num(p.get("y"))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            x, y = _num(p[0]), _num(p[1])
        else:
            return None
        if x is None or y is None:
            return None
        pts.append((x, y))
    # 闭合重复首点去掉，避免退化边
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return pts


def _area(pts):
    total = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _edges(pts):
    n = len(pts)
    return tuple((pts[i], pts[(i + 1) % n]) for i in range(n))


def _bbox(pts):
    if not pts:
        return None
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _normalize_pour(entry):
    """单块铺铜归一化；返回 (dict|None, 问题列表)。"""
    if not isinstance(entry, dict):
        return None, ["铺铜条目不是对象"]
    problems = []
    rtype = str(entry.get("record_type") or entry.get("type")
                or "POUR").upper()
    if rtype not in ("POUR", "FILL", "REGION"):
        problems.append(f"record_type 不认识：{rtype}")
        rtype = "POUR"
    net = entry.get("net")
    net = net.strip() if isinstance(net, str) and net.strip() else None
    if rtype in ("POUR", "FILL") and net is None:
        problems.append("缺网络名 net")
    layer = _layer_code(entry.get("layer_code", entry.get("layer")))
    if layer is None:
        problems.append("缺图层 layer_code")
    elif rtype in ("POUR", "FILL") and layer not in _COPPER_LAYERS:
        # v0.70：丝印/阻焊等非铜层上的「铺铜」曾被当铜皮
        # 锚定判绿；铜皮只认铜层码，其余灰灯不猜
        problems.append(f"铺铜图层 {layer} 不是铜层码")
    elif rtype == "REGION" and layer <= 0:
        problems.append(f"REGION 图层 {layer} 非法")
    pts = _points(entry.get("points_mm") or entry.get("points"))
    if pts is None or len(pts) < 3 or _area(pts) <= EPS:
        problems.append("多边形点列缺失/不足 3 点/面积为零")
        pts = pts or []
    holes = []
    raw_holes = entry.get("holes_mm") or entry.get("holes") or []
    if not isinstance(raw_holes, (list, tuple)):
        problems.append("holes 形态非法")
    else:
        for raw in raw_holes:
            hole = _points(raw)
            if hole is None or len(hole) < 3 or _area(hole) <= EPS:
                problems.append("挖空多边形形态非法")
            else:
                holes.append(hole)
    if entry.get("status") == "unknown" \
            or entry.get("unknown_reasons"):
        problems.append("解析器标记 unknown："
                        + "、".join(str(r) for r in
                                    entry.get("unknown_reasons")
                                    or ["字段未定版"]))
    # v0.72 性能：边表/bbox/几何签名/净面积一次预计算，
    # 万级锚点×多边形不再每测重建边表（pts[1:]+pts[:1]）
    return {"id": entry.get("id"), "record_type": rtype,
            "net": net, "layer_code": layer, "points": pts,
            "holes": holes,
            "edges": _edges(pts), "bbox": _bbox(pts),
            "hole_edges": [_edges(h) for h in holes],
            "hole_bboxes": [_bbox(h) for h in holes],
            "geom_sig": (tuple(pts),
                         tuple(tuple(h) for h in holes)),
            "net_area": max(0.0, _area(pts)
                            - sum(_area(h) for h in holes))
            if pts else 0.0,
            "geometry_complete": entry.get("geometry_complete")
            is True}, problems


def _on_segment(px, py, x1, y1, x2, y2):
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if abs(cross) > 1e-9:
        return False
    return min(x1, x2) - EPS <= px <= max(x1, x2) + EPS \
        and min(y1, y2) - EPS <= py <= max(y1, y2) + EPS


def _point_in_polygon(px, py, pts, edges=None, bbox=None):
    """射线法，边界算内。v0.72：bbox 预筛 + 内联边界
    判定（原每边一次 _on_segment 函数调用且重建边表，
    万级锚点×百顶点多边形超时）。"""
    if bbox is not None and (px < bbox[0] - EPS
                             or px > bbox[2] + EPS
                             or py < bbox[1] - EPS
                             or py > bbox[3] + EPS):
        return False
    if edges is None:
        edges = _edges(pts)
    inside = False
    for (x1, y1), (x2, y2) in edges:
        if min(x1, x2) - EPS <= px <= max(x1, x2) + EPS \
                and min(y1, y2) - EPS <= py <= max(y1, y2) + EPS:
            cross = (px - x1) * (y2 - y1) \
                - (py - y1) * (x2 - x1)
            if abs(cross) <= 1e-9:
                return True
        if (y1 > py) != (y2 > py):
            x_cross = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_cross:
                inside = not inside
    return inside


def _spans_at(edges, cy):
    xs_cross = []
    for (x1, y1), (x2, y2) in edges:
        if (y1 > cy) != (y2 > cy):
            xs_cross.append(x1 + (cy - y1) * (x2 - x1) / (y2 - y1))
    xs_cross.sort()
    return [(xs_cross[i], xs_cross[i + 1])
            for i in range(0, len(xs_cross) - 1, 2)]


def _subtract_spans(spans, cuts):
    for c0, c1 in cuts:
        out = []
        for s0, s1 in spans:
            if c1 < s0 or c0 > s1:
                out.append((s0, s1))
                continue
            if c0 > s0:
                out.append((s0, c0))
            if c1 < s1:
                out.append((c1, s1))
        spans = out
    return spans


def _pour_spans_at(entry, cy):
    spans = _spans_at(entry.get("edges")
                      or _edges(entry["points"]), cy)
    for hole_edges in entry.get("hole_edges") or []:
        spans = _subtract_spans(spans, _spans_at(hole_edges, cy))
    return spans


def _build_point_grid(pour):
    """多边形点定位粗网格（v0.72）：格中心扫描线分类，
    边穿过的格标 boundary 走精确判定；万级锚点落入
    同一多边形时点查询 O(1)，不再逐锚点扫全部边。"""
    bbox = pour.get("bbox")
    if bbox is None:
        return None
    x0, y0, x1, y1 = bbox
    width, height = x1 - x0, y1 - y0
    if width <= EPS or height <= EPS:
        return None
    nx = 64
    ny = max(1, min(64, round(64 * height / width))) \
        if width >= height else 64
    if height > width:
        nx = max(1, min(64, round(64 * width / height)))
    cell_w, cell_h = width / nx, height / ny
    state = bytearray(nx * ny)
    for iy in range(ny):
        cy = y0 + (iy + 0.5) * cell_h
        for s0, s1 in _pour_spans_at(pour, cy):
            ix0 = max(0, math.ceil((s0 - x0) / cell_w - 0.5))
            ix1 = min(nx - 1, math.floor((s1 - x0) / cell_w - 0.5))
            for ix in range(ix0, ix1 + 1):
                state[iy * nx + ix] = 1
    all_edges = list(pour.get("edges") or _edges(pour["points"]))
    for hole_edges in pour.get("hole_edges") or []:
        all_edges.extend(hole_edges)
    step = min(cell_w, cell_h) / 2.0
    for (ax, ay), (bx, by) in all_edges:
        length = math.hypot(bx - ax, by - ay)
        steps = max(1, int(length / step) + 1) if step > 0 else 1
        for k in range(steps + 1):
            px = ax + (bx - ax) * k / steps
            py = ay + (by - ay) * k / steps
            cx = min(nx - 1, max(0, int((px - x0) / cell_w)))
            cyi = min(ny - 1, max(0, int((py - y0) / cell_h)))
            for jy in range(max(0, cyi - 1), min(ny, cyi + 2)):
                for jx in range(max(0, cx - 1), min(nx, cx + 2)):
                    state[jy * nx + jx] = 2
    return (x0, y0, cell_w, cell_h, nx, ny, state)


def _point_in_pour(px, py, pour, cache=None):
    # v0.72：同几何签名铺铜共享点判定缓存（100 块同形
    # 铺铜×1 万焊盘曾逐块重测）；缓存有界防内存膨胀
    key = None
    if cache is not None:
        # 签名先映射为小整数 id（check_pour 预分配）：
        # 直接拿百点元组作缓存键，每次查表都要哈希全表
        key = (pour.get("_sig_id", id(pour)), px, py)
        if key in cache:
            return cache[key]
    grid = pour.get("_point_grid")
    if grid is None and len(pour["points"]) >= 48:
        pour["_grid_queries"] = pour.get("_grid_queries", 0) + 1
        if pour["_grid_queries"] > 32:
            grid = _build_point_grid(pour)
            pour["_point_grid"] = grid
    if grid is not None:
        gx0, gy0, cell_w, cell_h, nx, ny, state = grid
        bbox = pour["bbox"]
        if px < bbox[0] - EPS or px > bbox[2] + EPS \
                or py < bbox[1] - EPS or py > bbox[3] + EPS:
            result = False
        else:
            ix = min(nx - 1, max(0, int((px - gx0) / cell_w)))
            iy = min(ny - 1, max(0, int((py - gy0) / cell_h)))
            cell_state = state[iy * nx + ix]
            if cell_state == 1:
                result = True
            elif cell_state == 0:
                result = False
            else:
                result = None  # boundary：走下方精确判定
        if result is not None:
            if cache is not None and len(cache) < 65536:
                cache[key] = result
            return result
    result = _point_in_polygon(
        px, py, pour["points"], pour.get("edges"),
        pour.get("bbox")) and not any(
            _point_in_polygon(px, py, hole, hole_edges, hole_bbox)
            and not any(_on_segment(px, py, x1, y1, x2, y2)
                        for (x1, y1), (x2, y2) in hole_edges)
            for hole, hole_edges, hole_bbox in zip(
                pour["holes"], pour.get("hole_edges")
                or [_edges(h) for h in pour["holes"]],
                pour.get("hole_bboxes")
                or [_bbox(h) for h in pour["holes"]]))
    if cache is not None and len(cache) < 65536:
        cache[key] = result
    return result


def _segments_intersect(a, b, c, d):
    # v0.72：边 bbox 预筛，多数不相交边对快速排除
    if max(a[0], b[0]) < min(c[0], d[0]) - EPS \
            or max(c[0], d[0]) < min(a[0], b[0]) - EPS \
            or max(a[1], b[1]) < min(c[1], d[1]) - EPS \
            or max(c[1], d[1]) < min(a[1], b[1]) - EPS:
        return False
    def orient(p, q, r):
        val = (q[0] - p[0]) * (r[1] - p[1]) \
            - (q[1] - p[1]) * (r[0] - p[0])
        if abs(val) <= 1e-9:
            return 0
        return 1 if val > 0 else -1
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    if o1 != o2 and o3 != o4:
        return True
    return (o1 == 0 and _on_segment(c[0], c[1], *a, *b)) \
        or (o2 == 0 and _on_segment(d[0], d[1], *a, *b)) \
        or (o3 == 0 and _on_segment(a[0], a[1], *c, *d)) \
        or (o4 == 0 and _on_segment(b[0], b[1], *c, *d))


def _polygons_touch(p1, p2, a=None, b=None):
    """两多边形相交/包含/搭接。a/b 为归一化铺铜 dict
    时用预计算 bbox/边表/几何签名（v0.72）。"""
    if a is not None and b is not None:
        if a.get("_sig_id") is not None \
                and a["_sig_id"] == b.get("_sig_id"):
            return True
        ba, bb = a.get("bbox"), b.get("bbox")
        if ba is not None and bb is not None and (
                ba[2] < bb[0] - EPS or bb[2] < ba[0] - EPS
                or ba[3] < bb[1] - EPS or bb[3] < ba[1] - EPS):
            return False
        if any(_point_in_polygon(x, y, p2, b.get("edges"), bb)
               for x, y in p1) \
                or any(_point_in_polygon(x, y, p1,
                                         a.get("edges"), ba)
                       for x, y in p2):
            return True
        return any(_segments_intersect(e1, e2, e3, e4)
                   for e1, e2 in a.get("edges") or _edges(p1)
                   for e3, e4 in b.get("edges") or _edges(p2))
    if any(_point_in_polygon(x, y, p2) for x, y in p1) \
            or any(_point_in_polygon(x, y, p1) for x, y in p2):
        return True
    return any(_segments_intersect(e1, e2, e3, e4)
               for e1, e2 in _edges(p1)
               for e3, e4 in _edges(p2))


def _trace_touches_pour(trace_pts, pour, cache=None):
    if any(_point_in_pour(x, y, pour, cache)
           for x, y in trace_pts):
        return True
    bbox = pour.get("bbox")
    if bbox is not None:
        tb = _bbox(trace_pts)
        if tb[2] < bbox[0] - EPS or bbox[2] < tb[0] - EPS \
                or tb[3] < bbox[1] - EPS \
                or bbox[3] < tb[1] - EPS:
            return False
    return any(_segments_intersect(a, b, c, d)
               for a, b in zip(trace_pts, trace_pts[1:])
               for c, d in pour.get("edges")
               or _edges(pour["points"]))


def _anchor_layer_state(entry, kind):
    """锚点层状态：("all"|层码集合, 是否未知)。

    焊盘 layer12=MULTI 通孔跨层；过孔 span 定版才有
    起止层，span_unknown/无 span 信息但声明通孔
    （via_span.declared=through）按跨全部铜层；其余
    未知不猜。
    """
    layer = _layer_code(entry.get("layer_code", entry.get("layer")))
    if kind == "pad":
        if layer == _MULTI_LAYER:
            return "all", False
        if layer in _COPPER_LAYERS:
            return {layer}, False
        return None, True
    span = entry.get("via_span") \
        if isinstance(entry.get("via_span"), dict) else {}
    if span.get("span_unknown"):
        return None, True
    sta = _layer_code(span.get("start_layer_code"))
    end = _layer_code(span.get("end_layer_code"))
    if sta is not None and end is not None:
        # v0.70：span 1.5/2.9 曾截断成 {1,2} 假锚定；
        # 起止层须为整数铜层码，否则跨度未知灰灯
        if sta in _COPPER_LAYERS and end in _COPPER_LAYERS:
            return {sta, end}, False
        return None, True
    if span.get("declared") == "through" \
            or entry.get("via_kind") == "through" \
            or layer is None and not span:
        # JSON 合成输入未声明跨度的过孔按通孔处理；
        # 解析器提取的过孔恒带 via_span，不走此路
        return "all", False
    if layer in _COPPER_LAYERS:
        return {layer}, False
    return None, True


# 地网名识别（与 erc.py _GND_RE 同口径）：GND/AGND/DGND/
# PGND 分段、0V、GROUND。不同地网名视为不同地域，
# 互不连通不判分割（可能是有意分地）。
_GND_RE = re.compile(r"(^|_)(A|D|P)?GND($|_)|^0V$|GROUND", re.I)


def _is_ground_net(net):
    return isinstance(net, str) and bool(_GND_RE.search(net.strip()))


def _ground_gray(detail):
    return _finding(
        "unknown", "ERC-POUR-003", "地回流", detail,
        "等 POUR 字段定版后复检；合成/显式完整几何可"
        "声明 pours_complete=true 启用地回流判定",
        reason="GROUND_GEOMETRY_UNVERIFIED")


def _valid_traces(traces):
    out = []
    for trace in traces if isinstance(traces, list) else []:
        if not isinstance(trace, dict):
            continue
        net = trace.get("net")
        layer = _layer_code(trace.get("layer_code",
                                      trace.get("layer")))
        pts = _points(trace.get("points_mm")
                      or trace.get("points"))
        if isinstance(net, str) and net.strip() \
                and pts is not None and len(pts) >= 2:
            out.append({"net": net.strip(), "layer_code": layer,
                        "points": pts})
    return out


def _raster_anchor_state(pour, regions, anchor_pts):
    """栅格判定一块地铺铜内锚点是否被挖空/REGION 切断。

    返回 (state, neck_mm, cell_mm)：state 为
    connected/cut/uncertain；neck_mm 为连通时最宽
    路径瓶颈宽度估算（mm，栅格近似，仅报实测）。
    """
    xs = [p[0] for p in pour["points"]]
    ys = [p[1] for p in pour["points"]]
    x0, y0 = min(xs), min(ys)
    width, height = max(xs) - x0, max(ys) - y0
    if width <= EPS or height <= EPS:
        return "uncertain", None, None
    cell = max(width, height) / 240.0
    nx = max(1, math.ceil(width / cell))
    ny = max(1, math.ceil(height / cell))
    copper_grid = bytearray(nx * ny)
    # v0.72 扫描线填充：原逐格 _point_in_pour 是
    # 格子数(≤240²)×顶点数，大多边形/多挖空超时；
    # 改每行求边交点区间再填格，栅格近似口径不变
    for iy in range(ny):
        cy = y0 + (iy + 0.5) * cell
        spans = _pour_spans_at(pour, cy)
        for region in regions:
            spans = _subtract_spans(
                spans, _pour_spans_at(region, cy))
            if not spans:
                break
        for s0, s1 in spans:
            ix0 = max(0, math.ceil((s0 - x0) / cell - 0.5))
            ix1 = min(nx - 1,
                      math.floor((s1 - x0) / cell - 0.5))
            for ix in range(ix0, ix1 + 1):
                copper_grid[iy * nx + ix] = 1

    def anchor_cell(px, py):
        ix = min(nx - 1, max(0, int((px - x0) / cell)))
        iy = min(ny - 1, max(0, int((py - y0) / cell)))
        for radius in range(5):
            best = None
            for jy in range(max(0, iy - radius),
                            min(ny, iy + radius + 1)):
                for jx in range(max(0, ix - radius),
                                min(nx, ix + radius + 1)):
                    if copper_grid[jy * nx + jx]:
                        dist = (jx - ix) ** 2 + (jy - iy) ** 2
                        if best is None or dist < best[0]:
                            best = (dist, jy * nx + jx)
            if best is not None:
                return best[1]
        return None

    cells = [anchor_cell(px, py) for px, py in anchor_pts]
    if any(c is None for c in cells):
        return "uncertain", None, cell
    labels = [-1] * (nx * ny)
    for start in cells:
        if labels[start] >= 0:
            continue
        label = start
        stack = [start]
        labels[start] = label
        while stack:
            cur = stack.pop()
            cx, cy = cur % nx, cur // nx
            for jx, jy in ((cx - 1, cy), (cx + 1, cy),
                           (cx, cy - 1), (cx, cy + 1)):
                if 0 <= jx < nx and 0 <= jy < ny:
                    nxt = jy * nx + jx
                    if copper_grid[nxt] and labels[nxt] < 0:
                        labels[nxt] = label
                        stack.append(nxt)
    if len({labels[c] for c in cells}) > 1:
        return "cut", None, cell
    # 窄颈估算：到非铜格的距离变换 + 锚点间最宽路径
    dist = [-1] * (nx * ny)
    queue = deque()
    for idx in range(nx * ny):
        if not copper_grid[idx]:
            dist[idx] = 0
            queue.append(idx)
    for ix in range(nx):
        for idx in (ix, (ny - 1) * nx + ix):
            if copper_grid[idx] and dist[idx] < 0:
                dist[idx] = 1
                queue.append(idx)
    for iy in range(ny):
        for idx in (iy * nx, iy * nx + nx - 1):
            if copper_grid[idx] and dist[idx] < 0:
                dist[idx] = 1
                queue.append(idx)
    while queue:
        cur = queue.popleft()
        cx, cy = cur % nx, cur // nx
        for jx, jy in ((cx - 1, cy), (cx + 1, cy),
                       (cx, cy - 1), (cx, cy + 1)):
            if 0 <= jx < nx and 0 <= jy < ny:
                nxt = jy * nx + jx
                if dist[nxt] < 0:
                    dist[nxt] = dist[cur] + 1
                    queue.append(nxt)
    targets = set(cells[1:])
    best = {cells[0]: dist[cells[0]]}
    heap = [(-dist[cells[0]], cells[0])]
    bottleneck = None
    while heap:
        neg, cur = heapq.heappop(heap)
        if -neg != best.get(cur):
            continue
        if cur in targets:
            bottleneck = -neg
            break
        cx, cy = cur % nx, cur // nx
        for jx, jy in ((cx - 1, cy), (cx + 1, cy),
                       (cx, cy - 1), (cx, cy + 1)):
            if 0 <= jx < nx and 0 <= jy < ny:
                nxt = jy * nx + jx
                if copper_grid[nxt]:
                    cand = min(-neg, dist[nxt])
                    if cand > best.get(nxt, -1):
                        best[nxt] = cand
                        heapq.heappush(heap, (-cand, nxt))
    neck = max(0.0, (2 * bottleneck - 1) * cell) \
        if bottleneck is not None else None
    return "connected", neck, cell


def _group_pours(entries, with_layer=False):
    """同网（可选同层）同几何签名铺铜分组（v0.72）。

    锚点/搭接判定只测每组代表块、结果展开到组内，
    千块同形铺铜×万锚点不再逐块重复判定。组 dict：
    {rep, indices, layers, by_layer{层:[下标]}}。"""
    groups, by_key = [], {}
    for i, entry in enumerate(entries):
        key = (entry["net"], entry.get("_sig_id", i),
               entry["layer_code"] if with_layer else None)
        group = by_key.get(key)
        if group is None:
            group = {"rep": i, "indices": [], "layers": set(),
                     "by_layer": {}}
            by_key[key] = group
            groups.append(group)
        group["indices"].append(i)
        group["layers"].add(entry["layer_code"])
        group["by_layer"].setdefault(
            entry["layer_code"], []).append(i)
    return groups


def _check_ground_return(pours, copper, pads, vias, traces):
    """ERC-POUR-003：仅显式完整几何调用（见模块 docstring）。"""
    ground = [p for p in copper if _is_ground_net(p["net"])]
    regions = [p for p in pours if p["record_type"] == "REGION"]
    valid_traces = _valid_traces(traces)
    signal_traces = [t for t in valid_traces
                     if not _is_ground_net(t["net"])]
    area_sum = sum(p.get("net_area", 0.0) for p in ground)
    # v0.72：地铺铜按网+几何分组，锚点/过孔只测同网
    # 代表块（原逐锚点扫全部地铺铜，千块同形超时）
    net_groups = _group_pours(ground)
    groups_by_net = {}
    for group in net_groups:
        groups_by_net.setdefault(
            ground[group["rep"]]["net"], []).append(group)
    point_cache = {}
    # 缝合过孔：地过孔同时落在同名地网 >=2 层的地铺铜内
    # 且过孔层跨度覆盖这些层；跨度未知不计数、单独记。
    stitching, stitching_uncertain = 0, 0
    stitching_links = []  # (地铺铜下标, 地铺铜下标)
    for entry in vias if isinstance(vias, list) else []:
        if not isinstance(entry, dict) \
                or not _is_ground_net(entry.get("net")):
            continue
        x, y = _num(entry.get("x_mm")), _num(entry.get("y_mm"))
        if x is None or y is None:
            continue
        net = entry["net"].strip()
        hit_groups = [g for g in groups_by_net.get(net, [])
                      if _point_in_pour(x, y, ground[g["rep"]],
                                        point_cache)]
        hit_layers = set()
        for g in hit_groups:
            hit_layers |= g["layers"]
        if len(hit_layers) < 2:
            continue
        layers, unknown_layer = _anchor_layer_state(entry, "via")
        if unknown_layer:
            stitching_uncertain += 1
        elif layers == "all" or hit_layers <= layers:
            stitching += 1
            reps = [g["by_layer"][layer][0]
                    for g in hit_groups
                    for layer in sorted(g["layers"])]
            stitching_links += [(reps[0], i) for i in reps[1:]]
    measured = {
        "ground_pour_count": len(ground),
        "ground_nets": sorted({p["net"] for p in ground}),
        "ground_layers": sorted({p["layer_code"] for p in ground}),
        "ground_area_mm2_sum": round(area_sum, 3),
        "stitching_via_count": stitching,
        "stitching_via_uncertain_count": stitching_uncertain,
        "stitching_density_per_cm2":
            round(stitching / (area_sum / 100.0), 3)
            if area_sum > EPS else None,
        "stitching_mean_spacing_mm_approx":
            round(math.sqrt(area_sum / stitching), 3)
            if stitching and area_sum > EPS else None,
        "signal_trace_count": len(signal_traces),
        "signal_layers": sorted({t["layer_code"]
                                 for t in signal_traces
                                 if t["layer_code"] is not None}),
        "thresholds_verified": False,
    }
    stitching_note = (
        f"缝合过孔实测 {stitching} 个"
        + (f"、密度约 {measured['stitching_density_per_cm2']} "
           f"个/cm²（地铺铜净面积和约 {round(area_sum, 1)} "
           "mm²，重叠重复计）" if area_sum > EPS else "")
        + "；密度阈值未核对，仅报实测不判定是否足够")
    if not ground:
        if signal_traces:
            return _finding(
                "yellow", "ERC-POUR-003", "地回流",
                f"有 {len(signal_traces)} 条信号走线但无地"
                "铺铜，参考平面缺失，回流路径待确认"
                "（显式完整几何判定）；" + stitching_note,
                "加地铺铜/地平面，或确认地走线回流路径足够",
                reason="GROUND_REFERENCE_MISSING",
                measured=measured)
        if copper or pads or vias:
            return _finding(
                "unknown", "ERC-POUR-003", "地回流",
                "未检出地铺铜且无信号走线数据，参考平面"
                "待确认，不假绿；" + stitching_note,
                "补齐走线/地网数据后复检",
                reason="GROUND_REFERENCE_UNKNOWN",
                measured=measured)
        return _finding(
            "green", "ERC-POUR-003", "地回流",
            "显式完整几何下无铜皮与信号走线，无地回流"
            "可判；" + stitching_note,
            reason="GROUND_NOT_APPLICABLE", measured=measured)
    # 地锚点（同名地网焊盘/过孔落入地铺铜且层兼容）；
    # v0.72 按组判定、坐标去重（同坐标万锚点不重复存）
    definite = [[] for _ in ground]   # 每块的锚点坐标
    uncertain_anchor = [False] * len(ground)
    malformed_ground_anchors = 0
    definite_by_group_layer = {
        id(g): {layer: set() for layer in g["layers"]}
        for g in net_groups}
    uncertain_groups = set()
    for kind, entries in (("pad", pads), ("via", vias)):
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) \
                    or not _is_ground_net(entry.get("net")):
                continue
            x, y = _num(entry.get("x_mm")), _num(entry.get("y_mm"))
            if x is None or y is None:
                malformed_ground_anchors += 1
                continue
            net = entry["net"].strip()
            layers, unknown_layer = _anchor_layer_state(entry, kind)
            for group in groups_by_net.get(net, []):
                if not _point_in_pour(x, y, ground[group["rep"]],
                                      point_cache):
                    continue
                if unknown_layer:
                    uncertain_groups.add(id(group))
                else:
                    hit_layers = group["layers"] \
                        if layers == "all" \
                        else layers & group["layers"]
                    for layer in hit_layers:
                        definite_by_group_layer[id(group)][layer] \
                            .add((x, y))
    for group in net_groups:
        for layer, coords in \
                definite_by_group_layer[id(group)].items():
            for i in group["by_layer"].get(layer, []):
                definite[i] = sorted(coords)
        if id(group) in uncertain_groups:
            for i in group["indices"]:
                uncertain_anchor[i] = True
    trace_touched = [False] * len(ground)
    trace_links = []
    layer_groups = _group_pours(ground, with_layer=True)
    trace_groups = {}
    for group in layer_groups:
        rep = ground[group["rep"]]
        trace_groups.setdefault(
            (rep["net"], rep["layer_code"]), []).append(group)
    for trace in valid_traces:
        if not _is_ground_net(trace["net"]) \
                or trace["layer_code"] is None:
            continue
        hit = []
        for group in trace_groups.get(
                (trace["net"], trace["layer_code"]), []):
            if _trace_touches_pour(trace["points"],
                                   ground[group["rep"]],
                                   point_cache):
                hit.append(group["rep"])
                for i in group["indices"]:
                    trace_touched[i] = True
        trace_links += [(hit[0], i) for i in hit[1:]]
    parent = list(range(len(ground)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)

    for group in layer_groups:
        for i in group["indices"][1:]:
            union(group["rep"], i)
    for gi, ga in enumerate(layer_groups):
        a = ground[ga["rep"]]
        for gb in layer_groups[gi + 1:]:
            b = ground[gb["rep"]]
            if a["net"] == b["net"] \
                    and a["layer_code"] == b["layer_code"] \
                    and _polygons_touch(a["points"], b["points"],
                                        a, b):
                union(ga["rep"], gb["rep"])
    for i, j in stitching_links + trace_links:
        union(i, j)
    issues, uncertain_reasons = [], []
    neck_widths, raster_cells = [], []
    measured["ground_hole_count"] = sum(len(p["holes"])
                                        for p in ground)
    measured["overlapping_region_count"] = 0
    for net in sorted({p["net"] for p in ground}):
        idxs = [i for i, p in enumerate(ground) if p["net"] == net]
        anchored_roots = {find(i) for i in idxs if definite[i]}
        if len(anchored_roots) > 1:
            issues.append(
                f"地网 {net} 铺铜被分割成 "
                f"{len(anchored_roots)} 个带地锚点的互不"
                "连通分量，回流须绕行（同层分离或跨层"
                "无缝合过孔连接）")
        if not anchored_roots and not any(trace_touched[i]
                                          for i in idxs):
            if any(uncertain_anchor[i] for i in idxs):
                uncertain_reasons.append(
                    f"地网 {net} 锚点层跨度未知，连通性待确认")
            elif signal_traces:
                issues.append(
                    f"地网 {net} 铺铜无地焊盘/过孔/走线"
                    "落点，疑似悬浮，地回流无落点")
            else:
                uncertain_reasons.append(
                    f"地网 {net} 无地锚点且无信号走线数据，"
                    "回流落点待确认")
    region_groups = _group_pours(regions, with_layer=True)
    overlap_cache = {}
    raster_cache = {}
    for i, pour in enumerate(ground):
        overlap_key = (pour["layer_code"],
                       pour.get("_sig_id", i))
        if overlap_key not in overlap_cache:
            reps, count = [], 0
            for group in region_groups:
                region = regions[group["rep"]]
                if region["layer_code"] == pour["layer_code"] \
                        and _polygons_touch(
                            region["points"], pour["points"],
                            region, pour):
                    reps.append(region)
                    count += len(group["indices"])
            overlap_cache[overlap_key] = (reps, count)
        overlapping, overlap_count = overlap_cache[overlap_key]
        measured["overlapping_region_count"] += overlap_count
        if len(definite[i]) < 2 \
                or not (pour["holes"] or overlapping):
            continue
        raster_key = (pour.get("_sig_id", i),
                      tuple(r.get("_sig_id", id(r))
                            for r in overlapping),
                      tuple(definite[i]))
        if raster_key not in raster_cache:
            raster_cache[raster_key] = _raster_anchor_state(
                pour, overlapping, definite[i])
        state, neck, cell = raster_cache[raster_key]
        if cell is not None:
            raster_cells.append(round(cell, 4))
        label = pour["id"] if pour["id"] is not None else f"#{i + 1}"
        if state == "cut":
            issues.append(
                f"地铺铜 {label}（{pour['net']}，层 "
                f"{pour['layer_code']}）被挖空/禁止铺铜区"
                "切断，两侧地锚点在铜内不连通，回流须绕行")
        elif state == "uncertain":
            uncertain_reasons.append(
                f"地铺铜 {label} 挖空/REGION 切断判定"
                "栅格无法确认，待确认")
        elif neck is not None:
            neck_widths.append(round(neck, 3))
    if neck_widths:
        measured["neck_width_mm_approx"] = min(neck_widths)
    if raster_cells:
        measured["raster_cell_mm"] = max(raster_cells)
    if malformed_ground_anchors:
        uncertain_reasons.append(
            f"{malformed_ground_anchors} 个地锚点坐标畸形，"
            "连通性待确认")
    if issues:
        return _finding(
            "yellow", "ERC-POUR-003", "地回流",
            "；".join(issues) + "（显式完整几何判定）；"
            + stitching_note,
            "合并地铺铜/加缝合过孔/缩小挖空或禁止铺铜区，"
            "让地锚点在铜内连通",
            reason="GROUND_RETURN_BOTTLENECK", measured=measured)
    if uncertain_reasons:
        return _finding(
            "unknown", "ERC-POUR-003", "地回流",
            "；".join(uncertain_reasons) + "，不假绿；"
            + stitching_note,
            "补齐地锚点层跨度/坐标后复检",
            reason="GROUND_RETURN_UNKNOWN", measured=measured)
    return _finding(
        "green", "ERC-POUR-003", "地回流",
        f"地网 {'/'.join(measured['ground_nets'])} 铺铜 "
        f"{len(ground)} 块未检出分割/挖空切断/参考平面"
        "缺失（显式完整几何判定；层叠邻接与阻抗未"
        "核对，不宣称回流路径良好）；" + stitching_note
        + (f"；挖空窄颈宽度实测约 "
           f"{measured['neck_width_mm_approx']} mm"
           "（栅格近似，阈值未核对仅报实测）"
           if neck_widths else ""),
        reason="GROUND_RETURN_OK", measured=measured)


def _malformed_anchor_data(ir):
    """显式完整几何下锚点/走线畸形计数（v0.70）。

    此前 pads/vias/traces 里的垃圾条目被静默丢弃：空铜皮
    + 畸形信号走线曾判「无地回流可判」绿灯，垃圾锚点
    混在正常锚点里也照样全绿。声明几何完整却带畸形
    条目 = 数据自相矛盾，灰灯不猜。字段缺失（未带
    traces 等）不算畸形，保持既有口径。
    """
    bad = 0
    for key in ("pads", "vias"):
        entries = ir.get(key)
        if entries is None:
            continue
        if not isinstance(entries, list):
            bad += 1
            continue
        for entry in entries:
            if not isinstance(entry, dict) \
                    or not (isinstance(entry.get("net"), str)
                            and entry["net"].strip()) \
                    or _num(entry.get("x_mm")) is None \
                    or _num(entry.get("y_mm")) is None:
                bad += 1
    traces = ir.get("traces")
    if traces is not None:
        if not isinstance(traces, list):
            bad += 1
        else:
            for trace in traces:
                if not isinstance(trace, dict) \
                        or not (isinstance(trace.get("net"), str)
                                and trace["net"].strip()):
                    bad += 1
                    continue
                pts = _points(trace.get("points_mm")
                              or trace.get("points"))
                layer = trace.get("layer_code", trace.get("layer"))
                if pts is None or len(pts) < 2 or (
                        layer is not None
                        and _layer_code(layer) is None):
                    bad += 1
    return bad


def check_pour(ir):
    """铺铜孤岛+地回流检查入口（--checks pour 同名约定）。"""
    if not isinstance(ir, dict):
        return [_finding("unknown", "ERC-POUR-001", "铺铜几何",
                         "输入不是对象，铺铜几何待确认",
                         "提供含 pours/pads/vias 的板参或工程 IR",
                         reason="POUR_INPUT_MALFORMED"),
                _ground_gray("输入不是对象，地回流几何待确认，"
                             "不假绿")]
    raw_pours = ir.get("pours")
    declared_complete = ir.get("pours_complete") is True
    if raw_pours is None:
        return [_finding(
            "unknown", "ERC-POUR-001", "铺铜几何",
            "输入未带 pours 字段：POUR/FILL/REGION 字段布局"
            "未逐字段定版（待 dot 真机样本），孤岛判定尚未"
            "对真实工程实现，结论待确认，不假绿",
            "等 POUR 字段定版后复检，或在 JSON 输入中显式"
            "声明 pours_complete 与完整几何",
            reason="POUR_GEOMETRY_UNVERIFIED"),
            _ground_gray("输入未带 pours 字段：POUR 字段布局"
                         "未逐字段定版（待 dot 真机样本），"
                         "地回流判定尚未对真实工程实现，"
                         "待确认，不假绿")]
    if not isinstance(raw_pours, list) \
            or len(raw_pours) > _MAX_POURS:
        return [_finding("unknown", "ERC-POUR-001", "铺铜几何",
                         "pours 不是列表或条目超上限，待确认",
                         "修复 pours 数据后复检",
                         reason="POUR_INPUT_MALFORMED"),
                _ground_gray("pours 不是列表或条目超上限，"
                             "地回流待确认，不假绿")]
    pours, problems = [], []
    for entry in raw_pours:
        pour, probs = _normalize_pour(entry)
        if pour is not None:
            pours.append(pour)
        problems.extend(probs)
    _sig_ids = {}
    for pour in pours:
        pour["_sig_id"] = _sig_ids.setdefault(
            pour["geom_sig"], len(_sig_ids))
    copper = [p for p in pours if p["record_type"] in ("POUR", "FILL")]
    complete = declared_complete or (
        bool(pours) and all(p["geometry_complete"] for p in pours))
    if problems or not complete:
        detail = ("铺铜几何不完整，孤岛判定未实现/未启用："
                  "POUR/FILL/REGION 字段布局未逐字段定版"
                  "（待 dot 真机样本）")
        if pours:
            detail += (f"；防御性提取 {len(pours)} 块"
                       f"（铜皮 {len(copper)}、REGION "
                       f"{len(pours) - len(copper)}）")
        if problems:
            detail += "；问题：" + "；".join(problems[:8])
        if not complete and not problems:
            detail += "；几何完整性未显式声明"
        return [_finding(
            "unknown", "ERC-POUR-001", "铺铜几何", detail,
            "等 POUR 字段定版后复检；合成/显式完整几何可"
            "声明 pours_complete=true 启用孤岛判定",
            reason="POUR_GEOMETRY_UNVERIFIED"),
            _ground_gray("铺铜几何不完整，地回流瓶颈判定"
                         "未实现/未启用：POUR/FILL/REGION "
                         "字段布局未逐字段定版（待 dot "
                         "真机样本），待确认，不假绿")]
    malformed = _malformed_anchor_data(ir)
    if malformed:
        return [_finding(
            "unknown", "ERC-POUR-001", "铺铜几何",
            f"显式完整几何却带 {malformed} 条畸形 "
            "pads/vias/traces 条目（非对象/缺网络/坐标或"
            "点列非法），孤岛连通性待确认，不假绿",
            "修复或移除畸形锚点/走线条目后复检",
            reason="POUR_ANCHOR_MALFORMED"),
            _ground_gray("锚点/走线条目畸形，地回流连通性"
                         "待确认，不假绿")]
    if not copper:
        return [_finding("green", "ERC-POUR-002", "铺铜孤岛",
                         "显式完整几何下无 POUR/FILL 铜皮，"
                         "无孤岛可判（REGION 不参与判定）",
                         reason="NO_COPPER_POUR"),
                _check_ground_return(
                    pours, copper,
                    ir.get("pads") if isinstance(
                        ir.get("pads"), list) else [],
                    ir.get("vias") if isinstance(
                        ir.get("vias"), list) else [],
                    ir.get("traces"))]
    pads, vias = ir.get("pads"), ir.get("vias")
    if not isinstance(pads, list) or not isinstance(vias, list) \
            or len(pads) + len(vias) > _MAX_ANCHORS:
        return [_finding(
            "unknown", "ERC-POUR-001", "铺铜几何",
            "pads/vias 锚点缺失或超上限，孤岛连通性待确认，"
            "不假绿", "补齐 pads/vias 后复检",
            reason="POUR_ANCHORS_MISSING"),
            _ground_gray("pads/vias 锚点缺失或超上限，"
                         "地回流连通性待确认，不假绿")]
    traces = ir.get("traces") if isinstance(ir.get("traces"), list) \
        else []
    # 连通图：节点=铜皮块；边=同网同层搭接/同网走线桥接；
    # 锚点=同网焊盘/过孔落入多边形且层兼容
    parent = list(range(len(copper)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)

    # v0.72：同网同层同几何分组，搭接/锚点/走线只测
    # 代表块（千块同形铺铜×万锚点曾逐块重复判定超时）
    layer_groups = _group_pours(copper, with_layer=True)
    for group in layer_groups:
        for i in group["indices"][1:]:
            union(group["rep"], i)
    for gi, ga in enumerate(layer_groups):
        a = copper[ga["rep"]]
        for gb in layer_groups[gi + 1:]:
            b = copper[gb["rep"]]
            if a["net"] == b["net"] \
                    and a["layer_code"] == b["layer_code"] \
                    and _polygons_touch(a["points"], b["points"],
                                        a, b):
                union(ga["rep"], gb["rep"])
    anchored, uncertain = set(), set()
    net_groups = _group_pours(copper)
    groups_by_net = {}
    for group in net_groups:
        groups_by_net.setdefault(
            copper[group["rep"]]["net"], []).append(group)
    anchored_layers = {id(g): set() for g in net_groups}
    uncertain_groups = set()
    point_cache = {}
    for kind, entries in (("pad", pads), ("via", vias)):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            net = entry.get("net")
            x, y = _num(entry.get("x_mm")), _num(entry.get("y_mm"))
            if not isinstance(net, str) or x is None or y is None:
                continue
            net = net.strip()
            layers, unknown_layer = _anchor_layer_state(entry, kind)
            for group in groups_by_net.get(net, []):
                if anchored_layers[id(group)] >= group["layers"]:
                    continue  # 该组各层已锚定，不再重复测
                if not _point_in_pour(x, y,
                                      copper[group["rep"]],
                                      point_cache):
                    continue
                if unknown_layer:
                    uncertain_groups.add(id(group))
                elif layers == "all":
                    anchored_layers[id(group)] |= group["layers"]
                else:
                    anchored_layers[id(group)] |= \
                        layers & group["layers"]
    for group in net_groups:
        for layer in anchored_layers[id(group)]:
            anchored.update(group["by_layer"].get(layer, []))
        if id(group) in uncertain_groups:
            uncertain.update(group["indices"])
    trace_groups = {}
    for group in layer_groups:
        rep = copper[group["rep"]]
        trace_groups.setdefault(
            (rep["net"], rep["layer_code"]), []).append(group)
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        net = trace.get("net")
        layer = _layer_code(trace.get("layer_code",
                                      trace.get("layer")))
        pts = _points(trace.get("points_mm")
                      or trace.get("points"))
        if not isinstance(net, str) or layer is None \
                or pts is None or len(pts) < 2:
            continue
        net = net.strip()
        hit = [g["rep"] for g in trace_groups.get((net, layer), [])
               if _trace_touches_pour(pts, copper[g["rep"]],
                                      point_cache)]
        for i in hit[1:]:
            union(hit[0], i)
    anchored_roots = {find(i) for i in anchored}
    uncertain_roots = {find(i) for i in uncertain}
    findings = []
    for i, pour in enumerate(copper):
        root = find(i)
        label = pour["id"] if pour["id"] is not None else f"#{i + 1}"
        if root in anchored_roots:
            continue
        if root in uncertain_roots:
            findings.append(_finding(
                "unknown", "ERC-POUR-002", "铺铜孤岛",
                f"铺铜 {label}（{pour['net']}，层 "
                f"{pour['layer_code']}）内有同网锚点但层跨度"
                "未知，连通性待确认，不猜",
                "确认过孔跨度/焊盘层后复检",
                reason="POUR_ANCHOR_LAYER_UNKNOWN",
                pour_id=pour["id"], net=pour["net"]))
        else:
            findings.append(_finding(
                "yellow", "ERC-POUR-002", "铺铜孤岛",
                f"铺铜 {label}（{pour['net']}，层 "
                f"{pour['layer_code']}）无同网焊盘/过孔锚点，"
                "疑似孤岛铜皮（连通图判定，显式完整几何）",
                "确认是否为有意散热/屏蔽铜皮；否则加缝合"
                "过孔或与同网铜皮搭接",
                reason="POUR_ISLAND",
                pour_id=pour["id"], net=pour["net"]))
    if not findings:
        findings.append(_finding(
            "green", "ERC-POUR-002", "铺铜孤岛",
            f"{len(copper)} 块铜皮均有同网焊盘/过孔锚点"
            "（连通图判定，显式完整几何），未检出孤岛",
            reason="POUR_ALL_ANCHORED"))
    findings.append(_check_ground_return(pours, copper, pads,
                                         vias, traces))
    return findings
