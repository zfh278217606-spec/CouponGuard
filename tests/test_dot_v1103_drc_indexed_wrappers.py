"""v1.99.4（dot 01:05 DRC indexed wrapper）：globalIndex 空/假 passed 不得虚绿或虚红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _pairs(rows):
    return {(f["rule_id"], f["level"]) for f in rows}


def test_indexed_wrapper_without_leaves_never_green_or_false_red():
    for raw in (
        {"passed": False, "globalIndex": 7},
        {"status": "ok", "globalIndex": 7, "details": []},
        {"passed": True, "globalIndex": 7,
         "details": {"passed": True, "details": []}},
    ):
        rows = drc_bridge.normalize_official_findings(raw)
        assert rows and all(f["level"] == "unknown" for f in rows), raw
        assert not any(f["level"] in ("green", "red") for f in rows), raw

    # 带索引的 wrapper 有真实 child31：保 child 红 + 矛盾灰，不给绿。
    rows = drc_bridge.normalize_official_findings({
        "passed": True, "globalIndex": 7,
        "details": [{"severity": "error", "type": "clearance",
                     "globalIndex": 31, "description": "real"}]})
    assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows)
    assert ("OFFICIAL-DRC-PASSED-MISMATCH", "unknown") in _pairs(rows)
    assert not any(f["level"] == "green" for f in rows)


def test_unsupported_indexed_report_does_not_false_red_or_swallow_child():
    rows = drc_bridge.normalize_official_findings({
        "kicad_version": "9", "violations": {
            "provider": "unknown", "type": "report", "globalIndex": 7,
            "severity": "error", "description": "failed", "items": []}})
    assert _pairs(rows) == {("OFFICIAL-DRC-UNSUPPORTED", "unknown")}

    rows = drc_bridge.normalize_official_findings({
        "kicad_version": "9", "violations": {
            "provider": "unknown", "type": "report", "globalIndex": 7,
            "severity": "error", "description": "failed",
            "items": [{"severity": "error", "type": "clearance",
                       "globalIndex": 31, "description": "real"}]}})
    assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows)
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)
