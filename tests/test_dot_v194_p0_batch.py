"""v1.94（dot 00:03 P0）：MPN 不可哈希元数据、DRC report root、VIP typed flags、SMB 保局部红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402
import dfm  # noqa: E402
import drc_bridge  # noqa: E402
import mpn_review  # noqa: E402
import via_in_pad  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True,
                    "source": "synthetic anonymous only"}}


def _entry(ref, mpn, mfr="SYNTHCO", fn="latch_off", pkg="SOT-6"):
    return {"ref": ref, "mpn": mpn, "manufacturer": mfr,
            "function_class": fn, "package": pkg}


def _rules(res):
    return [f["rule_id"] for f in res["findings"]]


def test_mpn_unhashable_metadata_and_triple_duplicate_order():
    res = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "A", pkg=["bad"]),
                     _entry("X2", "A1", fn="f1")],
        "actual": [_entry("X1", "A", pkg=["bad"]),
                   _entry("X2", "A2", fn="f2")],
    })
    assert res["status"] == "red"
    assert "MPN-FUNCTION-PACKAGE-CONFLICT" in _rules(res)
    assert "MPN-CLASS-MISSING" in _rules(res)

    a = [_entry("X1", "A"), _entry("X1", "A"), _entry("X1", "B")]
    b = [_entry("X1", "B"), _entry("X1", "A"), _entry("X1", "A")]
    outs = []
    for approved in (a, b):
        res = mpn_review.review_mpn_identity({
            "approved": approved, "actual": [_entry("X1", "A")]})
        outs.append((res["status"], _rules(res)))
        assert res["status"] == "unknown"
        assert _rules(res).count("MPN-DUPLICATE-CONFLICT") == 1
    assert outs[0] == outs[1]

    # assembly 纯 Python 超大 int Value 与 map 非字符串 key 不崩。
    base = {"text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
            "bom": ["X1"], "cpl": ["X1"], "approved_install": ["X1"],
            "bom_items": [{"ref": "X1", "mpn": None,
                           "value": 10 ** 5000}],
            "source_sha256": "ef" * 32,
            "conditions": {"side": "top", "variant": "A",
                           "excluded": []},
            "orientation_complete": True,
            "placement_range_mm": {"x_min": 0, "x_max": 10,
                                   "y_min": 0, "y_max": 10}}
    res = assembly_review.review_assembly(base)
    assert "ASSY-MPN-EMPTY" in _rules(res)
    data = dict(base)
    del data["bom_items"]
    data["mpn"] = {1: "X", "X1": "SYNTH-MPN"}
    res = assembly_review.review_assembly(data)
    assert "ASSY-MPN-SOURCE-CONFLICT" in _rules(res)


def test_drc_report_root_role_not_violation_leaf_and_preserves_child():
    raw = {"kicad_version": "9", "violations": {
        "provider": "unknown", "severity": "error",
        "description": "report job failed, no violation records",
        "items": []}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
    assert {(f["rule_id"], f["level"]) for f in rows} == {
        ("OFFICIAL-DRC-UNSUPPORTED", "unknown")}

    raw = {"kicad_version": "9", "violations": {
        "provider": "unknown", "severity": "warning",
        "description": "root warning",
        "items": [{"errorType": "Clearance", "globalIndex": 31,
                   "errorInfo": "real child"}]}}
    rows = drc_bridge.normalize_official_findings(raw)
    pairs = {(f["rule_id"], f["level"]) for f in rows}
    assert ("OFFICIAL-CLEARANCE", "red") in pairs
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in pairs


def test_vip_typed_flags_contradictions_gray_and_valid_red_kept():
    via = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
           "layer_code": 1,
           "via_span": {"declared": "through", "via_kind": "through",
                        "span_unknown": False}}
    base = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 1,
            "hole_type": "ROUND", "hole_present": False,
            "no_hole_sentinel": True, "geometry_valid": True,
            "hole_classification_unknown": False}
    contradictions = [
        {"plated": True}, {"pth": True}, {"layer_code": 12},
        {"geometry_valid": "false"}, {"geometry_valid": 0},
        {"hole_classification_unknown": "true"},
        {"hole_classification_unknown": 1},
        {"hole_diameter_mm": -0.1, "hole_diameter": 0.8},
        {"hole_diameter_mm": 0, "hole_diameter": 0.8},
        {"hole_radius_mm": -0.1, "hole_radius": 0.4},
    ]
    for extra in contradictions:
        pad = dict(base)
        pad.update(extra)
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[pad], vias=[via], geometry_complete=True, layers=4))
        assert rows and all(f["level"] == "unknown" for f in rows), extra

    rows = via_in_pad.check_via_in_pad(dict(
        pads=[base], vias=[via], geometry_complete=True, layers=4))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in rows)

    bad = dict(base, hole_diameter_mm=0.8, hole_x_mm=0, hole_y_mm=0)
    good = dict(base, x_mm=10.0)
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[good, bad],
        vias=[dict(via, x_mm=10.0), dict(via, x_mm=0.0)],
        geometry_complete=True, layers=4))
    assert any(f["level"] == "red" for f in rows)
    assert any(f["level"] == "unknown" for f in rows)


def _smb(ir):
    return [(r["level"], r["detail"]) for r in dfm.check_dfm(ir, T)
            if r["rule_id"] == "DFM-SMB-01"]


def _op(id_, x=0.0, side="top", r=0.3, o=0.05, **extra):
    data = {"id": id_, "side": side, "x_mm": x, "y_mm": 0.0,
            "radius_mm": r, "expansion_mm": o}
    data.update(extra)
    return data


def test_smb_incomplete_keeps_local_red_and_alias_duplicate_rules():
    rows = _smb({"mask_openings": [_op("A", 0), _op("B", 0.75)],
                 "geometry_complete": False})
    levels = [l for l, _ in rows]
    assert "red" in levels and "unknown" in levels

    first = [_op("A", 0.0), _op("G", 2.0)]
    second = [_op("A", 0.0), _op("B", 0.75)]
    for ir in (
        {"mask_openings": first, "solder_mask_openings": second},
        {"mask_openings": second, "solder_mask_openings": first},
    ):
        levels = [l for l, _ in _smb(ir)]
        assert "red" in levels and "unknown" in levels

    rows = _smb({"mask_openings": [_op("A", 0.0), _op("A", 0.0),
                                   _op("B", 0.75)]})
    levels = [l for l, _ in rows]
    assert "red" in levels and "unknown" in levels

    # 可识别同 ID A 的畸形记录：A 归歧义灰，独立 C-D 红保留。
    rows = _smb({"mask_openings": [
        {"id": "A", "side": "top", "x_mm": 1.0, "y_mm": 0.0,
         "expansion_mm": 0.05},
        _op("A", 0.0), _op("B", 2.0),
        _op("C", 0.0), _op("D", 0.75)]})
    levels = [l for l, _ in rows]
    assert "red" in levels and "unknown" in levels

    rows = _smb({"mask_openings": [
        {"id": "A", "side": "top", "x_mm": 0.0, "y_mm": 0.0,
         "shape": "SQUARE", "width_mm": 1.4, "height_mm": 0.6,
         "expansion_mm": 0.05}, _op("B", 2.0)]})
    assert rows and all(l == "unknown" for l, _ in rows)
