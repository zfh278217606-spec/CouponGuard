#!/usr/bin/env python3
"""封装几何间距候选（v0.73，纯标准库）。

从 FOOTPRINT 焊盘中心坐标防御性计算最小中心距，作为
球距/引脚间距的**候选旁证**，不是封装 pitch 定版：

- 只有调用方显式声明几何完整（geometry_complete=True）
  且坐标单位明确（mm/mil）时才计算；单位或完整性不明
  一律 status="unknown"，不给出间距数值；
- 焊盘号缺失/重复、坐标缺失/畸形/多别名冲突、中心
  重合、间距荒谬一律 unknown，不挑子集算一个好看的数；
- 候选恒 candidate_only=True、feeds_smt=False，永不
  喂经济型 SMT 判定（SMT 只认显式声明的
  bga_pitch_mm/pin_pitch_mm）；热焊盘/机械焊盘/交错
  排布都可能让最小中心距不等于 pitch，这正是只作
  候选的原因；
- 与声明 pitch 冲突时报黄灯提示核对，不取较小者
  冒充声明值，也不把候选升格为红灯定版。

FOOTPRINT 字段形态未逐字段定版，待 dot 真机样本；
合成样本验证不等于真实工程证据。
"""
import math
import re
import unicodedata

_UNIT_TO_MM = {
    "mm": 1.0, "millimeter": 1.0, "millimeters": 1.0,
    "millimetre": 1.0, "millimetres": 1.0, "毫米": 1.0,
    "mil": 0.0254, "mils": 0.0254, "密耳": 0.0254,
}
_NUMBER_KEYS = ("number", "num", "pad_number", "padnumber",
                "pin_number", "pinnumber", "name")
_X_KEYS = ("x", "center_x", "centerx", "position_x",
           "positionx", "pos_x", "posx")
_Y_KEYS = ("y", "center_y", "centery", "position_y",
           "positiony", "pos_y", "posy")
# 候选与声明的比对容差：mil 坐标量化（0.4mm=15.748mil，
# 取整 16mil=0.4064mm，偏差约 1.6%）不应误报冲突；
# 容差本身未经数据手册核对，只决定是否提示核对。
_CONFLICT_ABS_MM = 0.02
_CONFLICT_REL = 0.05
_MAX_SPACING_MM = 100.0
_COORD_LIMIT = 10 ** 15


def _safe_num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, int):
        return float(val) if abs(val) < _COORD_LIMIT else None
    return float(val) if math.isfinite(val) \
        and abs(val) < _COORD_LIMIT else None


def _pad_number(val):
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return str(val) if abs(val) < _COORD_LIMIT else None
    if isinstance(val, float) and math.isfinite(val) \
            and abs(val) < _COORD_LIMIT and val == int(val):
        return str(int(val))
    if isinstance(val, str) and val.strip():
        return val.strip()
    return None


def _canonical_pad_number(val):
    """焊盘号查重键（v0.74）：NFKC 全角归一、去零宽/BOM、
    大小写折叠，数字段去前导零（01/１/A01 与 1/A1
    规范形相同）。规范形碰撞只作重复/冲突灰灯依据，
    不断言两写法在 EDA 里必然同一焊盘。"""
    text = unicodedata.normalize("NFKC", str(val))
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    text = text.strip().upper()
    if text.startswith("+"):
        text = text[1:]
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    return re.sub(r"\d+", lambda m: m.group(0).lstrip("0")
                  or "0", text)


def normalize_unit(val):
    """坐标单位归一化：只认 mm/mil（及中英文别名），
    其余（含缺失/畸形）返回 None，不猜单位。"""
    if not isinstance(val, str):
        return None
    # v0.74：全角 ｍｍ/ＭＩＬ、㎜/㏕ 等 NFKC 归一，
    # 零宽字符不让单位识别落空（仍只认 mm/mil）
    key = unicodedata.normalize("NFKC", val)
    key = "".join(ch for ch in key
                  if ch not in "\u200b\u200c\u200d\ufeff")
    key = key.strip().lower().replace(" ", "").replace("_", "") \
        .replace("-", "")
    for alias, factor in _UNIT_TO_MM.items():
        if key == alias.replace("_", ""):
            return "mm" if factor == 1.0 else "mil"
    return None


def _field_values(pad, keys):
    """按别名键收集在场值（大小写不敏感，null/空串视为
    未声明）。返回原始值列表，冲突/畸形由调用方判定，
    不按键序先到先得。"""
    lowered = {}
    for key, raw in pad.items():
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


def _pad_point(pad):
    """单个焊盘 -> (焊盘号, x, y, 原因列表)。"""
    reasons = []
    numbers = [_pad_number(v)
               for v in _field_values(pad, _NUMBER_KEYS)]
    if not numbers or any(n is None for n in numbers):
        reasons.append("missing_pad_number")
        number = None
    elif len({_canonical_pad_number(n) for n in numbers}) > 1:
        reasons.append("conflicting_pad_number")
        number = None
    else:
        number = numbers[0]
    coords = []
    for axis, keys in (("x", _X_KEYS), ("y", _Y_KEYS)):
        raw_values = _field_values(pad, keys)
        values = [_safe_num(v) for v in raw_values]
        if not values:
            reasons.append(f"missing_pad_{axis}")
            coords.append(None)
        elif any(v is None for v in values):
            reasons.append(f"malformed_pad_{axis}")
            coords.append(None)
        elif max(values) - min(values) > 1e-9:
            reasons.append(f"conflicting_pad_{axis}")
            coords.append(None)
        else:
            coords.append(values[0])
    return number, coords[0], coords[1], reasons


def _closest_pair(points):
    """最近点对（分治，O(n log n)）：points=[(x,y,号)]，
    返回 (距离, 号1, 号2)。BGA 数千焊盘也不 O(n²)。"""
    pts = sorted(points)

    def dist2(a, b):
        return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2

    def brute(group):
        best = None
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                d2 = dist2(group[i], group[j])
                if best is None or d2 < best[0]:
                    best = (d2, group[i][2], group[j][2])
        return best

    def solve(group):
        if len(group) <= 3:
            return brute(group)
        mid = len(group) // 2
        mid_x = group[mid][0]
        best = min(solve(group[:mid]), solve(group[mid:]),
                   key=lambda item: item[0])
        strip = [p for p in group
                 if (p[0] - mid_x) ** 2 < best[0]]
        strip.sort(key=lambda p: p[1])
        for i, point in enumerate(strip):
            for other in strip[i + 1:]:
                if (other[1] - point[1]) ** 2 >= best[0]:
                    break
                d2 = dist2(point, other)
                if d2 < best[0]:
                    best = (d2, point[2], other[2])
        return best

    d2, first, second = solve(pts)
    return math.sqrt(d2), first, second


def _declared_value(val):
    """声明 pitch 校验：只认数值 mm（0<值<=10，与
    couponguard SMT 判定口径一致），字符串/bool/超大
    一律畸形不转换冒充。"""
    num = _safe_num(val)
    if num is None or num <= 0 or num > 10:
        return None
    return num


def pitch_conflict(spacing_mm, declared_pitch_mm):
    """候选间距与声明 pitch 是否冲突：True/False，
    任一非法返回 None（比对未知，不猜）。"""
    spacing = _safe_num(spacing_mm)
    declared = _declared_value(declared_pitch_mm)
    if spacing is None or spacing <= 0 or declared is None:
        return None
    tolerance = max(_CONFLICT_ABS_MM, declared * _CONFLICT_REL)
    return abs(spacing - declared) > tolerance


def _kind(package):
    if isinstance(package, str):
        # v0.74：全角 ＢＧＡ 曾判 pin 候选、声明比对选错字段
        upper = unicodedata.normalize("NFKC", package).upper()
        if "BGA" in upper or "WLCSP" in upper:
            return "ball_pitch_candidate"
        if upper.strip():
            return "pin_pitch_candidate"
    return "pad_spacing_candidate"


def estimate_package_pitch(pads, coordinate_unit=None,
                           geometry_complete=None,
                           declared_pitch_mm=None, package=None):
    """防御计算最小焊盘中心距候选。

    pads: [{number/num, x/centerX, y/centerY}, ...]。
    仅 geometry_complete 显式 True 且 coordinate_unit
    明确（mm/mil）时给出 min_center_spacing_mm；否则
    status="unknown" 且间距为 None。候选永不喂 SMT。
    """
    reasons = []
    unit = normalize_unit(coordinate_unit)
    if coordinate_unit is None or (
            isinstance(coordinate_unit, str)
            and not coordinate_unit.strip()):
        reasons.append("missing_coordinate_unit")
    elif unit is None:
        reasons.append("unknown_coordinate_unit")
    if geometry_complete is not True:
        reasons.append(
            "geometry_completeness_unverified"
            if geometry_complete is None
            or isinstance(geometry_complete, bool)
            else "malformed_geometry_complete")
    points = []
    pad_count = 0
    if not isinstance(pads, (list, tuple)):
        reasons.append("malformed_pads")
    else:
        pad_count = len(pads)
        if pad_count < 2:
            reasons.append("insufficient_pads")
        seen_numbers = {}
        for pad in pads:
            if not isinstance(pad, dict):
                if "malformed_pad_entry" not in reasons:
                    reasons.append("malformed_pad_entry")
                continue
            number, x, y, pad_reasons = _pad_point(pad)
            for reason in pad_reasons:
                if reason not in reasons:
                    reasons.append(reason)
            if number is not None:
                seen_numbers.setdefault(
                    _canonical_pad_number(number), []).append(number)
            if number is not None and x is not None \
                    and y is not None:
                points.append((x, y, number))
        if any(len(group) > 1
               for group in seen_numbers.values()):
            reasons.append("duplicate_pad_number")
    declared = None
    comparison_reasons = []
    if declared_pitch_mm is not None:
        declared = _declared_value(declared_pitch_mm)
        if declared is None:
            comparison_reasons.append("malformed_declared_pitch")
    spacing_mm = None
    nearest_pair = None
    if not reasons and len(points) >= 2:
        distance, first, second = _closest_pair(points)
        nearest_pair = [first, second]
        if distance <= 0:
            reasons.append("duplicate_pad_center")
            nearest_pair = [first, second]
        else:
            spacing_mm = round(distance * _UNIT_TO_MM[unit], 6)
            if spacing_mm <= 0:
                # v0.74：亚微米间距四舍五入成 0.0 曾报
                # candidate 自相矛盾，降 unknown 不给数
                reasons.append("spacing_out_of_range")
                spacing_mm = None
            elif spacing_mm > _MAX_SPACING_MM:
                reasons.append("spacing_out_of_range")
                spacing_mm = None
    status = "candidate" if spacing_mm is not None else "unknown"
    if status != "candidate":
        spacing_mm = None
    conflict = pitch_conflict(spacing_mm, declared) \
        if declared is not None else None
    if declared is None and not comparison_reasons:
        comparison = "not_declared"
    elif conflict is None:
        comparison = "unknown"
    elif conflict:
        comparison = "conflict"
    else:
        comparison = "consistent"
    return {
        "status": status,
        "kind": _kind(package),
        "min_center_spacing_mm": spacing_mm,
        "coordinate_unit": unit,
        "geometry_complete": geometry_complete is True,
        "pad_count": pad_count,
        "nearest_pair": nearest_pair if status == "candidate"
        or "duplicate_pad_center" in reasons else None,
        "declared_pitch_mm": declared,
        "pitch_conflict": conflict,
        "comparison_status": comparison,
        "unknown_reasons": reasons,
        "comparison_reasons": comparison_reasons,
        "candidate_only": True,
        "feeds_smt": False,
        "layout_unverified": True,
    }


def _candidate_spacing(candidate):
    """复核候选 dict 本身（不信任 status 自称）：字段
    齐全且口径自洽才返回间距，否则 None。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("status") != "candidate":
        return None
    if candidate.get("geometry_complete") is not True:
        return None
    if normalize_unit(candidate.get("coordinate_unit")) is None:
        return None
    if candidate.get("candidate_only") is not True \
            or candidate.get("feeds_smt") is not False:
        return None
    # v0.74：伪造候选自洽复核——pad_count/nearest_pair/
    # unknown_reasons/layout_unverified/kind 任一不自洽
    # 都不认间距（曾 pad_count=1 带 unknown_reasons
    # 仍被当一致候选静默放行）
    pad_count = candidate.get("pad_count")
    if isinstance(pad_count, bool) \
            or not isinstance(pad_count, int) or pad_count < 2:
        return None
    pair = candidate.get("nearest_pair")
    if not isinstance(pair, (list, tuple)) or len(pair) != 2 \
            or any(not isinstance(n, str) or not n.strip()
                   for n in pair) \
            or _canonical_pad_number(pair[0]) \
            == _canonical_pad_number(pair[1]):
        return None
    if candidate.get("unknown_reasons") not in ([], ()):
        return None
    if candidate.get("layout_unverified") is not True:
        return None
    if candidate.get("kind") not in (
            "ball_pitch_candidate", "pin_pitch_candidate",
            "pad_spacing_candidate"):
        return None
    spacing = _safe_num(candidate.get("min_center_spacing_mm"))
    if spacing is None or spacing <= 0 \
            or spacing > _MAX_SPACING_MM:
        return None
    return spacing


def candidate_finding(candidate, declared_pitch_mm=None, name=""):
    """候选 -> finding 或 None（与声明一致时不另报，
    SMT 判定仍只按声明值）。

    unknown/畸形候选报灰灯；无声明 pitch 报灰灯（候选
    不喂 SMT，不能拿它放行）；冲突报黄灯提示核对，
    不取较小者冒充声明值。"""
    label = str(name or "未命名元件")[:100] \
        .replace("\n", " ").replace("\r", " ")
    item = f"封装几何间距候选 · {label}"
    spacing = _candidate_spacing(candidate)
    if spacing is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [str(r)[:80] for r in raw
                           if isinstance(r, str)][:6]
        if "ambiguous_pcb_footprint" in reasons:
            return {"level": "unknown", "rule_id": "SMT-PITCH-CANDIDATE",
                    "item": item,
                    "detail": "工程含多个 PCB，未选板。同位号元件的封装引用"
                              "不一致或缺失，无法确定焊盘间距。",
                    "advice": "请导出单个 PCB，核对该位号的封装和间距后复检",
                    "coupon_impact": "unknown"}
        detail = "FOOTPRINT 焊盘几何间距候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；单位/几何完整性未显式确认前不计算"
                   "间距，候选不喂经济型 SMT 判定")
        return {"level": "unknown",
                "rule_id": "SMT-PITCH-CANDIDATE", "item": item,
                "detail": detail,
                "advice": "补齐显式完整焊盘几何与坐标单位，"
                          "或按数据手册声明 pitch 后复检",
                "coupon_impact": "unknown"}
    if declared_pitch_mm is None:
        return {"level": "unknown",
                "rule_id": "SMT-PITCH-CANDIDATE", "item": item,
                "detail": f"焊盘最小中心距候选 {spacing:g}mm"
                          "（几何旁证，未定版）；无声明 pitch "
                          "可比对，候选不喂经济型 SMT 判定，"
                          "不能据此放行",
                "advice": "按数据手册补齐声明 pitch 后复检",
                "coupon_impact": "unknown"}
    declared = _declared_value(declared_pitch_mm)
    if declared is None:
        return {"level": "unknown",
                "rule_id": "SMT-PITCH-CANDIDATE", "item": item,
                "detail": f"声明 pitch 数据非法"
                          f"（{declared_pitch_mm!r}），与焊盘"
                          f"中心距候选 {spacing:g}mm 无法比对，"
                          "待确认",
                "advice": "补齐合法声明 pitch（mm）后复检",
                "coupon_impact": "unknown"}
    if pitch_conflict(spacing, declared):
        return {"level": "yellow",
                "rule_id": "SMT-PITCH-CANDIDATE", "item": item,
                "detail": f"焊盘最小中心距候选 {spacing:g}mm "
                          f"与声明 pitch {declared:g}mm 不一致；"
                          "候选只是几何旁证（热焊盘/机械焊盘/"
                          "交错排布都可能让最小中心距不等于 "
                          "pitch），不取较小者冒充声明值，"
                          "SMT 判定仍只按声明值",
                "advice": "核对数据手册 pitch 与封装焊盘"
                          "几何后再投板",
                "coupon_impact": "unknown"}
    return None
