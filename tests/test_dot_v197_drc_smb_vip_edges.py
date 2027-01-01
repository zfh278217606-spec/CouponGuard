"""v1.97（dot 00:32）：DRC 根报告/子容器/别名、SMB 阈值冲突、VIP provenance/layer。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402
import drc_bridge  # noqa: E402
import via_in_pad  # noqa: E402


def _pairs(rows):
    return {(f["rule_id"], f["level"]) for f in rows}


def test_drc_root_containers_aliases_and_explicit_leaf_context():
    for cont in ("errors", "findings", "result", "checks"):
        raw = {"kicad_version": "9", "violations": {
            "provider": "unknown", "severity": "warning",
            "description": "root", "items": [],
            cont: [{"errorType": "Clearance", "globalIndex": 31,
                    "errorInfo": "real"}]}}
        rows = drc_bridge.normalize_official_findings(raw)
        assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows), cont

    # 显式 violations 内无 type/ID 的父 error 叶子保留父红，不跑成 affected ID9。
    raw = {"kicad_version": "9", "violations": [{
        "severity": "error", "description": "parent",
        "items": [{"errorType": "Clearance", "globalIndex": 9,
                   "errorInfo": "affected"}]}]}
    rows = drc_bridge.normalize_official_findings(raw)
    reds = [f for f in rows if f["level"] == "red"]
    assert len(reds) == 1 and reds[0]["rule_id"] == "OFFICIAL-UNKNOWN"
    assert reds[0].get("global_index") is None

    # warning 父叶带受影响 ID9 不得虚红；root message/level 别名保 child31。
    raw = {"kicad_version": "9", "violations": [{
        "severity": "warning", "description": "parent",
        "items": [{"errorType": "Clearance", "globalIndex": 9,
                   "errorInfo": "affected"}]}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)

    raw = {"kicad_version": "9", "violations": {
        "provider": "unknown", "level": "error", "message": "failed",
        "items": [{"errorType": "Clearance", "globalIndex": 31,
                   "errorInfo": "real"}]}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows)


def test_drc_report_code_type_status_roots_no_false_red_but_keep_child():
    for root in (
        {"code": "REPORT_CHECKSUM_FAILED", "severity": "error",
         "items": []},
        {"type": "report_status", "severity": "error",
         "description": "failed", "items": []},
    ):
        rows = drc_bridge.normalize_official_findings({
            "kicad_version": "9", "violations": root})
        assert _pairs(rows) == {("OFFICIAL-DRC-UNSUPPORTED", "unknown")}

    rows = drc_bridge.normalize_official_findings({
        "kicad_version": "9", "violations": {
            "code": "REPORT_PARTIAL", "severity": "warning",
            "items": [{"errorType": "Clearance", "globalIndex": 31,
                       "errorInfo": "real"}]}})
    assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows)
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)


def test_smb_conflicting_threshold_aliases_keep_geometry_gray():
    ops = [{"id": "A", "side": "top", "x_mm": 0.0, "y_mm": 0.0,
            "radius_mm": 0.3, "expansion_mm": 0.05},
           {"id": "B", "side": "top", "x_mm": 0.75, "y_mm": 0.0,
            "radius_mm": 0.3, "expansion_mm": 0.05}]
    for th in ({"threshold_mm": 0.01, "value": 0.1, "verified": True},
               {"value": 0.1, "threshold_mm": 0.01, "verified": True},
               {"threshold_mm": "bad", "value": 0.1, "verified": True}):
        rows = [r for r in dfm.check_dfm(
            {"mask_openings": ops}, {"DFM-SMB-01": th})
            if r["rule_id"] == "DFM-SMB-01"]
        assert rows and all(r["level"] == "unknown" for r in rows), th
        assert "0.0500" in rows[0]["detail"]


def test_vip_provenance_and_layer_malformed_gray_but_valid_red():
    via = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
           "layer_code": 1,
           "via_span": {"declared": "through", "via_kind": "through",
                        "span_unknown": False}}
    base = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 1,
            "hole_type": "ROUND", "hole_present": False,
            "no_hole_sentinel": True, "geometry_valid": True,
            "hole_classification_unknown": False}
    for extra in ({"lookup_failed": "true"}, {"lookup_failed": 1},
                  {"lookup_failed": {}}, {"lookup_failed": "false"},
                  {"lookup_failed": False}):
        span = dict(via["via_span"])
        span.update(extra)
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[dict(base)], vias=[dict(via, via_span=span)],
            geometry_complete=True, layers=4))
        expected = "red" if extra.get("lookup_failed") is False else "unknown"
        if expected == "unknown":
            assert rows and all(f["level"] == "unknown" for f in rows), extra
        else:
            assert any(f["level"] == "red" for f in rows)

    for src in ([], {}, 1, "rule_lookup_failed", "rule_blind_via"):
        span = dict(via["via_span"])
        span["source"] = src
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[dict(base)], vias=[dict(via, via_span=span)],
            geometry_complete=True, layers=4))
        assert rows and all(f["level"] == "unknown" for f in rows), src

    for layer, expected in (("MultiLayer", "unknown"),
                            ("Inner1", "unknown"),
                            ("Top", "red"), ("Bottom", "red")):
        pad = dict(base)
        pad.pop("layer_code")
        pad["layer"] = layer
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[pad], vias=[dict(via)], geometry_complete=True, layers=4))
        if expected == "unknown":
            assert rows and all(f["level"] == "unknown" for f in rows), layer
            if layer == "MultiLayer":
                assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
                           for f in rows), layer
        else:
            assert any(f["level"] == "red" for f in rows), layer
