"""v0.30 捷配券种 + 券到期判定测试。

v0.39 预期更新（dot 回归）：捷配判定须 quantity/board_category/
expiry 齐全才判绿/黄，旧用例补齐字段，断言不变。
v0.41 预期更新（官网核对）：三档 verified=True、来源
2026-12-29；600 档官网核对 3 片，旧用例 quantity 5 改 3。
"""
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import coupons  # noqa: E402

TODAY = datetime.date(2026, 12, 29)
# v0.44 预期更新（dot 回归）：捷配绿/黄须拼版/板材/已用张数/
# 会员状态声明齐全，旧用例补齐字段，断言不变。
DECL = {"panelization": False, "material": "FR4",
        "coupons_used_this_month": 0, "enterprise": False}
ROOT = Path(__file__).resolve().parent.parent


def test_catalog_has_jiepei_tiers_with_source():
    ids = coupons.coupon_ids()
    for cid in ("jiepei240", "jiepei400", "jiepei600"):
        assert cid in ids
        c = coupons.get_coupon(cid)
        assert c["verified"] is True
        assert c["expiry_date"] is None
        assert c["source_date"] == "2026-12-29"
        assert any("键盘" in k for k in c["known_conditions"])


def test_jiepei240_green_and_alias():
    f = coupons.match_coupon(
        {"layers": 2, "order_amount_cny": 200, "quantity": 5,
         "board_category": "normal", "expiry_date": "2027-12-31",
         **DECL},
        "捷配240")
    assert f["level"] == "green" and f["rule_id"] == "COUPON-JIEPEI240"


def test_jiepei240_over_cap_yellow():
    f = coupons.match_coupon(
        {"layers": 2, "order_amount_cny": 300, "quantity": 5,
         "board_category": "normal", "expiry_date": "2027-12-31",
         **DECL}, "jiepei240")
    assert f["level"] == "yellow" and f["coupon_impact"] == "surcharge"


def test_jiepei240_layer_over_red():
    f = coupons.match_coupon(
        {"layers": 4, "order_amount_cny": 200}, "jiepei240")
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"


def test_jiepei_banned_categories_red():
    for board in ({"is_keyboard": True},
                  {"board_category": "keyboard"},
                  {"craft_board": True},
                  {"perfboard": True},
                  {"open_source_replica": True},
                  {"no_electrical_connection": True}):
        board.update(layers=2, order_amount_cny=100)
        f = coupons.match_coupon(board, "jiepei240")
        assert f["level"] == "red", board


def test_jiepei600_enterprise_gate():
    base = {"layers": 6, "order_amount_cny": 500, "quantity": 3,
            "board_category": "normal", "expiry_date": "2027-12-31",
            **DECL}
    del base["enterprise"]  # 缺企业标记须灰，单独验证
    assert coupons.match_coupon(
        dict(base, enterprise=False), "jiepei600")["level"] == "red"
    assert coupons.match_coupon(base, "jiepei600")["level"] == "unknown"
    assert coupons.match_coupon(
        dict(base, enterprise=True), "jiepei600")["level"] == "green"


def test_jiepei_missing_data_unknown():
    assert coupons.match_coupon({}, "jiepei240")["level"] == "unknown"
    assert coupons.match_coupon(
        {"layers": 4, "order_amount_cny": 300},
        "jiepei400")["level"] == "unknown"  # 缺企业标记


def test_expiry_expired_red_any_coupon():
    f = coupons.match_coupon(
        {"layers": 1, "surface_finish": "OSP", "eda_native": True,
         "expiry_date": "2026-12-01"}, "osp", today=TODAY)
    assert f["level"] == "red" and "过期" in f["detail"]


def test_expiry_near_yellow_and_far_unchanged():
    board = {"layers": 2, "order_amount_cny": 200, "quantity": 5,
             "board_category": "normal", **DECL}
    near = coupons.match_coupon(
        dict(board, expiry_date="2027-01-03"), "jiepei240", today=TODAY)
    assert near["level"] == "yellow" and "临期" in near["detail"]
    far = coupons.match_coupon(
        dict(board, expiry_date="2027-03-01"), "jiepei240", today=TODAY)
    assert far["level"] == "green"


def test_expiry_invalid_unknown():
    f = coupons.match_coupon(
        {"layers": 2, "order_amount_cny": 200,
         "expiry_date": "月底"}, "jiepei240", today=TODAY)
    assert f["level"] == "unknown"


def test_cli_coupon_jiepei_and_expiry(tmp_path):
    board = {"board_width_mm": 80, "board_height_mm": 80, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "board_thickness_mm": 1.6, "order_amount_cny": 200,
             "components": []}
    path = tmp_path / "b.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    out = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path),
         "--coupon", "jiepei240", "--coupon-expiry", "2020-01-01"],
        capture_output=True, text=True)
    assert "过期" in out.stdout
    assert out.returncode == 1
