"""v1.93（dot 23:05）：lookup_failed 与 span 声明矛盾降灰；integral float layers 一致解析。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _pad():
    return {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 1,
            "hole_type": "ROUND", "hole_present": False,
            "no_hole_sentinel": True, "geometry_valid": True,
            "hole_classification_unknown": False}


def _via(span=None):
    return {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": 1, "via_span": span or {
                "declared": "through", "via_kind": "through",
                "span_unknown": False}}


def test_lookup_failed_or_span_issue_contradiction_is_unknown():
    for span in (
        {"declared": "through", "via_kind": "through",
         "span_unknown": False, "source": "rule_lookup_failed"},
        {"declared": "through", "via_kind": "through",
         "span_unknown": False, "lookup_failed": True},
        {"declared": "through", "via_kind": "through",
         "span_unknown": False, "span_issue": "missing rule"},
    ):
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[_pad()], vias=[_via(span)], geometry_complete=True,
            layers=4))
        assert rows and all(f["level"] == "unknown" for f in rows), span


def test_integral_float_layers_consistent_span_and_charged_red():
    blind = {"declared": "blind", "via_kind": "blind",
             "span_unknown": False, "start_layer_code": 1,
             "end_layer_code": 15}
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[_pad()], vias=[_via(blind)], geometry_complete=True,
        layers=4.0))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)
    assert not any("span 未知" in f.get("detail", "") for f in rows)
