"""CouponGuard 盘中孔几何判定（v0.13）。

此前盘中孔只有用户自报 via_in_pad 布尔，工程输入恒 ⚪ 灰灯。
本模块用 IR 的 pads/vias 坐标+半径做圆-圆几何判定：

- 完全落入：圆心距 d + 过孔半径 r <= 焊盘半径 R + EPS
  -> 盘中孔（via-in-pad），🔴 废券级（与 rules.toml
  PCB-VIA-IN-PAD 同口径）。
- 部分重叠：d < R + r - EPS 且非完全落入（孔咬到焊盘边缘）
  -> 🟡 警告：孔破坏焊盘完整性，焊接/工艺风险，下单前确认。
- 相切（d == R + r）：不重叠，不报。
- 填孔状态：过孔记录带 filled/plugged/via_filled 显式字段才认；
  检出盘中孔但填孔状态未知时附加 ⚪ 灰灯提示（填孔与否影响
  工艺路线与费用，本工具不猜）。填孔为真仍报盘中孔——填孔
  本身就是特殊工艺，不因填了就当普通板。

数据纪律：pads/vias 键缺失、非列表、条目非法、任一缺坐标/半径、
geometry_complete 为 False（解析提取不完整）时结论 ⚪ 灰灯，
绝不凭残缺几何给绿灯；已检出的重叠照常报红/黄（检出是事实，
残缺只影响「没检出」的完备性）。显式空列表 = 无焊盘/无过孔，
几何完整时可绿。

半径字段（mm）：焊盘认 radius_mm/pad_radius_mm 或
pad_diameter_mm/diameter_mm；过孔认 hole_radius_mm/radius_mm/
via_radius_mm 或 hole_diameter_mm/drill_mm/diameter_mm。
过孔的 pad_diameter_mm 是其环焊盘径，不是孔径，不拿来冒充。
坐标认 x_mm/y_mm（或 x/y）。图层：双方都有具体层且不同则不配对；
MultiLayer（layer_code 11）/未知层视为贯穿，与任何层配对。

复杂度：均匀空间网格。格宽 = 最大 (R+r)，焊盘按圆心入格，
过孔只查自身及相邻 8 格——任何可能重叠的焊盘圆心距必小于
格宽，必在相邻格内。避免 pads×vias 两两 O(n²)。
"""
import math
import re
import unicodedata

EPS = 1e-6  # mm，浮点边界容差（与 dfm.py 一致）

_MULTILAYER_CODES = {11}
_MULTILAYER_NAMES = {"multilayer", "multi-layer", "multi layer"}


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _radius(obj, radius_keys, diameter_keys):
    for key in radius_keys:
        r = _num(obj.get(key))
        if r is not None:
            return r if r > 0 else None
    for key in diameter_keys:
        d = _num(obj.get(key))
        if d is not None:
            return d / 2 if d > 0 else None
    return None


def _layer(obj):
    """具体图层标识或 None（未知/MultiLayer 视为贯穿）。"""
    code = obj.get("layer_code")
    if isinstance(code, int) and not isinstance(code, bool):
        return None if code in _MULTILAYER_CODES else ("code", code)
    name = obj.get("layer")
    if isinstance(name, str) and name.strip():
        low = name.strip().lower()
        return None if low in _MULTILAYER_NAMES else ("name", low)
    return None


def _label(obj, idx, prefix):
    return str(_first(obj, "name", "id", "designator") or f"{prefix}{idx + 1}")


def _parse_circles(items, kind):
    """解析 pads/vias 为圆列表；返回 (circles, incomplete_count)。
    circles: [{x, y, r, layer, label, filled}]，filled 仅 vias 有意义
    （True/False/None 未知）。"""
    circles, incomplete = [], 0
    for idx, obj in enumerate(items):
        if not isinstance(obj, dict):
            incomplete += 1
            continue
        x = _num(_first(obj, "x_mm", "x"))
        y = _num(_first(obj, "y_mm", "y"))
        if kind == "pad":
            r = _radius(obj, ("radius_mm", "pad_radius_mm"),
                        ("pad_diameter_mm", "diameter_mm"))
        else:
            r = _radius(obj, ("hole_radius_mm", "radius_mm",
                              "via_radius_mm"),
                        ("hole_diameter_mm", "drill_mm", "diameter_mm"))
        if x is None or y is None or r is None:
            incomplete += 1
            continue
        filled = None
        if kind == "via":
            raw = _first(obj, "filled", "plugged", "via_filled",
                         "filled_via")
            if isinstance(raw, bool):
                filled = raw
            elif isinstance(raw, str) and raw.strip().lower() in (
                    "true", "false", "yes", "no"):
                filled = raw.strip().lower() in ("true", "yes")
        circles.append({"x": x, "y": y, "r": r, "layer": _layer(obj),
                        "label": _label(obj, idx,
                                        "焊盘" if kind == "pad" else "过孔"),
                        "filled": filled})
    return circles, incomplete


def _finding(level, rule_id, item, detail, advice="", impact="none",
             **extra):
    out = {"level": level, "rule_id": rule_id, "item": item,
           "detail": detail, "advice": advice, "coupon_impact": impact}
    out.update(extra)
    return out


def _overlap_pairs(pads, vias):
    """空间网格求完全落入/部分重叠对（格宽 = 最大可达
    圆心距，3x3 邻格必覆盖全部候选，避免 O(n²)）。"""
    cell = max(p["r"] for p in pads) + max(v["r"] for v in vias)
    grid = {}
    for pad in pads:
        key = (math.floor(pad["x"] / cell), math.floor(pad["y"] / cell))
        grid.setdefault(key, []).append(pad)
    full, partial = [], []
    for via in vias:
        cx, cy = math.floor(via["x"] / cell), math.floor(via["y"] / cell)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for pad in grid.get((gx, gy), ()):
                    if via["layer"] and pad["layer"] \
                            and via["layer"] != pad["layer"]:
                        continue
                    d = math.hypot(via["x"] - pad["x"],
                                   via["y"] - pad["y"])
                    if d + via["r"] <= pad["r"] + EPS:
                        full.append((via, pad, d))
                    elif d < pad["r"] + via["r"] - EPS:
                        partial.append((via, pad, d))
    return full, partial


def check_via_in_pad(data) -> list[dict]:
    """对含 pads/vias 的 IR/JSON dict 做盘中孔几何判定。

    返回 findings 列表；data 无 pads 且无 vias 键时返回 []
    （无几何输入，不表态——调用方保留原有灰灯/自报语义）。
    """
    if not isinstance(data, dict) or ("pads" not in data
                                      and "vias" not in data):
        return []
    pads_raw, vias_raw = data.get("pads"), data.get("vias")
    problems = []
    if not isinstance(pads_raw, list):
        problems.append("无 pads 焊盘几何")
        pads_raw = []
    if not isinstance(vias_raw, list):
        problems.append("无 vias 过孔几何")
        vias_raw = []
    pads, pad_bad = _parse_circles(pads_raw, "pad")
    vias, via_bad = _parse_circles(vias_raw, "via")
    if pad_bad:
        problems.append(f"{pad_bad} 个焊盘缺坐标/半径")
    if via_bad:
        problems.append(f"{via_bad} 个过孔缺坐标/孔半径")
    if data.get("geometry_complete") is False:
        problems.append("几何提取不完整（geometry_complete=false）")

    findings = []
    if pads and vias:
        full, partial = _overlap_pairs(pads, vias)
        if full:
            examples = "、".join(
                f"{v['label']}∈{p['label']}" for v, p, _ in full[:5])
            findings.append(_finding(
                "red", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
                f"检出 {len(full)} 处过孔完全落入焊盘（{examples}），"
                "需要盘中孔/特殊工艺，免费券失效【废券级】",
                "改走线把过孔移出焊盘，或接受特殊工艺付费",
                "voucher_void",
                via_in_pad_count=len(full),
                via_in_pad_pairs=[{"via": v["label"], "pad": p["label"],
                                   "center_distance_mm": round(d, 6)}
                                  for v, p, d in full[:20]]))
            unknown_filled = [v for v, _, _ in full if v["filled"] is None]
            if unknown_filled:
                findings.append(_finding(
                    "unknown", "PCB-VIA-IN-PAD-FILL", "盘中孔填孔状态",
                    f"{len(unknown_filled)} 处盘中孔的填孔/塞孔状态未知"
                    "（工程数据未标注 filled），工艺路线与费用待确认",
                    "在 EDA/下单页确认是否填孔（树脂塞孔/电镀填平）",
                    "unknown"))
            elif all(v["filled"] for v, _, _ in full):
                findings.append(_finding(
                    "yellow", "PCB-VIA-IN-PAD-FILL", "盘中孔填孔状态",
                    "盘中孔均标注已填孔；填孔本身是特殊工艺，"
                    "免费券口径以当期下单页为准",
                    "下单页确认填孔工艺费用", "surcharge"))
        if partial:
            examples = "、".join(
                f"{v['label']}∩{p['label']}" for v, p, _ in partial[:5])
            findings.append(_finding(
                "yellow", "PCB-VIA-PAD-OVERLAP", "过孔与焊盘部分重叠",
                f"检出 {len(partial)} 处过孔与焊盘部分重叠（{examples}），"
                "孔咬入焊盘边缘，焊接与工艺风险",
                "把过孔移出焊盘或拉开间距后复检", "unknown",
                overlap_count=len(partial)))
    if problems:
        findings.append(_finding(
            "unknown", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
            "盘中孔几何判定数据不全：" + "；".join(problems) +
            "，未检出不等于没有，结论待确认",
            "补齐 pads/vias 坐标与半径（或待解析器字段定版）后复检",
            "unknown"))
    elif not findings:
        findings.append(_finding(
            "green", "PCB-VIA-IN-PAD", "盘中孔（几何判定）",
            f"几何判定完成：{len(vias)} 个过孔与 {len(pads)} 个焊盘"
            "无完全落入/部分重叠，无盘中孔"))
    return findings


def merge_via_findings(results, geometry):
    """把几何判定并入 check() 结果。

    geometry 为空（无几何输入）原样返回。几何有结论时去掉
    check() 的「盘中孔状态无法确认」占位灰灯；但用户自报
    via_in_pad=true 的红灯保留——自报与几何不一致时两边都摆
    在报告里，不互相洗白。
    """
    if not geometry:
        return results
    kept = [r for r in results
            if not (r.get("rule_id") == "PCB-VIA-IN-PAD"
                    and r.get("level") == "unknown")]
    return kept + geometry


# ---------------------------------------------------------- v0.75 候选层
# 盘中孔几何候选（旁证）：与上面 check_via_in_pad 的显式
# 几何判定分开。候选来自焊盘/过孔坐标的防御性推断，
# 字段布局未逐字段定版（待 dot 真机样本），所以：
# - 只有调用方显式声明 geometry_complete=True 且坐标
#   单位明确（mm/mil）时才计算；完整性/单位不明、任一
#   条目畸形/别名冲突/标识重复一律 status="unknown"，
#   不给计数、不挑子集算一个好看的数；
# - 候选恒 candidate_only=True、feeds_coupon=False，
#   永不直接喂券判定（不产生红灯/voucher_void）；
# - 与声明 via_in_pad 冲突报黄灯提示核对，一致不另报，
#   无声明报灰灯（候选不能拿来放行或定罪）。

_UNIT_TO_MM = {
    "mm": 1.0, "millimeter": 1.0, "millimeters": 1.0,
    "millimetre": 1.0, "millimetres": 1.0, "毫米": 1.0,
    "mil": 0.0254, "mils": 0.0254, "密耳": 0.0254,
}
_COORD_LIMIT_MM = 1e6
_RADIUS_LIMIT_MM = 100.0


def normalize_unit(val):
    """坐标单位归一（NFKC 全角 ㎜/ｍｍ/ＭＩＬ 同口径）；
    只认 mm/mil 系，未知返回 None 不猜。"""
    if not isinstance(val, str):
        return None
    text = unicodedata.normalize("NFKC", val).strip().lower()
    return text if text in _UNIT_TO_MM else None


def _strict_num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, int) and abs(val) >= 10 ** 15:
        return None
    num = float(val)
    return num if math.isfinite(num) else None


def _canonical_label(val):
    text = unicodedata.normalize("NFKC", str(val))
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    text = text.strip().upper()
    if text.startswith("+"):
        text = text[1:]
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".")[0]
    return re.sub(r"\d+", lambda m: m.group(0).lstrip("0") or "0",
                  text)


def _alias_values(obj, plain_keys, mm_keys, factor):
    """收集同一量的全部别名写法并换算 mm；plain 键按声明
    单位、*_mm 键恒 mm。任一写法畸形或多写法不一致
    返回 None（不取先到者冒充）。"""
    values = []
    for key in plain_keys:
        if key in obj and obj[key] is not None:
            num = _strict_num(obj[key])
            if num is None:
                return None
            values.append(num * factor)
    for key in mm_keys:
        if key in obj and obj[key] is not None:
            num = _strict_num(obj[key])
            if num is None:
                return None
            values.append(num)
    if not values:
        return None
    if max(values) - min(values) > EPS + 1e-9 * max(
            abs(v) for v in values):
        return None
    return values[0]


def _strict_circles(items, kind, factor):
    """严格解析候选几何；返回 (circles, reasons)。任一
    条目畸形即记 reason，调用方整体降 unknown。"""
    circles, reasons, labels = [], [], {}
    for idx, obj in enumerate(items):
        if not isinstance(obj, dict):
            reasons.append(f"malformed_{kind}_entry")
            continue
        x = _alias_values(obj, ("x",), ("x_mm",), factor)
        y = _alias_values(obj, ("y",), ("y_mm",), factor)
        if kind == "pad":
            r = _alias_values(obj, ("radius", "pad_radius"),
                              ("radius_mm", "pad_radius_mm"), factor)
            d = _alias_values(obj, ("diameter", "pad_diameter"),
                              ("diameter_mm", "pad_diameter_mm"),
                              factor)
        else:
            r = _alias_values(
                obj, ("hole_radius", "radius", "via_radius"),
                ("hole_radius_mm", "radius_mm", "via_radius_mm"),
                factor)
            d = _alias_values(
                obj, ("hole_diameter", "drill", "diameter"),
                ("hole_diameter_mm", "drill_mm", "diameter_mm"),
                factor)
        if d is not None:
            if r is not None and abs(2 * r - d) > EPS:
                reasons.append(f"conflicting_{kind}_size")
                continue
            r = d / 2
        if x is None or y is None or r is None:
            reasons.append(f"missing_or_conflicting_{kind}_geometry")
            continue
        if abs(x) > _COORD_LIMIT_MM or abs(y) > _COORD_LIMIT_MM \
                or not 0 < r <= _RADIUS_LIMIT_MM:
            reasons.append(f"absurd_{kind}_geometry")
            continue
        code = obj.get("layer_code")
        if code is not None and (isinstance(code, bool)
                                 or not isinstance(code, int)):
            reasons.append(f"malformed_{kind}_layer")
            continue
        name = obj.get("layer")
        if name is not None and not isinstance(name, str):
            reasons.append(f"malformed_{kind}_layer")
            continue
        label = _first(obj, "name", "id", "designator")
        if label is not None:
            if isinstance(label, bool) \
                    or not isinstance(label, (str, int, float)) \
                    or not str(label).strip():
                reasons.append(f"malformed_{kind}_label")
                continue
            key = _canonical_label(label)
            if key in labels:
                reasons.append(f"duplicate_{kind}_label")
                continue
            labels[key] = idx
        circles.append({"x": x, "y": y, "r": r,
                        "layer": _layer(obj),
                        "label": str(label) if label is not None
                        else f"{'焊盘' if kind == 'pad' else '过孔'}"
                             f"{idx + 1}",
                        "filled": None})
    return circles, reasons


def candidate_from_geometry(data):
    """从 pads/vias 坐标防御计算盘中孔候选。

    data 须显式带 geometry_complete=True 与
    coordinate_unit（mm/mil）；缺一即 unknown 不给计数。
    返回候选 dict（恒 candidate_only、feeds_coupon=False、
    layout_unverified=True，待 dot 定版）。"""
    reasons = []
    if not isinstance(data, dict):
        data, reasons = {}, ["geometry_not_object"]
    complete = data.get("geometry_complete")
    if complete is not True:
        reasons.append("geometry_complete_not_declared")
    unit = normalize_unit(data.get("coordinate_unit")
                          or data.get("unit"))
    if unit is None:
        reasons.append("coordinate_unit_unknown")
    pads_raw, vias_raw = data.get("pads"), data.get("vias")
    if not isinstance(pads_raw, list):
        reasons.append("pads_missing")
        pads_raw = []
    if not isinstance(vias_raw, list):
        reasons.append("vias_missing")
        vias_raw = []
    pads = vias = []
    if unit is not None:
        factor = _UNIT_TO_MM[unit]
        pads, pad_reasons = _strict_circles(pads_raw, "pad", factor)
        vias, via_reasons = _strict_circles(vias_raw, "via", factor)
        reasons.extend(pad_reasons + via_reasons)
    base = {"kind": "via_in_pad_candidate",
            "geometry_complete": complete is True,
            "coordinate_unit": unit,
            "pad_count": len(pads_raw), "via_count": len(vias_raw),
            "candidate_only": True, "feeds_coupon": False,
            "layout_unverified": True}
    if reasons:
        return {**base, "status": "unknown", "via_in_pad": None,
                "full_count": None, "partial_count": None,
                "pairs": [], "unknown_reasons": sorted(set(reasons))}
    full, partial = _overlap_pairs(pads, vias) if pads and vias \
        else ([], [])
    return {**base, "status": "candidate",
            "via_in_pad": bool(full),
            "full_count": len(full), "partial_count": len(partial),
            "pairs": [{"via": v["label"], "pad": p["label"],
                       "center_distance_mm": round(d, 6)}
                      for v, p, d in full[:20]],
            "unknown_reasons": []}


def _validated_candidate(candidate):
    """复核候选 dict 自洽性（不信任 status 自称）；
    齐全自洽返回 (via_bool, full, partial)，否则 None。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("status") != "candidate" \
            or candidate.get("kind") != "via_in_pad_candidate" \
            or candidate.get("geometry_complete") is not True \
            or normalize_unit(candidate.get("coordinate_unit")) is None \
            or candidate.get("candidate_only") is not True \
            or candidate.get("feeds_coupon") is not False \
            or candidate.get("layout_unverified") is not True \
            or candidate.get("unknown_reasons") not in ([], ()):
        return None
    counts = {}
    for key in ("pad_count", "via_count", "full_count",
                "partial_count"):
        val = candidate.get(key)
        if isinstance(val, bool) or not isinstance(val, int) \
                or val < 0:
            return None
        counts[key] = val
    via = candidate.get("via_in_pad")
    if not isinstance(via, bool) \
            or via != (counts["full_count"] > 0):
        return None
    if counts["full_count"] and (not counts["pad_count"]
                                 or not counts["via_count"]):
        return None
    pairs = candidate.get("pairs")
    if not isinstance(pairs, list) \
            or len(pairs) != min(counts["full_count"], 20):
        return None
    for pair in pairs:
        if not isinstance(pair, dict) \
                or not isinstance(pair.get("via"), str) \
                or not pair["via"].strip() \
                or not isinstance(pair.get("pad"), str) \
                or not pair["pad"].strip():
            return None
        dist = _strict_num(pair.get("center_distance_mm"))
        if dist is None or dist < 0:
            return None
    return via, counts["full_count"], counts["partial_count"]


def candidate_finding(candidate, declared=None):
    """候选 -> finding 或 None（与声明一致时不另报）。

    unknown/伪造候选灰灯；与声明 via_in_pad 冲突黄灯；
    无声明灰灯。候选永不产生红灯、不喂券判定，
    coupon_impact 恒 unknown。"""
    item = "盘中孔几何候选"
    validated = _validated_candidate(candidate)
    if validated is None:
        reasons = []
        if isinstance(candidate, dict):
            raw = candidate.get("unknown_reasons")
            if isinstance(raw, list):
                reasons = [str(r)[:80] for r in raw
                           if isinstance(r, str)][:6]
        detail = "盘中孔几何候选待确认"
        if reasons:
            detail += f"（{', '.join(reasons)}）"
        detail += ("；几何完整性/坐标单位未显式确认前不计算"
                   "候选，候选不喂券判定")
        return _finding("unknown", "PCB-VIA-IN-PAD-CANDIDATE",
                        item, detail,
                        "补齐显式完整焊盘/过孔几何与坐标单位，"
                        "或声明 via_in_pad 后复检", "unknown")
    via, full, partial = validated
    if declared is not None and not isinstance(declared, bool):
        return _finding(
            "unknown", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"声明 via_in_pad 数据非法（{declared!r}），与几何"
            f"候选（完全落入 {full} 处）无法比对，待确认；"
            "候选不喂券判定",
            "把 via_in_pad 声明为 true/false 后复检", "unknown")
    if declared is None:
        return _finding(
            "unknown", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"几何候选：过孔完全落入焊盘 {full} 处、部分重叠 "
            f"{partial} 处（旁证，未定版）；无声明 via_in_pad "
            "可比对，候选不喂券判定，不能据此放行或定罪",
            "在 EDA 里确认盘中孔后声明 via_in_pad 复检",
            "unknown")
    if via != declared:
        return _finding(
            "yellow", "PCB-VIA-IN-PAD-CANDIDATE", item,
            f"几何候选与声明不一致：候选完全落入 {full} 处"
            f"（via_in_pad 候选={str(via).lower()}），声明 "
            f"via_in_pad={str(declared).lower()}；候选只是"
            "几何旁证（焊盘形状/层跨度/字段布局未定版都"
            "可能让候选不等于真实盘中孔），不取候选冒充"
            "声明，券判定仍只按声明值",
            "核对 EDA 盘中孔与声明后再投板", "unknown")
    return None
