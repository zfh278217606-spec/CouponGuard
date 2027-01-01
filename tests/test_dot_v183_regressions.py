"""v1.83（dot 22:33）：DRC 叶 provenance、装配缺失来源/条件/双源、span 真实声明。

全部匿名合成记录，不含真实设计/坐标/料号。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402
import drc_bridge  # noqa: E402
import via_in_pad  # noqa: E402

SHA = "aa" * 32


def _base(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["R1", "C1"], "cpl": ["R1", "C1"],
        "approved_install": ["R1", "C1"],
        "bom_items": [
            {"ref": "R1", "mpn": "SYNTH-R-10K", "value": "10k"},
            {"ref": "C1", "mpn": "SYNTH-C-100N", "value": "100nF"}],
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


def test_drc_red_leaf_provenance_preserved_and_warning_with_source_skipped():
    raw = {"provider": "KiCad", "status": "error",
           "value": {"result": {"violations": [
               {"severity": "error", "type": "clearance",
                "source": "kicad-drc", "tool": "kicad",
                "generator": "cli", "description": "synthetic red"}]}}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert ("OFFICIAL-CLEARANCE", "red") in \
        [(r["rule_id"], r["level"]) for r in rows]
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in \
        [(r["rule_id"], r["level"]) for r in rows]

    for field in ("source", "tool", "generator"):
        raw = {"kicad_version": "10.0.8", "violations": [
            {"severity": "warning", "type": "track_dangling",
             field: "kicad", "items": [
                 {"severity": "error", "type": "clearance",
                  "description": "affected object"}],
             "details": [{"severity": "error", "type": "clearance"}]}],
               "unconnected_items": [], "schematic_parity": []}
        rows = drc_bridge.normalize_official_findings(raw)
        assert [(r["rule_id"], r["level"]) for r in rows] == [
            ("OFFICIAL-DRC-UNSUPPORTED", "unknown")], field


def test_assembly_missing_sources_do_not_swallow_independent_red():
    missing_dnp = assembly_review.review_assembly(_base(
        text_dnp=None, pcb_dnp=None,
        bom=["R1"], cpl=["R1"]))
    rules = _rules(missing_dnp)
    assert "ASSY-APPROVED-MISMATCH" in rules
    assert any(f["rule_id"] == "ASSY-APPROVED-MISMATCH"
               and f["level"] == "red" for f in missing_dnp["findings"])
    assert missing_dnp["status"] == "red"

    bom_missing = assembly_review.review_assembly(_base(
        bom=None, cpl=["R1"]))
    assert any(f["rule_id"] == "ASSY-APPROVED-MISMATCH"
               and f["level"] == "red" and "CPL" in f["detail"]
               for f in bom_missing["findings"])
    assert bom_missing["status"] == "red"
    assert "ASSY-SOURCE-REF" in _rules(bom_missing)

    bom_cpl = assembly_review.review_assembly(_base(
        text_dnp=None, pcb_dnp=None, bom=["R1", "C1"],
        cpl=["R1"]))
    assert "ASSY-BOM-CPL" in _rules(bom_cpl)
    assert "ASSY-SOURCE-REF" in _rules(bom_cpl)
    assert any(f["rule_id"] == "ASSY-APPROVED-MISMATCH"
               and f["level"] == "red" and "CPL" in f["detail"]
               for f in bom_cpl["findings"])


def test_assembly_conditions_scope_excluded_conflict_and_strict_inputs():
    scope = assembly_review.review_assembly(_base(
        conditions=None, approved_install=["R1", "C1", "U1"]))
    red = [f for f in scope["findings"]
           if f["rule_id"] == "ASSY-APPROVED-MISMATCH"
           and f["level"] == "red"]
    assert red and "scope" in red[0]["detail"]
    assert "ASSY-CONDITIONS" in _rules(scope)

    excluded = assembly_review.review_assembly(_base(
        approved_install=["R1", "C1"],
        conditions={"side": "top", "variant": "A",
                    "excluded": ["R1", "R1"]}))
    assert "ASSY-CONDITIONS-CONFLICT" in _rules(excluded)
    assert excluded["status"] == "unknown"

    newline = assembly_review.review_assembly(_base(
        source_sha256=SHA + "\n"))
    assert "ASSY-SOURCE-SHA" in _rules(newline)

    huge_float = assembly_review.review_assembly(_base(
        approved_install=["R1", "C1", "U1"],
        placement_range_mm={"x_min": 0, "x_max": 1e308,
                            "y_min": 0, "y_max": 10}))
    assert "ASSY-PLACEMENT" in _rules(huge_float)
    assert huge_float["status"] == "red"


def test_assembly_dual_sources_conflict_and_placeholder_variants():
    dual = assembly_review.review_assembly(_base(
        mpn={"R1": "SYNTH-OTHER-MPN"},
        value={"C1": "100nF"}))
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(dual)

    item_mismatch = assembly_review.review_assembly(_base(
        bom=["R1"], cpl=["R1"], approved_install=["R1"],
        bom_items=[_base()["bom_items"][0],
                   {"ref": "C1", "mpn": "SYNTH-C-100N",
                    "value": "100nF"}]))
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(item_mismatch)

    for placeholder in ("DNP", "not available", "待定料号", "NOT KNOWN"):
        result = assembly_review.review_assembly(_base(
            bom=["R1"], cpl=["R1"], approved_install=["R1"],
            bom_items=[{"ref": "R1", "mpn": placeholder,
                        "value": "10k"}]))
        assert "ASSY-MPN-PLACEHOLDER" in _rules(result), placeholder

    for real_like in ("TBD1234", "TBD-1234"):
        result = assembly_review.review_assembly(_base(
            bom=["R1"], cpl=["R1"], approved_install=["R1"],
            bom_items=[{"ref": "R1", "mpn": real_like,
                        "value": "10k"}]))
        assert "ASSY-MPN-PLACEHOLDER" not in _rules(result), real_like


def test_span_real_parser_blind_via_rule_declared_accepted():
    for kind, start, end, pad_layer in (
            ("blind", 1, 15, 15), ("buried", 15, 16, 16)):
        span = {"declared": "blind_via_rule", "via_kind": kind,
                "span_unknown": False, "start_layer_code": start,
                "end_layer_code": end}
        via = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
               "layer_code": 1, "via_span": span}
        pad = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
               "layer_code": pad_layer}
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[pad], vias=[via], geometry_complete=True, layers=4))
        assert any(f["rule_id"] == "PCB-VIA-IN-PAD"
                   and f["level"] == "red" for f in rows), (kind, rows)
    # 合成 through/kind blind 矛盾仍不因兼容规则放行。
    span = {"declared": "through", "via_kind": "blind",
            "span_unknown": False, "start_layer_code": 1,
            "end_layer_code": 15}
    via = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
           "layer_code": 1, "via_span": span}
    pad = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 15}
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[pad], vias=[via], geometry_complete=True, layers=4))
    assert rows and all(f["level"] == "unknown" for f in rows)
