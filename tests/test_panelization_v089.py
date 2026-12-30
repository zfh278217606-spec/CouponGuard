"""v0.89：拼板候选防御（合成样本）。

候选只作旁证：显式完整来源+明确拼板证据+多来源
一致才给状态，冲突/荒谬/不明恒 unknown 灰灯；候选
永不喂券判定，与声明 panelization 冲突黄灯、一致
不另报、无声明灰灯。拼板属性键未逐字段定版，待
dot 样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import panelization

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "quantity": 5,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-PANEL-CANDIDATE"]


def test_candidate_basic_and_aliases():
    cand = panelization.candidate_from_geometry(_src([
        {"panelization": {"rows": 2, "cols": 3,
                          "designs": 1}}]))
    assert cand["status"] == "candidate"
    assert cand["is_panel"] is True
    assert (cand["rows"], cand["cols"],
            cand["designs"]) == (2, 3, 1)
    assert cand["source_count"] == 1
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    cand = panelization.candidate_from_geometry(_src([
        {"拼板": "2x3"}, {"款数": "3款"},
        {"panel_rows": "2行"}]))
    assert cand["status"] == "candidate"
    assert (cand["rows"], cand["cols"],
            cand["designs"]) == (2, 3, 3)
    assert cand["source_count"] == 3
    # 全角键与全角网格串
    cand = panelization.candidate_from_geometry(_src([
        {"ｐａｎｅｌｉｚａｔｉｏｎ": "２×３"}]))
    assert cand["status"] == "candidate"
    assert (cand["rows"], cand["cols"]) == (2, 3)
    # 单板显式证据
    for val in (False, "单板", "none",
                {"enabled": False}, {"rows": 1, "cols": 1}):
        cand = panelization.candidate_from_geometry(
            _src([{"panelization": val}]))
        assert cand["status"] == "candidate", val
        assert cand["is_panel"] is False, val


def test_candidate_identity_and_attr_forms():
    # 身份自认拼板/订单时通用 rows/cols 才算证据
    cand = panelization.candidate_from_geometry(_src([
        {"type": "panelization", "rows": 2, "cols": 2}]))
    assert cand["status"] == "candidate"
    assert cand["is_panel"] is True
    cand = panelization.candidate_from_geometry(_src([
        {"name": "订单", "rows": 1, "cols": 4,
         "designs": 2}]))
    assert cand["status"] == "candidate"
    assert cand["designs"] == 2
    # key/value 属性形态
    cand = panelization.candidate_from_geometry(_src([
        {"key": "panelization", "value": "2行3列"}]))
    assert cand["status"] == "candidate"
    assert (cand["rows"], cand["cols"]) == (2, 3)
    cand = panelization.candidate_from_geometry(_src([
        {"key": "款数", "value": "4款"}]))
    assert cand["status"] == "candidate"
    assert cand["designs"] == 4
    # ATTR 数组（下标 7=key、8=value）
    cand = panelization.candidate_from_geometry(_src([
        ["ATTR", "a1", "p1", 0, 0, 0, 0,
         "是否拼板", "是"]]))
    assert cand["status"] == "candidate"
    assert cand["is_panel"] is True
    # 分板方式作拼板旁证
    cand = panelization.candidate_from_geometry(_src([
        {"type": "拼板", "separation": "邮票孔"}]))
    assert cand["status"] == "candidate"
    assert cand["is_panel"] is True


def test_completeness_unconfirmed_unknown():
    for data in (
            {"records": [{"panelization": True}]},
            {"source_complete": False,
             "records": [{"panelization": True}]},
            {"source_complete": "maybe",
             "records": [{"panelization": True}]},
            {"source_complete": True, "records": []},
            {"source_complete": True},
            "garbage", None, 42):
        cand = panelization.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["is_panel"] is None


def test_no_explicit_source_no_impersonation():
    # 通用 rows/cols/designs 无身份不冒充拼板
    cand = panelization.candidate_from_geometry(_src([
        {"rows": 2, "cols": 3, "designs": 2}]))
    assert cand["status"] == "unknown"
    assert "panelization_source_missing" \
        in cand["unknown_reasons"]
    # 元件/库存记录不冒充
    cand = panelization.candidate_from_geometry(_src([
        {"name": "元件清单", "rows": 2, "cols": 3}]))
    assert cand["status"] == "unknown"


def test_partial_state_unconfirmed_unknown():
    # 单维 1/款数 1 推不出是否拼板，恒灰不冒充单板
    for rec in ({"panel_rows": 1}, {"panel_cols": 1},
                {"款数": 1},
                {"panelization": {"rows": 1}}):
        cand = panelization.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec
        assert "panelization_state_unconfirmed" \
            in cand["unknown_reasons"]


def test_absurd_and_unknown_values_unknown():
    for val in (0, -1, 2.5, "约2行", "2-3行", "待定",
                10 ** 30, True, None, "", "拼板中"):
        cand = panelization.candidate_from_geometry(
            _src([{"panel_rows": val}]))
        assert cand["status"] == "unknown", val
    for val in ("maybe", {}, {"rows": 0},
                {"rows": 100000}, {"enabled": "maybe"},
                {"separation": "激光切割"}):
        cand = panelization.candidate_from_geometry(
            _src([{"panelization": val}]))
        assert cand["status"] == "unknown", val


def test_conflicts_unknown():
    cases = [
        [{"panelization": False}, {"panel_rows": 2}],
        [{"panelization": "2x3"}, {"panel_cols": 4}],
        [{"panelization": True},
         {"panelization": {"rows": 1, "cols": 1}}],
        [{"panelization": {"enabled": False, "rows": 3}}],
        [{"款数": 2}, {"款数": 3}],
        # 通用行列已知异值不藏冲突
        [{"panel_rows": 2, "rows": 5, "cols": 3}],
        # 否定式身份并存不静默忽略
        [{"panelization": True},
         {"name": "NotPanelization", "rows": 2}],
        [{"name": "拼板已删除", "panelization": True}],
        [{"name": "面板", "panelization": True}],
    ]
    for records in cases:
        cand = panelization.candidate_from_geometry(
            _src(records))
        assert cand["status"] == "unknown", records


def test_contradictory_flags_unknown():
    for rec in ({"panelization": True, "disabled": True},
                {"panelization": True, "hidden": True},
                {"panelization": True, "template": True},
                {"panelization": True, "visible": False},
                {"panelization": True,
                 "panel_unknown": True}):
        cand = panelization.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": True}], template=True))
    assert cand["status"] == "unknown"


def test_candidate_finding_levels():
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": "2x3"}]))
    # 一致不另报（声明形态多样）
    for declared in ({"rows": 2, "cols": 3}, True,
                     "2x3", {"enabled": True, "rows": 2}):
        assert panelization.candidate_finding(
            cand, declared) is None, declared
    # 冲突黄灯
    for declared in (False, "单板", {"rows": 3, "cols": 3},
                     {"enabled": False}):
        finding = panelization.candidate_finding(
            cand, declared)
        assert finding["level"] == "yellow", declared
        assert finding["coupon_impact"] == "unknown"
    # 无声明/声明畸形灰灯
    for declared in (None, "", "maybe", {"rows": 0}):
        finding = panelization.candidate_finding(
            cand, declared)
        assert finding["level"] == "unknown", declared
    # unknown 候选灰灯
    finding = panelization.candidate_finding(
        panelization.candidate_from_geometry({}), False)
    assert finding["level"] == "unknown"


def test_forged_candidate_unknown():
    base = panelization.candidate_from_geometry(
        _src([{"panelization": "2x3"}]))
    for mutate in (
            {"feeds_coupon": True},
            {"candidate_only": False},
            {"layout_unverified": False},
            {"is_panel": False},
            {"rows": 0}, {"rows": "2"}, {"cols": 10 ** 9},
            {"source_count": 0}, {"source_count": "1"},
            {"unknown_reasons": ["x"]},
            {"status": "unknown"}, {"kind": "other"}):
        forged = dict(base, **mutate)
        finding = panelization.candidate_finding(
            forged, False)
        assert finding["level"] == "unknown", mutate


def test_check_integration_never_feeds_coupon():
    geo = _src([{"panelization": "2x3"}])
    # 候选拼板 + 声明单板：只黄灯提示，不产生红灯
    board = dict(BOARD, panelization=False,
                 panelization_geometry=geo)
    assert _cand_levels(board) == ["yellow"]
    # 候选单板 + 声明拼板：声明结论不被候选洗白，
    # 候选本身只黄灯
    board = dict(BOARD, panelization={"rows": 2,
                                       "cols": 3},
                 panelization_geometry=_src(
                     [{"panelization": False}]))
    assert _cand_levels(board) == ["yellow"]
    # 一致不另报
    board = dict(BOARD, panelization={"rows": 2,
                                       "cols": 3},
                 panelization_geometry=geo)
    assert _cand_levels(board) == []
    # 无声明灰灯
    board = dict(BOARD, panelization_geometry=geo)
    assert _cand_levels(board) == ["unknown"]
    # 多处声明冲突不藏：panelization 单板 + is_panel
    # 拼板并存，候选比对灰灯
    board = dict(BOARD, panelization=False, is_panel=True,
                 panelization_geometry=geo)
    assert _cand_levels(board) == ["unknown"]
    # 双来源不一致灰灯
    cand = panelization.candidate_from_geometry(geo)
    board = dict(BOARD, panelization=False,
                 panelization_candidate=cand,
                 panelization_geometry=_src(
                     [{"panelization": False}]))
    assert _cand_levels(board) == ["unknown"]
    # 垃圾候选灰灯不崩
    board = dict(BOARD, panelization=False,
                 panelization_candidate="garbage")
    assert _cand_levels(board) == ["unknown"]


def test_parser_ir_candidate_not_in_check_input():
    import eprj3_parser
    ir = eprj3_parser.parse_project(
        ROOT / "tests" / "fixtures" / "synthetic-demo")
    cand = ir["panelization_candidate"]
    assert cand["status"] == "unknown"
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["panelization_candidate_status"] \
        == "unknown"
    board = eprj3_parser.board_to_check_input(ir)
    assert "panelization_candidate" not in board
    assert "panelization_geometry" not in board
