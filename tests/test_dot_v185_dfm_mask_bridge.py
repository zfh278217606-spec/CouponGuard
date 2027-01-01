"""v1.85（dot 22:34）：DFM-SMB-01 同面/唯一id/真实shape/完整性合成回归。

全部匿名合成几何；阈值 0.10mm 为纯合成，不代表厂家工艺规范。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True,
                    "source": "synthetic anonymous only"}}


def _f(openings, thresholds=T):
    rows = dfm.check_dfm({"mask_openings": openings}, thresholds)
    return [r for r in rows if r["rule_id"] == "DFM-SMB-01"][0]


def _op(id_, x, side="top", r=0.3, o=0.05, **extra):
    data = {"id": id_, "side": side, "x_mm": x, "y_mm": 0,
            "radius_mm": r, "expansion_mm": o}
    data.update(extra)
    return data


def test_cross_side_not_compared_and_same_side_pairs_only():
    # 不同板面同 xy：不得跨面判负桥红。
    one_each = _f([_op("A", 0, "top"), _op("B", 0, "bottom")])
    assert one_each["level"] == "green"  # 仅规则不适用，不是全板放行
    assert "不适用" in one_each["detail"]

    two_each = _f([
        _op("A1", 0, "top"), _op("A2", 1.0, "top"),
        _op("B1", 0, "bottom"), _op("B2", 1.0, "bottom")])
    assert two_each["level"] == "green"
    assert abs(two_each["measured_mm"] - 0.30) < 1e-9
    assert "共 2 对同面配对" in two_each["detail"]

    # side 缺失/未知保持灰，不猜同面也不红。
    for bad_side in (None, "", "edge", 1):
        op = _op("A", 0, "top")
        if bad_side is None:
            op.pop("side")
        else:
            op["side"] = bad_side
        row = _f([op, _op("B", 1.0, "top")])
        assert row["level"] == "unknown", bad_side
        assert row["reason"] == "MISSING_SOLDER_MASK_OPENING"


def test_duplicate_id_and_rect_radius_contradiction_are_unknown():
    dup = _f([_op("A", 0, "top"), _op("A", 1.0, "top")])
    assert dup["level"] == "unknown" and "重复" in dup["detail"]

    contradiction = _op("R", 0, "top", shape="RECT",
                        width_mm=1.4, height_mm=0.4,
                        radius_mm=0.30)
    row = _f([contradiction, _op("C", 2.0, "top")])
    assert row["level"] == "unknown"
    assert "矛盾" in row["detail"]


def test_real_shape_rectangle_circle_overlap_red_not_simplified_green():
    rect = {"id": "R", "side": "top", "x_mm": 0, "y_mm": 0,
            "shape": "RECT", "width_mm": 1.4, "height_mm": 0.4,
            "expansion_mm": 0.05}
    circle = {"id": "C", "side": "top", "x_mm": 1.0, "y_mm": 0,
              "shape": "CIRCLE", "radius_mm": 0.3,
              "expansion_mm": 0.05}
    row = _f([rect, circle])
    assert row["level"] == "red"
    assert abs(row["measured_mm"] - (-0.10)) < 1e-9


def test_single_malformed_not_green_but_valid_single_not_applicable():
    malformed = [{"id": "A", "side": "top", "x_mm": 0, "y_mm": 0,
                  "expansion_mm": 0.05}]
    row = _f(malformed)
    assert row["level"] == "unknown"
    assert row["reason"] == "MISSING_SOLDER_MASK_OPENING"

    valid_single = _f([_op("A", 0, "top")])
    assert valid_single["level"] == "green"
    assert "不适用" in valid_single["detail"]


if __name__ == "__main__":
    unittest.main()
