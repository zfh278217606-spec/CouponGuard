"""v0.75：盘中孔几何候选防御（合成样本）。

候选只作旁证：显式完整几何+单位明确才计算，完整性/
单位不明恒 unknown 灰灯；候选永不喂券判定，与声明
via_in_pad 冲突黄灯、一致不另报、无声明灰灯。
字段布局未逐字段定版，待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import via_in_pad

PAD = {"name": "U1.1", "x": 10.0, "y": 10.0, "pad_diameter": 0.6}
VIA_IN = {"name": "V1", "x": 10.05, "y": 10.0, "hole_diameter": 0.2}
VIA_OUT = {"name": "V1", "x": 50.0, "y": 50.0, "hole_diameter": 0.2}
BOARD = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
         "solder_mask": "black", "surface_finish": "OSP",
         "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _geom(pads, vias, **kw):
    data = {"pads": pads, "vias": vias,
            "geometry_complete": True, "coordinate_unit": "mm"}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "PCB-VIA-IN-PAD-CANDIDATE"]


def test_candidate_full_in_pad_mm():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_IN]))
    assert cand["status"] == "candidate"
    assert cand["via_in_pad"] is True
    assert cand["full_count"] == 1 and cand["partial_count"] == 0
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert cand["layout_unverified"] is True


def test_candidate_none_and_partial():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_OUT]))
    assert cand["via_in_pad"] is False and cand["full_count"] == 0
    partial = via_in_pad.candidate_from_geometry(_geom(
        [PAD], [{"x": 10.35, "y": 10.0, "hole_diameter": 0.2}]))
    assert partial["via_in_pad"] is False
    assert partial["partial_count"] == 1
    empty = via_in_pad.candidate_from_geometry(_geom([], []))
    assert empty["status"] == "candidate"
    assert empty["via_in_pad"] is False


def test_incomplete_or_unit_unknown_always_unknown():
    for data in (
            {"pads": [PAD], "vias": [VIA_IN],
             "coordinate_unit": "mm"},                      # 未声明完整
            _geom([PAD], [VIA_IN], geometry_complete=False),
            _geom([PAD], [VIA_IN], geometry_complete="true"),
            {"pads": [PAD], "vias": [VIA_IN],
             "geometry_complete": True},                    # 单位缺失
            _geom([PAD], [VIA_IN], coordinate_unit="inch"),
            _geom(None, [VIA_IN]),
            _geom([PAD], None),
            "not-a-dict"):
        cand = via_in_pad.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["via_in_pad"] is None
        assert cand["full_count"] is None  # 不给残缺计数
        finding = via_in_pad.candidate_finding(cand, False)
        assert finding["level"] == "unknown"
        assert finding["coupon_impact"] == "unknown"


def test_mil_and_fullwidth_unit():
    # 400mil=10.16mm，焊盘径 24mil、孔径 8mil，同心落入
    cand = via_in_pad.candidate_from_geometry({
        "pads": [{"x": 400, "y": 400, "pad_diameter": 24}],
        "vias": [{"x": 400, "y": 400, "hole_diameter": 8}],
        "geometry_complete": True, "coordinate_unit": "ＭＩＬ"})
    assert cand["status"] == "candidate"
    assert cand["via_in_pad"] is True
    assert cand["coordinate_unit"] == "mil"
    cand2 = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_IN], coordinate_unit="㎜"))
    assert cand2["status"] == "candidate"


def test_malformed_entries_unknown_not_subset():
    bad_pads = [
        [{"x": 10, "y": 10}],                              # 缺半径
        [{"x": "10", "y": 10, "pad_diameter": 0.6}],       # 字符串坐标
        [{"x": True, "y": 10, "pad_diameter": 0.6}],       # bool
        [{"x": 10, "y": 10, "pad_diameter": -0.6}],        # 负径
        [{"x": 10, "y": 10, "pad_diameter": 0.6,
          "pad_radius": 0.5}],                             # 径/半径冲突
        [{"x": 10, "x_mm": 11, "y": 10,
          "pad_diameter": 0.6}],                           # 别名冲突
        [{"x": 1e9, "y": 10, "pad_diameter": 0.6}],        # 荒谬坐标
        [dict(PAD), dict(PAD, name="u1.1")],               # 标识重复
        [dict(PAD), dict(PAD, name="Ｕ１.１")],             # 全角重复
        ["garbage"],
    ]
    for pads in bad_pads:
        cand = via_in_pad.candidate_from_geometry(
            _geom(pads, [VIA_IN]))
        assert cand["status"] == "unknown", pads
    # 一好一坏也不挑子集给数
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD, {"x": 1, "y": 1}], [VIA_IN]))
    assert cand["status"] == "unknown"
    assert cand["full_count"] is None


def test_layer_mismatch_and_malformed_layer():
    cand = via_in_pad.candidate_from_geometry(_geom(
        [dict(PAD, layer_code=1)],
        [dict(VIA_IN, layer_code=2)]))
    assert cand["via_in_pad"] is False  # 异层不配对
    cand = via_in_pad.candidate_from_geometry(_geom(
        [dict(PAD, layer_code="1")], [VIA_IN]))
    assert cand["status"] == "unknown"  # 层形态畸形不猜


def test_conflict_yellow_consistent_silent_undeclared_grey():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_IN]))
    conflict = via_in_pad.candidate_finding(cand, False)
    assert conflict["level"] == "yellow"
    assert conflict["coupon_impact"] == "unknown"  # 不喂券
    assert via_in_pad.candidate_finding(cand, True) is None
    assert via_in_pad.candidate_finding(cand, None)["level"] \
        == "unknown"
    assert via_in_pad.candidate_finding(cand, "yes")["level"] \
        == "unknown"
    cand_out = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_OUT]))
    assert via_in_pad.candidate_finding(cand_out, True)["level"] \
        == "yellow"
    assert via_in_pad.candidate_finding(cand_out, False) is None


def test_forged_candidate_rejected_grey():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_IN]))
    forgeries = [
        dict(cand, feeds_coupon=True),
        dict(cand, candidate_only=False),
        dict(cand, layout_unverified=False),
        dict(cand, geometry_complete=False),
        dict(cand, full_count=0),              # 与 via 不自洽
        dict(cand, pairs=[]),                  # 计数/对子不自洽
        dict(cand, unknown_reasons=["x"]),
        dict(cand, coordinate_unit="inch"),
        dict(cand, via_in_pad="true"),
        {"status": "candidate"},
        None, "candidate", 42,
    ]
    for forged in forgeries:
        finding = via_in_pad.candidate_finding(forged, False)
        assert finding["level"] == "unknown", forged


def test_check_candidate_never_feeds_coupon():
    # 候选检出 + 声明无盘中孔：只有黄灯冲突，无红灯废券
    board = dict(BOARD, via_in_pad=False,
                 via_in_pad_geometry=_geom([PAD], [VIA_IN]))
    findings = couponguard.check(board)
    assert _cand_levels(board) == ["yellow"]
    assert not any(f["level"] == "red" for f in findings)
    assert not any(f["coupon_impact"] == "voucher_void"
                   for f in findings)
    # 无声明：灰灯，不放行也不定罪
    board2 = dict(BOARD,
                  via_in_pad_geometry=_geom([PAD], [VIA_IN]))
    assert _cand_levels(board2) == ["unknown"]
    # 一致：不另报；声明红灯仍由声明本身产生
    board3 = dict(BOARD, via_in_pad=True,
                  via_in_pad_geometry=_geom([PAD], [VIA_IN]))
    assert _cand_levels(board3) == []
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD"
               and f["level"] == "red"
               for f in couponguard.check(board3))
    # 完整性不明：灰灯恒定
    board4 = dict(BOARD, via_in_pad=False,
                  via_in_pad_geometry={"pads": [PAD],
                                       "vias": [VIA_IN]})
    assert _cand_levels(board4) == ["unknown"]


def test_check_precomputed_candidate_and_garbage():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA_OUT]))
    board = dict(BOARD, via_in_pad=True,
                 via_in_pad_candidate=cand)
    assert _cand_levels(board) == ["yellow"]
    board_bad = dict(BOARD, via_in_pad=False,
                     via_in_pad_candidate={"status": "candidate",
                                           "via_in_pad": True})
    assert _cand_levels(board_bad) == ["unknown"]
    board_geo_bad = dict(BOARD, via_in_pad=False,
                         via_in_pad_geometry="garbage")
    assert _cand_levels(board_geo_bad) == ["unknown"]


def test_parser_ir_candidate_not_in_board_input(tmp_path):
    # 合成 .epru 工程：候选只挂 IR 旁证（恒不喂券），
    # 不进 board_to_check_input 判定输入
    import json
    import eprj3_parser
    proj = tmp_path / "proj"
    proj.mkdir()
    lines = [
        {"type": "DOCHEAD", "docType": "PCB"},
        {"type": "CANVAS"},
    ]
    doc = proj / "board.epru"
    doc.write_text("\n".join(json.dumps(x) for x in lines),
                   encoding="utf-8")
    ir = eprj3_parser.parse_project(proj)
    cand = ir["via_in_pad_candidate"]
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["via_in_pad_candidate_status"] \
        == cand["status"]
    board = eprj3_parser.board_to_check_input(ir)
    assert "via_in_pad_candidate" not in board
    assert "via_in_pad_geometry" not in board
