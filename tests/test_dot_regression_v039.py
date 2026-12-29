"""v0.39 dot 真机回归 P0 假绿修复测试。

证据：dot 分支 dot/realboard-panel-evidence-20261229 三批回报
（v0.23/v0.26/v0.32 真实板回归），水位见
~/workspace/goals/couponguard/hidden_files/dot-check-watermark.md。
"""
import datetime
import json
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import advanced  # noqa: E402
import coupons  # noqa: E402
import couponguard  # noqa: E402
import eprj3_parser  # noqa: E402
import mcp_server  # noqa: E402
import mech  # noqa: E402
import panel  # noqa: E402
import silkscreen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TODAY = datetime.date(2026, 12, 29)
# v0.44 预期更新（dot 回归）：捷配绿/黄须拼版/板材/已用张数/
# 会员状态声明齐全，基座补齐字段，断言不变。
FULL_JIEPEI = {"layers": 2, "order_amount_cny": 226, "quantity": 5,
               "board_category": "normal", "expiry_date": "2027-12-31",
               "width_mm": 400, "height_mm": 100,
               "panelization": False, "material": "FR4",
               "coupons_used_this_month": 0, "enterprise": False}


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_layer_template_disabled_not_counted_bottom_counted(tmp_path):
    doc = tmp_path / "b.epcb2"
    lines = []
    for i in range(33):
        lines.append(json.dumps(
            {"type": "LAYER_PHYS", "id": f"t{i}", "ticket": 1})
            + "||" + json.dumps(
                {"material": "COPPER", "use": False}) + "|")
    for lid in (1, 2):
        lines.append(json.dumps(
            {"type": "LAYER_PHYS", "id": f"c{lid}", "ticket": 1})
            + "||" + json.dumps(
                {"material": "COPPER", "use": True,
                 "layerId": lid}) + "|")
        lines.append(json.dumps(
            {"type": "LINE", "id": f"l{lid}", "ticket": 1})
            + "||" + json.dumps({"layerId": lid}) + "|")
    doc.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(doc)
    cand = ir["board"]["layers_candidate"]
    assert cand["layer_phys_copper_count"] == 2
    assert cand["copper_layer_codes_used"] == [1, 2]


def test_epro_members_without_epru_suffix_parsed(tmp_path):
    epru = "\n".join([
        json.dumps({"type": "DOCHEAD"}),
        json.dumps({"type": "CANVAS"}),
        json.dumps(["COMPONENT", "e1", 100, 100, 0, 1, 0, None, 0, 0, 0]),
        json.dumps(["ATTR", "a1", "e1", "Designator", "R1"]),
    ])
    path = tmp_path / "proj.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "x"}))
        zf.writestr("documents/9f2c-uuid-no-suffix", epru)
        zf.writestr("lib.epsb", b"\x00\x01")
    ir = eprj3_parser.parse_project(path)
    assert ir["stats"]["documents"] >= 1
    assert ir["stats"]["components"] >= 1


def test_pnl002_separation_missing_invalid_none_gray():
    for sep in (None, "bogus", "none", ""):
        p = {"enabled": True, "rows": 1, "cols": 2}
        if sep is not None:
            p["separation"] = sep
        got = _by_id(panel.check_panel(
            {"panelization": p, "mounting_holes": []}))
        assert got["PNL-002"]["level"] == "unknown", sep
    got = _by_id(panel.check_panel(
        {"panelization": {"enabled": True, "rows": 1, "cols": 2,
                          "separation": "vcut"},
         "mounting_holes": []}))
    assert got["PNL-002"]["level"] == "green"


SILK_THR = {
    "SILK-001": {"verified": True, "line_width_min_mm": 0.1,
                 "char_height_min_mm": 0.8, "pad_clearance_min_mm": 0.1,
                 "edge_clearance_min_mm": 0.3},
    "SILK-002": {"verified": True, "opening_clearance_min_mm": 0.02,
                 "bridge_width_min_mm": 0.05},
    "SILK-003": {"verified": True, "require_marker": True,
                 "angle_tolerance_deg": 5},
}
SILK_GOOD = {"line_width_mm": 0.15, "char_height_mm": 1.0,
             "pad_clearance_mm": 0.2, "edge_clearance_mm": 0.5}


def test_silk_second_entry_incomplete_gray_and_red_not_swallowed():
    board = {"silkscreen": [SILK_GOOD, {"line_width_mm": 0.15}],
             "solder_mask_openings": [
                 {"opening_clearance_mm": 0.05, "bridge_width_mm": 0.1},
                 {"opening_clearance_mm": 0.05}],
             "polarity": [
                 {"marker_present": True, "rotation_deg": 90,
                  "expected_rotation_deg": 90},
                 {"marker_present": True}],
             "silkscreen_thresholds": SILK_THR}
    got = _by_id(silkscreen.check_silkscreen(board))
    assert [got[r]["level"] for r in
            ("SILK-001", "SILK-002", "SILK-003")] == ["unknown"] * 3
    board["silkscreen"] = [dict(SILK_GOOD, line_width_mm=0.05),
                           {"line_width_mm": 0.15}]
    got = _by_id(silkscreen.check_silkscreen(board))
    assert got["SILK-001"]["level"] == "red"


ADV_THR = {
    "ADV-001": {"verified": True, "skew_max_mm": 1.0,
                "spacing_min_mm": 0.1},
    "ADV-002": {"verified": True, "distance_max_mm": 5,
                "require_guard_ring": True},
    "ADV-003": {"verified": True, "thermal_vias_min": 4,
                "copper_area_min_mm2": 50, "temp_rise_max_c": 30},
    "ADV-004": {"verified": True, "require_tvs": True,
                "distance_max_mm": 5},
    "ADV-005": {"verified": True, "diameter_min_mm": 0.8,
                "spacing_min_mm": 2.0},
}
ADV_GOOD = {
    "diff_pairs": [{"skew_mm": 0.3, "spacing_mm": 0.15}],
    "crystal": [{"distance_to_mcu_mm": 3, "load_cap_pf": 12,
                 "guard_ring": True}],
    "thermal": [{"power_w": 1, "thermal_vias": 9,
                 "copper_area_mm2": 120, "temp_rise_c": 18}],
    "esd": [{"tvs_present": True, "distance_to_connector_mm": 2}],
    "test_points": [{"diameter_mm": 1.0, "spacing_mm": 2.54}],
}


def test_advanced_second_entry_incomplete_gray_red_kept_cap_only():
    board = {k: v + [{}] for k, v in ADV_GOOD.items()}
    board["advanced_thresholds"] = ADV_THR
    got = _by_id(advanced.check_advanced(board))
    assert all(got[f"ADV-00{i}"]["level"] == "unknown"
               for i in range(1, 6))
    board = dict(ADV_GOOD, advanced_thresholds=ADV_THR)
    board["diff_pairs"] = [{"skew_mm": 9, "spacing_mm": 0.15}, {}]
    got = _by_id(advanced.check_advanced(board))
    assert got["ADV-001"]["level"] == "red"
    # 晶振 cap-only 不崩、灰灯
    got = _by_id(advanced.check_advanced(
        {"crystal": [{"load_cap_pf": 12}], "diff_pairs": [],
         "thermal": [], "esd": [], "test_points": []}))
    assert got["ADV-002"]["level"] == "unknown"


def test_jiepei_no_jlc_size_rule_cli(tmp_path):
    board = dict(FULL_JIEPEI, solder_mask="black",
                 surface_finish="OSP", board_thickness_mm=1.6,
                 components=[])
    path = tmp_path / "b.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    out = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path),
         "--coupon", "jiepei240", "--json"],
        capture_output=True, text=True)
    assert "BRD-SIZE-100" not in out.stdout
    assert out.returncode != 1, out.stdout


def test_jiepei_missing_and_negative_gray_not_free():
    for drop in ("quantity", "board_category", "expiry_date"):
        board = {k: v for k, v in FULL_JIEPEI.items() if k != drop}
        f = coupons.match_coupon(board, "jiepei240", today=TODAY)
        assert f["level"] == "unknown", drop
    for bad in ({"order_amount_cny": -1}, {"quantity": -5},
                {"quantity": 0}):
        f = coupons.match_coupon(dict(FULL_JIEPEI, **bad),
                                 "jiepei240", today=TODAY)
        assert f["level"] == "unknown", bad
    import cost_breakdown
    f = coupons.match_coupon(
        {k: v for k, v in FULL_JIEPEI.items() if k != "quantity"},
        "jiepei240", today=TODAY)
    assert cost_breakdown.build_cost_breakdown(
        [f])["free_possible"] is not True


def test_keyboard_red_not_overridden_by_bad_date_near_expiry_impact():
    f = coupons.match_coupon(
        dict(FULL_JIEPEI, is_keyboard=True, expiry_date="月底"),
        "jiepei240", today=TODAY)
    assert f["level"] == "red"
    near = coupons.match_coupon(
        dict(FULL_JIEPEI, expiry_date="2027-01-03"),
        "jiepei240", today=TODAY)
    assert near["level"] == "yellow"
    assert near["coupon_impact"] != "surcharge"


def test_mech_missing_fields_gray():
    got = _by_id(mech.check_mech(
        {"width_mm": 100, "height_mm": 62,
         "enclosure": {"inner_width_mm": 102},
         "programming": [{"interface": "SWD", "pitch_mm": 1.27}]}))
    assert got["MECH-001"]["level"] == "unknown"
    assert got["MECH-002"]["level"] == "unknown"
    assert got["MECH-003"]["level"] == "unknown"


def test_mcp_accepts_new_check_groups():
    result = mcp_server._call_check_board(
        {"board": {"width_mm": 80, "height_mm": 80, "layers": 2,
                   "solder_mask": "green", "surface_finish": "OSP",
                   "board_thickness_mm": 1.6, "components": []},
         "checks": ["panel", "silkscreen", "advanced", "mech"]},
        None)
    assert not result.get("isError"), result
    text = result["content"][0]["text"]
    for rid in ("PNL-001", "SILK-001", "ADV-001", "MECH-001"):
        assert rid in text
