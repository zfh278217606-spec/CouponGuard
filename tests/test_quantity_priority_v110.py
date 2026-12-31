"""dot 14:46 的数量反例。全部使用合成订单，不访问下单系统。"""
import io
import json
from contextlib import redirect_stdout

import couponguard
import coupons
import mcp_server


BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "surface_finish": "OSP", "solder_mask": "green",
        "board_thickness_mm": 1.6, "is_panel": False, "eda_native": True,
        "prior_month_paid_cny": 25, "prior_month_shipped": True,
        "components": [{"package": "0402"}]}


def _rejected(board, cid):
    f = coupons.match_coupon(board, cid)
    assert (f["level"], f["coupon_impact"]) == ("red", "voucher_void"), f
    assert f["rule_id"] == "COUPON-" + cid.upper()
    return f["detail"]


def test_quantity_alone_can_rule_out_all_three_coupons():
    for cid in ("osp", "enig", "general"):
        for fields in ({"quantity": 6}, {"pieces": 4},
                       {"quantity": 21, "pieces": 21.0}):
            detail = _rejected(fields, cid)
            assert "5 片" in detail and "超样板限量" not in detail


def test_other_unknowns_cannot_hide_wrong_quantity():
    for cid, finish in (("osp", "OSP"), ("enig", "ENIG"),
                        ("general", "OSP"), ("general", "ENIG")):
        board = dict(BASE, surface_finish=finish, quantity=6)
        for field in ("layers", "surface_finish"):
            _rejected({k: v for k, v in board.items() if k != field}, cid)
        for fields in ({"impedance": "?"}, {"via_in_pad": "?"},
                       {"via_in_pad": True, "layers": None},
                       {"width_mm": "?"}, {"height_mm": 0}, {"layers": 2.5},
                       {"prior_month_paid_cny": -1}, {"is_panel": None}):
            assert "6 片" in _rejected(dict(board, **fields), cid)


def test_sample_limit_detail_needs_known_layers():
    for layers, qty in ((2, 21), (4, 11), (6, 11)):
        board = dict(BASE, layers=layers, pieces=qty, impedance="?")
        detail = _rejected(board, "osp")
        assert "超样板限量" in detail and "待核对" in detail and "Q5" in detail
    for layers in (None, "?", 2.5):
        assert "超样板限量" not in _rejected({"layers": layers, "pieces": 21}, "osp")


def test_invalid_or_disputed_quantity_does_not_imply_rejection():
    for fields in ({"quantity": 6, "pieces": 5}, {"quantity": 6, "pieces": None},
                   {"quantity": 6, "pieces": 7}, {"pieces": "6"},
                   {"quantity": True}, {"quantity": 0}, {"quantity": -1},
                   {"quantity": 5.5}, {"pieces": float("inf")},
                   {"quantity_candidate": {"quantity": 6}}):
        for cid in ("osp", "general"):
            f = coupons.match_coupon(dict(BASE, **fields), cid)
            assert f["level"] == f["coupon_impact"] == "unknown", (fields, f)
    assert coupons.match_coupon({"quantity": 5}, "osp")["level"] == "unknown"
    assert coupons.match_coupon(dict(BASE, quantity=5), "osp")["level"] == "green"


def test_quantity_gate_is_specific_to_jlc_pcb_coupons():
    for cid in ("lcsc", "smt"):
        before = coupons.match_coupon({}, cid)
        assert coupons.match_coupon({"quantity": 3}, cid) == before, cid
    board = {"layers": 4, "quantity": 3, "order_amount_cny": 400,
             "enterprise": True, "coupons_used_this_month": 0, "material": "FR4",
             "board_category": "normal", "panelization": False, "expiry_date": "2099-12-31"}
    assert coupons.match_coupon(board, "jiepei400")["level"] == "green"


def test_cli_mcp_show_voucher_void_with_missing_layers(tmp_path):
    board = dict(BASE, quantity=6)
    del board["layers"]
    path = tmp_path / "six.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    with redirect_stdout(io.StringIO()) as buf:
        assert couponguard.main([str(path), "--coupon", "osp", "--json"]) == 1
    out = buf.getvalue()
    cli = json.loads(out[out.rindex("\n{"):])
    result = mcp_server._call_check_board({"board": board, "coupon": "osp"}, None)
    assert not result.get("isError")
    mcp = json.loads(result["content"][0]["text"])
    assert mcp["verdict"] == "red"
    for report in (cli, mcp):
        f, = [f for f in report["findings"] if f["rule_id"] == "COUPON-OSP"]
        assert (f["level"], f["coupon_impact"]) == ("red", "voucher_void")
        assert report["cost_breakdown"]["free_possible"] is False
