"""v1.99.3（dot 01:04 追加）：SMB 不完整保局部测量/有符号零同一物理对；DRC snake alias/同位置不同消息。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402
import drc_bridge  # noqa: E402


def _op(i, x, y=0.0):
    return {"id": i, "side": "top", "x_mm": x, "y_mm": y,
            "radius_mm": 0.3, "expansion_mm": 0.05}


def test_smb_incomplete_threshold_conflict_keeps_measured_gray():
    T = {"DFM-SMB-01": {"threshold_mm": 0.01, "value": 0.1,
                        "verified": True}}
    rows = [r for r in dfm.check_dfm(
        {"mask_openings": [_op("A", 0.0), _op("B", 0.75)],
         "geometry_complete": False}, T)
        if r["rule_id"] == "DFM-SMB-01"]
    assert rows and all(r["level"] == "unknown" for r in rows)
    assert any("0.0500" in r["detail"] for r in rows)


def test_smb_signed_zero_alias_same_physical_pair_counts_once():
    T = {"DFM-SMB-01": {"threshold_mm": 0.1, "verified": True}}
    a = [_op("A", 0.0), _op("B", 0.75)]
    b = [_op("A", -0.0), _op("B", 0.75)]
    rows = [r for r in dfm.check_dfm(
        {"mask_openings": a, "solder_mask_openings": b}, T)
        if r["rule_id"] == "DFM-SMB-01"]
    assert len(rows) == 1 and rows[0]["level"] == "red"
    assert "唯一物理配对" in rows[0]["detail"]
    assert "来源记录对 2" in rows[0]["detail"]


def test_drc_snake_global_index_and_same_pos_different_official_message():
    raw = [{"severity": "error", "type": "clearance",
            "global_index": 31, "description": "snake"}]
    rows = drc_bridge.normalize_official_findings(raw)
    assert rows[0]["global_index"] == 31

    base = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
            "item": "x", "category": "drc", "layer": "top",
            "x_mm": 1.0, "y_mm": 1.0, "net": "A", "source": "official"}
    fs = [dict(base, detail="msgA"), dict(base, detail="msgB")]
    assert len(drc_bridge.dedupe_findings(fs)) == 2
    # 自有 vs 官方仍合并且官方优先。
    own = {"level": "red", "rule_id": "DFM-TRC-001", "item": "x",
           "detail": "own", "category": "drc", "layer": "top",
           "x_mm": 1.0, "y_mm": 1.0, "net": "A"}
    merged = drc_bridge.dedupe_findings([own, dict(base, detail="off")])
    assert len(merged) == 1 and merged[0]["source"] == "official"
