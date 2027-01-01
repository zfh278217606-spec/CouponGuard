"""v1.99.51（dot 02:38 DRC 真实 218 矩阵自回放）：角色/身份/独立证据边界。"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402

LEAF31 = {"severity": "error", "type": "clearance",
          "description": "independent clearance", "globalIndex": 31,
          "layer": "top", "net": "A"}
AFFECTED9 = {"severity": "error", "type": "clearance",
             "description": "affected object metadata", "globalIndex": 9,
             "layer": "top", "net": "A"}


def _levels(rows):
    return dict(Counter(f["level"] for f in rows if str(
        f.get("rule_id", "")).startswith("OFFICIAL-")))


def test_explicit_ok_true_empty_details_stays_green_and_empty_value_gray():
    rows = drc_bridge.normalize_official_findings(
        {"ok": True, "details": []})
    assert [f["level"] for f in rows] == ["green"]
    for raw in ({"status": "ok", "globalIndex": 7, "value": []},
                {"status": "ok", "globalIndex": 7, "value": {}}):
        rows = drc_bridge.normalize_official_findings(raw)
        assert rows and all(f["level"] == "unknown" for f in rows), raw
        assert not any(f["level"] == "green" for f in rows), raw


def test_report_root_errorinfo_job_metadata_preserves_child_red():
    rows = drc_bridge.normalize_official_findings({
        "status": "ok", "type": "report", "errorInfo": "job info",
        "globalIndex": 7, "details": [LEAF31]})
    assert _levels(rows) == {"red": 1}
    assert any(f.get("global_index") == 31 for f in rows)
    assert not any(f["level"] == "green" for f in rows)


def test_null_error_type_preserves_child_red_plus_unknown_identity():
    rows = drc_bridge.normalize_official_findings({
        "status": "ok", "errorType": None, "globalIndex": 7,
        "details": [LEAF31]})
    assert _levels(rows) == {"red": 1, "unknown": 1}
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert not any(f["level"] == "green" for f in rows)


def test_typed_leaf_details_errors_affected_metadata_not_false_red():
    for key in ("details", "errors"):
        warn = {"severity": "warning", "type": "track_dangling",
                "description": "warning", "globalIndex": 34,
                "layer": "top", "net": "A", key: [AFFECTED9]}
        rows = drc_bridge.normalize_official_findings(warn)
        assert _levels(rows) == {"yellow": 1}, key
        assert any(f.get("global_index") == 34 for f in rows), key
        assert not any(f["level"] == "red" for f in rows), key
        red = {"severity": "error", "type": "clearance",
               "description": "actual red", "globalIndex": 31,
               "layer": "top", "net": "A", key: [AFFECTED9]}
        rows = drc_bridge.normalize_official_findings(red)
        assert _levels(rows) == {"red": 1}, key
        assert any(f.get("global_index") == 31 for f in rows), key
        assert not any(f.get("global_index") == 9 for f in rows), key


def test_status_error_and_conflicting_containers_preserve_child_red():
    rows = drc_bridge.normalize_official_findings({
        "status": "ok", "globalIndex": 7, "error": "job error",
        "details": [LEAF31]})
    assert _levels(rows) == {"red": 1, "unknown": 1}
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    rows = drc_bridge.normalize_official_findings({
        "status": "ok", "globalIndex": 7, "errors": [LEAF31],
        "findings": []})
    assert _levels(rows) == {"red": 1, "unknown": 1}
    assert any(f["rule_id"] == "OFFICIAL-DRC-CONFLICT" for f in rows)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)


def test_details_red_with_empty_sibling_findings_adds_conflict():
    rows = drc_bridge.normalize_official_findings({
        "status": "ok", "globalIndex": 7, "details": [LEAF31],
        "findings": []})
    assert _levels(rows) == {"red": 1, "unknown": 1}
    assert any(f["rule_id"] == "OFFICIAL-DRC-CONFLICT" for f in rows)
    assert any(f.get("global_index") == 31 for f in rows)


def test_unsupported_index_only_no_false_red_and_provider_index_report_gray():
    rows = drc_bridge.normalize_official_findings({
        "kicad_version": "10.0.8", "violations": [{"globalIndex": 31}],
        "unconnected_items": [], "schematic_parity": []})
    assert _levels(rows) == {"unknown": 1}
    assert not any(f["level"] == "red" for f in rows)
    rows = drc_bridge.normalize_official_findings({
        "provider": "unknown", "severity": "error",
        "description": "job error", "globalIndex": 7})
    assert _levels(rows) == {"unknown": 1}
    assert not any(f["level"] == "red" for f in rows)


def test_dual_index_conflict_preserves_red_and_values():
    rows = drc_bridge.normalize_official_findings({
        "severity": "error", "type": "clearance",
        "description": "known independent red", "globalIndex": 31,
        "layer": "top", "net": "A", "global_index": 32})
    assert _levels(rows) == {"red": 1, "unknown": 1}
    red = [f for f in rows if f["level"] == "red"][0]
    assert red.get("global_index") is None
    unk = [f for f in rows if f["level"] == "unknown"][0]
    assert unk.get("global_index_conflict") is True
    assert unk.get("global_index_values") == [31, 32]
    assert unk.get("global_index") is None


def test_same_coordinate_distinct_objs_and_51st_tail_not_merged():
    rows = drc_bridge.normalize_official_findings({
        "kicad_version": "10.0.8", "violations": [
            {"severity": "error", "type": "clearance",
             "description": "anonymous", "layer": "top", "net": "A",
             "x_mm": 10.002, "y_mm": 5, "objs": [{"uuid": "A"}]},
            {"severity": "error", "type": "clearance",
             "description": "anonymous", "layer": "top", "net": "A",
             "x_mm": 10.002, "y_mm": 5, "objs": [{"uuid": "B"}]}],
        "unconnected_items": [], "schematic_parity": []})
    rows = drc_bridge.dedupe_findings(rows)
    assert _levels(rows) == {"red": 2, "unknown": 1}
    base = dict(LEAF31, x_mm=10.002, y_mm=5)
    objs = [{"uuid": f"anon-{i}"} for i in range(50)]
    rows = drc_bridge.dedupe_findings(
        drc_bridge.normalize_official_findings({
            "kicad_version": "10.0.8", "violations": [
                dict(base, objs=objs + [{"uuid": "tail-A"}]),
                dict(base, objs=objs + [{"uuid": "tail-B"}])],
            "unconnected_items": [], "schematic_parity": []}))
    assert _levels(rows) == {"red": 2, "unknown": 1}
