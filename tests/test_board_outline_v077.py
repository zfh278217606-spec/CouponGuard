"""v0.77：板框尺寸几何候选防御（合成样本）。

候选只作旁证：显式完整几何+单位明确才计算，弧线/
自交/畸形/单位不明恒 unknown 灰灯；候选永不喂券
判定，与声明宽高冲突黄灯、一致不另报、无声明灰灯。
板框字段布局未逐字段定版，待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import board_outline
import couponguard

RECT = [[0, 0], [100, 0], [100, 62], [0, 62]]
BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _geom(points, **kw):
    data = {"points": points, "geometry_complete": True,
            "coordinate_unit": "mm"}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-OUTLINE-CANDIDATE"]


def test_candidate_rectangle_mm():
    cand = board_outline.candidate_from_geometry(_geom(RECT))
    assert cand["status"] == "candidate"
    assert cand["width_mm"] == 100 and cand["height_mm"] == 62
    assert cand["area_mm2"] == 6200
    assert cand["perimeter_mm"] == 324
    assert cand["point_count"] == 4
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert cand["layout_unverified"] is True


def test_candidate_closed_and_dict_points_mil():
    pts = [{"x": 0, "y": 0}, {"x": 1000, "y": 0},
           {"x": 1000, "y": 500}, {"x": 0, "y": 500},
           {"x": 0, "y": 0}]
    cand = board_outline.candidate_from_geometry(
        _geom(pts, coordinate_unit="mil"))
    assert cand["status"] == "candidate"
    assert cand["width_mm"] == 25.4
    assert cand["height_mm"] == 12.7
    assert cand["point_count"] == 4


def test_candidate_l_shape_bbox():
    pts = [[0, 0], [80, 0], [80, 30], [40, 30],
           [40, 60], [0, 60]]
    cand = board_outline.candidate_from_geometry(_geom(pts))
    assert cand["status"] == "candidate"
    assert (cand["width_mm"], cand["height_mm"]) == (80, 60)
    assert cand["area_mm2"] == 80 * 30 + 40 * 30


def test_unknown_without_complete_or_unit():
    for kw in ({"geometry_complete": None},
               {"geometry_complete": False},
               {"geometry_complete": "true"},
               {"coordinate_unit": None},
               {"coordinate_unit": "cm"},
               {"coordinate_unit": 42}):
        cand = board_outline.candidate_from_geometry(
            _geom(RECT, **kw))
        assert cand["status"] == "unknown", kw
        assert cand["width_mm"] is None
        assert cand["height_mm"] is None


def test_unit_conflict_and_fullwidth_unit():
    cand = board_outline.candidate_from_geometry(
        _geom(RECT, unit="mil"))
    assert cand["status"] == "unknown"
    assert "coordinate_unit_conflict" in cand["unknown_reasons"]
    cand = board_outline.candidate_from_geometry(
        _geom(RECT, coordinate_unit="㎜"))
    assert cand["status"] == "candidate"


def test_arc_markers_unknown():
    variants = [
        [{"x": 0, "y": 0}, {"x": 100, "y": 0, "bulge": 0.5},
         {"x": 100, "y": 62}, {"x": 0, "y": 62}],
        [{"x": 0, "y": 0, "type": "arc"}, {"x": 100, "y": 0},
         {"x": 100, "y": 62}, {"x": 0, "y": 62}],
    ]
    for pts in variants:
        cand = board_outline.candidate_from_geometry(_geom(pts))
        assert cand["status"] == "unknown"
        assert "arc_segment_unverified" in cand["unknown_reasons"]
    cand = board_outline.candidate_from_geometry(
        _geom("M0 0 L100 0 A5 5 0 0 1 100 62 Z"))
    assert cand["status"] == "unknown"
    assert "arc_segment_unverified" in cand["unknown_reasons"]
    cand = board_outline.candidate_from_geometry(
        _geom(RECT, has_arc=True))
    assert cand["status"] == "unknown"


def test_self_intersecting_and_degenerate_unknown():
    bowtie = [[0, 0], [100, 62], [100, 0], [0, 62]]
    cand = board_outline.candidate_from_geometry(_geom(bowtie))
    assert cand["status"] == "unknown"
    assert "self_intersecting_outline" in cand["unknown_reasons"]
    collinear = [[0, 0], [50, 0], [100, 0]]
    cand = board_outline.candidate_from_geometry(_geom(collinear))
    assert cand["status"] == "unknown"
    dup = [[0, 0], [100, 0], [100, 62], [100, 0], [0, 62]]
    cand = board_outline.candidate_from_geometry(_geom(dup))
    assert cand["status"] == "unknown"
    assert "duplicate_vertex" in cand["unknown_reasons"]


def test_malformed_points_unknown_no_subset():
    variants = [
        [[0, 0], [100, 0]],
        [[0, 0], [100, "x"], [100, 62], [0, 62]],
        [[0, 0], [100, 0, 5], [100, 62], [0, 62]],
        [[0, 0], None, [100, 62], [0, 62]],
        [{"x": 0}, {"x": 100, "y": 0},
         {"x": 100, "y": 62}, {"x": 0, "y": 62}],
        [{"x": 0, "center_x": 9, "y": 0}, {"x": 100, "y": 0},
         {"x": 100, "y": 62}, {"x": 0, "y": 62}],
        [[0, 0], [10 ** 400, 0], [100, 62], [0, 62]],
        "not-a-polygon",
        None,
    ]
    for pts in variants:
        cand = board_outline.candidate_from_geometry(_geom(pts))
        assert cand["status"] == "unknown", pts
        assert cand["width_mm"] is None


def test_finding_conflict_consistent_swapped_no_declared():
    cand = board_outline.candidate_from_geometry(_geom(RECT))
    assert board_outline.candidate_finding(cand, 100, 62) is None
    # 宽高互换（转 90°）一致不误报
    assert board_outline.candidate_finding(cand, 62, 100) is None
    finding = board_outline.candidate_finding(cand, 90, 62)
    assert finding["level"] == "yellow"
    assert finding["coupon_impact"] == "unknown"
    finding = board_outline.candidate_finding(cand)
    assert finding["level"] == "unknown"
    finding = board_outline.candidate_finding(cand, "100", 62)
    assert finding["level"] == "unknown"
    finding = board_outline.candidate_finding(cand, 100, None)
    assert finding["level"] == "unknown"


def test_forged_candidate_rejected():
    cand = board_outline.candidate_from_geometry(_geom(RECT))
    for patch in ({"feeds_coupon": True},
                  {"candidate_only": False},
                  {"layout_unverified": False},
                  {"unknown_reasons": ["x"]},
                  {"point_count": 2},
                  {"area_mm2": 999999},
                  {"width_mm": "100"},
                  {"bbox": None},
                  {"geometry_complete": False}):
        forged = {**cand, **patch}
        finding = board_outline.candidate_finding(
            forged, 100, 62)
        assert finding is not None, patch
        assert finding["level"] == "unknown", patch


def test_check_candidate_never_feeds_coupon():
    # 候选超 100mm 但声明在范围内：只黄灯冲突，
    # BRD-SIZE-100 仍按声明绿，不产生废券红
    big = [[0, 0], [120, 0], [120, 62], [0, 62]]
    board = {**BOARD, "board_outline_geometry": _geom(big)}
    findings = couponguard.check(board)
    assert _cand_levels(board) == ["yellow"]
    size = [f for f in findings
            if f["rule_id"] == "BRD-SIZE-100"]
    assert size and size[0]["level"] == "green"
    assert not [f for f in findings if f["level"] == "red"
                and f["coupon_impact"] == "voucher_void"]
    # 声明超限仍按声明红，候选一致不洗白
    board = {**BOARD, "width_mm": 120,
             "board_outline_geometry": _geom(big)}
    findings = couponguard.check(board)
    assert _cand_levels(board) == []
    size = [f for f in findings
            if f["rule_id"] == "BRD-SIZE-100"]
    assert size and size[0]["level"] == "red"


def test_check_dual_source_and_unknown_gray():
    cand = board_outline.candidate_from_geometry(_geom(RECT))
    board = {**BOARD, "board_outline_candidate": cand}
    assert _cand_levels(board) == []
    # 双来源不一致灰灯，不藏冲突
    other = [[0, 0], [90, 0], [90, 62], [0, 62]]
    board = {**BOARD, "board_outline_candidate": cand,
             "board_outline_geometry": _geom(other)}
    assert _cand_levels(board) == ["unknown"]
    # 几何不明灰灯
    board = {**BOARD, "board_outline_geometry":
             {"points": RECT}}
    assert _cand_levels(board) == ["unknown"]
    # 垃圾候选灰灯不崩
    board = {**BOARD, "board_outline_candidate": 42}
    assert _cand_levels(board) == ["unknown"]
