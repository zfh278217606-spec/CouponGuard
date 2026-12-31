"""CG022 回归。合成订单只验证到期日合并、灯色和费用状态。"""
import datetime
import io
import itertools
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import couponguard  # noqa: E402
import coupons  # noqa: E402
import mcp_server  # noqa: E402

PAST = "2000-01-01"
FUTURE = "2099-12-31"
TODAY = datetime.date(2026, 12, 31)
BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
         "eda_native": True, "components": [{"package": "0402"}]}
TWO = dict(BOARD, expiry_date=FUTURE, coupon_expiry_date=FUTURE)


def _check_unknown(payload):
    finding, = [f for f in payload["findings"] if f["rule_id"] == "COUPON-OSP"]
    assert finding["level"] == finding["coupon_impact"] == "unknown"
    assert "到期日" in finding["detail"]
    assert payload["cost_breakdown"]["free_possible"] is None


def test_three_sources_conflict_in_any_order():
    for vals in ((PAST, FUTURE, FUTURE), (PAST, PAST, FUTURE),
                 (PAST, FUTURE, "2098-01-01"), (" " + FUTURE, FUTURE, PAST)):
        for a, b, c in set(itertools.permutations(vals)):
            board = dict(BOARD, expiry_date=a, coupon_expiry_date=b)
            merged = coupons.merge_expiry(board, c)
            assert board == dict(BOARD, expiry_date=a, coupon_expiry_date=b)
            f = coupons.match_coupon(merged, "osp", today=TODAY)
            assert f["level"] == "unknown" and "冲突" in f["detail"]


def test_agreement_keeps_expired_near_and_valid_results():
    for date, expected in ((PAST, "red"), ("2027-01-07", "yellow"),
                           ("2027-01-08", "green"), (FUTURE, "green")):
        board = dict(BOARD, expiry_date=date, coupon_expiry_date=" " + date)
        merged = coupons.merge_expiry(board, date + " ")
        assert coupons.match_coupon(merged, "osp", today=TODAY)["level"] == expected


def test_conflict_preserves_known_voucher_void():
    merged = coupons.merge_expiry(dict(TWO, quantity=6), PAST)
    f = coupons.match_coupon(merged, "osp", today=TODAY)
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    assert "6 片" in f["detail"] and "冲突" in f["detail"]


def test_cli_expiry_cannot_be_dropped(tmp_path):
    path = tmp_path / "board.json"
    for board, dates in ((TWO, [PAST]), (TWO, [""]), (BOARD, [""]),
                         (BOARD, [PAST, FUTURE]), (TWO, [PAST, FUTURE])):
        path.write_text(json.dumps(board), encoding="utf-8")
        args = [str(path), "--coupon", "osp", "--json"]
        for date in dates:
            args.extend(["--coupon-expiry", date])
        with redirect_stdout(io.StringIO()) as buf:
            assert couponguard.main(args) == 3
        output = buf.getvalue()
        _check_unknown(json.loads(output[output.rindex("\n{"):]))
    with redirect_stderr(io.StringIO()):
        assert couponguard.main([str(path), "--coupon-expiry", ""]) == 2


def test_mcp_expired_and_invalid_third_source():
    for value in (PAST, "", "  ", False, 0, None, [], {}):
        result = mcp_server._call_check_board(
            {"board": TWO, "coupon": "osp", "coupon_expiry": value}, None)
        assert not result.get("isError")
        payload = json.loads(result["content"][0]["text"])
        assert payload["verdict"] == "unknown" and payload["has_unknown"]
        _check_unknown(payload)


def test_jiepei_uses_same_expiry_reconciliation():
    board = dict(TWO, order_amount_cny=100, board_category="normal",
                 panelization=False, material="FR4", enterprise=False,
                 coupons_used_this_month=0)
    assert coupons.match_coupon(board, "jiepei240", today=TODAY)["level"] == "green"
    f = coupons.match_coupon(coupons.merge_expiry(board, PAST),
                             "jiepei240", today=TODAY)
    assert f["level"] == "unknown" and "冲突" in f["detail"]
