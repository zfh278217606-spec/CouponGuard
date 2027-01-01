"""v1.96（dot 00:03 剩余）：DRC leaf 含 checks 保真 leaf、report_status 根、同 ID/无 ID 去重。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_leaf_with_checks_keeps_true_id_not_affected_child():
    raw = {"kicad_version": "9", "violations": [{
        "errorType": "Clearance", "globalIndex": 31,
        "errorInfo": "real leaf",
        "checks": [{"severity": "error", "type": "short",
                    "globalIndex": 9, "description": "affected child"}]}]}
    rows = drc_bridge.normalize_official_findings(raw)
    reds = [f for f in rows if f["level"] == "red"]
    assert len(reds) == 1
    assert reds[0]["rule_id"] == "OFFICIAL-CLEARANCE"
    assert reds[0]["global_index"] == 31
    assert not any(f.get("global_index") == 9 for f in rows)


def test_report_status_root_error_not_red():
    raw = {"kicad_version": "9", "violations": {
        "provider": "unknown", "report_status": "error",
        "description": "job failed", "items": []}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert {(f["rule_id"], f["level"]) for f in rows} == {
        ("OFFICIAL-DRC-UNSUPPORTED", "unknown")}


def test_dedupe_preserves_same_id_different_detail_and_no_id_different_net():
    base = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
            "item": "x", "category": "drc", "layer": "top",
            "x_mm": 1.0, "y_mm": 1.0, "source": "official"}
    fs = [dict(base, detail="msgA", global_index=31),
          dict(base, detail="msgB", global_index=31)]
    assert len(drc_bridge.dedupe_findings(fs)) == 2
    fs = [dict(base, detail="d", net="A"),
          dict(base, detail="d", net="B")]
    assert len(drc_bridge.dedupe_findings(fs)) == 2
