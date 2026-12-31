"""v1.06：OSP/沉金免费券「通用券 vs EDA 专用券」设计来源判定。

官网 2026-11-17《PCB免费打样规则及领券使用教程》：免费券分
通用券（不限设计软件，上月 PCB 实付 ≥¥20 且订单已发货可领）与
EDA 专用券（须 PCB 完全用嘉立创 EDA 原生设计；未达 ¥20 只能领它）。
旧版 `_match_pcb_finish` 一律要求 eda_native=true：
  - 假红：非原生工程 + 上月实付 ≥¥20（本可用通用券）被判红；
  - 假灰：上月实付 ≥¥20 时原生与否无关，却仍要求 eda_native。
v1.06 判定表（native = eda_native）：
  native=True → 通过；paid≥20 → 通过（通用券）；
  native=False 且 paid<20 → 红；native 非 True 且 paid<20/缺失 → 灰。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "surface_finish": "OSP", "quantity": 5, "is_panel": False,
        "solder_mask": "green", "board_thickness_mm": 1.6}


def _m(cid="osp", **kw):
    return coupons.match_coupon(dict(BASE, **kw), cid)


def test_native_true_passes_without_paid():
    assert _m(eda_native=True)["level"] == "green"
    y = _m("enig", eda_native=True, surface_finish="ENIG", layers=4,
           enig_area_ratio=10)
    assert y["level"] == "green" and "EDA 原生" in y["detail"]


def test_non_native_with_paid_20_uses_general_voucher():
    # 旧版假红场景：非原生 + 上月实付 ≥¥20 可用通用券
    g = _m(eda_native=False, prior_month_paid_cny=25,
           prior_month_shipped=True)
    assert g["level"] == "green" and g["coupon_impact"] == "none"
    assert "不限设计软件（通用券" in g["detail"]
    assert "EDA 原生）" not in g["detail"]
    y = _m("enig", eda_native=False, prior_month_paid_cny=20,
           prior_month_shipped=True,
           surface_finish="ENIG", layers=2, enig_area_ratio=10)
    assert y["level"] == "green" and "不限设计软件（通用券" in y["detail"]
    assert "¥30" in y["detail"]


def test_non_native_low_paid_red():
    f = _m(eda_native=False, prior_month_paid_cny=10)
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    assert "未达通用券门槛 ¥20" in f["detail"]
    assert "EDA 专用券" in f["detail"]
    # 19.9 也红
    assert _m(eda_native=False, prior_month_paid_cny=19.9)["level"] == "red"


def test_non_native_missing_paid_grey():
    f = _m(eda_native=False)
    assert f["level"] == "unknown"
    assert "只能用通用券" in f["detail"]
    assert "prior_month_paid_cny" in f["detail"]


def test_missing_native_paid_20_green_no_longer_false_grey():
    # 旧版假灰场景：上月实付 ≥¥20，原生与否无关
    g = _m(prior_month_paid_cny=25, prior_month_shipped=True)
    assert g["level"] == "green"
    assert "不限设计软件（通用券" in g["detail"]
    y = _m("enig", prior_month_paid_cny=20, prior_month_shipped=True,
           surface_finish="ENIG", layers=6, enig_area_ratio=10)
    assert y["level"] == "green" and "¥50" in y["detail"]


def test_missing_native_low_or_unknown_paid_grey():
    f = _m(prior_month_paid_cny=10)
    assert f["level"] == "unknown"
    assert "缺是否嘉立创 EDA 原生设计" in f["detail"]
    assert "只能领 EDA 专用券" in f["detail"]
    f2 = _m()
    assert f2["level"] == "unknown"
    assert "eda_native" in f2["detail"] and "prior_month_paid_cny" in f2["detail"]
    f3 = _m(prior_month_paid_cny=-5)
    assert f3["level"] == "unknown" and "参数非法" in f3["detail"]


def test_board_red_takes_precedence_over_design_gate():
    # 板级红（尺寸/数量/层数）优先于设计来源灰/红
    f = _m(width_mm=200, eda_native=False, prior_month_paid_cny=10)
    assert f["level"] == "red" and "100x100" in f["detail"]
    f2 = _m(quantity=10, prior_month_paid_cny=-5)
    assert f2["level"] == "red" and "≠ 官网免费数量 5 片" in f2["detail"]
    f3 = _m(layers=8, eda_native=False)
    assert f3["level"] == "red"
    # 沉金面积 >20% 与通用券判定同样红
    f4 = _m("enig", surface_finish="ENIG", layers=4, enig_area_ratio=30,
            eda_native=False, prior_month_paid_cny=25)
    assert f4["level"] == "red" and "20%" in f4["detail"]
