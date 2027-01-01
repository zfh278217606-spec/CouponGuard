"""v1.99.6（dot 01:04 SMB）：空白差异坏 ID 若与真 ID 同语义须降灰，独立对保红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True}}


def _op(i, x=0.0, y=0.0, **extra):
    d = {"id": i, "side": "top", "x_mm": x, "y_mm": y,
         "radius_mm": 0.3, "expansion_mm": 0.05}
    d.update(extra)
    return d


def _rows(ir):
    return [r for r in dfm.check_dfm(ir, T) if r["rule_id"] == "DFM-SMB-01"]


def test_whitespace_bad_id_same_physical_downgrades_red():
    bad = _op(" A ", x=0.0)
    rows = _rows({"mask_openings": [bad, _op("A", 0.0), _op("B", 0.75)]})
    assert rows and all(r["level"] == "unknown" for r in rows)
    assert not any(r["level"] == "red" for r in rows)


def test_whitespace_bad_id_does_not_swallow_independent_pair():
    rows = _rows({"mask_openings": [
        _op(" A ", x=9.0), _op("C", 0.0), _op("D", 0.75)]})
    assert any(r["level"] == "red" for r in rows)
    assert any(r["level"] == "unknown" for r in rows)
