"""v1.90（dot 23:33 P0）：非法/矛盾 SMD 无孔哨兵必须 HOLE-UNKNOWN，不能清钻误红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _via():
    return {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": 1,
            "via_span": {"declared": "through", "via_kind": "through",
                         "span_unknown": False}}


def _run(pad):
    return via_in_pad.check_via_in_pad(dict(
        pads=[pad], vias=[_via()], geometry_complete=True, layers=4))


def _base(**extra):
    data = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 1}
    data.update(extra)
    return data


def test_valid_native_smd_sentinel_still_red_but_illegal_sentinels_unknown():
    valid = _base(hole_type="ROUND", hole_present=False,
                  no_hole_sentinel=True, geometry_valid=True,
                  hole_classification_unknown=False)
    rows = _run(valid)
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)

    # 真实 parser 非法哨兵（plated=1/2/null）：geometry_valid=false,
    # hole_classification_unknown=true；v1.88 曾误作无孔红。
    illegal = _base(hole_type="ROUND", hole_present=False,
                    geometry_valid=False,
                    hole_classification_unknown=True)
    rows = _run(illegal)
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
               and f["level"] == "unknown" for f in rows)
    assert not any(f["level"] == "red" for f in rows)


def test_contradictory_physical_sentinel_declarations_stay_unknown():
    variants = [
        _base(hole_type="ROUND", hole_present=False,
              no_hole_sentinel=True, hole_diameter_mm=0.8),
        _base(hole_type="ROUND", hole_present=True,
              no_hole_sentinel=True, hole_diameter_mm=0.8,
              hole_x_mm=0, hole_y_mm=0),
        _base(hole_type="SLOT", hole_present=False,
              no_hole_sentinel=True, slot_width_mm=0.5,
              slot_length_mm=1.0,
              slot_endpoints_mm=[[0, 0], [0.5, 0]]),
        _base(hole_type="ROUND", hole_present=False),
    ]
    for pad in variants:
        rows = _run(pad)
        assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
                   and f["level"] == "unknown" for f in rows), pad
        assert not any(f["level"] == "red" for f in rows), pad

    # 混合：非法哨兵灰 + 合法 SMD 独立红同时保留。
    good = _base(x_mm=10.0, hole_type="ROUND", hole_present=False,
                 no_hole_sentinel=True, geometry_valid=True,
                 hole_classification_unknown=False)
    bad = _base(x_mm=20.0, hole_type="ROUND", hole_present=False,
                hole_classification_unknown=True)
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[good, bad],
        vias=[dict(_via(), x_mm=10.0), dict(_via(), x_mm=20.0)],
        geometry_complete=True, layers=4))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
               and f["level"] == "unknown" for f in rows)
