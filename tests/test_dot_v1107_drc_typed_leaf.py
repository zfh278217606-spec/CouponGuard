"""v1.99.8（dot 01:34 历史退化）：typed+index 真 leaf 带 checks/affected 时保 31 不换 9；warning 34 不冒 9 红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_typed_indexed_leaf_checks_keeps_true_id31():
    raw = {"severity": "error", "type": "clearance", "globalIndex": 31,
           "description": "leaf", "checks": [{
               "severity": "error", "type": "short", "globalIndex": 9,
               "description": "affected"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    reds = [f for f in rows if f["level"] == "red"]
    assert len(reds) == 1
    assert reds[0]["rule_id"] == "OFFICIAL-CLEARANCE"
    assert reds[0]["global_index"] == 31
    assert not any(f.get("global_index") == 9 for f in rows)


def test_typed_warning_leaf_checks_does_not_become_affected_red9():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "warn", "checks": [{
               "severity": "error", "type": "clearance", "globalIndex": 9,
               "description": "affected"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
    assert any(f.get("global_index") == 34 for f in rows)
    assert not any(f.get("global_index") == 9 for f in rows)


def test_typed_indexed_leaf_items_keeps_true_id31():
    raw = {"severity": "error", "type": "clearance", "globalIndex": 31,
           "description": "leaf", "items": [{
               "severity": "error", "type": "short", "globalIndex": 9,
               "description": "affected"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert not any(f["level"] == "red" and f.get("global_index") == 9
                   for f in rows)
