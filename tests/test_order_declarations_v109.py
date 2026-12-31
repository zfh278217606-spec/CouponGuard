"""合成订单回归。嘉立创免费范围表的数量和出货方式须同时确认。"""
import io
import json
from contextlib import redirect_stdout

import couponguard
import coupons
import mcp_server


BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "eda_native": True,
        "components": [{"package": "0402"}]}


def test_missing_declarations_for_all_jlc_pcb_coupons():
    for cid, finish in (("osp", "OSP"), ("enig", "ENIG"),
                        ("general", "OSP"), ("general", "ENIG")):
        board = dict(BASE, surface_finish=finish, prior_month_paid_cny=25,
                     prior_month_shipped=True)
        for fields in ({"quantity": 5}, {"is_panel": False}, {}):
            f = coupons.match_coupon(dict(board, **fields), cid)
            assert f["level"] == f["coupon_impact"] == "unknown", (cid, fields)
            assert ("quantity" in f["detail"]) == ("quantity" not in fields)
            assert ("is_panel" in f["detail"]) == ("is_panel" not in fields)


def test_explicit_single_and_quantity_aliases():
    for qty in ({"quantity": 5}, {"pieces": 5}, {"quantity": 5, "pieces": 5.0}):
        for single in ({"is_panel": False}, {"panel": "single"},
                       {"panelization": False}, {"panel": {"enabled": False}}):
            f = coupons.match_coupon(dict(BASE, **qty, **single), "osp")
            assert f["level"] == "green" and f["coupon_impact"] == "none"


def test_candidates_do_not_replace_missing_order_fields():
    board = dict(BASE, quantity_candidate={"quantity": 5},
                 panelization_candidate={"is_panel": False})
    for fields in ({"quantity": 5}, {"is_panel": False}, {}):
        f = coupons.match_coupon(dict(board, **fields), "osp")
        assert f["level"] == f["coupon_impact"] == "unknown"


def test_empty_or_contradictory_aliases_do_not_confirm_single():
    for fields in ({"panel": None}, {"panelization": None, "is_panel": False},
                   {"panel": False, "is_panel": None},
                   {"is_panel": False, "panelization": True},
                   {"is_panel": False, "pieces": None}):
        f = coupons.match_coupon(dict(BASE, quantity=5, **fields), "osp")
        assert f["level"] == f["coupon_impact"] == "unknown"


def test_missing_declarations_do_not_override_known_rejections():
    for fields in ({"quantity": 6}, {"pieces": 4}, {"panel": True},
                   {"is_panel": True}, {"panelization": "2x3"},
                   {"width_mm": 101}, {"impedance": True},
                   {"quantity": 6, "panel": "invalid"},
                   {"eda_native": False, "prior_month_paid_cny": 10}):
        f = coupons.match_coupon(dict(BASE, **fields), "osp")
        assert f["level"] == "red" and f["coupon_impact"] == "voucher_void", fields


def test_cli_mcp_missing_one_field_never_implies_free(tmp_path):
    path = tmp_path / "order.json"
    for fields in ({"quantity": 5}, {"is_panel": False}, {}):
        board = dict(BASE, **fields)
        path.write_text(json.dumps(board), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as buf:
            assert couponguard.main([str(path), "--coupon", "osp", "--json"]) == 3
        out = buf.getvalue()
        cli = json.loads(out[out.rindex("\n{"):])
        result = mcp_server._call_check_board({"board": board, "coupon": "osp"}, None)
        assert not result.get("isError")
        mcp = json.loads(result["content"][0]["text"])
        assert mcp["verdict"] == "unknown"
        for payload in (cli, mcp):
            f, = [f for f in payload["findings"] if f["rule_id"] == "COUPON-OSP"]
            assert f["level"] == f["coupon_impact"] == "unknown"
            assert payload["cost_breakdown"]["free_possible"] is None
