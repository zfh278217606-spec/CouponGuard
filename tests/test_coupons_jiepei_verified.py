"""v0.41 捷配官网核对回填测试（2026-12-29，
jiepei.com/Activity/newfree.html）。

240 单双面/铝基 5 片≤¥240、400 四层 3 片≤¥400 企业、
600 六层 3 片≤¥600 企业、每月领 2 企业用 2 非企业用 1、
当月有效、不支持拼版、禁用类目、板材不含铜基/高频/HDI/
FPC/无卤。
"""
import io
from contextlib import redirect_stdout

import coupons
import couponguard

# v0.44 预期更新（dot 回归）：捷配绿/黄须拼版/板材/已用张数/
# 会员状态声明齐全，基座补齐字段，断言不变。
BASE = {"board_category": "normal", "expiry_date": "2027-12-31",
        "panelization": False, "material": "FR4",
        "coupons_used_this_month": 0, "enterprise": False}


def test_jiepei_verified_flags_and_source():
    for cid in ("jiepei240", "jiepei400", "jiepei600"):
        c = coupons.get_coupon(cid)
        assert c["verified"] is True, cid
        assert c["source_url"] == \
            "https://jiepei.com/Activity/newfree.html"
        assert c["verified_date"] == "2026-12-29"
        joined = "；".join(c["known_conditions"])
        for want in ("每月可领 2 张", "企业每月可用 2 张",
                     "非企业可用 1 张", "当月有效", "不支持拼版",
                     "铜基/高频/HDI/FPC/无卤", "键盘"):
            assert want in joined, (cid, want)


def test_jiepei_tier_terms():
    joined240 = "；".join(
        coupons.get_coupon("jiepei240")["known_conditions"])
    assert "单双面/铝基板 5 片" in joined240 and "¥240" in joined240
    joined400 = "；".join(
        coupons.get_coupon("jiepei400")["known_conditions"])
    assert "四层 3 片" in joined400 and "¥400" in joined400
    assert "企业会员专享" in joined400
    joined600 = "；".join(
        coupons.get_coupon("jiepei600")["known_conditions"])
    assert "六层 3 片" in joined600 and "¥600" in joined600
    assert "企业会员专享" in joined600


def test_jiepei400_600_exact_layers_and_qty_cap():
    ok400 = dict(BASE, layers=4, order_amount_cny=400, quantity=3,
                 enterprise=True)
    assert coupons.match_coupon(ok400, "jiepei400")["level"] == "green"
    wrong_layer = dict(ok400, layers=2)
    assert coupons.match_coupon(
        wrong_layer, "jiepei400")["level"] == "red"
    over_qty = dict(ok400, quantity=4)
    f = coupons.match_coupon(over_qty, "jiepei400")
    assert f["level"] == "yellow" and f["coupon_impact"] == "surcharge"
    ok600 = dict(BASE, layers=6, order_amount_cny=600, quantity=3,
                 enterprise=True)
    assert coupons.match_coupon(ok600, "jiepei600")["level"] == "green"
    assert coupons.match_coupon(
        dict(ok600, layers=4), "jiepei600")["level"] == "red"
    assert coupons.match_coupon(
        dict(ok600, quantity=5), "jiepei600")["level"] == "yellow"


def test_jiepei240_qty_cap_and_amount():
    ok = dict(BASE, layers=1, order_amount_cny=240, quantity=5)
    assert coupons.match_coupon(ok, "jiepei240")["level"] == "green"
    assert coupons.match_coupon(
        dict(ok, quantity=6), "jiepei240")["level"] == "yellow"
    assert coupons.match_coupon(
        dict(ok, order_amount_cny=241),
        "jiepei240")["level"] == "yellow"


def test_jiepei_panel_not_supported_red():
    board = dict(BASE, layers=2, order_amount_cny=200, quantity=5,
                 panelization=True)
    f = coupons.match_coupon(board, "jiepei240")
    assert f["level"] == "red" and "不支持拼版" in f["detail"]
    board2 = dict(BASE, layers=2, order_amount_cny=200, quantity=5,
                  panel={"rows": 2, "cols": 2})
    del board2["panelization"]  # 与 panel 冲突时按 v0.45 灰灯
    assert coupons.match_coupon(board2, "jiepei240")["level"] == "red"


def test_jiepei_excluded_materials_red():
    for material in ("铜基", "高频", "HDI", "FPC", "无卤",
                     "copper_base", "halogen_free"):
        board = dict(BASE, layers=2, order_amount_cny=200,
                     quantity=5, material=material)
        f = coupons.match_coupon(board, "jiepei240")
        assert f["level"] == "red", material
    board = dict(BASE, layers=2, order_amount_cny=200, quantity=5,
                 material="FR4")
    assert coupons.match_coupon(board, "jiepei240")["level"] == "green"


def test_jiepei_monthly_use_cap():
    board = dict(BASE, layers=2, order_amount_cny=200, quantity=5,
                 coupons_used_this_month=1)
    # 非企业每月可用 1 张，已用 1 张本月用不了
    assert coupons.match_coupon(board, "jiepei240")["level"] == "red"
    ent = dict(board, enterprise=True)
    assert coupons.match_coupon(ent, "jiepei240")["level"] == "green"
    ent2 = dict(ent, coupons_used_this_month=2)
    assert coupons.match_coupon(ent2, "jiepei240")["level"] == "red"
    bad = dict(board, coupons_used_this_month=-1)
    assert coupons.match_coupon(bad, "jiepei240")["level"] == "unknown"


def test_catalog_shows_jiepei_verified():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = couponguard.main(["--coupons"])
    assert code == 0
    out = buf.getvalue()
    assert "v0.41" in out
    assert "https://jiepei.com/Activity/newfree.html" in out
    assert "不支持拼版" in out and "当月有效" in out
