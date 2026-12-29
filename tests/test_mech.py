"""v0.32 外壳配合/烧录接口检查测试（合成数据）。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mech

REPO = Path(__file__).resolve().parent.parent

BOARD = {
    "width_mm": 100, "height_mm": 62,
    "enclosure": {"inner_width_mm": 102, "inner_depth_mm": 64,
                  "inner_height_mm": 12,
                  "max_component_height_mm": 8.5,
                  "cutouts": [{"name": "USB-C",
                               "alignment_offset_mm": 0.2}]},
    "programming": [{"interface": "SWD", "pins": 4,
                     "pitch_mm": 1.27, "accessible": True,
                     "edge_distance_mm": 3.0}],
}

THRESHOLDS = {
    "MECH-001": {"verified": True, "clearance_min_mm": 0.5},
    "MECH-002": {"verified": True, "height_margin_min_mm": 1.0,
                 "cutout_offset_max_mm": 0.5},
    "MECH-003": {"verified": True, "pitch_min_mm": 1.0,
                 "require_accessible": True},
}

RULES = ("MECH-001", "MECH-002", "MECH-003")


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_missing_fields_all_gray():
    got = _by_id(mech.check_mech({}))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 3
    assert all(got[r]["coupon_impact"] == "unknown" for r in RULES)


def test_explicit_empty_green():
    got = _by_id(mech.check_mech({"enclosure": [],
                                   "programming": []}))
    assert [got[r]["level"] for r in RULES] == ["green"] * 3


def test_strict_reports_measured_only():
    got = _by_id(mech.check_mech(BOARD))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 3
    assert got["MECH-001"]["measured_mm"] == 1.0  # (102-100)/2
    assert "高度余量 3.5mm" in got["MECH-002"]["detail"]
    assert "1.27mm" in got["MECH-003"]["detail"]


def test_verified_thresholds_green():
    got = _by_id(mech.check_mech(BOARD, thresholds=THRESHOLDS))
    assert [got[r]["level"] for r in RULES] == ["green"] * 3


def test_verified_thresholds_red():
    board = {"width_mm": 100, "height_mm": 62,
             "enclosure": {"inner_width_mm": 100.4,
                           "inner_height_mm": 8,
                           "max_component_height_mm": 9,
                           "cutouts": [{"name": "KEY",
                                        "offset_mm": 1.2}]},
             "programming": [{"interface": "UART",
                              "pitch_mm": 0.5,
                              "accessible": False}]}
    got = _by_id(mech.check_mech(board, thresholds=THRESHOLDS))
    assert [got[r]["level"] for r in RULES] == ["red"] * 3


def test_unverified_thresholds_not_judged():
    thr = {r: dict(v, verified=False) for r, v in THRESHOLDS.items()}
    got = _by_id(mech.check_mech(BOARD, thresholds=thr))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 3


def test_invalid_entries_gray():
    board = {"enclosure": {"cutouts": [{"name": "USB-C"}]},
             "programming": [{"interface": "SWD"}, "bad"]}
    got = _by_id(mech.check_mech(board))
    assert [got[r]["level"] for r in RULES] == ["unknown"] * 3


def test_negative_clearance_reported():
    board = {"enclosure": {"clearance_mm": -0.3,
                           "height_margin_mm": -1}}
    got = _by_id(mech.check_mech(board))
    assert "负间隙" in got["MECH-001"]["detail"]
    assert "负余量" in got["MECH-002"]["detail"]


def test_cli_mech_exit_3():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.json"
        path.write_text(json.dumps(BOARD), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(REPO / "couponguard.py"),
             str(path), "--checks", "mech", "--json"],
            capture_output=True, text=True, cwd=REPO)
    assert proc.returncode == 3, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    ids = {f["rule_id"] for f in payload["findings"]}
    assert set(RULES) <= ids
