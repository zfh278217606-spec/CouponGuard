"""v0.85：板厚候选防御（合成样本）。

候选只作旁证：显式完整来源+明确板厚证据+多来源一致
才给数值，mm/mil 归一、层叠求和，冲突/荒谬/不明恒
unknown 灰灯；候选永不喂券判定，与声明
board_thickness_mm 冲突黄灯、一致不另报、无声明灰灯。
板厚/层叠属性键未逐字段定版，待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import board_thickness
import couponguard

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-THICKNESS-CANDIDATE"]


def test_candidate_unit_normalization():
    cand = board_thickness.candidate_from_geometry(
        _src([{"board_thickness_mm": 1.6}]))
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6
    assert cand["source_count"] == 1
    # mil 归一：63mil = 1.6002mm，与 1.6 一致
    cand = board_thickness.candidate_from_geometry(_src([
        {"board_thickness": "63mil"},
        {"板厚": "1.6毫米"},
        {"board_thickness_mil": 63}]))
    assert cand["status"] == "candidate"
    assert abs(cand["thickness_mm"] - 1.6) < 0.01
    assert cand["source_count"] == 3
    # 全角键与全角数值
    cand = board_thickness.candidate_from_geometry(
        _src([{"ｂｏａｒｄ＿ｔｈｉｃｋｎｅｓｓ＿ｍｍ":
               "１.６ｍｍ"}]))
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6


def test_candidate_stackup_sum():
    cand = board_thickness.candidate_from_geometry(_src([
        {"type": "stackup", "unit": "mm", "layers": [
            {"name": "Top", "thickness": 0.035},
            {"name": "Core", "thickness": 1.53},
            {"name": "Bottom", "thickness": 0.035}]}]))
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6
    # 任一层缺厚度整叠灰灯，不挑子集求和
    cand = board_thickness.candidate_from_geometry(_src([
        {"type": "层叠", "unit": "mm", "layers": [
            {"thickness": 0.035}, {"name": "Core"}]}]))
    assert cand["status"] == "unknown"
    assert cand["thickness_mm"] is None


def test_completeness_unconfirmed_unknown():
    for data in (
            {"records": [{"board_thickness_mm": 1.6}]},
            {"source_complete": False,
             "records": [{"board_thickness_mm": 1.6}]},
            {"source_complete": "yes",
             "records": [{"board_thickness_mm": 1.6}],
             "incomplete": True},
            _src([]),
            _src([{"board_thickness_mm": 1.6}],
                 template=True),
            "garbage", None, 42):
        cand = board_thickness.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["thickness_mm"] is None


def test_no_explicit_source_no_impersonation():
    # 单层 thickness 挂铜层记录不冒充成品板厚
    cand = board_thickness.candidate_from_geometry(_src([
        {"name": "TopLayer", "thickness": 0.035,
         "unit": "mm"}]))
    assert cand["status"] == "unknown"
    # 无单位裸数值不猜
    cand = board_thickness.candidate_from_geometry(
        _src([{"board_thickness": 1.6}]))
    assert cand["status"] == "unknown"
    # unit 字段明确才认裸数值
    cand = board_thickness.candidate_from_geometry(
        _src([{"board_thickness": 1.6, "unit": "mm"}]))
    assert cand["status"] == "candidate"


def test_absurd_and_malformed_unknown():
    for val in (0, -1.6, 100, 1e14, 1e-320, True,
                float("nan"), float("inf"), 10 ** 400,
                "约1.6mm", "1.6-2.0mm", "not 1.6mm",
                "1.6inch", "", None, [1.6]):
        cand = board_thickness.candidate_from_geometry(
            _src([{"board_thickness_mm": val}]))
        assert cand["status"] == "unknown", val
    # 单位冲突：键名 mm + unit mil / 后缀 mil
    for rec in ({"board_thickness_mm": 1.6, "unit": "mil"},
                {"board_thickness_mm": "63mil"},
                {"board_thickness": "1.6mm", "unit": "mil"}):
        cand = board_thickness.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec


def test_conflicting_sources_unknown():
    cand = board_thickness.candidate_from_geometry(_src([
        {"board_thickness_mm": 1.6},
        {"board_thickness_mm": 2.0}]))
    assert cand["status"] == "unknown"
    # 通用 thickness 已知异值藏冲突灰灯
    cand = board_thickness.candidate_from_geometry(_src([
        {"board_thickness_mm": 1.6, "thickness": 2.0,
         "unit": "mm"}]))
    assert cand["status"] == "unknown"
    # 否定式身份冒充灰灯
    for name in ("NotBoardThickness", "非板厚",
                 "BoardThicknessRemoved", "层叠已删除"):
        cand = board_thickness.candidate_from_geometry(
            _src([{"name": name, "thickness": 1.6,
                   "unit": "mm"}]))
        assert cand["status"] == "unknown", name


def test_contradictory_flags_unknown():
    for rec in ({"board_thickness_mm": 1.6,
                 "disabled": True},
                {"board_thickness_mm": 1.6,
                 "is_board_thickness": False},
                {"board_thickness_mm": 1.6,
                 "template": True},
                {"name": "TopSilk 板厚", "thickness": 1.6,
                 "unit": "mm"}):
        cand = board_thickness.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec
    # 非矛盾方向不误伤
    cand = board_thickness.candidate_from_geometry(_src([
        {"board_thickness_mm": 1.6, "disabled": False,
         "visible": True}]))
    assert cand["status"] == "candidate"


def test_attr_record():
    cand = board_thickness.candidate_from_geometry(_src([
        ["ATTR", "id1", "p", "x", "y", "z", "w",
         "board_thickness_mm", 1.6]]))
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6
    cand = board_thickness.candidate_from_geometry(_src([
        ["ATTR", "id1", "p", "x", "y", "z", "w",
         "color", "black"]]))
    assert cand["status"] == "unknown"


def test_finding_levels():
    cand = board_thickness.candidate_from_geometry(
        _src([{"board_thickness_mm": 2.0}]))
    finding = board_thickness.candidate_finding(cand, 1.6)
    assert finding["level"] == "yellow"
    assert finding["coupon_impact"] == "unknown"
    # 62mil 标称差在容差内不另报
    cand62 = board_thickness.candidate_from_geometry(
        _src([{"board_thickness": "62mil"}]))
    assert board_thickness.candidate_finding(
        cand62, 1.6) is None
    assert board_thickness.candidate_finding(
        cand, None)["level"] == "unknown"
    assert board_thickness.candidate_finding(
        cand, "garbage")["level"] == "unknown"
    assert board_thickness.candidate_finding(
        cand, -1)["level"] == "unknown"


def test_forged_candidate_unknown():
    base = {"kind": "board_thickness_candidate",
            "status": "candidate", "thickness_mm": 1.6,
            "source_count": 1, "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}
    assert board_thickness.candidate_finding(
        dict(base), 1.6) is None
    for patch in ({"feeds_coupon": True},
                  {"candidate_only": False},
                  {"thickness_mm": "1.6"},
                  {"thickness_mm": 100},
                  {"thickness_mm": True},
                  {"source_count": 0},
                  {"unknown_reasons": ["x"]},
                  {"status": "unknown"}):
        forged = dict(base, **patch)
        finding = board_thickness.candidate_finding(
            forged, 1.6)
        assert finding["level"] == "unknown", patch


def test_check_integration_never_feeds_coupon():
    board = dict(BOARD)
    board["board_thickness_geometry"] = _src(
        [{"board_thickness_mm": 2.0}])
    assert _cand_levels(board) == ["yellow"]
    board = dict(BOARD)
    board["board_thickness_geometry"] = _src(
        [{"board_thickness_mm": 1.6}])
    assert _cand_levels(board) == []
    # 双来源不一致灰灯
    board = dict(BOARD)
    board["board_thickness_geometry"] = _src(
        [{"board_thickness_mm": 1.6}])
    board["board_thickness_candidate"] = \
        board_thickness.candidate_from_geometry(
            _src([{"board_thickness_mm": 2.0}]))
    assert _cand_levels(board) == ["unknown"]
    # 垃圾输入灰灯不崩
    board = dict(BOARD)
    board["board_thickness_geometry"] = "garbage"
    assert _cand_levels(board) == ["unknown"]


def test_parser_ir_candidate_not_in_input():
    import eprj3_parser
    fixture = ROOT / "tests" / "fixtures" / "synthetic-demo"
    ir = eprj3_parser.parse_project(str(fixture))
    cand = ir["board_thickness_candidate"]
    assert cand["status"] == "unknown"
    assert cand["feeds_coupon"] is False
    assert ir["stats"][
        "board_thickness_candidate_status"] == "unknown"
    check_input = eprj3_parser.board_to_check_input(ir)
    assert "board_thickness_candidate" not in check_input
    assert "board_thickness_geometry" not in check_input
