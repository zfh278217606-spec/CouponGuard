"""v0.25 丝印/阻焊开窗/极性朝向检查测试（合成数据）。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import silkscreen

REPO = Path(__file__).resolve().parent.parent

BOARD = {
    "silkscreen": [{"refdes": "R1", "line_width_mm": 0.15,
                    "char_height_mm": 1.0, "pad_clearance_mm": 0.2,
                    "edge_clearance_mm": 0.5}],
    "solder_mask_openings": [{"refdes": "U1", "pad_width_mm": 0.3,
                              "opening_width_mm": 0.4,
                              "bridge_width_mm": 0.1}],
    "polarity": [{"refdes": "D1", "kind": "led",
                  "marker_present": True, "rotation_deg": 90,
                  "expected_rotation_deg": 90}],
}

THRESHOLDS = {
    "SILK-001": {"verified": True, "line_width_min_mm": 0.1,
                 "char_height_min_mm": 0.8,
                 "pad_clearance_min_mm": 0.1,
                 "edge_clearance_min_mm": 0.3},
    "SILK-002": {"verified": True, "opening_clearance_min_mm": 0.03,
                 "bridge_width_min_mm": 0.08},
    "SILK-003": {"verified": True, "require_marker": True,
                 "angle_tolerance_deg": 5},
}


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_missing_fields_all_gray():
    got = _by_id(silkscreen.check_silkscreen({}))
    assert [got[r]["level"] for r in
            ("SILK-001", "SILK-002", "SILK-003")] == ["unknown"] * 3
    assert all(got[r]["coupon_impact"] == "unknown"
               for r in got)


def test_explicit_empty_green():
    board = {"silkscreen": [], "solder_mask_openings": [],
             "polarity": []}
    got = _by_id(silkscreen.check_silkscreen(board))
    assert [f["level"] for f in got.values()] == ["green"] * 3


def test_strict_unverified_gray_reports_measured():
    got = _by_id(silkscreen.check_silkscreen(BOARD))
    assert [f["level"] for f in got.values()] == ["unknown"] * 3
    assert all(f["reason"] == "UNVERIFIED_RULE" for f in got.values())
    assert "0.15" in got["SILK-001"]["detail"]
    # 开窗余量由 (0.4-0.3)/2 推算
    assert "0.05" in got["SILK-002"]["detail"]
    assert "有标记 1 个" in got["SILK-003"]["detail"]


def test_unverified_threshold_flag_not_judged():
    board = dict(BOARD, silkscreen_thresholds={
        k: dict(v, verified=False) for k, v in THRESHOLDS.items()})
    got = _by_id(silkscreen.check_silkscreen(board))
    assert [f["level"] for f in got.values()] == ["unknown"] * 3


def test_verified_thresholds_green():
    board = dict(BOARD, silkscreen_thresholds=THRESHOLDS)
    got = _by_id(silkscreen.check_silkscreen(board))
    assert [f["level"] for f in got.values()] == ["green"] * 3


def test_verified_thresholds_red_and_yellow():
    board = {
        "silkscreen": [{"line_width_mm": 0.05,
                        "char_height_mm": 0.8}],
        "solder_mask_openings": [{"opening_clearance_mm": 0.01,
                                  "bridge_width_mm": 0.08}],
        "polarity": [{"refdes": "D2", "marker_present": False,
                      "rotation_deg": 180,
                      "expected_rotation_deg": 0}],
        "silkscreen_thresholds": THRESHOLDS,
    }
    got = _by_id(silkscreen.check_silkscreen(board))
    # 线宽 0.05 < 0.1 红（字高临界黄，取最严重）
    assert got["SILK-001"]["level"] == "red"
    # 开窗余量 0.01 < 0.03 红
    assert got["SILK-002"]["level"] == "red"
    # 无标记 + 偏差 180° 红
    assert got["SILK-003"]["level"] == "red"
    assert "D2" in got["SILK-003"]["detail"]


def test_summary_dict_and_invalid_entries_gray():
    board = {"silkscreen": {"min_line_width_mm": 0.15,
                            "min_char_height_mm": 1.0},
             "solder_mask_openings": [{"refdes": "U1"}, "junk"],
             "polarity": [{"refdes": "D1"}]}
    got = _by_id(silkscreen.check_silkscreen(board))
    assert got["SILK-001"]["level"] == "unknown"  # strict 未核对
    assert "0.15" in got["SILK-001"]["detail"]
    assert got["SILK-002"]["level"] == "unknown"
    assert got["SILK-003"]["level"] == "unknown"


def test_angle_deviation_wraparound():
    board = {"polarity": [{"refdes": "D1", "marker_present": True,
                           "rotation_deg": 359,
                           "expected_rotation_deg": 1}],
             "silkscreen_thresholds": THRESHOLDS}
    got = _by_id(silkscreen.check_silkscreen(board))
    assert got["SILK-003"]["level"] == "green"  # 偏差 2° ≤ 容差 5°


def test_cli_checks_silkscreen():
    board = json.loads((REPO / "examples" / "normal.json")
                       .read_text(encoding="utf-8"))
    board.update(BOARD)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.json"
        path.write_text(json.dumps(board), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(REPO / "couponguard.py"), str(path),
             "--checks", "silkscreen"],
            capture_output=True, text=True, timeout=60)
    assert "SILK-001" in proc.stdout
    assert "SILK-002" in proc.stdout
    assert "SILK-003" in proc.stdout
    # strict 灰灯阻断绿灯：无红有灰退出码 3
    assert proc.returncode == 3
