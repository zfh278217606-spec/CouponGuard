"""v1.92（dot 23:05）：DRC 叶元数据不降红、警告 items 不虚红、深包装不吞红、distinct globalIndex 去重。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _pairs(rows):
    return {(f["rule_id"], f["level"]) for f in rows}


def test_provider_schema_coordinate_leaf_red_not_downgraded():
    for meta in ({"provider": "x"}, {"schema_version": 7},
                 {"coordinate_units": "mm"}):
        leaf = {"severity": "error", "type": "clearance",
                "description": "synthetic clearance"}
        leaf.update(meta)
        raw = {"kicad_version": "9", "violations": [leaf]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows), meta
        assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)


def test_warning_leaf_affected_items_not_false_red():
    raw = {"kicad_version": "9", "violations": [{
        "severity": "warning", "type": "track_dangling",
        "description": "synthetic warning", "provider": "x",
        "items": [{"severity": "error", "type": "short",
                   "description": "affected child"}]}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert _pairs(rows) == {("OFFICIAL-DRC-UNSUPPORTED", "unknown")}


def test_deep_9_12_wrapper_keeps_red_and_distinct_global_index_dedupe():
    for depth in (9, 12):
        node = {"severity": "error", "type": "short",
                "description": "deep synthetic"}
        for _ in range(depth):
            node = {"details": [node]}
        raw = {"kicad_version": "9", "violations": node}
        rows = drc_bridge.normalize_official_findings(raw)
        assert ("OFFICIAL-SHORT", "red") in _pairs(rows), depth
        assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)

    fs = [{"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
           "item": "x", "detail": "d", "category": "drc",
           "layer": "top", "x_mm": 1.0, "y_mm": 1.0,
           "global_index": gi, "source": "official"} for gi in (31, 32)]
    out = drc_bridge.dedupe_findings(fs)
    assert len(out) == 2
    assert sorted(f["global_index"] for f in out) == [31, 32]
