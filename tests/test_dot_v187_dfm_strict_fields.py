"""v1.87（dot 23:04）：DFM-SMB-01 字段别名冲突、保留独立红、数值安全。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True,
                    "source": "synthetic anonymous only"}}


def _rows(ir):
    return [r for r in dfm.check_dfm(ir, T) if r["rule_id"] == "DFM-SMB-01"]


def _op(id_, x=0.0, side="top", r=0.3, o=0.05, **extra):
    data = {"id": id_, "side": side, "x_mm": x, "y_mm": 0.0,
            "radius_mm": r, "expansion_mm": o}
    data.update(extra)
    return data


def _good_pair(side="top"):
    # 0.75 - .35 - .35 = 0.05 < 0.10 -> 独立红对
    return [_op("A", 0, side), _op("B", 0.75, side)]


def test_alias_conflicts_and_malformed_rotation_stay_unknown():
    cases = [
        [_op("A", shape="CIRCLE", width_mm=1.4, height_mm=0.4),
         _op("B", 2.0)],
        [_op("A", radius_mm=0.3, diameter_mm=0.8), _op("B", 2.0)],
        [_op("A", radius_mm=0.3, pad_radius_mm=0.4), _op("B", 2.0)],
        [{"id": "A", "side": "top", "x_mm": 0, "y_mm": 0,
          "shape": "RECT", "width_mm": 1.4, "rect_width_mm": 1.2,
          "height_mm": 0.4, "expansion_mm": 0.05}, _op("B", 2.0)],
        [_op("A", side="top", board_side="bottom"), _op("B", 2.0)],
        [{"id": "A", "side": "top", "x_mm": 0, "x": 4.0,
          "y_mm": 0, "radius_mm": 0.3, "expansion_mm": 0.05},
         _op("B", 2.0)],
        [_op("A", expansion_mm=0.05, mask_expansion_mm=0.08),
         _op("B", 2.0)],
        [{"id": "A", "side": "top", "x_mm": 0, "y_mm": 0,
          "shape": "RECT", "width_mm": 1.4, "height_mm": 0.4,
          "rotation": "bad", "expansion_mm": 0.05}, _op("B", 2.0)],
    ]
    for ops in cases:
        rows = _rows({"mask_openings": ops})
        assert rows and all(r["level"] == "unknown" for r in rows), ops


def test_mixed_entries_preserve_independent_red_and_duplicate_id():
    ops = _good_pair() + [{"id": "BAD", "side": "top",
                           "x_mm": 3.0, "y_mm": 0.0,
                           "expansion_mm": 0.05}]
    rows = _rows({"mask_openings": ops})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels

    # 同来源重复同 ID A 与 B 配对：分组消歧不做真实红，只灰。
    dup = _good_pair() + [_op("A", 3.0)]
    rows = _rows({"mask_openings": dup})
    assert rows and all(r["level"] == "unknown" for r in rows)
    # 无关重复 C 不得吞独立 A-B 真红。
    dup_unrelated = _good_pair() + [_op("C", 0.0), _op("C", 5.0)]
    rows = _rows({"mask_openings": dup_unrelated})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels


def test_empty_geometry_incomplete_and_alias_hidden_red():
    rows = _rows({"mask_openings": [], "geometry_complete": False})
    assert rows and all(r["level"] == "unknown" for r in rows)

    rows = _rows({"mask_openings": [],
                  "solder_mask_openings": _good_pair()})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels

    # 两个别名都不一致：不得用空/绿别名洗白。
    rows = _rows({"mask_openings": _good_pair(),
                  "solder_mask_openings": [
                      _op("C", 0, "top"), _op("D", 2.0, "top")]})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels
    assert not all(r["level"] == "green" for r in rows)


def test_huge_finite_coordinate_or_expansion_no_inf_and_json_safe():
    for ops in (
        [_op("A", x=1e308), _op("B", 2e308)],
        [_op("A", o=1e308), _op("B", 2.0)],
        [_op("A", r=1e308), _op("B", 2.0)],
    ):
        rows = _rows({"mask_openings": ops})
        assert rows and all(r["level"] == "unknown" for r in rows), ops
        # 标准 JSON 可序列化，无 inf/-inf/NaN。
        json.dumps(rows, allow_nan=False)
        assert all(r.get("measured_mm") is None or
                   isinstance(r["measured_mm"], int) or
                   isinstance(r["measured_mm"], float) for r in rows)
