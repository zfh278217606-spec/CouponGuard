"""v1.81（dot 22:18）：MPN 占位值识别；匿名 150-ref 合成形状。

全部为匿名合成位号/料号，不含任何真实设计、实际料号、坐标或网名。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402

SHA = "ef" * 32


def _base(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["X0001"], "cpl": ["X0001"],
        "approved_install": ["X0001"],
        "bom_items": [{"ref": "X0001", "mpn": "SYNTH-MPN-0001",
                       "value": "10k"}],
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


def test_mpn_placeholder_variants_are_unknown_not_valid():
    for idx, placeholder in enumerate(
            ("TBD", "unknown", "TBD (see BOM)", "待定", "N/A", "-", "?")):
        ref = f"X{idx:04d}"
        items = [{"ref": ref, "mpn": placeholder, "value": "10k"}]
        result = assembly_review.review_assembly(_base(
            bom=[ref], cpl=[ref], approved_install=[ref],
            bom_items=items))
        assert "ASSY-MPN-PLACEHOLDER" in _rules(result), placeholder
        assert result["summary"]["mpn_placeholder_count"] == 1
        assert result["release_allowed"] is False
        assert not any(f["level"] in ("green", "red")
                       for f in result["findings"])

    valid = assembly_review.review_assembly(_base(
        bom_items=[{"ref": "X0001", "mpn": "SYNTH-MPN-0001",
                    "value": "10k"}]))
    assert "ASSY-MPN-PLACEHOLDER" not in _rules(valid)
    assert valid["summary"]["mpn_placeholder_count"] == 0


def test_anonymous_150_ref_shape_classifies_29_placeholders_and_27_models():
    refs = [f"X{i:04d}" for i in range(1, 151)]
    items = []
    placeholder_refs = refs[:29]
    model_refs = refs[29:56]
    verified_refs = refs[56:]
    for idx, ref in enumerate(refs):
        if ref in placeholder_refs:
            items.append({"ref": ref, "mpn": "TBD", "value": "TBD"})
        elif ref in model_refs:
            items.append({"ref": ref, "mpn": "",
                          "value": f"SYNTH-MODEL-{idx:04d}"})
        else:
            items.append({"ref": ref, "mpn": f"SYNTH-MPN-{idx:04d}",
                          "value": "SYNTH-VAL"})
    data = _base(
        bom=list(refs), cpl=list(refs), approved_install=list(refs),
        bom_items=items)
    result = assembly_review.review_assembly(data)
    rules = _rules(result)
    assert rules.count("ASSY-MPN-PLACEHOLDER") == 29
    assert rules.count("ASSY-MPN-VALUE-MODEL") == 27
    assert result["summary"]["mpn_placeholder_count"] == 29
    assert result["status"] == "unknown"
    assert result["release_allowed"] is False
    assert not any(f["level"] in ("green", "red")
                   for f in result["findings"])
