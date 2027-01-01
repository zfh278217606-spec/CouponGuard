"""v1.99.5（dot 01:05 继承边界）：provider 无 type 报告头不误红；同 ID/detail 不同 objs 不合并。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _pairs(rows):
    return {(f["rule_id"], f["level"]) for f in rows}


def test_provider_only_report_root_error_and_warning_gray_not_red():
    for sev in ("error", "warning"):
        rows = drc_bridge.normalize_official_findings({
            "provider": "unknown", "severity": sev,
            "description": "report job failed"})
        assert rows and all(f["level"] == "unknown" for f in rows), sev
        assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)
        assert not any(f["level"] == "red" for f in rows), sev

    rows = drc_bridge.normalize_official_findings({
        "provider": "unknown", "severity": "error",
        "description": "failed",
        "errors": [{"severity": "error", "type": "clearance",
                    "globalIndex": 31, "description": "real"}]})
    assert ("OFFICIAL-CLEARANCE", "red") in _pairs(rows)
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in _pairs(rows)


def test_drc_same_id_same_detail_different_objs_not_merged():
    base = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
            "item": "x", "detail": "same", "category": "drc",
            "layer": "top", "x_mm": 1.0, "y_mm": 1.0,
            "global_index": 31, "source": "official"}
    fs = [dict(base, objs=[{"designator": "R1"}]),
          dict(base, objs=[{"designator": "R2"}])]
    assert len(drc_bridge.dedupe_findings(fs)) == 2
    same = [dict(base, objs=[{"designator": "R1"}]),
            dict(base, objs=[{"designator": "R1"}])]
    assert len(drc_bridge.dedupe_findings(same)) == 1
