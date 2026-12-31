"""v1.14：dot 15:30/15:33 验收残余的三个硬拒优先级与建议修正。

1. Q30：非原生 + 明确未发货（prior_month_shipped=false）即使缺实付
   或实付非法也红（未发货排除通用券，只剩须原生的 EDA 专用券）。
2. Q30/Q31：通用券负付款 + 板级硬拒（200mm 等）时，券种 finding
   必须直接红（旧版先报「实付为负参数非法」灰，靠总体红兜底）。
3. Q31：PCB-ENIG-FEE 的 fix_detail 改 OSP 时复检命令须带
   `--coupon osp`（只改工艺仍沿用 ENIG 券必红）。
4. dot 15:30：拼板声明 {enabled:false, rows:"2"} 矛盾旧版仍绿，
   现灰；可解析单行/缺省或非法行列均按未知处理。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cost_breakdown  # noqa: E402
import couponguard  # noqa: E402
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "surface_finish": "OSP", "solder_mask": "green",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}


def test_non_native_not_shipped_red_even_without_paid():
    for paid_kw in ({}, {"prior_month_paid_cny": None},
                    {"prior_month_paid_cny": -5}):
        b = dict(BASE, eda_native=False, prior_month_shipped=False,
                 **paid_kw)
        f = coupons.match_coupon(b, "osp")
        assert f["level"] == "red" and f["coupon_impact"] == "voucher_void", \
            (paid_kw, f["detail"])
        assert "未发货" in f["detail"] and "EDA 专用券" in f["detail"]
    # 非原生 + 未发货 + 缺数量声明：硬拒（未发货）优先于缺声明灰
    b = dict(BASE, eda_native=False, prior_month_shipped=False)
    b.pop("quantity")
    f = coupons.match_coupon(b, "osp")
    assert f["level"] == "red" and "未发货" in f["detail"], f["detail"]


def test_general_board_red_beats_invalid_paid():
    # 负付款 + 200mm：券 finding 直接红（100x100），不是参数非法灰
    f = coupons.match_coupon(
        dict(BASE, prior_month_paid_cny=-1, width_mm=200), "general")
    assert f["level"] == "red" and "100x100" in f["detail"], f["detail"]
    # 负付款 + 8 层
    f2 = coupons.match_coupon(
        dict(BASE, prior_month_paid_cny=-1, layers=8), "general")
    assert f2["level"] == "red" and "层" in f2["detail"]
    # 板级合规时负付款仍参数非法灰
    f3 = coupons.match_coupon(
        dict(BASE, prior_month_paid_cny=-1, prior_month_shipped=True),
        "general")
    assert f3["level"] == "unknown" and "参数非法" in f3["detail"]
    # 总体保持红（不因券 finding 改变）
    findings = couponguard.check(
        dict(BASE, prior_month_paid_cny=-1, width_mm=200))
    assert any(x["level"] == "red" and x["rule_id"] == "BRD-SIZE-100"
               for x in findings)


def test_enig_fee_recheck_command_has_coupon_osp():
    cb = cost_breakdown.build_cost_breakdown(
        couponguard.check({"width_mm": 60, "height_mm": 40, "layers": 4,
                           "solder_mask": "green", "surface_finish": "ENIG",
                           "board_thickness_mm": 1.6, "quantity": 5,
                           "is_panel": False, "eda_native": True,
                           "enig_area_ratio": 10,
                           "components": [{"package": "0402"}]}))
    item = [i for i in cb["unknown_items"]
            if i["rule_id"] == "PCB-ENIG-FEE"][0]
    cmd = item["fix_detail"]["recheck_command"]
    assert "--surface-finish OSP" in cmd and "--coupon osp" in cmd


def test_panel_dict_conflict_not_green():
    for panel in ({"enabled": False, "rows": "2"},
                  {"enabled": False, "rows": 2},
                  {"enabled": False, "cols": "3"},
                  {"enabled": False, "rows": "abc"}):
        f = coupons.match_coupon(dict(BASE, panel=panel), "osp")
        assert f["level"] == "unknown", (panel, f["level"], f["detail"])
        assert "拼板" in f["detail"]
    # 明确单片/单行/缺省仍绿
    for panel in ({"enabled": False}, {"enabled": False, "rows": "1"},
                  {"enabled": False, "rows": 1, "cols": 1}):
        f = coupons.match_coupon(dict(BASE, panel=panel), "osp")
        assert f["level"] == "green", (panel, f["level"], f["detail"])
