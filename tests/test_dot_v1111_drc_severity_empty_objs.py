"""v1.99.12（dot 02:04 DRC P0 残余）：泛 severity 根不吞 child31；空状态集合不虚绿；长 objs 尾不吞；保留红计数真实。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402

LEAF = {"severity": "error", "type": "clearance", "globalIndex": 31,
        "description": "real"}


def test_typed_ok_or_warning_root_with_details_keeps_child_no_green():
    for sev in ("ok", "warning"):
        rows = drc_bridge.normalize_official_findings({
            "severity": sev, "type": "clearance", "globalIndex": 7,
            "details": [LEAF]})
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), sev
        assert not any(f["level"] == "green" for f in rows), sev
        assert not any(f.get("global_index") == 7 for f in rows), sev


def test_status_only_empty_details_not_green():
    for raw in ({"status": "ok", "details": []},
                {"status": "ok"},
                {"severity": "ok", "details": []}):
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "unknown" for f in rows), raw
        assert not any(f["level"] == "green" for f in rows), raw
    # passed=true details=[] 是显式完整成功，仍可绿。
    rows = drc_bridge.normalize_official_findings(
        {"passed": True, "details": []})
    assert [f["level"] for f in rows] == ["green"]


def test_long_objs_tail_difference_not_merged_and_red_count_truthful():
    base = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
            "item": "x", "detail": "same", "category": "drc",
            "layer": "top", "x_mm": 1.0, "y_mm": 1.0,
            "global_index": 31, "source": "official"}
    fs = [dict(base, objs={"s": "x" * 600 + "TAIL_A"}),
          dict(base, objs={"s": "x" * 600 + "TAIL_B"})]
    assert len(drc_bridge.dedupe_findings(fs)) == 2
    same = [dict(base, objs={"s": "x" * 600 + "TAIL_A"}),
            dict(base, objs={"s": "x" * 600 + "TAIL_A"})]
    assert len(drc_bridge.dedupe_findings(same)) == 1
    # unsupported 双索引冲突只产 unknown，文案不得称已保留红 1。
    rows = drc_bridge.normalize_official_findings({
        "provider": "unknown", "type": "report", "severity": "error",
        "description": "x", "globalIndex": 31, "global_index": 32,
        "items": []})
    assert not any(f["level"] == "red" for f in rows)
    unsup = [f for f in rows if f["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED"]
    assert unsup and "已保留报告内显式已知红" not in unsup[0]["detail"]
