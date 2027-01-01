"""v1.99.35（dot 01:33 SMB）：等义 alias 仅逆序/别名表达不同且规范化集合全等 -> 不判冲突，保留 .40 局部测量。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.5, "verified": True,
                    "source": "synthetic anonymous only"}}


def _op(ident, x, use_name=False):
    d = {"side": "top", "x_mm": x, "y_mm": 0.0,
         "radius_mm": 0.3, "expansion_mm": 0.05}
    d["name" if use_name else "id"] = ident
    return d


def _rows(ir):
    return [r for r in dfm.check_dfm(ir, T) if r["rule_id"] == "DFM-SMB-01"]


def test_reordered_equivalent_aliases_keep_local_gap_measurement():
    a = [_op("A", 0.0), _op("B", 1.1)]
    b = [_op("B", 1.1, use_name=True), _op("A", 0.0, use_name=True)]
    rows = _rows({"mask_openings": a, "solder_mask_openings": b})
    red = [r for r in rows if r["level"] == "red"]
    assert len(red) == 1
    assert "0.4000mm" in red[0]["detail"]
    assert not any("别名冲突" in r["detail"] for r in rows)
    assert not any(r["level"] == "unknown" for r in rows)


def test_different_canonical_alias_set_still_conflict_gray():
    a = [_op("A", 0.0), _op("B", 1.1)]
    b = [_op("A", 0.0), _op("B", 1.2)]  # 真不同几何
    rows = _rows({"mask_openings": a, "solder_mask_openings": b})
    assert any(r["level"] == "unknown" for r in rows)
    assert not any(r["level"] == "red" and "0.4000mm" in r["detail"]
                   for r in rows)
