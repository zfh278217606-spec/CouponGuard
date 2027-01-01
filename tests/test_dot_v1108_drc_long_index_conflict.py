"""v1.99.9（dot 01:34 残余）：长 detail 尾不同不吞、camel+snake globalIndex 冲突降灰不任选。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_long_detail_tail_difference_not_merged():
    a = "x" * 600 + "TAIL_A"
    b = "x" * 600 + "TAIL_B"
    rows = drc_bridge.normalize_official_findings([
        {"severity": "error", "type": "clearance", "globalIndex": 31,
         "description": a},
        {"severity": "error", "type": "clearance", "globalIndex": 31,
         "description": b}])
    assert len(rows) == 2
    assert len(drc_bridge.dedupe_findings(rows)) == 2
    assert rows[0]["detail"] != rows[1]["detail"]
    same = drc_bridge.normalize_official_findings([
        {"severity": "error", "type": "clearance", "globalIndex": 31,
         "description": a},
        {"severity": "error", "type": "clearance", "globalIndex": 31,
         "description": a}])
    assert len(drc_bridge.dedupe_findings(same)) == 1


def test_camel_snake_global_index_conflict_gray_not_arbitrary():
    rows = drc_bridge.normalize_official_findings([
        {"severity": "error", "type": "clearance", "globalIndex": 31,
         "global_index": 32, "description": "conflict"}])
    assert len(rows) == 1
    f = rows[0]
    assert f["level"] == "unknown"
    assert f.get("global_index_conflict") is True
    assert f.get("global_index") is None
    assert f.get("global_index_values") == [31, 32]
    assert "冲突" in f["detail"]
