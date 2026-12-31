"""v0.76：对抗硬化第六轮（合成样本）。

专打 v0.75 via_in_pad 候选、组合检查组+券、性能
大输入，只修真实复现：极小/荒谬几何与超大整数
崩溃、畸形尺寸别名被吞、单位/层冲突静默、伪造
候选计数超总对数、双来源冲突被藏、密集几何
O(n²) 卡死、MCP 畸形 checks/coupon/mode 崩溃。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import mcp_server
import via_in_pad

PAD = {"name": "U1.1", "x": 10.0, "y": 10.0, "pad_diameter": 0.6}
VIA = {"name": "V1", "x": 10.0, "y": 10.0, "hole_diameter": 0.2}
BOARD = {"name": "t", "width_mm": 50, "height_mm": 50, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "via_in_pad": False,
         "components": [{"name": "R1", "package": "0402"}]}


def _geom(pads, vias, **kw):
    data = {"pads": pads, "vias": vias,
            "geometry_complete": True, "coordinate_unit": "mm"}
    data.update(kw)
    return data


def test_tiny_and_absurd_geometry_no_crash_grey():
    # 1e-320mm 孔径曾让网格除法溢出 OverflowError
    cand = via_in_pad.candidate_from_geometry(_geom(
        [dict(PAD, pad_diameter=1e-320)],
        [dict(VIA, hole_diameter=1e-320)]))
    assert cand["status"] == "unknown"
    out = via_in_pad.check_via_in_pad({
        "pads": [{"x_mm": 10, "y_mm": 10,
                  "pad_diameter_mm": 1e-320}],
        "vias": [{"x_mm": 10, "y_mm": 10,
                  "hole_diameter_mm": 1e-320}],
        "geometry_complete": True})
    assert [f["level"] for f in out] == ["unknown"]
    # 1e308mm 焊盘曾判红、超大整数坐标曾崩溃
    out = via_in_pad.check_via_in_pad({
        "pads": [{"x_mm": 10**5000, "y_mm": 10,
                  "pad_diameter_mm": 1e308}],
        "vias": [{"x_mm": 10, "y_mm": 10,
                  "hole_diameter_mm": 0.2}],
        "geometry_complete": True})
    assert [f["level"] for f in out] == ["unknown"]


def test_huge_and_nan_labels_unknown_not_crash():
    for label in (10**5000, float("nan"), float("inf"), "x" * 500):
        cand = via_in_pad.candidate_from_geometry(
            _geom([dict(PAD, name=label)], [VIA]))
        assert cand["status"] == "unknown", label
    # 显式判定路径超大整数标签不崩
    out = via_in_pad.check_via_in_pad({
        "pads": [{"name": 10**5000, "x_mm": 10, "y_mm": 10,
                  "pad_diameter_mm": 0.6}],
        "vias": [{"x_mm": 10, "y_mm": 10,
                  "hole_diameter_mm": 0.2}],
        "layers": 2,
        "geometry_complete": True})
    assert any(f["level"] == "red" for f in out)


def test_malformed_size_alias_not_swallowed():
    # 半径合法但直径垃圾曾把畸形直径当缺失照常给候选
    for pad in ({"name": "P", "x": 10, "y": 10,
                 "radius": 0.3, "diameter": "garbage"},
                {"name": "P", "x": 10, "y": 10,
                 "radius": "garbage", "diameter": 0.6}):
        cand = via_in_pad.candidate_from_geometry(
            _geom([pad], [VIA]))
        assert cand["status"] == "unknown", pad
    cand = via_in_pad.candidate_from_geometry(_geom(
        [PAD], [{"name": "V", "x": 10, "y": 10,
                 "hole_radius": 0.1, "hole_diameter": "x"}]))
    assert cand["status"] == "unknown"


def test_unit_alias_conflict_unknown():
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA], unit="mil"))
    assert cand["status"] == "unknown"
    assert "coordinate_unit_conflict" in cand["unknown_reasons"]
    # 同义单位并存不误报
    cand = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA], unit="毫米"))
    assert cand["status"] == "candidate"


def test_layer_code_name_conflict_unknown():
    cand = via_in_pad.candidate_from_geometry(_geom(
        [dict(PAD, layer_code=1, layer="bottom")],
        [dict(VIA, layer_code=2)]))
    assert cand["status"] == "unknown"
    # 一致写法不误报；全角 MultiLayer 贯穿配对
    cand = via_in_pad.candidate_from_geometry(_geom(
        [dict(PAD, layer_code=1, layer="TopLayer")],
        [dict(VIA, layer="ＭｕｌｔｉＬａｙｅｒ")]))
    assert cand["status"] == "candidate"
    assert cand["via_in_pad"] is True


def test_forged_candidate_counts_bounded_by_pairs():
    cand = via_in_pad.candidate_from_geometry(_geom([PAD], [VIA]))
    for forged in (
            dict(cand, full_count=100,
                 pairs=[{"via": f"V{i}", "pad": "U1.1",
                         "center_distance_mm": 0}
                        for i in range(20)]),
            dict(cand, via_in_pad=False, full_count=0,
                 partial_count=999999, pairs=[]),
            dict(cand, pad_count=0, via_count=0,
                 via_in_pad=False, full_count=0,
                 partial_count=5, pairs=[]),
            dict(cand, full_count=10**5000),
            dict(cand, pairs=[{"via": "V1", "pad": "U1.1",
                               "center_distance_mm": 9999}])):
        finding = via_in_pad.candidate_finding(forged, True)
        assert finding["level"] == "unknown", forged
    # 声明值超大整数不崩
    finding = via_in_pad.candidate_finding(cand, 10**5000)
    assert finding["level"] == "unknown"


def test_dual_source_conflict_not_hidden():
    cand_out = via_in_pad.candidate_from_geometry(
        _geom([PAD], [dict(VIA, x=50, y=50)]))
    board = dict(BOARD, via_in_pad_candidate=cand_out,
                 via_in_pad_geometry=_geom([PAD], [VIA]))
    levels = [f["level"] for f in couponguard.check(board)
              if f["rule_id"] == "PCB-VIA-IN-PAD-CANDIDATE"]
    assert levels == ["unknown"]  # 曾静默 [] 藏掉冲突
    # 双来源一致不另报
    cand_in = via_in_pad.candidate_from_geometry(
        _geom([PAD], [VIA]))
    board = dict(BOARD, via_in_pad=True,
                 via_in_pad_candidate=cand_in,
                 via_in_pad_geometry=_geom([PAD], [VIA]))
    levels = [f["level"] for f in couponguard.check(board)
              if f["rule_id"] == "PCB-VIA-IN-PAD-CANDIDATE"]
    assert levels == []


def test_fullwidth_declared_bool_recognized():
    board = dict(BOARD, via_in_pad="ｔｒｕｅ")
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD"
               and f["level"] == "red"
               for f in couponguard.check(board))


def test_clustered_identical_geometry_grouped_count():
    # 5000×5000 同点曾两两枚举 31s；分组乘计数精确且快
    n = 5000
    pads = [{"name": f"P{i}", "x": 10, "y": 10,
             "pad_diameter": 0.6} for i in range(n)]
    vias = [{"name": f"V{i}", "x": 10, "y": 10,
             "hole_diameter": 0.2} for i in range(n)]
    start = time.perf_counter()
    cand = via_in_pad.candidate_from_geometry(_geom(pads, vias))
    elapsed = time.perf_counter() - start
    assert cand["status"] == "candidate"
    assert cand["full_count"] == n * n
    assert elapsed < 5, f"同点分组计数耗时 {elapsed:.2f}s"


def test_dense_distinct_geometry_budget_degrades_grey():
    # 异坐标密集几何超配对预算：候选降灰不给残缺计数，
    # 显式判定报灰不假绿（已检出计数为下限）
    n = 2000
    pads = [{"name": f"P{i}", "x": i * 0.001, "y": 10,
             "pad_diameter": 0.6} for i in range(n)]
    vias = [{"name": f"V{i}", "x": i * 0.001, "y": 10,
             "hole_diameter": 0.2} for i in range(n)]
    start = time.perf_counter()
    cand = via_in_pad.candidate_from_geometry(_geom(pads, vias))
    elapsed = time.perf_counter() - start
    assert cand["status"] == "unknown"
    assert "geometry_pair_budget_exceeded" \
        in cand["unknown_reasons"]
    assert cand["full_count"] is None
    assert elapsed < 10, f"密集几何耗时 {elapsed:.2f}s"


def test_mcp_malformed_combo_args_is_error_not_crash():
    for args in ({"board": BOARD, "checks": [["erc"]]},
                 {"board": BOARD, "checks": [{"x": 1}]},
                 {"board": BOARD, "checks": [10**5000]},
                 {"board": BOARD, "coupon": 10**5000},
                 {"board": BOARD, "coupon": {"x": 1}},
                 {"board": BOARD, "mode": 10**5000},
                 {"board": BOARD, "coupon": "osp",
                  "checks": ["erc", ["pour"]]}):
        result = mcp_server._call_check_board(args, None)
        assert result["isError"] is True, args
    # 合法组合仍可用：券+检查组+全角组名
    result = mcp_server._call_check_board(
        {"board": BOARD, "coupon": "osp",
         "checks": ["ｅｒｃ", "pour", "erc"]}, None)
    assert result["isError"] is False


def test_combo_huge_values_no_crash():
    board = dict(BOARD, components=[
        {"name": "U1", "package": "BGA",
         "bga_pitch_mm": 10**5000}])
    findings = couponguard.check(board, mode=10**5000)
    assert any(f["level"] == "unknown" for f in findings)
    # 券种过滤直接 API 传超大整数不崩、不滤红线
    kept = couponguard.filter_for_coupon(
        [{"rule_id": "SMT-X", "level": "red"}], 10**5000)
    assert len(kept) == 1
