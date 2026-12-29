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
        # 空间网格：格宽 = 最大可达圆心距，3x3 邻格必覆盖全部候选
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
