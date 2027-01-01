"""v1.99.59（SMB99 复核）：等义 alias 重排/正负零规范化后不产生假别名灰，
保留真实负间隙红灯或几何不完整局部测量灰。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.1, "verified": True,
                    "source": "synthetic anonymous only"}}


def _rows(ir):
    return [r for r in dfm.check_dfm(ir, T)
            if r["rule_id"] == "DFM-SMB-01"]


def test_reordered_signed_zero_equivalent_alias_keeps_negative_red_only():
    a = [
        {"id": "A", "x_mm": 5, "y_mm": 0.0, "side": "top",
         "shape": "RECT", "width_mm": 0.4, "height_mm": 0.4,
         "expansion_mm": 0.05},
        {"id": "B", "x_mm": 5.5, "y_mm": 0.0, "side": "top",
         "shape": "circle", "radius_mm": 0.3, "expansion_mm": 0.05},
    ]
    b = [
        {"id": "B", "x_mm": 5.5, "y_mm": -0.0, "side": "top",
         "shape": "circle", "radius_mm": 0.3, "expansion_mm": 0.05},
        {"id": "A", "x_mm": 5, "y_mm": -0.0, "side": "top",
         "shape": "RECT", "width_mm": 0.4, "height_mm": 0.4,
         "expansion_mm": 0.05},
    ]
    rows = _rows({"mask_openings": a, "solder_mask_openings": b})
    assert len(rows) == 1
    assert rows[0]["level"] == "red"
    assert rows[0]["measured_mm"] == -0.09999999999999998
    assert "1 对同面唯一物理配对" in rows[0]["detail"]
    assert "别名冲突" not in rows[0]["detail"]


def test_incomplete_reordered_equivalent_alias_keeps_local_gray_only():
    a = [
        {"id": "A", "x_mm": 5, "y_mm": 5, "side": "top",
         "shape": "circle", "radius_mm": 0.3, "expansion_mm": 0.05},
        {"id": "B", "x_mm": 5.8, "y_mm": 5, "side": "top",
         "shape": "circle", "radius_mm": 0.3, "expansion_mm": 0.05},
    ]
    b = [a[1], a[0]]
    rows = _rows({"mask_openings": a, "solder_mask_openings": b,
                  "geometry_complete": False})
    assert len(rows) == 2
    assert all(r["level"] == "unknown" for r in rows)
    assert not any("别名冲突" in r["detail"] for r in rows)
    geom = [r for r in rows if r["reason"] == "SMB_GEOMETRY_INCOMPLETE"]
    assert len(geom) == 1
    assert geom[0]["measured_mm"] == 0.09999999999999987
    assert geom[0]["coupon_impact"] == "unknown"
