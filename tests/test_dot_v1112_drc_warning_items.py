"""v1.99.13（dot 02:04）：warning 根 items 内显式 error+globalIndex 红 child 不整根吞；affected ID9 不冒红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_warning_root_items_preserves_explicit_red_child31():
    raw = {"severity": "warning", "type": "clearance",
           "description": "w", "items": [{
               "severity": "error", "type": "clearance",
               "globalIndex": 31, "description": "real"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED"
               for f in rows)


def test_warning_affected_error_type_id9_still_not_red():
    raw = {"kicad_version": "9", "violations": [{
        "severity": "warning", "description": "parent",
        "items": [{"errorType": "Clearance", "globalIndex": 9,
                   "errorInfo": "affected"}]}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
