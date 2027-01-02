"""v0.28 券种目录与匹配测试：目录齐全、已知条件带来源、
未知标待核对、按券判定适用/不适用/待确认、CLI 接线。"""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import coupons
import couponguard
import cost_breakdown

ROOT = Path(__file__).resolve().parent.parent


def test_catalog_covers_all_coupon_types():
    ids = coupons.coupon_ids()
    for want in ("osp", "enig", "general", "color_silkscreen",
                 "lcsc", "smt", "3d_print", "cnc", "event"):
        assert want in ids
    for c in coupons.COUPON_CATALOG:
        assert c["name_zh"] and c["applies_to"]
        assert c["known_conditions"] and c["unknown_conditions"]
        assert c["source"] and c["source_date"]
        # v0.38 官网核对后 verified 按券种如实标记，见
        # test_coupons_verified.py；此处只查字段存在
        assert isinstance(c["verified"], bool)
        assert any("待官网核对" in u or "待官网" in u
                   for u in c["unknown_conditions"])


def test_resolve_aliases():
    assert coupons.resolve_coupon_type("osp") == "osp"
    assert coupons.resolve_coupon_type("沉金券") == "enig"
    assert coupons.resolve_coupon_type("LCSC券") == "lcsc"
    assert coupons.resolve_coupon_type("不存在的券") is None
    assert coupons.resolve_coupon_type(None) is None


def test_osp_match_green_red_unknown():
    ok = {"layers": 6, "surface_finish": "OSP", "eda_native": True,
          "quantity": 5, "is_panel": False,
          "width_mm": 60, "height_mm": 40, "solder_mask": "green",
          "board_thickness_mm": 1.6}
    assert coupons.match_coupon(ok, "osp")["level"] == "green"
    wrong_finish = dict(ok, surface_finish="ENIG")
    f = coupons.match_coupon(wrong_finish, "osp")
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    too_many = dict(ok, layers=8)
    assert coupons.match_coupon(too_many, "osp")["level"] == "red"
    imported = dict(ok, eda_native=False)
    # v1.06：非原生工程仅通用券（上月 PCB 实付 ≥¥20）可用
    assert coupons.match_coupon(imported, "osp")["level"] == "unknown"
    assert coupons.match_coupon(
        dict(imported, prior_month_paid_cny=25,
             prior_month_shipped=True), "osp")["level"] == "green"
    assert coupons.match_coupon(
        dict(imported, prior_month_paid_cny=10), "osp")["level"] == "red"
    missing = {"layers": 2, "surface_finish": "OSP"}
    assert coupons.match_coupon(missing, "osp")["level"] == "unknown"


def test_enig_applicable_policy_green_fee_unknown_elsewhere():
    ok = {"layers": 4, "surface_finish": "沉金", "eda_native": True,
          "quantity": 5, "is_panel": False, "enig_area_ratio": 10,
          "width_mm": 60, "height_mm": 40, "solder_mask": "green",
          "board_thickness_mm": 1.6}
    f = coupons.match_coupon(ok, "enig")
    # v1.12：官网政策符合限定沉金券范围应抵 0 → 券适用绿；
    # 沉金工艺费实际结算未证，单列在 PCB-ENIG-FEE（黄灯 unknown）
    assert f["level"] == "green" and f["coupon_impact"] == "none"
    assert "应抵扣至 0 元" in f["detail"]
    assert "PCB-ENIG-FEE" in f["detail"]
    one_layer = dict(ok, layers=1)
    assert coupons.match_coupon(one_layer, "enig")["level"] == "red"
    six_layer = dict(ok, layers=6)
    f6 = coupons.match_coupon(six_layer, "enig")
    assert f6["level"] == "green" and "¥50" in f6["detail"]


def test_general_prior_month_threshold():
    assert coupons.match_coupon({}, "general")["level"] == "unknown"
    low = {"prior_month_paid_cny": 10, "surface_finish": "OSP",
           "layers": 2}
    assert coupons.match_coupon(low, "general")["level"] == "red"
    # v1.05：通用券 = 不限软件的 OSP/沉金免费券，需同时满足板级条件
    ok = {"prior_month_paid_cny": 20, "prior_month_shipped": True,
          "surface_finish": "OSP",
          "layers": 2, "quantity": 5, "is_panel": False,
          "width_mm": 60, "height_mm": 40, "solder_mask": "green",
          "board_thickness_mm": 1.6}
    assert coupons.match_coupon(ok, "general")["level"] == "green"
    assert coupons.match_coupon(
        {"prior_month_paid_cny": 20}, "general")["level"] == "unknown"


def test_color_silkscreen_and_lcsc():
    assert coupons.match_coupon(
        {"color_silkscreen": True}, "color_silkscreen"
    )["level"] == "green"
    assert coupons.match_coupon(
        {"color_silkscreen": False}, "color_silkscreen"
    )["level"] == "red"
    assert coupons.match_coupon(
        {}, "color_silkscreen")["level"] == "unknown"
    assert coupons.match_coupon(
        {"order_amount_cny": 15}, "lcsc")["level"] == "red"
    assert coupons.match_coupon(
        {"order_amount_cny": 16}, "lcsc")["level"] == "green"
    assert coupons.match_coupon({}, "lcsc")["level"] == "unknown"


def test_smt_3d_cnc_event():
    reds = [{"rule_id": "SMT-BGA-04", "level": "red"}]
    board = {"components": [{"name": "U1"}]}
    f = coupons.match_coupon(board, "smt", reds)
    assert f["level"] == f["coupon_impact"] == "unknown"
    assert "SMT-BGA-04" in f["detail"]
    # v0.74：只有位号无封装/间距证据，SMT 券灰灯不假绿
    assert coupons.match_coupon(board, "smt", [])["level"] == "unknown"
    assert coupons.match_coupon({}, "smt", [])["level"] == "unknown"
    # PCB 参数拿 3D/CNC 券：待确认，不假绿不误红
    pcb = {"width_mm": 100, "layers": 2}
    assert coupons.match_coupon(pcb, "3d_print")["level"] == "unknown"
    assert coupons.match_coupon(pcb, "cnc")["level"] == "unknown"
    assert coupons.match_coupon(
        {"print_model": "shell.stl"}, "3d_print")["level"] == "green"
    assert coupons.match_coupon(
        {"event_registered": True}, "event")["level"] == "green"
    assert coupons.match_coupon(
        {"event_registered": False}, "event")["level"] == "red"
    assert coupons.match_coupon({}, "event")["level"] == "unknown"


def test_unknown_coupon_gray():
    f = coupons.match_coupon({}, "不存在的券")
    assert f["level"] == "unknown" and f["coupon_impact"] == "unknown"


def test_cost_breakdown_carries_coupon_type():
    bd = cost_breakdown.build_cost_breakdown([], coupon_type="enig")
    assert bd["coupon_type"] == "enig"
    assert cost_breakdown.build_cost_breakdown(
        [])["coupon_type"] is None
    assert "所选券种：enig" in cost_breakdown.format_cost_breakdown(bd)


def test_cli_coupons_catalog():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = couponguard.main(["--coupons"])
    assert code == 0
    out = buf.getvalue()
    for cid in coupons.coupon_ids():
        assert f"[{cid}]" in out
    assert "待官网" in out


def test_cli_coupon_match_and_bad_type():
    normal = str(ROOT / "examples" / "normal.json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = couponguard.main([normal, "--coupon", "enig", "--json"])
    out = buf.getvalue()
    assert code == 1  # OSP 板拿沉金券：不适用红灯
    payload = json.loads(out[out.rfind("\n{") + 1:])
    assert payload["cost_breakdown"]["coupon_type"] == "enig"
    assert any(f["rule_id"] == "COUPON-ENIG"
               and f["level"] == "red" for f in payload["findings"])
    err = io.StringIO()
    with redirect_stderr(err):
        code = couponguard.main([normal, "--coupon", "不存在的券"])
    assert code == 2
