"""v0.87：下单数量候选防御（合成样本）。

候选只作旁证：显式完整来源+明确下单数量证据+多来源
一致才给整数，冲突/荒谬/不明恒 unknown 灰灯；候选
永不喂券判定，与声明 quantity 冲突黄灯、一致不另报、
无声明灰灯。下单数量属性键未逐字段定版，待 dot 样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import quantity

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
            if f["rule_id"] == "BRD-QUANTITY-CANDIDATE"]


def test_candidate_basic_and_aliases():
    cand = quantity.candidate_from_geometry(
        _src([{"order_quantity": 5}]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 5
    assert cand["source_count"] == 1
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    cand = quantity.candidate_from_geometry(_src([
        {"下单数量": "5片"}, {"pieces": "5 pcs"},
        {"片数": 5.0}]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 5
    assert cand["source_count"] == 3
    # 全角键与全角数值
    cand = quantity.candidate_from_geometry(
        _src([{"ｏｒｄｅｒ＿ｑｕａｎｔｉｔｙ": "５片"}]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 5


def test_candidate_identity_and_attr_forms():
    # 身份自认订单时通用 quantity 才算证据
    cand = quantity.candidate_from_geometry(_src([
        {"type": "order", "quantity": 10}]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 10
    # key/value 属性形态
    cand = quantity.candidate_from_geometry(_src([
        {"key": "order_quantity", "value": "3"}]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 3
    # ATTR 数组（下标 7=key、8=value）
    cand = quantity.candidate_from_geometry(_src([
        ["ATTR", "a1", "p1", 0, 0, 0, 0,
         "下单数量", "5片"]]))
    assert cand["status"] == "candidate"
    assert cand["quantity"] == 5


def test_completeness_unconfirmed_unknown():
    for data in (
            {"records": [{"order_quantity": 5}]},
            {"source_complete": False,
             "records": [{"order_quantity": 5}]},
            {"source_complete": "maybe",
             "records": [{"order_quantity": 5}]},
            _src([]),
            _src([{"order_quantity": 5}],
                 template=True),
            _src([{"order_quantity": 5}],
                 has_order_quantity=False),
            "garbage", None, 42):
        cand = quantity.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["quantity"] is None


def test_generic_quantity_not_impersonate():
    # 元件/库存通用数量不冒充下单数量
    for records in (
            [{"quantity": 100}],
            [{"name": "R1", "quantity": 100}],
            [{"type": "component", "count": 50}],
            [{"key": "quantity", "value": 5}]):
        cand = quantity.candidate_from_geometry(
            _src(records))
        assert cand["status"] == "unknown", records


def test_absurd_and_malformed_values_unknown():
    for val in (0, -5, 5.5, True, None, "约5片",
                "5-10片", "not 5", "5.0", "",
                10 ** 400, 2_000_000, float("nan"),
                float("inf"), [5], {"qty": 5}):
        cand = quantity.candidate_from_geometry(
            _src([{"order_quantity": val}]))
        assert cand["status"] == "unknown", val
        assert cand["quantity"] is None


def test_conflicting_sources_unknown():
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5}, {"pieces": 10}]))
    assert cand["status"] == "unknown"
    # 明确证据旁通用 quantity 已知异值不藏冲突
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5, "quantity": 10}]))
    assert cand["status"] == "unknown"
    # 通用同值不误报
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5, "quantity": 5}]))
    assert cand["status"] == "candidate"


def test_negated_identity_and_flags_unknown():
    for records in (
            [{"name": "NotOrderQuantity",
              "quantity": 5}],
            [{"name": "下单数量待定", "quantity": 5}],
            [{"order_quantity": 5, "disabled": True}],
            [{"order_quantity": 5,
              "has_order_quantity": False}],
            [{"order_quantity": 5, "template": True}],
            [{"type": "order", "name": "库存",
              "quantity": 5}]):
        cand = quantity.candidate_from_geometry(
            _src(records))
        assert cand["status"] == "unknown", records


def test_unit_hint_discipline():
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5, "unit": "片"}]))
    assert cand["status"] == "candidate"
    # 单位不明不猜
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5, "unit": "kg"}]))
    assert cand["status"] == "unknown"


def test_finding_levels():
    cand = quantity.candidate_from_geometry(
        _src([{"order_quantity": 5}]))
    assert quantity.candidate_finding(cand, 5) is None
    assert quantity.candidate_finding(cand, "5片") is None
    finding = quantity.candidate_finding(cand, 10)
    assert finding["level"] == "yellow"
    assert finding["coupon_impact"] == "unknown"
    assert quantity.candidate_finding(
        cand, None)["level"] == "unknown"
    assert quantity.candidate_finding(
        cand, "abc")["level"] == "unknown"
    unknown = quantity.candidate_from_geometry(
        {"records": []})
    assert quantity.candidate_finding(
        unknown, 5)["level"] == "unknown"


def test_forged_candidate_rejected():
    base = {"kind": "quantity_candidate",
            "status": "candidate", "quantity": 5,
            "source_count": 1, "candidate_only": True,
            "feeds_coupon": False,
            "layout_unverified": True,
            "unknown_reasons": []}
    assert quantity.candidate_finding(base, 5) is None
    for patch in ({"feeds_coupon": True},
                  {"candidate_only": False},
                  {"quantity": 0}, {"quantity": 5.5},
                  {"quantity": "5"}, {"quantity": True},
                  {"source_count": 0},
                  {"unknown_reasons": ["x"]},
                  {"status": "unknown"},
                  {"kind": "other"}):
        forged = dict(base, **patch)
        finding = quantity.candidate_finding(forged, 5)
        assert finding["level"] == "unknown", patch


def test_check_integration_never_feeds_coupon():
    board = dict(BOARD, quantity_geometry=_src(
        [{"order_quantity": 5}]))
    assert _cand_levels(board) == []
    board = dict(BOARD, quantity_geometry=_src(
        [{"order_quantity": 10}]))
    assert _cand_levels(board) == ["yellow"]
    # 候选 10 片不改变按声明 quantity=5 的券判定：
    # 无候选 finding 之外的红灯新增
    plain = {(f["level"], f["rule_id"])
             for f in couponguard.check(BOARD)}
    with_cand = {(f["level"], f["rule_id"])
                 for f in couponguard.check(board)}
    assert with_cand - plain == {
        ("yellow", "BRD-QUANTITY-CANDIDATE")}
    # 无声明灰灯；pieces 别名声明可比对
    board = {k: v for k, v in BOARD.items()
             if k != "quantity"}
    board["quantity_geometry"] = _src(
        [{"order_quantity": 5}])
    assert _cand_levels(board) == ["unknown"]
    board["pieces"] = 5
    assert _cand_levels(board) == []
    # 双来源不一致灰灯不藏冲突
    cand = quantity.candidate_from_geometry(
        _src([{"order_quantity": 5}]))
    board = dict(BOARD, quantity_candidate=cand,
                 quantity_geometry=_src(
                     [{"order_quantity": 10}]))
    assert _cand_levels(board) == ["unknown"]
    board = dict(BOARD, quantity_candidate=cand,
                 quantity_geometry=_src(
                     [{"order_quantity": 5}]))
    assert _cand_levels(board) == []


def test_parser_ir_side_evidence_not_in_input():
    import eprj3_parser
    ir = eprj3_parser.parse_project(
        ROOT / "tests" / "fixtures" / "synthetic-demo")
    cand = ir["quantity_candidate"]
    assert cand["status"] == "unknown"
    assert cand["quantity"] is None
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["quantity_candidate_status"] == \
        "unknown"
    board = eprj3_parser.board_to_check_input(ir)
    assert "quantity_candidate" not in board
    assert "quantity_geometry" not in board
