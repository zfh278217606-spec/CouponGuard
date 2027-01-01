"""v1.91（dot 23:32）：SMB 非空 geometry_complete/别名保红/重复消歧/side-layer 冲突。"""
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


def _green_pair():
    return [_op("A", 0.0), _op("B", 2.0)]


def _red_pair(prefix="C"):
    return [_op(prefix + "1", 0.0), _op(prefix + "2", 0.75)]


def test_nonempty_geometry_complete_false_or_string_false_never_green():
    for complete in (False, "false", "0", None):
        for ops in ([_op("A", 0.0)], _green_pair()):
            rows = _rows({"mask_openings": ops,
                          "geometry_complete": complete})
            assert rows and all(r["level"] == "unknown" for r in rows), \
                (complete, ops)


def test_alias_and_malformed_source_preserve_provable_red_plus_gray():
    rows = _rows({"mask_openings": _green_pair(),
                  "solder_mask_openings": _red_pair()})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels
    assert not all(r["level"] == "green" for r in rows)

    rows = _rows({"mask_openings": {},
                  "solder_mask_openings": _red_pair()})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels


def test_duplicate_id_grouped_order_independent_and_cross_alias_same_id():
    dup = [_op("A", 0.0), _op("A", 0.75), _op("B", 0.75)]
    outcomes = []
    for ops in (dup, list(reversed(dup))):
        rows = _rows({"mask_openings": ops})
        outcomes.append([r["level"] for r in rows])
        assert rows and all(r["level"] == "unknown" for r in rows), ops
    assert outcomes[0] == outcomes[1]

    # 跨别名同 ID 矛盾：不把该 ID 当真实红。
    rows = _rows({"mask_openings": [_op("A", 0.0), _op("B", 2.0)],
                  "solder_mask_openings": [_op("A", 0.5),
                                          _op("B", 2.0)]})
    assert rows and all(r["level"] == "unknown" for r in rows)


def test_side_layer_conflict_and_independent_red_control():
    rows = _rows({"mask_openings": [
        _op("A", 0.0, side="top", layer="bottom"),
        _op("B", 0.75, side="top")]})
    assert rows and all(r["level"] == "unknown" for r in rows)

    # 无关 C 重复不得吞 A-B 独立红。
    rows = _rows({"mask_openings": _red_pair("A") + [
        _op("C", 0.0), _op("C", 5.0)]})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels
