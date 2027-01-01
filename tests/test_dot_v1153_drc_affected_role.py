"""v1.99.53（dot 02:38 私有 218 例 DRC 回放）：warning affected 元数据
不冒红、scoped 已知 provider error 保红、provider=unknown report 仍为 wrapper。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _pairs(rows):
    return {(f["level"], f.get("global_index")) for f in rows}


def test_typed_warning_affected_details_items_checks_no_false_red():
    affected = {"severity": "error", "type": "clearance",
                "description": "affected object metadata",
                "globalIndex": 9}
    for key in ("details", "items"):
        raw = {"kicad_version": "10.0.8", "violations": [{
            "severity": "warning", "type": "track_dangling",
            "description": "anonymous warning leaf", "globalIndex": 34,
            "source": "kicad", key: [affected]}],
            "unconnected_items": [], "schematic_parity": []}
        rows = drc_bridge.normalize_official_findings(raw)
        assert _pairs(rows) == {("unknown", None)}, key
    raw = {"kicad_version": "10.0.8", "violations": [{
        "severity": "warning", "type": "track_dangling",
        "description": "anonymous actual warning", "globalIndex": 34,
        "checks": [dict(affected, layer="top", net="A")]}],
        "unconnected_items": [], "schematic_parity": []}
    rows = drc_bridge.normalize_official_findings(raw)
    assert _pairs(rows) == {("unknown", None)}


def test_untyped_warning_affected_child_stays_gray():
    for parent in (
        {"severity": "warning", "description": "anonymous warning",
         "items": [{"severity": "error", "type": "clearance",
                    "description": "affected object metadata",
                    "globalIndex": 9}]},
        {"severity": "warning", "type": "track_dangling",
         "description": "actual warning subject",
         "items": [{"severity": "error", "type": "clearance",
                    "description": "affected object metadata",
                    "globalIndex": 34, "layer": "top", "net": "A"}]},
    ):
        raw = {"kicad_version": "10.0.8", "violations": [parent],
               "unconnected_items": [], "schematic_parity": []}
        rows = drc_bridge.normalize_official_findings(raw)
        assert _pairs(rows) == {("unknown", None)}, parent


def test_scoped_provider_kicad_error_red_and_warning_child_gray():
    raw = {"kicad_version": "10.0.8", "violations": [{
        "provider": "KiCad", "severity": "error",
        "description": "actual anonymous violation in scoped collection",
        "items": []}], "unconnected_items": [], "schematic_parity": []}
    rows = drc_bridge.normalize_official_findings(raw)
    assert ("red", None) in _pairs(rows)
    assert ("unknown", None) in _pairs(rows)

    raw = {"kicad_version": "10.0.8", "violations": [{
        "provider": "KiCad", "severity": "warning",
        "description": "warning affected object", "items": [{
            "severity": "error", "type": "clearance",
            "description": "affected metadata", "globalIndex": 9}]}],
        "unconnected_items": [], "schematic_parity": []}
    rows = drc_bridge.normalize_official_findings(raw)
    assert _pairs(rows) == {("unknown", None)}


def test_scoped_provider_unknown_report_still_wrapper_gray():
    raw = {"kicad_version": "9", "violations": {
        "provider": "unknown", "severity": "error",
        "description": "report job failed, no violation records",
        "items": []}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert _pairs(rows) == {("unknown", None)}
