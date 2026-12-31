"""v0.38 嘉立创官网核对回填测试（2026-12-29，jlc.com/coupons 等）。

已核对项 verified=True 带来源链接；彩印/CNC 查不到现行如实
标注 verified=False；沉金 6 层适用+工艺费分层；尺寸/数量/
样板限量判定；通用券/元器件/SMT 盲盒/3D 树脂条件回填。
"""
import io
from contextlib import redirect_stdout

import coupons
import couponguard


def test_verified_flags_and_source_url():
    for cid in ("osp", "enig", "general", "lcsc", "smt", "3d_print"):
        c = coupons.get_coupon(cid)
        assert c["verified"] is True, cid
        assert c["source_url"] == "https://jlc.com/coupons"
        assert c["verified_date"] == "2026-12-29"
    for cid in ("color_silkscreen", "cnc", "event"):
        assert coupons.get_coupon(cid)["verified"] is False, cid
    # v0.41 捷配三档已官网核对，verified=True（详见
    # test_coupons_jiepei_verified.py）


def test_not_found_coupons_labeled():
    for cid in ("color_silkscreen", "cnc"):
        c = coupons.get_coupon(cid)
        assert any("查不到现行" in k for k in c["known_conditions"])
    f = coupons.match_coupon({"color_silkscreen": True},
                             "color_silkscreen")
    assert "查不到现行" in f["detail"]
    f = coupons.match_coupon({"cnc_model": "panel.step"}, "cnc")
    assert f["level"] == "unknown" and "查不到现行" in f["detail"]


def test_enig_layers_and_fee_by_layer():
    base = {"surface_finish": "ENIG", "eda_native": True,
            "quantity": 5, "is_panel": False,
            "enig_area_ratio": 10, "width_mm": 60, "height_mm": 40,
            "solder_mask": "green", "board_thickness_mm": 1.6}
    for layers, fee in ((2, "¥30"), (4, "¥40"), (6, "¥50")):
        f = coupons.match_coupon(dict(base, layers=layers), "enig")
        assert f["level"] == "green" and fee in f["detail"]
    for layers in (1, 5, 8):
        f = coupons.match_coupon(dict(base, layers=layers), "enig")
        assert f["level"] == "red", layers


def test_size_quantity_sample_cap():
    base = {"layers": 2, "surface_finish": "OSP", "eda_native": True,
            "quantity": 5, "is_panel": False, "solder_mask": "green",
            "board_thickness_mm": 1.6}
    big = dict(base, width_mm=120, height_mm=80)
    assert coupons.match_coupon(big, "osp")["level"] == "red"
    edge = dict(base, width_mm=100, height_mm=100, quantity=5)
    assert coupons.match_coupon(edge, "osp")["level"] == "green"
    over_free = dict(base, quantity=6)
    f = coupons.match_coupon(over_free, "osp")
    # v1.03 官网 Q5：数量是否为 5，任一项超出券即不可用 → 红
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    assert "≠ 官网免费数量 5 片" in f["detail"]
    over_sample = dict(base, quantity=21)
    assert coupons.match_coupon(over_sample, "osp")["level"] == "red"
    four_layer = dict(base, layers=4, quantity=11)
    assert coupons.match_coupon(four_layer, "osp")["level"] == "red"


def test_general_terms_filled():
    c = coupons.get_coupon("general")
    joined = "；".join(c["known_conditions"])
    for want in ("不限设计软件", "OSP 通用券 1–6 层",
                 "沉金通用券 2–4 层与 6 层", "上月 PCB 实付 ≥¥20",
                 "每月 2 张", "单次", "有效期 30 天"):
        assert want in joined, want
    assert c["validity_days"] == 30
    f = coupons.match_coupon(
        {"prior_month_paid_cny": 25, "prior_month_shipped": True,
         "surface_finish": "OSP", "width_mm": 60, "height_mm": 40,
         "solder_mask": "green", "board_thickness_mm": 1.6,
         "layers": 2, "quantity": 5, "is_panel": False}, "general")
    assert f["level"] == "green" and "不限设计软件" in f["detail"]


def test_lcsc_smt_3d_terms():
    assert any("¥15" in k and "满 ¥16" in k
               for k in coupons.get_coupon("lcsc")["known_conditions"])
    assert any("盲盒" in k
               for k in coupons.get_coupon("smt")["known_conditions"])
    c3d = coupons.get_coupon("3d_print")
    joined = "；".join(c3d["known_conditions"])
    for want in ("X 树脂", "每月 1 张", "100x100x50"):
        assert want in joined, want
    ok = {"print_model": "shell.stl", "print_size_mm": [90, 90, 40]}
    assert coupons.match_coupon(ok, "3d_print")["level"] == "green"
    big = {"print_model": "shell.stl", "print_size_mm": [120, 90, 40]}
    assert coupons.match_coupon(big, "3d_print")["level"] == "red"
    tall = {"print_model": "shell.stl", "print_size_mm": [90, 90, 60]}
    assert coupons.match_coupon(tall, "3d_print")["level"] == "red"


def test_catalog_shows_verified_and_url():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = couponguard.main(["--coupons"])
    assert code == 0
    out = buf.getvalue()
    assert "v0.41" in out and "已官网核对" in out
    assert "https://jlc.com/coupons" in out
    assert "查不到现行" in out
