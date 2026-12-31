"""CouponGuard 丝印/阻焊开窗/极性朝向检查（v0.25）。

三条规则（JSON 输入字段，工程 IR 同构）：
- SILK-001 丝印：线宽/字高/距焊盘/距板边实测最小值
- SILK-002 阻焊开窗：开窗单边余量（开窗比焊盘大多少）/
  阻焊桥宽实测最小值
- SILK-003 极性朝向：极性标记有无、朝向角与期望角偏差实测

输入示例：
    {
      "silkscreen": [{"refdes": "R1", "line_width_mm": 0.15,
                      "char_height_mm": 1.0,
                      "pad_clearance_mm": 0.2,
                      "edge_clearance_mm": 0.5}],
      "solder_mask_openings": [{"refdes": "U1",
                                "pad_width_mm": 0.3,
                                "opening_width_mm": 0.4,
                                "bridge_width_mm": 0.1}],
      "polarity": [{"refdes": "D1", "kind": "led",
                    "marker_present": true, "rotation_deg": 90,
                    "expected_rotation_deg": 90}]
    }
silkscreen 也可写汇总对象 {"min_line_width_mm": ...,
"min_char_height_mm": ..., "min_pad_clearance_mm": ...,
"min_edge_clearance_mm": ...}。显式 [] 表示无丝印/无开窗/
无极性器件，本规则不适用（绿）。字段缺失/非法一律 ⚪ 灰灯，
绝不假绿。开窗余量可直接给 opening_clearance_mm，或由
(opening_width_mm - pad_width_mm) / 2 推算（单边）。

阈值纪律（同 dfm.py/panel.py）：本模块不内置任何阈值数字——
嘉立创当期丝印线宽/字高、阻焊开窗余量/桥宽、极性标记要求
尚未逐条对官网核对。strict 默认下只报告实测值并灰灯
（UNVERIFIED_RULE）阻断绿灯；调用方显式传入经核对阈值后
才判定红/黄/绿：

    check_silkscreen(ir, thresholds={
        "SILK-001": {"verified": True, "line_width_min_mm": ...,
                     "char_height_min_mm": ...,
                     "pad_clearance_min_mm": ...,
                     "edge_clearance_min_mm": ...,
                     "source": "核对来源"},
        "SILK-002": {"verified": True,
                     "opening_clearance_min_mm": ...,
                     "bridge_width_min_mm": ...},
        "SILK-003": {"verified": True, "require_marker": True,
                     "angle_tolerance_deg": ...},
    })
JSON 输入可带 silkscreen_thresholds 同构字段。判定（最小值
类）：实测 < T-EPS 红，|实测-T| <= EPS 黄（临界），
实测 > T+EPS 绿。极性：require_marker 时缺标记红；朝向
偏差 > 容差+EPS 红，临界黄。丝印/开窗/极性对免费券的
影响未经官网核对，coupon_impact 一律 unknown，不冒充
废券/免费结论。
"""
import math

EPS = 1e-6  # mm / 度，浮点边界容差

REASON_MISSING_SILK = "MISSING_SILKSCREEN"
REASON_MISSING_MASK = "MISSING_SOLDER_MASK_OPENINGS"
REASON_MISSING_POLARITY = "MISSING_POLARITY"
REASON_UNVERIFIED = "UNVERIFIED_RULE"

_MAX_ENTRIES = 20000  # 条目上限，防超大输入拖死检查


def _finding(level, rule_id, item, detail, advice="", reason=None,
             measured_mm=None):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown",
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


def _nonneg(val):
    num = _num(val)
    return num if num is not None and num >= 0 else None


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _threshold(thresholds, rule_id, key, allow_zero=False):
    """取经核对阈值；未传/未 verified/非法一律 None（strict 灰灯）。"""
    if not isinstance(thresholds, dict):
        return None
    entry = thresholds.get(rule_id)
    if not isinstance(entry, dict) or entry.get("verified") is not True:
        return None
    return _nonneg(entry.get(key)) if allow_zero else _pos(entry.get(key))


def _threshold_flag(thresholds, rule_id, key):
    if not isinstance(thresholds, dict):
        return None
    entry = thresholds.get(rule_id)
    if not isinstance(entry, dict) or entry.get("verified") is not True:
        return None
    val = entry.get(key)
    return val if isinstance(val, bool) else None


def _judge_min(measured, threshold):
    if measured < threshold - EPS:
        return "red"
    if measured <= threshold + EPS:
        return "yellow"
    return "green"


def _worst(levels):
    return max(levels, key=("green", "yellow", "red").index)


def _entries(ir, key):
    """返回 (state, list)：state ∈ missing/empty/ok/invalid。"""
    if key not in ir or ir[key] is None:
        return "missing", []
    raw = ir[key]
    if isinstance(raw, dict):
        return "ok", [raw]
    if not isinstance(raw, list):
        return "invalid", []
    if not raw:
        return "empty", []
    if len(raw) > _MAX_ENTRIES:
        return "invalid", []
    return "ok", raw


def _check_silkscreen(ir, thresholds):
    item = "丝印"
    state, entries = _entries(ir, "silkscreen")
    if state == "missing":
        return [_finding(
            "unknown", "SILK-001", item,
            "无 silkscreen 字段，丝印线宽/字高待确认（无丝印写 []）",
            "JSON 补 silkscreen（line_width_mm/char_height_mm 等）后复检",
            reason=REASON_MISSING_SILK)]
    if state == "invalid":
        return [_finding(
            "unknown", "SILK-001", item,
            "silkscreen 字段形态非法（应为列表或汇总对象），待确认",
            "修正 silkscreen 后复检", reason=REASON_MISSING_SILK)]
    if state == "empty":
        return [_finding("green", "SILK-001", item,
                         "已声明无丝印，本规则不适用")]
    specs = [
        ("线宽", ("line_width_mm", "min_line_width_mm"),
         "line_width_min_mm", _pos),
        ("字高", ("char_height_mm", "min_char_height_mm"),
         "char_height_min_mm", _pos),
        ("距焊盘", ("pad_clearance_mm", "min_pad_clearance_mm"),
         "pad_clearance_min_mm", _nonneg),
        ("距板边", ("edge_clearance_mm", "min_edge_clearance_mm"),
         "edge_clearance_min_mm", _nonneg),
    ]
    mins, invalid = {}, 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        seen = 0
        for label, keys, _thr_key, parse in specs:
            val = parse(_first(entry, *keys))
            if val is not None:
                seen += 1
                mins[label] = val if label not in mins \
                    else min(mins[label], val)
        if seen < len(specs):
            invalid += 1  # v0.39：任一条字段不全灰灯（红灯优先，见下）
    if not mins:
        return [_finding(
            "unknown", "SILK-001", item,
            f"silkscreen {len(entries)} 条字段非法（缺线宽/字高等），待确认",
            "补 line_width_mm/char_height_mm 后复检",
            reason=REASON_MISSING_SILK)]
    measured = "丝印实测最小：" + "、".join(
        f"{label} {mins[label]:g}mm" for label, *_ in specs
        if label in mins)
    measured_mm = min(mins.values())
    judged, expected = [], 0
    for label, _keys, thr_key, _parse in specs:
        if label not in mins:
            continue
        expected += 1
        thr = _threshold(thresholds, "SILK-001", thr_key,
                         allow_zero=thr_key.endswith("clearance_min_mm"))
        if thr is not None:
            judged.append(_judge_min(mins[label], thr))
    if "red" in judged:
        return [_finding("red", "SILK-001", item,
                         f"{measured}；已检出低于核对阈值项"
                         + (f"（另有 {invalid} 条不完整）" if invalid else ""),
                         "丝印太细/太小/太贴焊盘时加粗放大挪位后复检",
                         measured_mm=measured_mm)]
    if invalid:
        return [_finding(
            "unknown", "SILK-001", item,
            f"{measured}；另有 {invalid} 条数据不完整/非法，待确认",
            "补齐每条线宽/字高/距焊盘/距板边后复检",
            reason=REASON_MISSING_SILK, measured_mm=measured_mm)]
    if len(judged) < expected:
        return [_finding(
            "unknown", "SILK-001", item,
            f"{measured}；丝印阈值未与官网核对（strict），只报实测",
            "官网核对后回填 silkscreen_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured_mm)]
    level = _worst(judged)
    return [_finding(
        level, "SILK-001", item,
        f"{measured}；已按核对阈值判定",
        "丝印太细/太小/太贴焊盘时加粗放大挪位后复检"
        if level != "green" else "",
        measured_mm=measured_mm)]


def _opening_clearance(entry):
    direct = _num(_first(entry, "opening_clearance_mm",
                         "clearance_mm"))
    if direct is not None:
        return direct
    pad = _pos(_first(entry, "pad_width_mm", "pad_mm"))
    opening = _pos(_first(entry, "opening_width_mm", "opening_mm"))
    if pad is not None and opening is not None:
        return (opening - pad) / 2
    return None


def _check_mask_openings(ir, thresholds):
    item = "阻焊开窗"
    state, entries = _entries(ir, "solder_mask_openings")
    if state == "missing":
        return [_finding(
            "unknown", "SILK-002", item,
            "无 solder_mask_openings 字段，阻焊开窗待确认（无开窗写 []）",
            "JSON 补 solder_mask_openings（开窗余量/桥宽）后复检",
            reason=REASON_MISSING_MASK)]
    if state == "invalid":
        return [_finding(
            "unknown", "SILK-002", item,
            "solder_mask_openings 字段形态非法（应为列表），待确认",
            "修正 solder_mask_openings 后复检",
            reason=REASON_MISSING_MASK)]
    if state == "empty":
        return [_finding("green", "SILK-002", item,
                         "已声明无阻焊开窗，本规则不适用")]
    clearances, bridges, invalid = [], [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        clearance = _opening_clearance(entry)
        bridge = _nonneg(_first(entry, "bridge_width_mm",
                                "solder_mask_bridge_mm",
                                "min_bridge_width_mm"))
        if clearance is None or bridge is None:
            invalid += 1  # v0.39：开窗余量与桥宽须同条齐全
        if clearance is not None:
            clearances.append(clearance)
        if bridge is not None:
            bridges.append(bridge)
    if not clearances and not bridges:
        return [_finding(
            "unknown", "SILK-002", item,
            f"solder_mask_openings {len(entries)} 条字段非法"
            "（缺开窗余量/桥宽），待确认",
            "补 opening_clearance_mm 或 pad/opening 宽度后复检",
            reason=REASON_MISSING_MASK)]
    parts = []
    if clearances:
        parts.append(f"开窗单边余量最小 {min(clearances):g}mm")
    if bridges:
        parts.append(f"阻焊桥宽最小 {min(bridges):g}mm")
    measured = "阻焊开窗实测：" + "、".join(parts)
    measured_mm = min(clearances + bridges)
    judged, expected = [], 0
    if clearances:
        expected += 1
        thr = _threshold(thresholds, "SILK-002",
                         "opening_clearance_min_mm", allow_zero=True)
        if thr is not None:
            judged.append(_judge_min(min(clearances), thr))
    if bridges:
        expected += 1
        thr = _threshold(thresholds, "SILK-002",
                         "bridge_width_min_mm", allow_zero=True)
        if thr is not None:
            judged.append(_judge_min(min(bridges), thr))
    if "red" in judged:
        return [_finding("red", "SILK-002", item,
                         f"{measured}；已检出低于核对阈值项"
                         + (f"（另有 {invalid} 条不完整）" if invalid else ""),
                         "开窗余量/桥宽不足时加大开窗或拉开焊盘间距后复检",
                         measured_mm=measured_mm)]
    if invalid:
        return [_finding(
            "unknown", "SILK-002", item,
            f"{measured}；另有 {invalid} 条数据不完整/非法，待确认",
            "补齐每条开窗余量与桥宽后复检",
            reason=REASON_MISSING_MASK, measured_mm=measured_mm)]
    if len(judged) < expected:
        return [_finding(
            "unknown", "SILK-002", item,
            f"{measured}；阻焊开窗阈值未与官网核对（strict），只报实测",
            "官网核对后回填 silkscreen_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured_mm)]
    level = _worst(judged)
    return [_finding(
        level, "SILK-002", item,
        f"{measured}；已按核对阈值判定",
        "开窗余量/桥宽不足时加大开窗或拉开焊盘间距后复检"
        if level != "green" else "",
        measured_mm=measured_mm)]


def _angle_deviation(rotation, expected):
    diff = abs((rotation - expected) % 360.0)
    return min(diff, 360.0 - diff)


def _check_polarity(ir, thresholds):
    item = "极性朝向"
    state, entries = _entries(ir, "polarity")
    if state == "missing":
        return [_finding(
            "unknown", "SILK-003", item,
            "无 polarity 字段，极性器件朝向待确认（无极性器件写 []）",
            "JSON 补 polarity（refdes/marker_present/rotation_deg）后复检",
            reason=REASON_MISSING_POLARITY)]
    if state == "invalid":
        return [_finding(
            "unknown", "SILK-003", item,
            "polarity 字段形态非法（应为列表），待确认",
            "修正 polarity 后复检", reason=REASON_MISSING_POLARITY)]
    if state == "empty":
        return [_finding("green", "SILK-003", item,
                         "已声明无极性器件，本规则不适用")]
    total, marked, unmarked, deviations, invalid = 0, 0, [], [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        marker = _first(entry, "marker_present", "has_marker")
        rotation = _num(_first(entry, "rotation_deg", "rotation"))
        expected = _num(_first(entry, "expected_rotation_deg",
                               "expected_deg"))
        if not isinstance(marker, bool) or rotation is None \
                or expected is None:
            invalid += 1  # v0.39：标记与朝向须同条齐全
            if marker is not False:
                continue
        total += 1
        refdes = entry.get("refdes") or entry.get("name") or "?"
        if marker is True:
            marked += 1
        elif marker is False:
            unmarked.append(str(refdes))
        if rotation is not None and expected is not None:
            deviations.append(_angle_deviation(rotation, expected))
    if not total:
        return [_finding(
            "unknown", "SILK-003", item,
            f"polarity {len(entries)} 条字段非法"
            "（缺 marker_present/rotation_deg），待确认",
            "补 marker_present/rotation_deg 后复检",
            reason=REASON_MISSING_POLARITY)]
    parts = [f"极性器件 {total} 个、有标记 {marked} 个"]
    if unmarked:
        parts.append(f"无标记 {len(unmarked)} 个"
                     f"（{'、'.join(unmarked[:8])}）")
    if deviations:
        parts.append(f"朝向偏差最大 {max(deviations):g}°")
    measured = "极性朝向实测：" + "、".join(parts)
    require_marker = _threshold_flag(thresholds, "SILK-003",
                                     "require_marker")
    tolerance = _threshold(thresholds, "SILK-003",
                           "angle_tolerance_deg", allow_zero=True)
    # v0.42 dot 复跑：标记与角度分别判定。任一已知红灯
    # （如 marker=false 且 require_marker=true）不得被另一项
    # 缺阈值（角度容差未给）吞成 unknown。
    judged, unverified = [], False
    if unmarked or marked:
        if require_marker is None:
            unverified = True
        elif require_marker and unmarked:
            judged.append("red")
        else:
            judged.append("green")
    if deviations:
        if tolerance is None:
            unverified = True
        else:
            worst_dev = max(deviations)
            if worst_dev > tolerance + EPS:
                judged.append("red")
            elif worst_dev >= tolerance - EPS and tolerance > 0:
                judged.append("yellow")
            else:
                judged.append("green")
    if unverified and "red" not in judged:
        judged = None
    if judged and "red" in judged:
        return [_finding("red", "SILK-003", item,
                         f"{measured}；已检出极性问题"
                         + (f"（另有 {invalid} 条不完整）" if invalid else ""),
                         "补极性标记/纠正朝向后复检")]
    if invalid:
        return [_finding(
            "unknown", "SILK-003", item,
            f"{measured}；另有 {invalid} 条数据不完整/非法，待确认",
            "补齐每条 marker_present/rotation_deg/"
            "expected_rotation_deg 后复检",
            reason=REASON_MISSING_POLARITY)]
    if not judged:
        return [_finding(
            "unknown", "SILK-003", item,
            f"{measured}；极性标记/朝向容差未与官网核对"
            "（strict），只报实测",
            "官网核对后回填 silkscreen_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED)]
    level = _worst(judged)
    return [_finding(
        level, "SILK-003", item,
        f"{measured}；已按核对阈值判定",
        "补极性标记/纠正朝向后复检" if level != "green" else "")]


def check_silkscreen(ir, thresholds=None) -> list[dict]:
    """丝印/阻焊开窗/极性检查入口。thresholds 见模块 docstring；
    默认 strict：阈值未核对灰灯只报实测，字段缺失灰灯。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("silkscreen_thresholds")
    findings = []
    findings.extend(_check_silkscreen(ir, thresholds))
    findings.extend(_check_mask_openings(ir, thresholds))
    findings.extend(_check_polarity(ir, thresholds))
    if ir.get("geometry_complete") is False:
        findings.append(_finding(
            "unknown", "SILK-GEOMETRY-INCOMPLETE", "丝印几何提取",
            "工程几何提取不完整（字段布局未识别），"
            "以上结论只覆盖已提取数据，待确认",
            "待字段布局确认后复检", reason=REASON_MISSING_SILK))
    return findings
