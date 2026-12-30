"""CouponGuard 铺铜孤岛检查骨架（v0.68）。

两条规则（--checks pour / MCP checks=["pour"]）：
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
import math

EPS = 1e-9
_MAX_POURS = 20000
_MAX_POINTS = 10000
_MAX_ANCHORS = 200000

_COPPER_LAYERS = {1, 2} | set(range(15, 47))
_MULTI_LAYER = 12  # PAD layer12=MULTI 多层（v0.55 定版）


def _finding(level, rule_id, item, detail, advice="", reason=None,
             pour_id=None, net=None):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown", "reason": reason,
            "pour_id": pour_id, "net": net}


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and math.isfinite(val):
        return float(val)
    return None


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
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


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
    layer = entry.get("layer_code", entry.get("layer"))
    layer = int(layer) if _num(layer) is not None \
        and float(layer) == int(layer) else None
    if layer is None:
        problems.append("缺图层 layer_code")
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
    return {"id": entry.get("id"), "record_type": rtype,
            "net": net, "layer_code": layer, "points": pts,
            "holes": holes,
            "geometry_complete": entry.get("geometry_complete")
            is True}, problems


def _on_segment(px, py, x1, y1, x2, y2):
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if abs(cross) > 1e-9:
        return False
    return min(x1, x2) - EPS <= px <= max(x1, x2) + EPS \
        and min(y1, y2) - EPS <= py <= max(y1, y2) + EPS


def _point_in_polygon(px, py, pts):
    """射线法，边界算内。"""
    inside = False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if _on_segment(px, py, x1, y1, x2, y2):
            return True
        if (y1 > py) != (y2 > py):
            x_cross = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_cross:
                inside = not inside
    return inside


def _point_in_pour(px, py, pour):
    if not _point_in_polygon(px, py, pour["points"]):
        return False
    return not any(_point_in_polygon(px, py, hole)
                   and not any(_on_segment(px, py, x1, y1, x2, y2)
                               for (x1, y1), (x2, y2)
                               in zip(hole, hole[1:] + hole[:1]))
                   for hole in pour["holes"])


def _segments_intersect(a, b, c, d):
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


def _polygons_touch(p1, p2):
    if any(_point_in_polygon(x, y, p2) for x, y in p1) \
            or any(_point_in_polygon(x, y, p1) for x, y in p2):
        return True
    edges2 = list(zip(p2, p2[1:] + p2[:1]))
    return any(_segments_intersect(a, b, c, d)
               for a, b in zip(p1, p1[1:] + p1[:1])
               for c, d in edges2)


def _trace_touches_pour(trace_pts, pour):
    if any(_point_in_pour(x, y, pour) for x, y in trace_pts):
        return True
    edges = list(zip(pour["points"],
                     pour["points"][1:] + pour["points"][:1]))
    return any(_segments_intersect(a, b, c, d)
               for a, b in zip(trace_pts, trace_pts[1:])
               for c, d in edges)


def _anchor_layer_state(entry, kind):
    """锚点层状态：("all"|层码集合, 是否未知)。

    焊盘 layer12=MULTI 通孔跨层；过孔 span 定版才有
    起止层，span_unknown/无 span 信息但声明通孔
    （via_span.declared=through）按跨全部铜层；其余
    未知不猜。
    """
    layer = entry.get("layer_code", entry.get("layer"))
    layer = int(layer) if _num(layer) is not None \
        and float(layer) == int(layer) else None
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
    sta, end = span.get("start_layer_code"), span.get("end_layer_code")
    if _num(sta) is not None and _num(end) is not None:
        return {int(sta), int(end)}, False
    if span.get("declared") == "through" \
            or entry.get("via_kind") == "through" \
            or layer is None and not span:
        # JSON 合成输入未声明跨度的过孔按通孔处理；
        # 解析器提取的过孔恒带 via_span，不走此路
        return "all", False
    if layer in _COPPER_LAYERS:
        return {layer}, False
    return None, True


def check_pour(ir):
    """铺铜孤岛检查入口（--checks pour 同名约定）。"""
    if not isinstance(ir, dict):
        return [_finding("unknown", "ERC-POUR-001", "铺铜几何",
                         "输入不是对象，铺铜几何待确认",
                         "提供含 pours/pads/vias 的板参或工程 IR",
                         reason="POUR_INPUT_MALFORMED")]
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
            reason="POUR_GEOMETRY_UNVERIFIED")]
    if not isinstance(raw_pours, list) \
            or len(raw_pours) > _MAX_POURS:
        return [_finding("unknown", "ERC-POUR-001", "铺铜几何",
                         "pours 不是列表或条目超上限，待确认",
                         "修复 pours 数据后复检",
                         reason="POUR_INPUT_MALFORMED")]
    pours, problems = [], []
    for entry in raw_pours:
        pour, probs = _normalize_pour(entry)
        if pour is not None:
            pours.append(pour)
        problems.extend(probs)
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
            reason="POUR_GEOMETRY_UNVERIFIED")]
    if not copper:
        return [_finding("green", "ERC-POUR-002", "铺铜孤岛",
                         "显式完整几何下无 POUR/FILL 铜皮，"
                         "无孤岛可判（REGION 不参与判定）",
                         reason="NO_COPPER_POUR")]
    pads, vias = ir.get("pads"), ir.get("vias")
    if not isinstance(pads, list) or not isinstance(vias, list) \
            or len(pads) + len(vias) > _MAX_ANCHORS:
        return [_finding(
            "unknown", "ERC-POUR-001", "铺铜几何",
            "pads/vias 锚点缺失或超上限，孤岛连通性待确认，"
            "不假绿", "补齐 pads/vias 后复检",
            reason="POUR_ANCHORS_MISSING")]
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

    for i, a in enumerate(copper):
        for j in range(i + 1, len(copper)):
            b = copper[j]
            if a["net"] == b["net"] \
                    and a["layer_code"] == b["layer_code"] \
                    and _polygons_touch(a["points"], b["points"]):
                union(i, j)
    anchored, uncertain = set(), set()
    for kind, entries in (("pad", pads), ("via", vias)):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            net = entry.get("net")
            x, y = _num(entry.get("x_mm")), _num(entry.get("y_mm"))
            if not isinstance(net, str) or x is None or y is None:
                continue
            layers, unknown_layer = _anchor_layer_state(entry, kind)
            for i, pour in enumerate(copper):
                if pour["net"] != net \
                        or not _point_in_pour(x, y, pour):
                    continue
                if unknown_layer:
                    uncertain.add(i)
                elif layers == "all" \
                        or pour["layer_code"] in layers:
                    anchored.add(i)
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        net = trace.get("net")
        layer = trace.get("layer_code", trace.get("layer"))
        layer = int(layer) if _num(layer) is not None \
            and float(layer) == int(layer) else None
        pts = _points(trace.get("points_mm")
                      or trace.get("points"))
        if not isinstance(net, str) or layer is None \
                or pts is None or len(pts) < 2:
            continue
        hit = [i for i, pour in enumerate(copper)
               if pour["net"] == net
               and pour["layer_code"] == layer
               and _trace_touches_pour(pts, pour)]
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
    return findings
