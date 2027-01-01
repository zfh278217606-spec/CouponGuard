"""v1.99.10（dot 01:33 SMB）：verified 阈值 + 几何不完整应区分几何完整性灰，不误称阈值未核。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402


def test_smb_verified_incomplete_reports_geometry_reason_not_threshold():
    ops = [{"id": "A", "side": "top", "x_mm": 0.0, "y_mm": 0.0,
            "radius_mm": 0.3, "expansion_mm": 0.05},
           {"id": "B", "side": "top", "x_mm": 0.75, "y_mm": 0.0,
            "radius_mm": 0.3, "expansion_mm": 0.05}]
    rows = [r for r in dfm.check_dfm(
        {"mask_openings": ops, "geometry_complete": False},
        {"DFM-SMB-01": {"threshold_mm": 0.01, "verified": True}})
        if r["rule_id"] == "DFM-SMB-01"]
    assert rows and all(r["level"] == "unknown" for r in rows)
    assert any(r.get("reason") == "SMB_GEOMETRY_INCOMPLETE"
               and "0.0500" in r["detail"] for r in rows)
    assert not any("阈值未经官方核对" in r["detail"] for r in rows)
    # 有效阈值能证真实红时仍 red + 不完整灰。
    rows2 = [r for r in dfm.check_dfm(
        {"mask_openings": ops, "geometry_complete": False},
        {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True}})
        if r["rule_id"] == "DFM-SMB-01"]
    assert any(r["level"] == "red" for r in rows2)
    assert any(r["level"] == "unknown" for r in rows2)
