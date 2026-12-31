"""CouponGuard 拼板/邮票孔/板边/定位孔检查（v0.23）。

四条规则（JSON 输入字段，工程 IR 同构）：
- PNL-001 拼板结构：panelization 字段识别单板/拼板、行列数、
  分板方式（vcut / mouse_bites 邮票孔 / tab 桥连）
- PNL-002 邮票孔：孔径/孔距/数量实测
- PNL-003 板边：工艺边宽度 / 铜皮距板边实测
- PNL-004 定位孔：mounting_holes 孔径与孔边距实测
  （孔边距 = min(x, W-x, y, H-y) - r，坐标原点板框一角，mm）

输入示例：
    {
      "width_mm": 100, "height_mm": 80,
      "panelization": {"enabled": true, "rows": 2, "cols": 3,
                       "separation": "mouse_bites",
                       "edge_rail_width_mm": 5,
                       "stamp_holes": [{"diameter_mm": 0.5,
                                        "pitch_mm": 1.0, "count": 6}]},
      "mounting_holes": [{"x_mm": 5, "y_mm": 5, "diameter_mm": 3.2}]
    }
单板显式声明：panelization 为 false / "none" / {"enabled": false}，
拼板相关规则不适用（绿）；mounting_holes 显式 [] 表示无定位孔（绿）。
字段缺失/非法一律 ⚪ 灰灯，绝不假绿。

阈值纪律（同 dfm.py）：本模块不内置任何阈值数字——嘉立创当期
拼板/邮票孔/工艺边/定位孔工艺阈值尚未逐条对官网核对。strict
默认下只报告实测值并灰灯（UNVERIFIED_RULE）阻断绿灯；调用方
显式传入经核对阈值后才判定红/黄/绿：

    check_panel(ir, thresholds={
        "PNL-002": {"verified": True, "hole_diameter_min_mm": ...,
                    "pitch_min_mm": ..., "source": "核对来源"},
        "PNL-003": {"verified": True, "edge_rail_min_mm": ...},
        "PNL-004": {"verified": True, "edge_distance_min_mm": ...},
    })
JSON 输入可带 panel_thresholds 同构字段。判定（最小值类）：
实测 < T-EPS 红，|实测-T| <= EPS 黄（临界），实测 > T+EPS 绿。
拼板是否影响免费券（整板尺寸/分板费）未经官网核对，
coupon_impact 一律 unknown，不冒充废券/免费结论。
"""
import math

EPS = 1e-6  # mm，浮点边界容差

REASON_MISSING_PANEL = "MISSING_PANELIZATION"
REASON_MISSING_STAMP = "MISSING_STAMP_HOLES"
REASON_MISSING_EDGE = "MISSING_EDGE_DATA"
REASON_MISSING_MOUNTING = "MISSING_MOUNTING_HOLES"
REASON_UNVERIFIED = "UNVERIFIED_RULE"

_SEPARATIONS = {
    "vcut": "V-cut", "v-cut": "V-cut", "v_cut": "V-cut",
    "mouse_bites": "邮票孔", "mouse-bites": "邮票孔",
    "stamp_holes": "邮票孔", "stamp": "邮票孔",
    "tab": "桥连", "tabs": "桥连", "bridge": "桥连",
    "none": "无分板", "": "未声明",
}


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


def _count(val):
    num = _num(val)
    if num is None or num != int(num) or num < 1:
        return None
    return int(num)


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _board_size(ir):
    board = ir.get("board") if isinstance(ir.get("board"), dict) else {}
    w = _pos(_first(board, "width_mm") or ir.get("width_mm"))
    h = _pos(_first(board, "height_mm") or ir.get("height_mm"))
    return w, h


def _threshold(thresholds, rule_id, key):
    """取经核对阈值；未传/未 verified/非法一律 None（strict 灰灯）。"""
    if not isinstance(thresholds, dict):
        return None
    entry = thresholds.get(rule_id)
    if not isinstance(entry, dict) or entry.get("verified") is not True:
        return None
    return _pos(entry.get(key))


def _judge_min(measured, threshold):
    if measured < threshold - EPS:
        return "red"
    if measured <= threshold + EPS:
        return "yellow"
    return "green"


def _panel_state(ir):
    """返回 (state, panel_dict)：state ∈ missing/single/panel/invalid。"""
    if "panelization" not in ir or ir["panelization"] is None:
        return "missing", {}
    val = ir["panelization"]
    if val is False or (isinstance(val, str)
                        and val.strip().lower() in ("none", "single", "no")):
        return "single", {}
    if isinstance(val, dict):
        if val.get("enabled") is False:
            return "single", val
        return "panel", val
    return "invalid", {}


def _check_structure(ir, state, panel):
    item = "拼板结构"
    if state == "missing":
        return [_finding(
            "unknown", "PNL-001", item,
            "无 panelization 字段，是否拼板待确认",
            "JSON 补 panelization（单板写 false，拼板写行列/分板方式）后复检",
            reason=REASON_MISSING_PANEL)]
    if state == "invalid":
        return [_finding(
            "unknown", "PNL-001", item,
            "panelization 字段形态非法（应为 false 或对象），待确认",
            "修正 panelization 后复检", reason=REASON_MISSING_PANEL)]
    if state == "single":
        return [_finding("green", "PNL-001", item,
                         "已声明单板（未拼板），本规则不适用")]
    rows = _count(_first(panel, "rows", "row_count"))
    cols = _count(_first(panel, "cols", "columns", "col_count"))
    sep_raw = panel.get("separation")
    sep = _SEPARATIONS.get(str(sep_raw).strip().lower()) \
        if sep_raw is not None else None
    problems = []
    if rows is None or cols is None:
        problems.append("行列数缺失/非法")
    if sep is None:
        problems.append(f"分板方式未识别（{sep_raw!r}）")
    elif sep in ("无分板", "未声明"):
        problems.append("分板方式未声明")
    desc = (f"拼板 {rows}×{cols} 共 {rows * cols} 子板，分板方式 {sep}"
            if rows and cols and sep else "拼板已声明")
    if problems:
        return [_finding(
            "unknown", "PNL-001", item,
            f"{desc}；{'、'.join(problems)}，拼板结构待确认",
            "补齐 rows/cols/separation 后复检",
            reason=REASON_MISSING_PANEL)]
    if rows * cols <= 1:
        return [_finding(
            "unknown", "PNL-001", item,
            f"{desc}；子板数 ≤1 与拼板声明矛盾，待确认",
            "单板请写 panelization: false，拼板请核对行列数",
            reason=REASON_MISSING_PANEL)]
    return [_finding(
        "unknown", "PNL-001", item,
        f"{desc}；拼板对免费券的影响（整板尺寸/分板费）"
        "阈值未与官网核对，只报实测不下结论",
        "去嘉立创官网核对拼板免费条件后回填 verified 阈值",
        reason=REASON_UNVERIFIED)]


def _stamp_entries(panel):
    raw = _first(panel, "stamp_holes", "mouse_bites")
    if raw is None:
        return None, 0
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return None, 1
    good = [v for v in raw if isinstance(v, dict)]
    return good, len(raw) - len(good)


def _check_stamp(ir, state, panel, thresholds):
    item = "邮票孔"
    if state == "single":
        return [_finding("green", "PNL-002", item,
                         "单板无邮票孔，本规则不适用")]
    if state != "panel":
        return [_finding(
            "unknown", "PNL-002", item,
            "拼板状态待确认，邮票孔无法判定",
            "先补齐 panelization 后复检", reason=REASON_MISSING_STAMP)]
    sep = _SEPARATIONS.get(str(panel.get("separation") or "").strip().lower())
    if sep not in ("V-cut", "桥连"):
        # v0.39 dot 回归：分板方式缺失/非法/none 时不得假绿
        if sep != "邮票孔":
            return [_finding(
                "unknown", "PNL-002", item,
                "分板方式缺失/非法/none，是否邮票孔待确认",
                "补 panelization.separation（vcut/mouse_bites/tab）后复检",
                reason=REASON_MISSING_STAMP)]
    if sep != "邮票孔":
        return [_finding("green", "PNL-002", item,
                         f"分板方式为 {sep}，非邮票孔，本规则不适用")]
    entries, bad = _stamp_entries(panel)
    if not entries:
        return [_finding(
            "unknown", "PNL-002", item,
            "已声明邮票孔分板但无 stamp_holes 数据，待确认",
            "补 stamp_holes（diameter_mm/pitch_mm/count）后复检",
            reason=REASON_MISSING_STAMP)]
    diameters, pitches, counts, invalid = [], [], [], bad
    for entry in entries:
        if entry.get("geometry_valid") is False:
            invalid += 1
            continue
        d = _pos(_first(entry, "diameter_mm", "hole_diameter_mm"))
        p = _pos(_first(entry, "pitch_mm", "spacing_mm"))
        c = _count(entry.get("count"))
        if d is None or p is None:
            invalid += 1
            continue
        diameters.append(d)
        pitches.append(p)
        if c:
            counts.append(c)
    if not diameters:
        return [_finding(
            "unknown", "PNL-002", item,
            f"stamp_holes {len(entries)} 组字段非法（缺孔径/孔距），待确认",
            "补 diameter_mm/pitch_mm 后复检", reason=REASON_MISSING_STAMP)]
    d_min, p_min = min(diameters), min(pitches)
    measured = (f"邮票孔实测：孔径最小 {d_min:g}mm、孔距最小 {p_min:g}mm"
                + (f"、单组孔数 {min(counts)}–{max(counts)}" if counts else ""))
    if invalid:
        return [_finding(
            "unknown", "PNL-002", item,
            f"{measured}；另有 {invalid} 组数据非法未参与判定，待确认",
            "修复非法条目后复检", reason=REASON_MISSING_STAMP,
            measured_mm=d_min)]
    d_thr = _threshold(thresholds, "PNL-002", "hole_diameter_min_mm")
    p_thr = _threshold(thresholds, "PNL-002", "pitch_min_mm")
    if d_thr is None or p_thr is None:
        return [_finding(
            "unknown", "PNL-002", item,
            f"{measured}；邮票孔阈值未与官网核对（strict），只报实测",
            "官网核对后回填 panel_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=d_min)]
    level = max((_judge_min(d_min, d_thr), _judge_min(p_min, p_thr)),
                key=("green", "yellow", "red").index)
    return [_finding(
        level, "PNL-002", item,
        f"{measured}；核对阈值孔径 ≥{d_thr:g}mm、孔距 ≥{p_thr:g}mm",
        "孔径/孔距低于阈值时加大后复检" if level != "green" else "",
        measured_mm=d_min)]


def _check_edge(ir, state, panel, thresholds):
    item = "板边/工艺边"
    board = ir.get("board") if isinstance(ir.get("board"), dict) else {}
    rail = _pos(_first(panel, "edge_rail_width_mm", "rail_width_mm",
                       "process_edge_mm"))
    copper = _pos(_first(board, "copper_edge_clearance_mm")
                  or ir.get("copper_edge_clearance_mm"))
    parts, measured = [], None
    if rail is not None:
        parts.append(f"工艺边宽 {rail:g}mm")
        measured = rail
    if copper is not None:
        parts.append(f"铜皮距板边 {copper:g}mm")
        measured = copper if measured is None else min(measured, copper)
    if not parts:
        if state == "single":
            return [_finding(
                "unknown", "PNL-003", item,
                "无铜皮距板边数据（copper_edge_clearance_mm），待确认",
                "JSON 补 copper_edge_clearance_mm 后复检",
                reason=REASON_MISSING_EDGE)]
        return [_finding(
            "unknown", "PNL-003", item,
            "无工艺边/铜皮距板边数据，待确认",
            "补 panelization.edge_rail_width_mm 或 "
            "copper_edge_clearance_mm 后复检",
            reason=REASON_MISSING_EDGE)]
    rail_thr = _threshold(thresholds, "PNL-003", "edge_rail_min_mm")
    copper_thr = _threshold(thresholds, "PNL-003",
                            "copper_edge_clearance_min_mm")
    judged = []
    if rail is not None and rail_thr is not None:
        judged.append(_judge_min(rail, rail_thr))
    if copper is not None and copper_thr is not None:
        judged.append(_judge_min(copper, copper_thr))
    expected = (rail is not None) + (copper is not None)
    if len(judged) < expected:
        return [_finding(
            "unknown", "PNL-003", item,
            f"板边实测：{'、'.join(parts)}；阈值未与官网核对"
            "（strict），只报实测",
            "官网核对后回填 panel_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured)]
    level = max(judged, key=("green", "yellow", "red").index)
    return [_finding(
        level, "PNL-003", item,
        f"板边实测：{'、'.join(parts)}；已按核对阈值判定",
        "板边余量不足时加宽工艺边/内缩铜皮后复检" if level != "green" else "",
        measured_mm=measured)]


def _check_mounting(ir, thresholds):
    item = "定位孔"
    if "mounting_holes" not in ir or ir["mounting_holes"] is None:
        return [_finding(
            "unknown", "PNL-004", item,
            "无 mounting_holes 字段，定位孔待确认（无定位孔写 []）",
            "JSON 补 mounting_holes 后复检",
            reason=REASON_MISSING_MOUNTING)]
    raw = ir["mounting_holes"]
    if not isinstance(raw, list):
        return [_finding(
            "unknown", "PNL-004", item,
            "mounting_holes 形态非法（应为列表），待确认",
            "修正 mounting_holes 后复检", reason=REASON_MISSING_MOUNTING)]
    if not raw:
        return [_finding("green", "PNL-004", item,
                         "已声明无定位孔，本规则不适用")]
    width, height = _board_size(ir)
    diameters, edge_dists, invalid = [], [], 0
    for entry in raw:
        if not isinstance(entry, dict):
            invalid += 1
            continue
        d = _pos(_first(entry, "diameter_mm", "hole_diameter_mm"))
        x = _num(_first(entry, "x_mm", "x"))
        y = _num(_first(entry, "y_mm", "y"))
        if d is None:
            invalid += 1
            continue
        diameters.append(d)
        if x is not None and y is not None and width and height:
            edge_dists.append(min(x, width - x, y, height - y) - d / 2)
    if not diameters:
        return [_finding(
            "unknown", "PNL-004", item,
            f"mounting_holes {len(raw)} 条字段非法（缺孔径），待确认",
            "补 diameter_mm 后复检", reason=REASON_MISSING_MOUNTING)]
    parts = [f"定位孔 {len(diameters)} 个、孔径 "
             f"{min(diameters):g}–{max(diameters):g}mm"]
    if edge_dists:
        parts.append(f"孔边距最小 {min(edge_dists):g}mm")
    measured = min(edge_dists) if edge_dists else None
    if invalid or len(edge_dists) < len(diameters):
        return [_finding(
            "unknown", "PNL-004", item,
            f"{'、'.join(parts)}；部分定位孔缺坐标/板框尺寸，"
            "孔边距未全覆盖，待确认",
            "补齐坐标与板框尺寸后复检",
            reason=REASON_MISSING_MOUNTING, measured_mm=measured)]
    thr = _threshold(thresholds, "PNL-004", "edge_distance_min_mm")
    if thr is None:
        return [_finding(
            "unknown", "PNL-004", item,
            f"{'、'.join(parts)}；定位孔孔边距阈值未与官网核对"
            "（strict），只报实测",
            "官网核对后回填 panel_thresholds verified 阈值再判定",
            reason=REASON_UNVERIFIED, measured_mm=measured)]
    level = _judge_min(measured, thr)
    return [_finding(
        level, "PNL-004", item,
        f"{'、'.join(parts)}；核对阈值孔边距 ≥{thr:g}mm",
        "孔边距不足时内移定位孔后复检" if level != "green" else "",
        measured_mm=measured)]


def check_panel(ir, thresholds=None) -> list[dict]:
    """拼板/板边检查入口。thresholds 见模块 docstring；
    默认 strict：阈值未核对灰灯只报实测，字段缺失灰灯。"""
    if not isinstance(ir, dict):
        ir = {}
    if thresholds is None:
        thresholds = ir.get("panel_thresholds")
    state, panel = _panel_state(ir)
    findings = []
    findings.extend(_check_structure(ir, state, panel))
    findings.extend(_check_stamp(ir, state, panel, thresholds))
    findings.extend(_check_edge(ir, state, panel, thresholds))
    findings.extend(_check_mounting(ir, thresholds))
    if ir.get("geometry_complete") is False:
        findings.append(_finding(
            "unknown", "PNL-GEOMETRY-INCOMPLETE", "拼板几何提取",
            "工程几何提取不完整（字段布局未识别），"
            "以上结论只覆盖已提取数据，待确认",
            "待字段布局确认后复检", reason=REASON_MISSING_PANEL))
    return findings
