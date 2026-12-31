"""CouponGuard 高速/可靠性检查（v0.26）。

五条规则（JSON 输入字段，工程 IR 同构）：
- ADV-001 差分对：P/N 长度偏差（skew）/对内间距实测
- ADV-002 晶振：距主控距离/负载电容/保护环实测
- ADV-003 热管理：器件功耗/散热过孔数/铜皮面积/温升实测
- ADV-004 ESD：接口 TVS 有无/距连接器距离实测
- ADV-005 测试点：数量/直径/间距实测

输入示例：
    {
      "diff_pairs": [{"name": "USB_DP_DM", "length_p_mm": 32.1,
                      "length_n_mm": 32.4, "spacing_mm": 0.15}],
      "crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 3.2,
                   "load_cap_pf": 12, "guard_ring": true}],
      "thermal": [{"refdes": "U2", "power_w": 1.5,
                   "thermal_vias": 9, "copper_area_mm2": 120,
                   "temp_rise_c": 18}],
      "esd": [{"interface": "USB-C", "tvs_present": true,
               "distance_to_connector_mm": 2.0}],
      "test_points": [{"net": "VCC_3V3", "diameter_mm": 1.0,
                       "spacing_mm": 2.54}]
    }
diff_pairs 也可直接给 skew_mm；test_points 也可写汇总对象
{"count": ..., "min_diameter_mm": ..., "min_spacing_mm": ...}。
显式 [] 表示无差分对/无晶振/无发热器件/无外接接口/
无测试点，本规则不适用（绿）。字段缺失/非法一律 ⚪ 灰灯，
绝不假绿。

阈值纪律（同 dfm.py/panel.py/silkscreen.py）：本模块不内置
任何阈值数字——差分 skew/间距、晶振布局、散热、ESD、
测试点的判定限值尚未逐条对嘉立创官网/器件数据手册核对。
strict 默认下只报告实测值并灰灯（UNVERIFIED_RULE）阻断
绿灯；调用方显式传入经核对阈值后才判定红/黄/绿：

    check_advanced(ir, thresholds={
        "ADV-001": {"verified": True, "skew_max_mm": ...,
                    "spacing_min_mm": ..., "source": "核对来源"},
        "ADV-002": {"verified": True, "distance_max_mm": ...,
                    "require_guard_ring": True},
        "ADV-003": {"verified": True, "thermal_vias_min": ...,
                    "copper_area_min_mm2": ...,
                    "temp_rise_max_c": ...},
        "ADV-004": {"verified": True, "require_tvs": True,
                    "distance_max_mm": ...},
        "ADV-005": {"verified": True, "diameter_min_mm": ...,
                    "spacing_min_mm": ...},
    })
JSON 输入可带 advanced_thresholds 同构字段。判定：最小值类
实测 < T-EPS 红、临界黄；最大值类实测 > T+EPS 红、临界黄。
高速/可靠性问题对免费券的影响未经官网核对，coupon_impact
一律 unknown，不冒充废券/免费结论；这类问题主要影响
电路能不能稳定点亮（电路通部分）。
"""
import math

EPS = 1e-6  # mm / ℃ 等，浮点边界容差

REASON_MISSING = {
    "ADV-001": "MISSING_DIFF_PAIRS",
    "ADV-002": "MISSING_CRYSTAL",
    "ADV-003": "MISSING_THERMAL",
    "ADV-004": "MISSING_ESD",
    "ADV-005": "MISSING_TEST_POINTS",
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
            f"{measured}；阈值未与官网/数据手册核对（strict），只报实测",
            "核对后回填 advanced_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured_mm)]
    level = _worst(judged)
    return [_finding(
        level, rule_id, item, f"{measured}；已按核对阈值判定",
        advice if level != "green" else "",
        measured_mm=measured_mm)]


def _gate(ir, key, rule_id, item, field_hint, empty_detail):
    """字段缺失/非法/显式空的统一门禁；返回 (finding 或 None, entries)。"""
    state, entries = _entries(ir, key)
    if state == "missing":
        return _finding(
            "unknown", rule_id, item,
            f"无 {key} 字段，{item}待确认（不适用写 []）",
            f"JSON 补 {key}（{field_hint}）后复检",
            reason=REASON_MISSING[rule_id]), []
    if state == "invalid":
        return _finding(
            "unknown", rule_id, item,
            f"{key} 字段形态非法（应为列表或汇总对象），待确认",
            f"修正 {key} 后复检", reason=REASON_MISSING[rule_id]), []
    if state == "empty":
        return _finding("green", rule_id, item, empty_detail), []
    return None, entries


def _invalid_gate(rule_id, item, measured, invalid, measured_mm=None):
    if not invalid:
        return None
    return _finding(
        "unknown", rule_id, item,
        f"{measured}；另有 {invalid} 条数据非法未参与判定，待确认",
        "修复非法条目后复检", reason=REASON_MISSING[rule_id],
        measured_mm=measured_mm)


def _check_diff_pairs(ir, thresholds):
    rule_id, item = "ADV-001", "差分对"
    gate, entries = _gate(ir, "diff_pairs", rule_id, item,
                          "length_p_mm/length_n_mm 或 skew_mm",
                          "已声明无差分对，本规则不适用")
    if gate:
        return [gate]
    skews, spacings, invalid = [], [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        skew = _nonneg(_first(entry, "skew_mm", "length_skew_mm"))
        if skew is None:
            len_p = _pos(_first(entry, "length_p_mm", "p_length_mm"))
            len_n = _pos(_first(entry, "length_n_mm", "n_length_mm"))
            if len_p is not None and len_n is not None:
                skew = abs(len_p - len_n)
        spacing = _pos(_first(entry, "spacing_mm", "pair_spacing_mm"))
        if skew is None or spacing is None:
            invalid += 1  # v0.39：skew 与间距须同条齐全
        if skew is not None:
            skews.append(skew)
        if spacing is not None:
            spacings.append(spacing)
    if not skews and not spacings:
        return [_finding(
            "unknown", rule_id, item,
            f"diff_pairs {len(entries)} 条字段非法"
            "（缺 P/N 长度/skew/间距），待确认",
            "补 length_p_mm/length_n_mm 后复检",
            reason=REASON_MISSING[rule_id])]
    parts = [f"差分对 {len(entries) - invalid} 对"]
    if skews:
        parts.append(f"长度偏差最大 {max(skews):g}mm")
    if spacings:
        parts.append(f"对内间距最小 {min(spacings):g}mm")
    measured = "差分对实测：" + "、".join(parts)
    measured_mm = max(skews) if skews else min(spacings)
    bad = _invalid_gate(rule_id, item, measured, invalid, measured_mm)
    judged, expected = [], 0
    if skews:
        expected += 1
        thr = _threshold(thresholds, rule_id, "skew_max_mm",
                         allow_zero=True)
        if thr is not None:
            judged.append(_judge_max(max(skews), thr))
    if spacings:
        expected += 1
        thr = _threshold(thresholds, rule_id, "spacing_min_mm")
        if thr is not None:
            judged.append(_judge_min(min(spacings), thr))
    if bad and "red" not in judged:
        return [bad]
    return _finish(rule_id, item, measured, judged, expected,
                   "差分对等长绕线/调整对内间距后复检", measured_mm)


def _check_crystal(ir, thresholds):
    rule_id, item = "ADV-002", "晶振"
    gate, entries = _gate(ir, "crystal", rule_id, item,
                          "distance_to_mcu_mm/load_cap_pf/guard_ring",
                          "已声明无晶振，本规则不适用")
    if gate:
        return [gate]
    distances, caps, guarded, unguarded, invalid = [], [], 0, [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        distance = _nonneg(_first(entry, "distance_to_mcu_mm",
                                  "distance_mm"))
        cap = _pos(_first(entry, "load_cap_pf", "load_capacitance_pf"))
        guard = _first(entry, "guard_ring", "has_guard_ring")
        if distance is None or cap is None \
                or not isinstance(guard, bool):
            invalid += 1  # v0.39：距离/电容/保护环须同条齐全
        if distance is not None:
            distances.append(distance)
        if cap is not None:
            caps.append(cap)
        if guard is True:
            guarded += 1
        elif guard is False:
            unguarded.append(str(entry.get("refdes")
                                 or entry.get("name") or "?"))
    if not distances and not caps and not guarded and not unguarded:
        return [_finding(
            "unknown", rule_id, item,
            f"crystal {len(entries)} 条字段非法"
            "（缺距离/负载电容/保护环），待确认",
            "补 distance_to_mcu_mm/load_cap_pf 后复检",
            reason=REASON_MISSING[rule_id])]
    parts = [f"晶振 {len(entries) - invalid} 个"]
    if distances:
        parts.append(f"距主控最大 {max(distances):g}mm")
    if caps:
        parts.append(f"负载电容 {min(caps):g}~{max(caps):g}pF")
    if guarded or unguarded:
        parts.append(f"有保护环 {guarded} 个")
        if unguarded:
            parts.append(f"无保护环 {len(unguarded)} 个"
                         f"（{'、'.join(unguarded[:8])}）")
    measured = "晶振实测：" + "、".join(parts)
    measured_mm = max(distances) if distances else None
    bad = _invalid_gate(rule_id, item, measured, invalid, measured_mm)
    judged, expected = [], 0
    if distances:
        expected += 1
        thr = _threshold(thresholds, rule_id, "distance_max_mm")
        if thr is not None:
            judged.append(_judge_max(max(distances), thr))
    if guarded or unguarded:
        expected += 1
        require = _threshold_flag(thresholds, rule_id,
                                  "require_guard_ring")
        if require is not None:
            judged.append("red" if require and unguarded else "green")
    if caps:
        # 负载电容只报实测：合适值取决于晶振 CL，未给核对
        # 范围时不判定，也不阻断其余项的判定结论。
        cap_min = _threshold(thresholds, rule_id, "load_cap_min_pf")
        cap_max = _threshold(thresholds, rule_id, "load_cap_max_pf")
        if cap_min is not None and cap_max is not None:
            expected += 1
            judged.append(_worst([_judge_min(min(caps), cap_min),
                                  _judge_max(max(caps), cap_max)]))
    if bad and "red" not in judged:
        return [bad]
    return _finish(rule_id, item, measured, judged, expected,
                   "晶振贴近主控/补保护环/按 CL 复核负载电容后复检",
                   measured_mm)


def _check_crystal_caps(ir):
    """v0.58 ADV-002-CAP：负载电容对存在性/对称性、就近接地、
    CL 反推估算。字段：load_cap1_pf/load_cap2_pf（或单值
    load_cap_pf）、cap_distance_mm、cap_grounded、cl_pf、
    stray_pf。坐标/参数缺失灰；CL 估算标待核对，不编造容差。"""
    rule_id, item = "ADV-002-CAP", "晶振负载电容"
    state, entries = _entries(ir, "crystal")
    if state != "ok":
        return []  # 缺失/空/非法已由 ADV-002 主规则灰/绿
    out = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("refdes") or entry.get("name") or "Y?")
        cap1 = _pos(_first(entry, "load_cap1_pf", "cap1_pf",
                           "load_cap_a_pf"))
        cap2 = _pos(_first(entry, "load_cap2_pf", "cap2_pf",
                           "load_cap_b_pf"))
        single = _pos(_first(entry, "load_cap_pf",
                             "load_capacitance_pf"))
        aspects, levels = [], []
        if entry.get("load_cap_present") is False \
                or entry.get("load_caps_present") is False:
            aspects.append("已声明无外置负载电容（芯片/晶振内部"
                           "电容待数据手册核对）")
            levels.append("yellow")
        elif cap1 is not None and cap2 is not None:
            aspects.append(f"负载电容对 {cap1:g}pF/{cap2:g}pF")
            if abs(cap1 - cap2) > EPS:
                aspects.append("两只不对称，需按晶振 CL 核对")
                levels.append("yellow")
            else:
                aspects.append("对称")
                levels.append("green")
        elif single is not None:
            aspects.append(f"仅单值负载电容 {single:g}pF，"
                           "电容对对称性待确认")
            levels.append("unknown")
        else:
            aspects.append("负载电容字段缺失，存在性待确认")
            levels.append("unknown")
        cap_dist = _nonneg(_first(entry, "cap_distance_mm",
                                  "cap_to_crystal_mm",
                                  "load_cap_distance_mm"))
        if cap_dist is None:
            aspects.append("电容就近距离/坐标缺失，就近布局待确认")
            levels.append("unknown")
        else:
            aspects.append(f"电容距晶振 {cap_dist:g}mm（阈值未核对只报实测）")
            levels.append("yellow")
        grounded = _first(entry, "cap_grounded", "caps_grounded",
                          "load_cap_grounded")
        if grounded is True:
            aspects.append("电容接地已声明")
            levels.append("green")
        elif grounded is False:
            aspects.append("电容未接地/接地回路未声明")
            levels.append("yellow")
        else:
            aspects.append("电容接地连接待确认")
            levels.append("unknown")
        cl = _pos(_first(entry, "cl_pf", "crystal_cl_pf"))
        stray = _nonneg(_first(entry, "stray_pf", "stray_capacitance_pf"))
        if cl is not None and cap1 is not None and cap2 is not None \
                and stray is not None:
            est = cap1 * cap2 / (cap1 + cap2) + stray
            aspects.append(f"CL 反推估算 {est:.1f}pF"
                           f"（标称 {cl:g}pF，寄生 {stray:g}pF，"
                           "估算待数据手册核对）")
        elif cl is not None:
            aspects.append("CL 已给但电容对/寄生参数不全，不反推")
            levels.append("unknown")
        if "unknown" in levels:
            level = "unknown"
        elif "yellow" in levels:
            level = "yellow"
        else:
            level = "green"
        out.append(_finding(
            level, rule_id, f"{item} · {name}",
            "；".join(aspects),
            "负载电容成对对称、贴近晶振就近接地，按 CL 复核容值"
            if level != "green" else "",
            reason=REASON_MISSING["ADV-002"]
            if level == "unknown" else None))
    return out


def _check_thermal(ir, thresholds):
    rule_id, item = "ADV-003", "热管理"
    gate, entries = _gate(ir, "thermal", rule_id, item,
                          "power_w/thermal_vias/copper_area_mm2",
                          "已声明无发热器件，本规则不适用")
    if gate:
        return [gate]
    powers, vias, areas, rises, invalid = [], [], [], [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        power = _nonneg(_first(entry, "power_w", "dissipation_w"))
        via_count = _nonneg(_first(entry, "thermal_vias",
                                   "thermal_via_count"))
        area = _pos(_first(entry, "copper_area_mm2", "copper_mm2"))
        rise = _nonneg(_first(entry, "temp_rise_c",
                              "temperature_rise_c"))
        if power is None or via_count is None or area is None \
                or rise is None:
            invalid += 1  # v0.39：功耗/过孔/铜皮/温升须同条齐全
        if power is not None:
            powers.append(power)
        if via_count is not None:
            vias.append(via_count)
        if area is not None:
            areas.append(area)
        if rise is not None:
            rises.append(rise)
    if not powers and not vias and not areas and not rises:
        return [_finding(
            "unknown", rule_id, item,
            f"thermal {len(entries)} 条字段非法"
            "（缺功耗/散热过孔/铜皮面积），待确认",
            "补 power_w/thermal_vias 后复检",
            reason=REASON_MISSING[rule_id])]
    parts = [f"发热器件 {len(entries) - invalid} 个"]
    if powers:
        parts.append(f"单器件功耗最大 {max(powers):g}W")
    if vias:
        parts.append(f"散热过孔最少 {min(vias):g} 个")
    if areas:
        parts.append(f"铜皮面积最小 {min(areas):g}mm²")
    if rises:
        parts.append(f"温升最大 {max(rises):g}℃")
    measured = "热管理实测：" + "、".join(parts)
    bad = _invalid_gate(rule_id, item, measured, invalid)
    judged, expected = [], 0
    if vias:
        expected += 1
        thr = _threshold(thresholds, rule_id, "thermal_vias_min",
                         allow_zero=True)
        if thr is not None:
            judged.append(_judge_min(min(vias), thr))
    if areas:
        expected += 1
        thr = _threshold(thresholds, rule_id, "copper_area_min_mm2")
        if thr is not None:
            judged.append(_judge_min(min(areas), thr))
    if rises:
        expected += 1
        thr = _threshold(thresholds, rule_id, "temp_rise_max_c")
        if thr is not None:
            judged.append(_judge_max(max(rises), thr))
    if not expected:
        # 只有功耗实测、无可判定项：阈值核对前只报实测灰灯
        expected = 1
    if bad and "red" not in judged:
        return [bad]
    return _finish(rule_id, item, measured, judged, expected,
                   "加散热过孔/扩大铜皮/降功耗后复检")


def _check_esd(ir, thresholds):
    rule_id, item = "ADV-004", "ESD 防护"
    gate, entries = _gate(ir, "esd", rule_id, item,
                          "interface/tvs_present/"
                          "distance_to_connector_mm",
                          "已声明无外接接口，本规则不适用")
    if gate:
        return [gate]
    distances, protected, unprotected, invalid = [], 0, [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        tvs = _first(entry, "tvs_present", "has_tvs", "esd_protected")
        distance = _nonneg(_first(entry, "distance_to_connector_mm",
                                  "distance_mm"))
        if not isinstance(tvs, bool) or distance is None:
            invalid += 1  # v0.39：TVS 与距离须同条齐全
        if tvs is True:
            protected += 1
        elif tvs is False:
            unprotected.append(str(entry.get("interface")
                                   or entry.get("refdes")
                                   or entry.get("name") or "?"))
        if distance is not None:
            distances.append(distance)
    if not protected and not unprotected and not distances:
        return [_finding(
            "unknown", rule_id, item,
            f"esd {len(entries)} 条字段非法（缺 tvs_present/距离），待确认",
            "补 tvs_present 后复检", reason=REASON_MISSING[rule_id])]
    parts = [f"外接接口 {len(entries) - invalid} 个",
             f"有 TVS {protected} 个"]
    if unprotected:
        parts.append(f"无 TVS {len(unprotected)} 个"
                     f"（{'、'.join(unprotected[:8])}）")
    if distances:
        parts.append(f"TVS 距连接器最大 {max(distances):g}mm")
    measured = "ESD 实测：" + "、".join(parts)
    measured_mm = max(distances) if distances else None
    bad = _invalid_gate(rule_id, item, measured, invalid, measured_mm)
    judged, expected = [], 0
    if protected or unprotected:
        expected += 1
        require = _threshold_flag(thresholds, rule_id, "require_tvs")
        if require is not None:
            judged.append("red" if require and unprotected else "green")
    if distances:
        expected += 1
        thr = _threshold(thresholds, rule_id, "distance_max_mm")
        if thr is not None:
            judged.append(_judge_max(max(distances), thr))
    if bad and "red" not in judged:
        return [bad]
    return _finish(rule_id, item, measured, judged, expected,
                   "接口补 TVS 并贴近连接器放置后复检", measured_mm)


def _check_test_points(ir, thresholds):
    rule_id, item = "ADV-005", "测试点"
    gate, entries = _gate(ir, "test_points", rule_id, item,
                          "diameter_mm/spacing_mm 或汇总 count",
                          "已声明无测试点，本规则不适用")
    if gate:
        return [gate]
    diameters, spacings, counts, invalid = [], [], [], 0
    for entry in entries:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        diameter = _pos(_first(entry, "diameter_mm",
                               "min_diameter_mm", "pad_diameter_mm"))
        spacing = _pos(_first(entry, "spacing_mm",
                              "min_spacing_mm", "pitch_mm"))
        count = _nonneg(entry.get("count"))
        if diameter is None or spacing is None:
            invalid += 1  # v0.39：直径与间距须同条齐全（count 汇总亦然）
        if diameter is not None:
            diameters.append(diameter)
        if spacing is not None:
            spacings.append(spacing)
        if count is not None:
            counts.append(count)
    if not diameters and not spacings and not counts:
        return [_finding(
            "unknown", rule_id, item,
            f"test_points {len(entries)} 条字段非法"
            "（缺直径/间距/count），待确认",
            "补 diameter_mm 后复检", reason=REASON_MISSING[rule_id])]
    total = int(sum(counts)) if counts else len(entries) - invalid
    parts = [f"测试点 {total} 个"]
    if diameters:
        parts.append(f"直径最小 {min(diameters):g}mm")
    if spacings:
        parts.append(f"间距最小 {min(spacings):g}mm")
    measured = "测试点实测：" + "、".join(parts)
    measured_mm = min(diameters) if diameters else None
    bad = _invalid_gate(rule_id, item, measured, invalid, measured_mm)
    judged, expected = [], 0
    if diameters:
        expected += 1
        thr = _threshold(thresholds, rule_id, "diameter_min_mm")
        if thr is not None:
            judged.append(_judge_min(min(diameters), thr))
    if spacings:
        expected += 1
        thr = _threshold(thresholds, rule_id, "spacing_min_mm")
        if thr is not None:
            judged.append(_judge_min(min(spacings), thr))
    if not expected:
        expected = 1  # 只有数量实测：strict 只报实测灰灯
    if bad and "red" not in judged:
        return [bad]
    return _finish(rule_id, item, measured, judged, expected,
                   "加大测试点直径/拉开间距后复检", measured_mm)


def check_advanced(ir, thresholds=None) -> list[dict]:
    """差分对/晶振/热管理/ESD/测试点检查入口。
    thresholds 见模块 docstring；默认 strict：阈值未核对
    灰灯只报实测，字段缺失灰灯。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("advanced_thresholds")
    findings = []
    findings.extend(_check_diff_pairs(ir, thresholds))
    findings.extend(_check_crystal(ir, thresholds))
    findings.extend(_check_crystal_caps(ir))
    findings.extend(_check_thermal(ir, thresholds))
    findings.extend(_check_esd(ir, thresholds))
    findings.extend(_check_test_points(ir, thresholds))
    if ir.get("geometry_complete") is False:
        findings.append(_finding(
            "unknown", "ADV-GEOMETRY-INCOMPLETE", "高速几何提取",
            "工程几何提取不完整（字段布局未识别），"
            "以上结论只覆盖已提取数据，待确认",
            "待字段布局确认后复检",
            reason=REASON_MISSING["ADV-001"]))
    return findings
