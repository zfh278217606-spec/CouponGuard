"""CouponGuard 外壳配合/烧录接口检查（v0.32）。

三条规则（JSON 输入字段，工程 IR 同构）：
- MECH-001 外壳配合：板框与外壳内腔单边间隙实测
  （enclosure 给 clearance_mm，或 inner_width_mm/
  inner_depth_mm 与板宽高推算；板宽高缺省取顶层
  width_mm/height_mm）
- MECH-002 元件高度与开孔：最高元件 vs 内腔净高余量、
  连接器/按键开孔对位偏差实测
- MECH-003 烧录接口：SWD/UART/USB 等接口引脚数/间距/
  距板边/探针避让实测，装壳后可达性声明

输入示例：
    {
      "width_mm": 100, "height_mm": 62,
      "enclosure": {"inner_width_mm": 102, "inner_depth_mm": 64,
                    "inner_height_mm": 12,
                    "max_component_height_mm": 8.5,
                    "cutouts": [{"name": "USB-C",
                                 "alignment_offset_mm": 0.2}]},
      "programming": [{"interface": "SWD", "pins": 4,
                       "pitch_mm": 1.27, "accessible": true,
                       "edge_distance_mm": 3.0}]
    }
enclosure 显式 [] / false 表示无外壳（裸板），programming
显式 [] 表示无烧录接口（预烧录/无需调试），本规则不适用
（绿）。字段缺失/非法一律 ⚪ 灰灯，绝不假绿。

阈值纪律（同 dfm.py/panel.py/silkscreen.py/advanced.py）：
本模块不内置任何阈值数字——外壳间隙/高度余量/开孔对位/
烧录间距的判定限值取决于具体外壳与探针治具，尚未逐条
核对。strict 默认下只报告实测值并灰灯（UNVERIFIED_RULE）
阻断绿灯；调用方显式传入经核对阈值后才判定红/黄/绿：

    check_mech(ir, thresholds={
        "MECH-001": {"verified": True, "clearance_min_mm": ...,
                     "source": "核对来源"},
        "MECH-002": {"verified": True, "height_margin_min_mm": ...,
                     "cutout_offset_max_mm": ...},
        "MECH-003": {"verified": True, "pitch_min_mm": ...,
                     "require_accessible": True},
    })
JSON 输入可带 mech_thresholds 同构字段。判定：最小值类
实测 < T-EPS 红、临界黄；最大值类实测 > T+EPS 红、临界黄。
外壳/烧录问题对免费券的影响未经官网核对，coupon_impact
一律 unknown，不冒充废券/免费结论；这类问题主要影响
装配与调试能不能顺利进行（成品落地部分）。
"""
import math

EPS = 1e-6  # mm，浮点边界容差

REASON_MISSING = {
    "MECH-001": "MISSING_ENCLOSURE",
    "MECH-002": "MISSING_ENCLOSURE_HEIGHT",
    "MECH-003": "MISSING_PROGRAMMING",
}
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


def _judge_max(measured, threshold):
    if measured > threshold + EPS:
        return "red"
    if measured >= threshold - EPS:
        return "yellow"
    return "green"


def _worst(levels):
    return max(levels, key=("green", "yellow", "red").index)


def _finish(rule_id, item, measured, judged, expected, advice,
            measured_mm=None):
    """judged 为已判定灯色列表，expected 为应判定项数；
    阈值不全 strict 灰灯只报实测。"""
    if "red" in judged:
        return [_finding("red", rule_id, item,
                         f"{measured}；已检出超限项（阈值不全不吞红灯）",
                         advice, measured_mm=measured_mm)]
    if len(judged) < expected or not judged:
        return [_finding(
            "unknown", rule_id, item,
            f"{measured}；阈值未与外壳/治具核对（strict），只报实测",
            "核对后回填 mech_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured_mm)]
    level = _worst(judged)
    return [_finding(
        level, rule_id, item, f"{measured}；已按核对阈值判定",
        advice if level != "green" else "",
        measured_mm=measured_mm)]


def _enclosure(ir):
    """返回 (state, dict)：state ∈ missing/empty/ok/invalid。"""
    if "enclosure" not in ir or ir["enclosure"] is None:
        return "missing", {}
    raw = ir["enclosure"]
    if raw is False or raw == []:
        return "empty", {}
    if isinstance(raw, dict):
        return "ok", raw
    return "invalid", {}


def _check_clearance(ir, thresholds, state, enc):
    rule_id, item = "MECH-001", "外壳配合"
    if state == "missing":
        return [_finding(
            "unknown", rule_id, item,
            "无 enclosure 字段，外壳配合待确认（无外壳写 []）",
            "JSON 补 enclosure（inner_width_mm/inner_depth_mm "
            "或 clearance_mm）后复检",
            reason=REASON_MISSING[rule_id])]
    if state == "invalid":
        return [_finding(
            "unknown", rule_id, item,
            "enclosure 字段形态非法（应为对象或 []），待确认",
            "修正 enclosure 后复检",
            reason=REASON_MISSING[rule_id])]
    if state == "empty":
        return [_finding("green", rule_id, item,
                         "已声明无外壳（裸板），本规则不适用")]
    clearance = _num(_first(enc, "clearance_mm",
                            "min_clearance_mm"))
    margins = []
    if clearance is None:
        board_w = _pos(_first(enc, "board_width_mm")) \
            or _pos(ir.get("width_mm"))
        board_d = _pos(_first(enc, "board_depth_mm",
                              "board_height_mm")) \
            or _pos(ir.get("height_mm"))
        inner_w = _pos(_first(enc, "inner_width_mm"))
        inner_d = _pos(_first(enc, "inner_depth_mm",
                              "inner_length_mm"))
        if board_w is not None and inner_w is not None:
            margins.append((inner_w - board_w) / 2)
        if board_d is not None and inner_d is not None:
            margins.append((inner_d - board_d) / 2)
        if len(margins) == 2:
            clearance = min(margins)
        elif margins:
            thr = _threshold(thresholds, rule_id,
                             "clearance_min_mm", allow_zero=True)
            if thr is not None and _judge_min(margins[0], thr) == "red":
                return [_finding(
                    "red", rule_id, item,
                    f"外壳配合实测：单边间隙 {margins[0]:g}mm "
                    "已低于核对阈值（另一方向未给）",
                    "缩小板框/放大内腔后复检",
                    measured_mm=margins[0])]
            return [_finding(
                "unknown", rule_id, item,
                "enclosure 内腔/板框尺寸只给一个方向，间隙待确认",
                "补齐 inner_width_mm 与 inner_depth_mm 后复检",
                reason=REASON_MISSING[rule_id])]
    if clearance is None:
        return [_finding(
            "unknown", rule_id, item,
            "enclosure 缺 clearance_mm 或内腔/板框尺寸，"
            "间隙待确认",
            "补 inner_width_mm/inner_depth_mm（板宽高取顶层 "
            "width_mm/height_mm）后复检",
            reason=REASON_MISSING[rule_id])]
    measured = f"外壳配合实测：板框单边间隙最小 {clearance:g}mm"
    if clearance < 0:
        measured += "（负间隙，板框大于内腔）"
    judged, expected = [], 1
    thr = _threshold(thresholds, rule_id, "clearance_min_mm",
                     allow_zero=True)
    if thr is not None:
        judged.append(_judge_min(clearance, thr))
    return _finish(rule_id, item, measured, judged, expected,
                   "缩小板框/放大内腔/核对装配公差后复检",
                   clearance)


def _check_height_cutouts(ir, thresholds, state, enc):
    rule_id, item = "MECH-002", "元件高度与开孔"
    if state == "missing":
        return [_finding(
            "unknown", rule_id, item,
            "无 enclosure 字段，高度/开孔待确认（无外壳写 []）",
            "JSON 补 enclosure（inner_height_mm/"
            "max_component_height_mm/cutouts）后复检",
            reason=REASON_MISSING[rule_id])]
    if state == "invalid":
        return [_finding(
            "unknown", rule_id, item,
            "enclosure 字段形态非法（应为对象或 []），待确认",
            "修正 enclosure 后复检",
            reason=REASON_MISSING[rule_id])]
    if state == "empty":
        return [_finding("green", rule_id, item,
                         "已声明无外壳（裸板），本规则不适用")]
    margin = _num(_first(enc, "height_margin_mm"))
    if margin is None:
        inner_h = _pos(_first(enc, "inner_height_mm",
                              "cavity_height_mm"))
        comp_h = _nonneg(_first(enc, "max_component_height_mm",
                                "tallest_component_mm"))
        if inner_h is not None and comp_h is not None:
            margin = inner_h - comp_h
    offsets, invalid = [], 0
    cutouts = enc.get("cutouts")
    if cutouts is not None:
        if not isinstance(cutouts, list) \
                or len(cutouts) > _MAX_ENTRIES:
            invalid += 1
        else:
            for entry in cutouts:
                if not isinstance(entry, dict):
                    invalid += 1
                    continue
                offset = _nonneg(_first(
                    entry, "alignment_offset_mm", "offset_mm"))
                if offset is None:
                    invalid += 1
                else:
                    offsets.append(offset)
    _cutouts_missing = cutouts is None  # v0.39：未声明开孔不判绿
    if margin is None and not offsets:
        return [_finding(
            "unknown", rule_id, item,
            "enclosure 缺高度余量与开孔对位数据，待确认",
            "补 inner_height_mm/max_component_height_mm "
            "或 cutouts 后复检",
            reason=REASON_MISSING[rule_id])]
    parts = []
    if margin is not None:
        parts.append(f"高度余量 {margin:g}mm"
                     + ("（负余量，元件顶壳）" if margin < 0 else ""))
    if offsets:
        parts.append(f"开孔 {len(offsets)} 处、"
                     f"对位偏差最大 {max(offsets):g}mm")
    measured = "高度/开孔实测：" + "、".join(parts)
    measured_mm = margin if margin is not None else max(offsets)
    _bad_height = invalid
    judged, expected = [], 0
    if margin is not None:
        expected += 1
        thr = _threshold(thresholds, rule_id,
                         "height_margin_min_mm", allow_zero=True)
        if thr is not None:
            judged.append(_judge_min(margin, thr))
    if offsets:
        expected += 1
        thr = _threshold(thresholds, rule_id,
                         "cutout_offset_max_mm", allow_zero=True)
        if thr is not None:
            judged.append(_judge_max(max(offsets), thr))
    # v0.42 dot 复跑：只有开孔偏差、缺内壳高度/高度余量时
    # 本项单项灰灯，不得凭开孔一项判绿；已知开孔红灯不吞。
    if margin is None and "red" not in judged:
        return [_finding(
            "unknown", rule_id, item,
            f"{measured}；缺内壳高度 inner_height_mm 与最高元件"
            "高度（或 height_margin_mm），高度余量待确认",
            "补 inner_height_mm/max_component_height_mm "
            "或 height_margin_mm 后复检",
            reason=REASON_MISSING[rule_id],
            measured_mm=measured_mm)]
    if (_bad_height or _cutouts_missing) and "red" not in judged:
        return [_finding(
            "unknown", rule_id, item,
            f"{measured}；开孔数据不齐全/非法（{_bad_height} 条），待确认（无开孔写 cutouts: []）",
            "修复非法条目后复检", reason=REASON_MISSING[rule_id],
            measured_mm=measured_mm)]
    return _finish(rule_id, item, measured, judged, expected,
                   "换矮元件/加高外壳/修正开孔位置后复检",
                   measured_mm)


def _check_programming(ir, thresholds):
    rule_id, item = "MECH-003", "烧录接口"
    if "programming" not in ir or ir["programming"] is None:
        return [_finding(
            "unknown", rule_id, item,
            "无 programming 字段，烧录接口待确认"
            "（无烧录接口写 []）",
            "JSON 补 programming（interface/pins/pitch_mm/"
            "accessible）后复检",
            reason=REASON_MISSING[rule_id])]
    raw = ir["programming"]
    if isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, list) and len(raw) <= _MAX_ENTRIES:
        entries = raw
    else:
        return [_finding(
            "unknown", rule_id, item,
            "programming 字段形态非法（应为列表或对象），待确认",
            "修正 programming 后复检",
            reason=REASON_MISSING[rule_id])]
    if not entries:
        return [_finding("green", rule_id, item,
                         "已声明无烧录接口，本规则不适用")]
    pitches, edges, accessible, blocked, invalid = [], [], 0, [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        pitch = _pos(_first(entry, "pitch_mm", "pin_pitch_mm"))
        edge = _nonneg(_first(entry, "edge_distance_mm",
                              "distance_to_edge_mm"))
        pins = _pos(entry.get("pins"))
        reach = _first(entry, "accessible", "accessible_in_case")
        if pitch is None or not isinstance(reach, bool):
            invalid += 1  # v0.39：间距与可达性须同条齐全
        if pitch is not None:
            pitches.append(pitch)
        if edge is not None:
            edges.append(edge)
        if reach is True:
            accessible += 1
        elif reach is False:
            blocked.append(str(entry.get("interface")
                               or entry.get("name") or "?"))
    if not pitches and not edges and not accessible and not blocked:
        return [_finding(
            "unknown", rule_id, item,
            f"programming {len(entries)} 条字段非法"
            "（缺 pitch_mm/accessible），待确认",
            "补 pitch_mm/accessible 后复检",
            reason=REASON_MISSING[rule_id])]
    parts = [f"烧录接口 {len(entries) - invalid} 个"]
    if pitches:
        parts.append(f"引脚间距最小 {min(pitches):g}mm")
    if edges:
        parts.append(f"距板边最小 {min(edges):g}mm")
    if accessible or blocked:
        parts.append(f"装壳可达 {accessible} 个")
        if blocked:
            parts.append(f"装壳不可达 {len(blocked)} 个"
                         f"（{'、'.join(blocked[:8])}）")
    measured = "烧录接口实测：" + "、".join(parts)
    measured_mm = min(pitches) if pitches else None
    _bad_prog = invalid
    judged, expected = [], 0
    if pitches:
        expected += 1
        thr = _threshold(thresholds, rule_id, "pitch_min_mm")
        if thr is not None:
            judged.append(_judge_min(min(pitches), thr))
    if accessible or blocked:
        expected += 1
        require = _threshold_flag(thresholds, rule_id,
                                  "require_accessible")
        if require is not None:
            judged.append("red" if require and blocked else "green")
    if not expected:
        expected = 1  # 只有距板边实测：strict 只报实测灰灯
    if _bad_prog and "red" not in judged:
        return [_finding(
            "unknown", rule_id, item,
            f"{measured}；另有 {_bad_prog} 条数据不完整/非法，待确认",
            "补齐每条 pitch_mm/accessible 后复检",
            reason=REASON_MISSING[rule_id], measured_mm=measured_mm)]
    return _finish(rule_id, item, measured, judged, expected,
                   "加大烧录间距/移接口到可达位置/外壳开窗后复检",
                   measured_mm)


def check_mech(ir, thresholds=None) -> list[dict]:
    """外壳配合/高度开孔/烧录接口检查入口。
    thresholds 见模块 docstring；默认 strict：阈值未核对
    灰灯只报实测，字段缺失灰灯。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("mech_thresholds")
    state, enc = _enclosure(ir)
    findings = []
    findings.extend(_check_clearance(ir, thresholds, state, enc))
    findings.extend(_check_height_cutouts(ir, thresholds, state, enc))
    findings.extend(_check_programming(ir, thresholds))
    if ir.get("geometry_complete") is False:
        findings.append(_finding(
            "unknown", "MECH-GEOMETRY-INCOMPLETE", "结构几何提取",
            "工程几何提取不完整（字段布局未识别），"
            "以上结论只覆盖已提取数据，待确认",
            "待字段布局确认后复检",
            reason=REASON_MISSING["MECH-001"]))
    return findings
