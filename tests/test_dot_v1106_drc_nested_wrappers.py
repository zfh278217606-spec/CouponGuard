"""v1.99.7（dot 01:34 P0）：value/result 嵌套 child31 不被 green wrapper 吞；空 details 旁清单独留；objs canonical。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402

LEAF = {"severity": "error", "type": "clearance", "globalIndex": 31,
        "description": "real"}


def _pairs(rows):
    return {(f["rule_id"], f["level"]) for f in rows}


def test_nested_value_result_and_status_wrappers_preserve_child31():
    for raw in (
        {"status": "ok", "globalIndex": 7,
         "value": {"result": {"passed": True, "details": [LEAF]}}},
        {"status": "ok", "globalIndex": 7,
         "value": {"result": {"violations": [LEAF]}}},
        {"status": "ok", "globalIndex": 7,
         "result": {"violations": [LEAF]}},
    ):
        rows = drc_bridge.normalize_official_findings(raw)
        assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows), raw
        assert any(f.get("global_index") == 31 and f["level"] == "red"
                   for f in rows), raw
        assert not any(f["level"] == "green" for f in rows), raw


def test_empty_details_with_other_container_keeps_child_plus_conflict_gray():
    for key in ("findings", "errors"):
        rows = drc_bridge.normalize_official_findings({
            "passed": True, "globalIndex": 7, "details": [],
            key: [LEAF]})
        assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows), key
        assert ("OFFICIAL-DRC-PASSED-MISMATCH", "unknown") in _pairs(rows)
        assert not any(f["level"] == "green" for f in rows)


def test_objs_key_order_does_not_split_dedupe():
    base = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
            "item": "x", "detail": "same", "category": "drc",
            "layer": "top", "x_mm": 1.0, "y_mm": 1.0,
            "global_index": 31, "source": "official"}
    fs = [dict(base, objs={"a": 1, "b": 2}),
          dict(base, objs={"b": 2, "a": 1})]
    assert len(drc_bridge.dedupe_findings(fs)) == 1
