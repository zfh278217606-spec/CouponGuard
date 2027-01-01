"""v1.89（dot 23:04）：装配 bad_source 不吞独立红、alias 冲突、条件专项、畸形 MPN map、空 passive MPN。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402

SHA = "ef" * 32


def _base(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["R1", "C1"], "cpl": ["R1", "C1"],
        "approved_install": ["R1", "C1"],
        "bom_items": [{"ref": "R1", "mpn": "SYNTH-MPN-R1",
                       "value": "10k"},
                      {"ref": "C1", "mpn": "SYNTH-MPN-C1",
                       "value": "100nF"}],
        "source_sha256": SHA,
        "conditions": {"side": "top", "variant": "A", "excluded": []},
        "orientation_complete": True,
        "placement_range_mm": {"x_min": 0, "x_max": 10,
                               "y_min": 0, "y_max": 10},
    }
    data.update(changes)
    return data


def _rules(result):
    return [f["rule_id"] for f in result["findings"]]


def test_malformed_or_duplicate_unrelated_source_does_not_swallow_red():
    # CPL 缺 C1 -> 独立批准漏装红；畸形/重复 text_dnp 不得 early-return 吞红。
    for bad_text in (["R1", 3], ["R1", "R1"], "not-list"):
        result = assembly_review.review_assembly(_base(
            text_dnp=bad_text, cpl=["R1"]))
        assert result["status"] == "red", bad_text
        assert "ASSY-APPROVED-MISMATCH" in _rules(result)


def test_malformed_bom_keeps_independent_cpl_red():
    for bad_bom in ({"R1": "bad"}, [{"ref": "R1"}, 7],
                    ["R1", "R1"]):
        result = assembly_review.review_assembly(_base(
            bom=bad_bom, cpl=["R1"]))
        assert result["status"] == "red", bad_bom
        assert "ASSY-APPROVED-MISMATCH" in _rules(result)


def test_ref_alias_conflict_specific_and_conditions_without_approved():
    bom = [{"ref": "R1", "reference": "C1"}, "C1"]
    result = assembly_review.review_assembly(_base(
        bom=bom, cpl=["R1", "C1"], approved_install=["R1", "C1"]))
    assert "ASSY-SOURCE-REF-CONFLICT" in _rules(result)

    approved = [{"ref": "R1", "designator": "C1"}, "C1"]
    result = assembly_review.review_assembly(_base(
        approved_install=approved))
    assert "ASSY-SOURCE-REF-CONFLICT" in _rules(result)

    result = assembly_review.review_assembly(_base(
        approved_install=None,
        conditions={"side": "top", "variant": "A",
                    "excluded": ["R1", "R1"]}))
    assert "ASSY-CONDITIONS-CONFLICT" in _rules(result)


def test_malformed_mpn_maps_extra_map_ref_and_empty_passive_mpn():
    # 非 dict mpn/value map、非 list bom_items 不再静默忽略。
    result = assembly_review.review_assembly(_base(mpn=["bad"]))
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(result)
    result = assembly_review.review_assembly(_base(bom_items="bad"))
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(result)

    # 无 bom_items 时 mpn map 额外 ref 不静默接受。
    data = _base()
    del data["bom_items"]
    data["mpn"] = {"R1": "SYNTH-MPN-R1", "C1": "SYNTH-MPN-C1",
                   "EXTRA": "SYNTH-MPN-EXTRA"}
    result = assembly_review.review_assembly(data)
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(result)

    # passive 空 MPN 也显式报告，不仅依赖 Value 形状。
    result = assembly_review.review_assembly(_base(
        bom_items=[{"ref": "R1", "mpn": None, "value": "100nF"}],
        bom=["R1"], cpl=["R1"], approved_install=["R1"]))
    assert "ASSY-MPN-EMPTY" in _rules(result)
    assert result["status"] != "local_consistent"
    assert result["release_allowed"] is False
