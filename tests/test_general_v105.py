"""v1.05：通用券官网口径修正（不再只查上月消费即判绿）。

官网 2026-11-17《PCB免费打样规则及领券使用教程》与领券页
2026-11-28：通用券 = 不限设计软件的免费打样券（OSP 通用券 1–6 层、
沉金通用券 2–4 层与 6 层），与 EDA 专用券相对；领取门槛为上月
PCB 实付 ≥¥20 且订单已发货，未达只能领 EDA 专用券。
旧版 general 分支只查 prior_month_paid_cny，缺板级条件（200mm
大板/8 层/20 片/非 5 片）也判绿——假绿，本测试锁住修复。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "surface_finish": "OSP", "quantity": 5, "panelization": False,
        "solder_mask": "green", "board_thickness_mm": 1.6,
        "prior_month_paid_cny": 25, "prior_month_shipped": True}


def _m(**kw):
    return coupons.match_coupon(dict(BASE, **kw), "general")


def test_general_ok_osp_and_enig():
    f = _m()
    assert f["level"] == "green" and f["rule_id"] == "COUPON-GENERAL"
    assert f["coupon_impact"] == "none" and "不限设计软件" in f["detail"]
    # 通用券不限设计软件：eda_native=False 不影响
    assert _m(eda_native=False)["level"] == "green"
    # 沉金通用券（v1.12）：政策允许抵 0 → 券绿；费用待核在 PCB-ENIG-FEE
    for layers, fee in ((2, "¥30"), (4, "¥40"), (6, "¥50")):
        y = _m(surface_finish="ENIG", layers=layers, enig_area_ratio=10)
        assert y["level"] == "green" and y["coupon_impact"] == "none"
        assert fee in y["detail"] and "不限设计软件" in y["detail"]


def test_general_board_limits_no_longer_false_green():
    # 旧版这些全判绿；现必须红（废券级）
    assert _m(width_mm=200)["level"] == "red"
    assert _m(layers=8)["level"] == "red"
    assert _m(quantity=10)["level"] == "red"
    assert _m(quantity=1)["level"] == "red"
    assert _m(surface_finish="ENIG", layers=1)["level"] == "red"
    assert _m(height_mm=8)["level"] == "red"          # <1cm
    assert _m(surface_finish="ENIG", layers=4,
              enig_area_ratio=35)["level"] == "red"   # 沉金面积 >20%

    # 声明类条件同样生效
    assert _m(impedance=True)["level"] == "red"
    assert _m(panelization=True)["level"] == "red"
    assert _m(via_in_pad=True, layers=4)["level"] == "red"
    assert _m(via_in_pad=True, layers=6, surface_finish="ENIG",
              enig_area_ratio=10)["level"] == "green"


def test_general_threshold_and_missing_paid():
    assert _m(prior_month_paid_cny=19.9)["level"] == "red"
    assert "EDA 专用券" in _m(prior_month_paid_cny=10)["detail"]
    assert _m(prior_month_paid_cny=-1)["level"] == "unknown"
    # 缺上月实付：板级正常 → 灰；板级已红 → 红
    assert _m(prior_month_paid_cny=None)["level"] == "unknown"
    assert "prior_month_paid_cny" in \
        _m(prior_month_paid_cny=None)["detail"]
    assert _m(prior_month_paid_cny=None, width_mm=200)["level"] == "red"


def test_general_finish_missing_or_unsupported():
    f = _m(surface_finish=None)
    assert f["level"] == "unknown" and "表面处理" in f["detail"]
    f = _m(surface_finish="HASL")
    assert f["level"] == "red" and "HASL" in f["detail"]
    # 别名沉金/化金归一为 ENIG
    assert _m(surface_finish="沉金", layers=2,
              enig_area_ratio=10)["level"] == "green"


def test_general_against_osp_enig_coupon_behavior():
    # 同一 OSP 板（未声明 eda_native，上月实付 25）：通用券绿；
    # v1.06 起 OSP 券也绿（上月 ≥¥20 可领通用券，不限设计软件）
    board = {"width_mm": 60, "height_mm": 40, "layers": 2,
             "surface_finish": "OSP", "quantity": 5, "panelization": False,
             "solder_mask": "green", "board_thickness_mm": 1.6,
             "prior_month_paid_cny": 25, "prior_month_shipped": True}
    assert coupons.match_coupon(board, "general")["level"] == "green"
    f_osp = coupons.match_coupon(board, "osp")
    assert f_osp["level"] == "green"
    assert "不限设计软件（通用券" in f_osp["detail"]
    # 缺上月实付且未声明 eda_native：通用券灰，OSP 券也灰
    bare = {k: v for k, v in board.items()
            if k not in ("prior_month_paid_cny", "prior_month_shipped")}
    assert coupons.match_coupon(bare, "general")["level"] == "unknown"
    assert coupons.match_coupon(bare, "osp")["level"] == "unknown"
    # 8 层板：通用券与 OSP 券都红
    wide = dict(board, layers=8)
    assert coupons.match_coupon(wide, "general")["level"] == "red"
    assert coupons.match_coupon(wide, "osp")["level"] == "red"


def test_general_catalog_conditions_updated():
    c = coupons.get_coupon("general")
    assert c["applies_to"].startswith("PCB 免费打样")
    joined = "；".join(c["known_conditions"])
    assert "满 ¥20/¥50 档" not in joined
    assert "盲盒" in joined and "不拼板" in joined
    text = coupons.format_catalog()
    assert "通用券" in text
