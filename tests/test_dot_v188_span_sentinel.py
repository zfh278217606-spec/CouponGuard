"""v1.88（dot 23:05）：via_span.declared 非字符串不崩；native SMD 无孔哨兵不误当 drilled。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _via(x=0.0, span=None):
    return {"x_mm": x, "y_mm": 0.0, "hole_diameter_mm": 0.2,
            "layer_code": 1,
            "via_span": span or {
                "declared": "through", "via_kind": "through",
                "span_unknown": False}}


def test_declared_unhashable_returns_unknown_not_typeerror():
    for declared in ([], {}, 1, True):
        span = {"declared": declared, "via_kind": "through",
                "span_unknown": False, "start_layer_code": 1,
                "end_layer_code": 2}
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[{"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
                   "layer_code": 1}],
            vias=[_via(span=span)], geometry_complete=True, layers=4))
        assert rows and all(f["level"] == "unknown" for f in rows), declared


def test_native_smd_no_hole_sentinel_keeps_true_red_and_mixed_preserves():
    smd = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
           "layer_code": 1, "hole_type": "ROUND",
           "hole_present": False, "no_hole_sentinel": True}
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[smd], vias=[_via()], geometry_complete=True, layers=4))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)
    assert not any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
                   for f in rows)

    # 真实 native SMD 与 PTH 混合：SMD 独立红不得因别处 HOLE-UNKNOWN 被降灰。
    unknown_pth = {"x_mm": 10, "y_mm": 0, "radius_mm": 1.0,
                   "layer_code": 12, "hole_type": "ROUND",
                   "hole_diameter_mm": 0.6, "hole_x_mm": 10,
                   "hole_y_mm": 0.0, "hole_present": True}
    # 该 PTH 缺槽/孔几何矛盾变体：槽宽缺失
    broken_slot = {"x_mm": 20, "y_mm": 0, "radius_mm": 1.0,
                   "layer_code": 12, "hole_type": "SLOT"}
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[smd, unknown_pth, broken_slot],
        vias=[_via(), _via(10.0), _via(20.0)],
        geometry_complete=True, layers=4))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
               and f["level"] == "unknown" for f in rows)
