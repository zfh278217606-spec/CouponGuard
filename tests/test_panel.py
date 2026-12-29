"""v0.23 拼板/邮票孔/板边/定位孔检查测试（合成数据）。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import panel

REPO = Path(__file__).resolve().parent.parent

PANEL_BOARD = {
    "width_mm": 100, "height_mm": 80,
    "panelization": {"enabled": True, "rows": 2, "cols": 3,
                     "separation": "mouse_bites",
                     "edge_rail_width_mm": 5,
                     "stamp_holes": [{"diameter_mm": 0.5,
                                      "pitch_mm": 1.0, "count": 6}]},
    "mounting_holes": [{"x_mm": 5, "y_mm": 5, "diameter_mm": 3.2}],
}


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_missing_fields_all_gray():
    got = _by_id(panel.check_panel({}))
    assert [got[r]["level"] for r in
            ("PNL-001", "PNL-002", "PNL-003", "PNL-004")] == ["unknown"] * 4


def test_single_board_declared_green_except_edge():
    board = {"panelization": False, "mounting_holes": [],
             "copper_edge_clearance_mm": 0.5}
    got = _by_id(panel.check_panel(board))
    assert got["PNL-001"]["level"] == "green"
    assert got["PNL-002"]["level"] == "green"
    assert got["PNL-004"]["level"] == "green"
    # 板边阈值未核对 strict 灰灯，只报实测
    assert got["PNL-003"]["level"] == "unknown"
    assert got["PNL-003"]["reason"] == "UNVERIFIED_RULE"
    assert got["PNL-003"]["measured_mm"] == 0.5


def test_panel_strict_gray_measured_only():
    got = _by_id(panel.check_panel(PANEL_BOARD))
    assert all(got[r]["level"] == "unknown" for r in got)
    assert "2×3" in got["PNL-001"]["detail"]
    assert got["PNL-002"]["measured_mm"] == 0.5
    assert got["PNL-003"]["measured_mm"] == 5
    # 孔边距 = 5 - 3.2/2 = 3.4
    assert abs(got["PNL-004"]["measured_mm"] - 3.4) < 1e-9


def test_verified_thresholds_judge():
    board = dict(PANEL_BOARD)
    board["panel_thresholds"] = {
        "PNL-002": {"verified": True, "hole_diameter_min_mm": 0.4,
                    "pitch_min_mm": 0.8},
        "PNL-003": {"verified": True, "edge_rail_min_mm": 6},
        "PNL-004": {"verified": True, "edge_distance_min_mm": 3.4},
    }
    got = _by_id(panel.check_panel(board))
    assert got["PNL-002"]["level"] == "green"
    assert got["PNL-003"]["level"] == "red"      # 5 < 6
    assert got["PNL-004"]["level"] == "yellow"   # 恰临界


def test_unverified_threshold_dict_not_trusted():
    board = dict(PANEL_BOARD)
    board["panel_thresholds"] = {
        "PNL-002": {"hole_diameter_min_mm": 0.1, "pitch_min_mm": 0.1},
        "PNL-004": {"verified": "true", "edge_distance_min_mm": 0.1},
    }
    got = _by_id(panel.check_panel(board))
    assert got["PNL-002"]["level"] == "unknown"
    assert got["PNL-004"]["level"] == "unknown"


def test_stamp_declared_but_no_data_gray():
    board = {"panelization": {"rows": 1, "cols": 2,
                              "separation": "mouse_bites"}}
    got = _by_id(panel.check_panel(board))
    assert got["PNL-002"]["level"] == "unknown"
    assert got["PNL-002"]["reason"] == "MISSING_STAMP_HOLES"


def test_vcut_stamp_not_applicable():
    board = {"panelization": {"rows": 2, "cols": 2, "separation": "vcut"}}
    got = _by_id(panel.check_panel(board))
    assert got["PNL-002"]["level"] == "green"


def test_invalid_entries_gray_not_green():
    board = {"panelization": {"rows": "x", "cols": 2,
                              "separation": "mouse_bites",
                              "stamp_holes": [{"diameter_mm": -1}]},
             "mounting_holes": [123, {"diameter_mm": "abc"}]}
    got = _by_id(panel.check_panel(board))
    assert got["PNL-001"]["level"] == "unknown"
    assert got["PNL-002"]["level"] == "unknown"
    assert got["PNL-004"]["level"] == "unknown"


def test_cli_checks_panel(tmp_path=None):
    board = json.loads((REPO / "examples" / "normal.json").read_text())
    board.update(PANEL_BOARD)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.json"
        path.write_text(json.dumps(board), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(REPO / "couponguard.py"), str(path),
             "--checks", "panel"],
            capture_output=True, text=True, timeout=60)
    assert "PNL-001" in proc.stdout and "PNL-004" in proc.stdout
    assert proc.returncode == 3  # 无红有灰（strict 阈值未核对）
