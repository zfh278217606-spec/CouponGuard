"""v0.26 差分对/晶振/热管理/ESD/测试点检查测试（合成数据）。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import advanced

REPO = Path(__file__).resolve().parent.parent

BOARD = {
    "diff_pairs": [{"name": "USB_DP_DM", "length_p_mm": 32.1,
                    "length_n_mm": 32.4, "spacing_mm": 0.15}],
    "crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 3.2,
                 "load_cap_pf": 12, "guard_ring": True}],
    "thermal": [{"refdes": "U2", "power_w": 1.5,
                 "thermal_vias": 9, "copper_area_mm2": 120,
                 "temp_rise_c": 18}],
    "esd": [{"interface": "USB-C", "tvs_present": True,
             "distance_to_connector_mm": 2.0}],
    "test_points": [{"net": "VCC_3V3", "diameter_mm": 1.0,
                     "spacing_mm": 2.54}],
}

THRESHOLDS = {
    "ADV-001": {"verified": True, "skew_max_mm": 0.5,
                "spacing_min_mm": 0.1},
    "ADV-002": {"verified": True, "distance_max_mm": 5,
                "require_guard_ring": True},
    "ADV-003": {"verified": True, "thermal_vias_min": 4,
                "copper_area_min_mm2": 50, "temp_rise_max_c": 30},
    "ADV-004": {"verified": True, "require_tvs": True,
                "distance_max_mm": 5},
    "ADV-005": {"verified": True, "diameter_min_mm": 0.8,
                "spacing_min_mm": 1.0},
}

RULES = ("ADV-001", "ADV-002", "ADV-003", "ADV-004", "ADV-005")


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_missing_fields_all_gray():
    got = _by_id(advanced.check_advanced({}))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 5
    assert all(got[r]["coupon_impact"] == "unknown" for r in RULES)
    assert got["ADV-001"]["reason"] == "MISSING_DIFF_PAIRS"


def test_explicit_empty_green():
    board = {key: [] for key in
             ("diff_pairs", "crystal", "thermal", "esd",
              "test_points")}
    got = _by_id(advanced.check_advanced(board))
    assert [got[r]["level"] for r in RULES] == ["green"] * 5


def test_strict_unverified_gray_reports_measured():
    got = _by_id(advanced.check_advanced(BOARD))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 5
    assert all(got[r]["reason"] == "UNVERIFIED_RULE" for r in RULES)
    assert "0.3" in got["ADV-001"]["detail"]  # skew = |32.1-32.4|
    assert "1.5W" in got["ADV-003"]["detail"]


def test_verified_thresholds_green():
    got = _by_id(advanced.check_advanced(BOARD, THRESHOLDS))
    assert [got[r]["level"] for r in RULES] == ["green"] * 5


def test_verified_thresholds_red():
    board = {
        "diff_pairs": [{"skew_mm": 2.0, "spacing_mm": 0.05}],
        "crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 20,
                     "guard_ring": False}],
        "thermal": [{"power_w": 3, "thermal_vias": 0,
                     "copper_area_mm2": 10, "temp_rise_c": 60}],
        "esd": [{"interface": "USB-C", "tvs_present": False,
                 "distance_to_connector_mm": 15}],
        "test_points": [{"diameter_mm": 0.3, "spacing_mm": 0.5}],
    }
    got = _by_id(advanced.check_advanced(board, THRESHOLDS))
    assert [got[r]["level"] for r in RULES] == ["red"] * 5
    assert "USB-C" in got["ADV-004"]["detail"]


def test_boundary_yellow():
    board = dict(BOARD)
    board["diff_pairs"] = [{"skew_mm": 0.5, "spacing_mm": 0.15}]
    got = _by_id(advanced.check_advanced(board, THRESHOLDS))
    assert got["ADV-001"]["level"] == "yellow"


def test_unverified_thresholds_not_judged():
    fake = {r: dict(v, verified=False)
            for r, v in THRESHOLDS.items()}
    got = _by_id(advanced.check_advanced(BOARD, fake))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 5
    bare = {r: {k: v for k, v in vals.items() if k != "verified"}
            for r, vals in THRESHOLDS.items()}
    got = _by_id(advanced.check_advanced(BOARD, bare))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 5


def test_invalid_entries_gray_not_green():
    board = dict(BOARD)
    board["diff_pairs"] = [{"name": "X"}, "junk",
                           {"skew_mm": 0.1, "spacing_mm": 0.2}]
    board["esd"] = [{"interface": "HDMI"}]
    got = _by_id(advanced.check_advanced(board, THRESHOLDS))
    assert got["ADV-001"]["level"] == "unknown"
    assert got["ADV-004"]["level"] == "unknown"


def test_summary_object_and_thresholds_in_json():
    board = {"test_points": {"count": 12, "min_diameter_mm": 1.0,
                             "min_spacing_mm": 2.0},
             "advanced_thresholds": THRESHOLDS}
    got = _by_id(advanced.check_advanced(board))
    assert got["ADV-005"]["level"] == "green"
    assert "12" in got["ADV-005"]["detail"]


def test_geometry_incomplete_extra_gray():
    board = dict(BOARD, geometry_complete=False)
    got = _by_id(advanced.check_advanced(board, THRESHOLDS))
    assert got["ADV-GEOMETRY-INCOMPLETE"]["level"] == "unknown"


def test_cli_checks_advanced():
    board = json.loads((REPO / "examples" / "normal.json")
                       .read_text(encoding="utf-8"))
    board.update(BOARD)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.json"
        path.write_text(json.dumps(board), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(REPO / "couponguard.py"), str(path),
             "--checks", "advanced", "--json"],
            capture_output=True, text=True, timeout=60)
    assert proc.returncode == 3, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    ids = {f["rule_id"] for f in payload["findings"]}
    assert set(RULES) <= ids
