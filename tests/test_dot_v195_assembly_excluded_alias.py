"""v1.95（dot 00:03 剩余）：缺/空 approved 时 excluded 与 fitted 专项灰；bom_items ref alias 冲突。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402

SHA = "ef" * 32


def _base(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["R1"], "cpl": ["R1"],
        "approved_install": ["R1"],
        "bom_items": [{"ref": "R1", "mpn": "SYNTH-MPN-R1",
                       "value": "10k"}],
        "source_sha256": SHA,
        "conditions": {"side": "top", "variant": "A", "excluded": []},
        "orientation_complete": True,
        "placement_range_mm": {"x_min": 0, "x_max": 10,
                               "y_min": 0, "y_max": 10},
    }
    data.update(changes)
    return data


def _rules(res):
    return [f["rule_id"] for f in res["findings"]]


def test_excluded_overlap_fitted_when_approved_missing_or_empty():
    for approved in (None, []):
        res = assembly_review.review_assembly(_base(
            approved_install=approved,
            conditions={"side": "top", "variant": "A",
                        "excluded": ["R1"]}))
        assert "ASSY-CONDITIONS-CONFLICT" in _rules(res)
        assert any("excluded_in_fitted" in f["detail"]
                   for f in res["findings"]
                   if f["rule_id"] == "ASSY-CONDITIONS-CONFLICT")
        assert res["release_allowed"] is False


def test_bom_items_ref_reference_alias_conflict_not_silent():
    data = _base(bom_items=[{"ref": "R1", "reference": "C1",
                             "mpn": "SYNTH-MPN-R1", "value": "10k"}])
    res = assembly_review.review_assembly(data)
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(res)
    assert any("alias_conflict" in f["detail"] for f in res["findings"]
               if f["rule_id"] == "ASSY-MPN-SOURCE-CONFLICT")
    assert res["release_allowed"] is False
