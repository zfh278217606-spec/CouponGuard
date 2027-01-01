"""v1.99.28（dot 02:04 DRC）：warning typed+index 叶 checks/list 内带 errorType 身份的独立红 child 不整根吞成 yellow；无 errorType affected 不冒红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_warning_checks_list_error_identity_child_preserves_red():
    for key in ("checks", "list"):
        raw = {"severity": "warning", "type": "track_dangling",
               "globalIndex": 34, "description": "w",
               key: [{"type": "clearance", "errorType": "Clearance Error",
                      "globalIndex": 31, "description": "real"}]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert any(f["level"] == "yellow" and f.get("global_index") == 34
                   for f in rows), key


def test_warning_checks_affected_without_error_type_stays_no_red():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "severity": "error", "type": "clearance",
               "globalIndex": 9, "description": "affected"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_explicit_red_error_type_without_type_preserved():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "severity": "error", "errorType": "Clearance Error",
               "globalIndex": 31, "description": "real"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_error_type_only_child_preserves_red():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "errorType": "Clearance Error", "globalIndex": 31}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_explicit_red_layer_net_child_without_error_type_preserved():
    for key in ("checks", "list"):
        raw = {"severity": "warning", "type": "track_dangling",
               "globalIndex": 34, "description": "w", key: [{
                   "severity": "error", "type": "clearance",
                   "description": "independent clearance",
                   "globalIndex": 31, "layer": "top", "net": "A"}]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert any(f["level"] == "yellow" and f.get("global_index") == 34
                   for f in rows), key
        assert not any(f.get("global_index") == 9 for f in rows), key


def test_warning_items_unsupported_marker_still_preserves_red_child():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "items": [{
               "severity": "error", "type": "clearance",
               "description": "independent clearance",
               "globalIndex": 31, "layer": "top", "net": "A"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED"
               and f["level"] == "unknown" for f in rows)
