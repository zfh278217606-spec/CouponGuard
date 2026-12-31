"""CouponGuard 走线质量检查（v0.8 原型，合成几何）。

三条规则，输入 BoardIR 风格 dict 的 traces 字段：
    traces: [{net, layer, width_mm, points: [[x, y], ...],
              segments: [{width_mm, ...}, ...]（可选，逐段宽度）}]
坐标单位 mm。当前 .eprj3 解析器尚未提取走线几何，工程输入
启用 --checks trace 时报灰灯说明缺什么，绝不假绿。

- DFM-TRC-001 锐角/酸液陷阱：相邻线段在顶点处的内夹角
  <90° 报黄、<45° 报红；135° 拐弯正常不报。角度是几何
  事实，不依赖未核对的工艺阈值，可直接判定。
- DFM-TRC-002 stub 残桩：走线端点度数为 1（不与任何其他
  走线顶点重合，snap 容差 1e-3mm）且不在 pads/vias 坐标
  附近，视为悬空残桩。stub 长度阈值是工艺参数，未经官方
  核对时 strict 灰灯只报实测端段长度；传入 verified 阈值
  （thresholds 参数或 JSON 的 trace_thresholds）才判定：
  超阈值黄。无 pads/vias 数据时灰灯（分不清残桩与正常端点）。
- DFM-TRC-003 线宽突变/缩颈：同 net 相邻段宽度比
  min/max <0.5 报黄。需 traces 带 segments 逐段宽度；
  只有整线 width_mm 时灰灯说明无法判定逐段突变。

缺 traces 字段整体灰灯；traces 显式为空列表表示无走线，
三条规则均绿（不适用）。
"""
import math

ANGLE_EPS_DEG = 1e-6   # 角度容差（度），只吸收浮点表示误差
SNAP_MM = 1e-3         # 端点重合判定容差 mm
NECK_RATIO = 0.5       # 线宽突变比阈值（几何比值，非工艺阈值）

REASON_MISSING_TRACES = "MISSING_TRACE_GEOMETRY"
REASON_MISSING_PADS = "MISSING_PAD_VIA_GEOMETRY"
REASON_MISSING_SEGMENTS = "MISSING_SEGMENT_WIDTHS"
REASON_UNVERIFIED = "UNVERIFIED_RULE"


def _finding(level, rule_id, item, detail, advice="", reason=None,
             measured_mm=None, category=None, layer=None, net=None,
             x_mm=None, y_mm=None):
    f = {"level": level, "rule_id": rule_id, "item": item,
         "detail": detail, "advice": advice,
         "coupon_impact": "unknown" if level == "unknown" else "none",
         "reason": reason, "measured_mm": measured_mm,
         "category": category}
    if layer is not None:
        f["layer"] = layer
    if net is not None:
        f["net"] = net
    if x_mm is not None:
        f["x_mm"] = x_mm
    if y_mm is not None:
        f["y_mm"] = y_mm
    return f


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) else None


def _point(raw):
    if isinstance(raw, dict):
        x = _num(raw.get("x_mm", raw.get("x")))
        y = _num(raw.get("y_mm", raw.get("y")))
    elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
        x, y = _num(raw[0]), _num(raw[1])
    else:
        return None
    return (x, y) if x is not None and y is not None else None


def _parse_traces(ir):
    """返回 (traces, present, bad)：traces 为归一化列表，
    present 表示字段存在且为列表，bad 为非法条目数。"""
    if not isinstance(ir, dict) or "traces" not in ir:
        return [], False, 0
    raw = ir["traces"]
    if not isinstance(raw, list):
        return [], False, 0
    traces, bad = [], 0
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            bad += 1
            continue
        points_raw = entry.get("points")
        points = [_point(p) for p in points_raw] \
            if isinstance(points_raw, list) else []
        if len(points) < 2 or any(p is None for p in points):
            bad += 1
            continue
        segments = entry.get("segments")
        seg_widths = None
        if isinstance(segments, list) and segments:
            seg_widths = []
            for seg in segments:
                w = _num(seg.get("width_mm", seg.get("width"))) \
                    if isinstance(seg, dict) else _num(seg)
                seg_widths.append(w if w is not None and w > 0 else None)
        traces.append({
            "net": str(entry.get("net") or entry.get("net_name")
                       or f"走线{idx + 1}"),
            "layer": str(entry["layer"]) if entry.get("layer") else None,
            "width_mm": _num(entry.get("width_mm", entry.get("width"))),
            "points": points,
            "segment_widths": seg_widths,
            # v0.51：ARC 提取为 kind="arc"，points 只是起终点；
            # 弧段不进折线角度/缩颈检查，不拿弦长当弧长。
            "kind": "arc" if entry.get("kind") == "arc" else "line",
        })
    return traces, True, bad


def _threshold(thresholds, rule_id):
    """取经核对阈值（同 dfm.py 纪律）；未 verified 一律 None。"""
    if not isinstance(thresholds, dict):
        return None
    entry = thresholds.get(rule_id)
    if not isinstance(entry, dict) or entry.get("verified") is not True:
        return None
    for key in ("threshold_mm", "value", "max_mm", "min_mm"):
        val = _num(entry.get(key))
        if val is not None and val >= 0:
            return val
    return None


# -------------------------------------------------------------- DFM-TRC-001
def _check_acute(traces):
    rule_id, item = "DFM-TRC-001", "锐角拐弯"
    out = []
    for tr in traces:
        pts = tr["points"]
        for i in range(1, len(pts) - 1):
            ax, ay = pts[i - 1][0] - pts[i][0], pts[i - 1][1] - pts[i][1]
            bx, by = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            na, nb = math.hypot(ax, ay), math.hypot(bx, by)
            if na <= 0 or nb <= 0:
                continue  # 重合点无方向，跳过（不编造角度）
            cosang = max(-1.0, min(1.0, (ax * bx + ay * by) / (na * nb)))
            angle = math.degrees(math.acos(cosang))
            if angle < 90.0 - ANGLE_EPS_DEG:
                level = "red" if angle < 45.0 - ANGLE_EPS_DEG else "yellow"
                out.append(_finding(
                    level, rule_id, f"{item} · {tr['net']}",
                    f"顶点 ({pts[i][0]:g}, {pts[i][1]:g})mm 内夹角 "
                    f"{angle:.1f}° < 90°，锐角酸液陷阱风险",
                    "改 135° 拐弯或圆弧走线",
                    category="acute-angle", layer=tr["layer"],
                    net=tr["net"], x_mm=pts[i][0], y_mm=pts[i][1]))
    if not out:
        out.append(_finding("green", rule_id, item,
                            "无 <90° 锐角拐弯", category="acute-angle"))
    return out


# -------------------------------------------------------------- DFM-TRC-002
def _snap_key(pt):
    return (round(pt[0] / SNAP_MM), round(pt[1] / SNAP_MM))


def _pad_via_points(ir):
    """返回 (坐标列表, 是否有 pads/vias 字段)。"""
    points, present = [], False
    for key in ("pads", "vias", "holes"):
        val = ir.get(key) if isinstance(ir, dict) else None
        if isinstance(val, list):
            present = True
            for entry in val:
                if isinstance(entry, dict):
                    pt = _point({"x": entry.get("x_mm", entry.get("x")),
                                 "y": entry.get("y_mm", entry.get("y"))})
                    if pt is not None:
                        points.append(pt)
    return points, present


def _check_stub(ir, traces, thresholds):
    rule_id, item = "DFM-TRC-002", "stub 残桩"
    anchors, anchors_present = _pad_via_points(ir)
    if not anchors_present:
        return [_finding("unknown", rule_id, item,
                         "无 pads/vias 坐标数据，分不清悬空残桩与"
                         "正常走线端点，待确认",
                         "解析器提取焊盘/过孔坐标或用 JSON 补齐后复检",
                         reason=REASON_MISSING_PADS, category="stub")]
    # 顶点度数：端点与任何走线顶点（含自身另一端/中间点）重合即非悬空
    vertex_count = {}
    for tr in traces:
        for pt in tr["points"]:
            key = _snap_key(pt)
            vertex_count[key] = vertex_count.get(key, 0) + 1

    # 锚点网格索引，避免端点×锚点两两比较的平方爆炸
    anchor_grid = {}
    for ax, ay in anchors:
        anchor_grid.setdefault(_snap_key((ax, ay)), []).append((ax, ay))

    def near_anchor(pt):
        cx, cy = _snap_key(pt)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ax, ay in anchor_grid.get((cx + dx, cy + dy), ()):
                    if math.hypot(pt[0] - ax, pt[1] - ay) <= SNAP_MM:
                        return True
        return False

    stubs = []  # (端段长度, net, layer, 端点)
    arc_dangling = []  # (net, layer, 端点)：弧端点悬空，弧长不以弦长代
    for tr in traces:
        pts = tr["points"]
        for end_pt, next_pt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            if vertex_count.get(_snap_key(end_pt), 0) > 1:
                continue
            if near_anchor(end_pt):
                continue
            if tr.get("kind") == "arc":
                arc_dangling.append((tr["net"], tr["layer"], end_pt))
                continue
            length = math.hypot(end_pt[0] - next_pt[0],
                                end_pt[1] - next_pt[1])
            stubs.append((length, tr["net"], tr["layer"], end_pt))
    if not stubs and not arc_dangling:
        return [_finding("green", rule_id, item,
                         "无悬空走线端点", category="stub")]
    if arc_dangling and not stubs:
        net, layer, pt = arc_dangling[0]
        return [_finding(
            "unknown", rule_id, item,
            f"发现 {len(arc_dangling)} 个悬空弧端点（如 {net} "
            f"({pt[0]:g}, {pt[1]:g})mm），弧段长度不以端点弦长"
            "冒充，stub 待确认",
            "确认弧端点连接或删除残桩后复检",
            reason=REASON_UNVERIFIED, category="stub",
            layer=layer, net=net, x_mm=pt[0], y_mm=pt[1])]
    threshold = _threshold(thresholds, rule_id)
    if threshold is None:
        worst = max(stubs, key=lambda s: s[0])
        return [_finding(
            "unknown", rule_id, item,
            f"发现 {len(stubs)} 个悬空端点，最长端段 "
            f"{worst[0]:.3f}mm（{worst[1]}）；stub 长度阈值未经"
            "官方核对（strict 模式），只报实测值，阻断绿灯",
            "对官方工艺核对 stub 阈值后以 verified 阈值复检，"
            "或删除残桩",
            reason=REASON_UNVERIFIED, measured_mm=worst[0],
            category="stub", layer=worst[2], net=worst[1],
            x_mm=worst[3][0], y_mm=worst[3][1])]
    out = []
    for length, net, layer, pt in stubs:
        if length > threshold + 1e-9:
            out.append(_finding(
                "yellow", rule_id, f"{item} · {net}",
                f"端点 ({pt[0]:g}, {pt[1]:g})mm 悬空，端段长 "
                f"{length:.3f}mm > 核对阈值 {threshold:g}mm，残桩",
                "删除残桩或接到焊盘/过孔",
                measured_mm=length, category="stub", layer=layer,
                net=net, x_mm=pt[0], y_mm=pt[1]))
    if not out:
        out.append(_finding("green", rule_id, item,
                            f"{len(stubs)} 个悬空端点端段均未超核对阈值 "
                            f"{threshold:g}mm", category="stub"))
    return out


# -------------------------------------------------------------- DFM-TRC-003
def _check_neck(traces):
    rule_id, item = "DFM-TRC-003", "线宽突变/缩颈"
    out = []
    missing = []
    for tr in traces:
        widths = tr["segment_widths"]
        if not widths or len(widths) != len(tr["points"]) - 1 \
                or any(w is None for w in widths):
            missing.append(tr["net"])
            continue
        for i in range(len(widths) - 1):
            ratio = min(widths[i], widths[i + 1]) \
                / max(widths[i], widths[i + 1])
            if ratio < NECK_RATIO - 1e-9:
                pt = tr["points"][min(i + 1, len(tr["points"]) - 1)]
                out.append(_finding(
                    "yellow", rule_id, f"{item} · {tr['net']}",
                    f"相邻段线宽 {widths[i]:g}mm → {widths[i + 1]:g}mm，"
                    f"比值 {ratio:.2f} < {NECK_RATIO:g}，缩颈",
                    "渐变过渡或统一线宽",
                    measured_mm=min(widths[i], widths[i + 1]),
                    category="trace-width", layer=tr["layer"],
                    net=tr["net"], x_mm=pt[0], y_mm=pt[1]))
    if missing:
        out.append(_finding(
            "unknown", rule_id, item,
            f"{len(missing)} 条走线只有整线宽度、无 segments 逐段宽度"
            f"（{', '.join(missing[:5])}），线宽突变待确认",
            "提取逐段宽度或用 JSON 补齐 segments 后复检",
            reason=REASON_MISSING_SEGMENTS, category="trace-width"))
    if not out:
        out.append(_finding("green", rule_id, item,
                            "无相邻段线宽比 <0.5 的缩颈",
                            category="trace-width"))
    return out


def check_traces(ir, thresholds=None) -> list[dict]:
    """走线质量检查入口。thresholds 见模块 docstring；
    默认 strict：stub 阈值未核对只报实测长度灰灯。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("trace_thresholds")
    traces, present, bad = _parse_traces(ir)
    if not present:
        return [_finding("unknown", "DFM-TRC-000", "走线质量",
                         "无 traces 走线几何字段，走线质量待确认",
                         "解析器提取走线几何或用 JSON 补齐 traces 后复检",
                         reason=REASON_MISSING_TRACES, category="trace")]
    if not traces and not bad and ir.get("traces_complete") is False:
        return [_finding("unknown", "DFM-TRC-000", "走线质量",
                         "走线提取不完整（字段布局未识别），"
                         "不能确认无走线，待确认",
                         "待字段布局确认后复检",
                         reason=REASON_MISSING_TRACES, category="trace")]
    if not traces and not bad:
        return [_finding("green", rule_id, item, "无走线，本规则不适用",
                         category=cat)
                for rule_id, item, cat in (
                    ("DFM-TRC-001", "锐角拐弯", "acute-angle"),
                    ("DFM-TRC-002", "stub 残桩", "stub"),
                    ("DFM-TRC-003", "线宽突变/缩颈", "trace-width"))]
    findings = []
    if bad:
        findings.append(_finding(
            "unknown", "DFM-TRC-000", "走线质量",
            f"{bad} 条走线条目非法（缺 points 或坐标非法），未参与检查",
            "修复走线数据后复检", reason=REASON_MISSING_TRACES,
            category="trace"))
    lines = [tr for tr in traces if tr.get("kind") != "arc"]
    arcs = [tr for tr in traces if tr.get("kind") == "arc"]
    degenerate = sum(
        1 for tr in lines for a, b in zip(tr["points"], tr["points"][1:])
        if a == b)
    if degenerate:
        findings.append(_finding(
            "unknown", "DFM-TRC-000", "走线质量",
            f"{degenerate} 段走线零长度（相邻顶点重合），角度无法判定",
            "清理重复顶点后复检", reason=REASON_MISSING_TRACES,
            category="trace"))
    if lines or not arcs:
        findings.extend(_check_acute(lines))
    findings.extend(_check_stub(ir, traces, thresholds))
    if lines or not arcs:
        findings.extend(_check_neck(lines))
    if arcs:
        # 弧段已提取（v0.51），但锐角/缩颈/弧长检查未覆盖
        # 弧段几何：报灰不假绿，不拿端点弦长当弧长。
        findings.append(_finding(
            "unknown", "DFM-TRC-000", "走线质量",
            f"{len(arcs)} 条 ARC 弧段已提取，但弧段几何质量"
            "（锐角/缩颈/弧长）未覆盖检查，待确认",
            "以官方 DRC 或 CAM 复核弧段后复检",
            reason=REASON_MISSING_TRACES, category="trace"))
    if ir.get("traces_complete") is False:
        findings.append(_finding(
            "unknown", "DFM-TRC-000", "走线质量",
            "走线提取不完整（部分 LINE/ARC 记录未提取），"
            "以上结论只覆盖已提取走线，待确认",
            "待字段布局确认后复检", reason=REASON_MISSING_TRACES,
            category="trace"))
    if bad or degenerate:
        # v0.72：有非法/零长度走线未参与检查时，子规则
        # 绿灯只覆盖合法走线却写成全称结论（如 traces
        # 全垃圾曾三绿一灰）；绿灯降灰、红黄实证不动
        for f in findings:
            if f["level"] == "green":
                f["level"] = "unknown"
                f["coupon_impact"] = "unknown"
                f["detail"] += (f"（仅合法走线；另有 {bad} 条"
                                f"非法、{degenerate} 段零长度"
                                "走线未判定，不假绿）")
    return findings


# CLI --checks trace 按 check_<name> 约定调用
check_trace = check_traces
