"""v1.99.26（dot 02:04 DRC 残余）：warning root items 内无 severity 但有 type+errorType+globalIndex 红 child 不丢；affected 无 type 仍不冒红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_warning_items_typed_no_severity_child_preserves_red31():
    raw = {"severity": "warning", "type": "warning",
           "description": "w", "items": [{
               "type": "clearance", "errorType": "Clearance Error",
               "globalIndex": 31, "description": "real"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED" for f in rows)


def test_warning_items_untyped_no_severity_affected_stays_gray():
    raw = {"severity": "warning", "type": "warning",
           "description": "w", "items": [{
               "errorType": "Clearance Error", "globalIndex": 9}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
