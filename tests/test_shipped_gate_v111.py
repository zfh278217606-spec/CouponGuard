"""v1.11：通用券门槛须同时有「上月 PCB 实付 ≥¥20」与「订单已发货」证据。

官网 65083（页面更新 2026-11-17）：上个月 PCB 实付订单金额 ≥20 元，
且订单已发货 → 本月可领通用券或 EDA 专用券；未达 20 元 → 只能领
EDA 专用券。dot 14:46 反例：通用券 ≥¥20 无发货证据仍总体绿。
v1.11 新增声明字段 prior_month_shipped（true/false）：
  - 通用券（general）与 OSP/沉金券的通用券分支都要求 paid≥20 且
    shipped=true；缺 shipped 证据灰灯，明确未发货红（未发货不能领
    通用券），声明非布尔值灰（参数非法），板级红仍优先；
  - eda_native=true 仍可走 EDA 专用券，不受发货状态影响。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "surface_finish": "OSP", "solder_mask": "green",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "prior_month_paid_cny": 25,
        "prior_month_shipped": True,
        "components": [{"package": "0402"}]}


def _m(cid="general", **kw):
    return coupons.match_coupon(dict(BASE, **kw), cid)


def test_general_requires_shipped_evidence():
    no_ship = {k: v for k, v in BASE.items() if k != "prior_month_shipped"}
    f = coupons.match_coupon(no_ship, "general")
    assert f["level"] == f["coupon_impact"] == "unknown", f
    assert "prior_month_shipped" in f["detail"] and "已发货" in f["detail"]
    f2 = _m(prior_month_shipped=False)
    assert f2["level"] == "red" and f2["coupon_impact"] == "voucher_void"
    assert "未发货" in f2["detail"] and "EDA 专用券" in f2["detail"]
    ok = _m(prior_month_shipped=True)
    assert ok["level"] == "green" and ok["coupon_impact"] == "none"


def test_shipped_evidence_edge_values():
    # 明确未达 ¥20：无论是否发货都红
    assert _m(prior_month_paid_cny=10, prior_month_shipped=True)["level"] == "red"
    assert _m(prior_month_paid_cny=10, prior_month_shipped=False)["level"] == "red"
    # 缺实付但已发货：灰且提示 prior_month_paid_cny
    f = _m(prior_month_paid_cny=None, prior_month_shipped=True)
    assert f["level"] == "unknown" and "prior_month_paid_cny" in f["detail"]
    # 非布尔声明：参数非法灰
    for bad in ("yes", 1, [], {"ok": True}):
        f = _m(prior_month_shipped=bad)
        assert f["level"] == f["coupon_impact"] == "unknown", bad
        assert "prior_month_shipped" in f["detail"] and "参数非法" in f["detail"]
    # 负实付保持参数非法灰（不得被 shipped 盖住）
    f = _m(prior_month_paid_cny=-1, prior_month_shipped=True)
    assert f["level"] == "unknown" and "参数非法" in f["detail"]


def test_board_red_precedence_over_shipped():
    f = _m(width_mm=200, prior_month_shipped=None)
    assert f["level"] == "red" and "100x100" in f["detail"]
    f2 = _m(width_mm=200, prior_month_shipped=False)
    assert f2["level"] == "red" and "100x100" in f2["detail"]
    # OSP 券：非原生 + 200mm 板，缺发货证据，板级红优先于灰灯
    for kw in ({"prior_month_shipped": None}, {}):
        board = dict(BASE, eda_native=False, width_mm=200, **kw)
        board.pop("prior_month_shipped", None)
        if kw:
            board.update(kw)
        f3 = coupons.match_coupon(board, "osp")
        assert f3["level"] == "red" and "100x100" in f3["detail"], kw


def test_osp_enig_design_gate_needs_shipped_for_general_branch():
    no_ship = {k: v for k, v in BASE.items() if k != "prior_month_shipped"}
    for cid in ("osp", "enig"):
        base = dict(BASE)
        if cid == "enig":
            base.update(surface_finish="ENIG", layers=4,
                        enig_area_ratio=10)
        # 非原生 + ≥¥20 但缺发货证据：灰，点名 prior_month_shipped
        b = {k: v for k, v in base.items()
             if k != "prior_month_shipped"}
        b.update(eda_native=False)
        f = coupons.match_coupon(b, cid)
        assert f["level"] == "unknown" and "prior_month_shipped" in f["detail"]
        # 非原生 + ≥¥20 + 明确未发货：红（不能领通用券）
        f2 = coupons.match_coupon(
            dict(base, eda_native=False, prior_month_shipped=False), cid)
        assert f2["level"] == "red" and f2["coupon_impact"] == "voucher_void"
        assert "未发货" in f2["detail"] and "EDA 专用券" in f2["detail"]
        # 非原生 + ≥¥20 + 已发货：通过（通用券）
        f3 = coupons.match_coupon(
            dict(base, eda_native=False, prior_month_shipped=True), cid)
        assert f3["level"] in ("green", "yellow")
        assert "不限设计软件（通用券" in f3["detail"]
    # 原生工程：EDA 专用券不看到货证据
    f4 = coupons.match_coupon(
        dict(BASE, eda_native=True, **{k: v for k, v in
                                      {"prior_month_shipped": None}.items()}),
        "osp")
    assert f4["level"] == "green" and "EDA 原生" in f4["detail"]
    # 原生与否未知 + ≥¥20 + 缺发货证据：灰
    b5 = {k: v for k, v in BASE.items() if k != "prior_month_shipped"}
    b5.pop("eda_native")
    f5 = coupons.match_coupon(b5, "osp")
    assert f5["level"] == "unknown" and "prior_month_shipped" in f5["detail"]


def test_other_declarations_still_enforced_with_shipped():
    # 数量不符：即使发货证据齐也红；未发货也先报数量
    for ship in (True, False, None):
        f = _m(quantity=6, prior_month_shipped=ship)
        assert f["level"] == "red" and "5 片" in f["detail"], ship
    f = _m(is_panel=True, prior_month_shipped=True)
    assert f["level"] == "red" and "拼板" in f["detail"]


def test_docs_and_catalog_mention_shipped_field():
    cat = "；".join(coupons.get_coupon("general")["known_conditions"])
    assert "已发货" in cat
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "prior_month_shipped" in readme
    faq = (ROOT / "docs" / "FAQ.md").read_text(encoding="utf-8")
    assert "prior_month_shipped" in faq and "已发货" in faq
