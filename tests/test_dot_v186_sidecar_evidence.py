"""v1.86（dot 22:36）：via_in_pad_candidate 旁证证据不足时不得一律 True/full1。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _geom(pads, vias):
    return {"pads": pads, "vias": vias, "geometry_complete": True,
            "coordinate_unit": "mm"}


def _pad(**extra):
    data = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
            "layer_code": 1}
    data.update(extra)
    return data


def _via(span):
    return {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": 1, "via_span": span}


def test_candidate_unknown_for_unknown_span_blind_no_layers_and_hole_pad():
    unknown_span = {"declared": "blind", "via_kind": "unknown",
                    "span_unknown": True}
    cand = via_in_pad.candidate_from_geometry(_geom(
        [_pad()], [_via(unknown_span)]))
    assert cand["status"] == "unknown"
    assert cand["full_count"] is None
    assert "via_span_unknown" in cand["unknown_reasons"]
    assert cand["feeds_coupon"] is False

    blind = {"declared": "blind", "via_kind": "blind",
             "span_unknown": False, "start_layer_code": 1,
             "end_layer_code": 15}
    cand = via_in_pad.candidate_from_geometry(_geom(
        [_pad()], [_via(blind)]))
    assert cand["status"] == "unknown"

    hole_pad = _pad(hole_type="ROUND", hole_diameter_mm=0.8)
    through = {"declared": "through", "via_kind": "through",
               "span_unknown": False}
    cand = via_in_pad.candidate_from_geometry(_geom(
        [hole_pad], [dict(_via(through), x_mm=0.7)]))
    assert cand["status"] == "unknown"
    assert "pad_hole_geometry_requires_full_check" in \
        cand["unknown_reasons"]


def test_candidate_valid_synthetic_through_still_candidate_not_coupon():
    through = {"declared": "through", "via_kind": "through",
               "span_unknown": False}
    cand = via_in_pad.candidate_from_geometry(_geom(
        [_pad()], [_via(through)]))
    assert cand["status"] == "candidate"
    assert cand["full_count"] == 1
    assert cand["feeds_coupon"] is False
    assert cand["candidate_only"] is True
    assert cand["layout_unverified"] is True
