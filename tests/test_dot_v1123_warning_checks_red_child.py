"""v1.99.28（dot 02:04 DRC）：warning typed+index 叶 checks/list 内带 errorType 身份的独立红 child 不整根吞成 yellow；无 errorType affected 不冒红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_warning_checks_list_error_identity_child_preserves_red():
    for key in ("checks", "list"):
        raw = {"severity": "warning", "type": "track_dangling",
               "globalIndex": 34, "description": "w",
               key: [{"type": "clearance", "errorType": "Clearance Error",
                      "globalIndex": 31, "description": "real"}]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert any(f["level"] == "yellow" and f.get("global_index") == 34
                   for f in rows), key


def test_warning_checks_affected_without_error_type_stays_no_red():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "severity": "error", "type": "clearance",
               "globalIndex": 9, "description": "affected"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert not any(f["level"] == "red" for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_explicit_red_error_type_without_type_preserved():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "severity": "error", "errorType": "Clearance Error",
               "globalIndex": 31, "description": "real"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_error_type_only_child_preserves_red():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "checks": [{
               "errorType": "Clearance Error", "globalIndex": 31}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_warning_checks_explicit_red_layer_net_child_without_error_type_preserved():
    for key in ("checks", "list"):
        raw = {"severity": "warning", "type": "track_dangling",
               "globalIndex": 34, "description": "w", key: [{
                   "severity": "error", "type": "clearance",
                   "description": "independent clearance",
                   "globalIndex": 31, "layer": "top", "net": "A"}]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert any(f["level"] == "yellow" and f.get("global_index") == 34
                   for f in rows), key
        assert not any(f.get("global_index") == 9 for f in rows), key


def test_warning_items_unsupported_marker_still_preserves_red_child():
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w", "items": [{
               "severity": "error", "type": "clearance",
               "description": "independent clearance",
               "globalIndex": 31, "layer": "top", "net": "A"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED"
               and f["level"] == "unknown" for f in rows)


def test_ok_status_root_checks_items_list_red_child_not_whole_board_green():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    for key in ("checks", "list", "items"):
        raw = {"status": "ok", "severity": "ok",
               "description": "report executed successfully",
               "globalIndex": 7, key: [child]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert not any(f["level"] == "green" for f in rows), key
        assert any(f["level"] == "unknown" and f.get("global_index") == 7
                   for f in rows), key


def test_bare_empty_result_containers_not_green_except_public_controls():
    for raw in ({"findings": []}, {"items": []}, {"details": []},
                {"list": []}, {"checks": []},
                {"status": "ok", "errors": []},
                {"ok": True, "findings": []},
                {"ok": True, "errors": []},
                {"ok": True, "checks": []},
                {"status": "ok", "severity": "ok", "description": "x",
                 "globalIndex": 7, "findings": []},
                {"status": "ok", "severity": "ok", "description": "x",
                 "globalIndex": 7, "errors": []}):
        rows = drc_bridge.normalize_official_findings(raw)
        assert rows and all(f["level"] == "unknown" for f in rows), raw
    for raw in ({"violations": []}, {"errors": []},
                {"passed": True, "details": []}):
        rows = drc_bridge.normalize_official_findings(raw)
        assert rows and all(f["level"] == "green" for f in rows), raw


def test_ok_root_checks_mapping_red_child_not_green():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    for checks in ({"items": [child]}, {"31": child}):
        raw = {"status": "ok", "severity": "ok",
               "description": "report executed successfully",
               "globalIndex": 7, "checks": checks}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), checks
        assert not any(f["level"] == "green" for f in rows), checks
        assert any(f["level"] == "unknown" and f.get("global_index") == 7
                   for f in rows), checks


def test_warning_checks_mapping_nested_red_child_preserves_red():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    raw = {"severity": "warning", "type": "track_dangling",
           "globalIndex": 34, "description": "w",
           "checks": {"items": [child]}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert any(f["level"] == "yellow" and f.get("global_index") == 34
               for f in rows)


def test_minimal_ok_root_dict_mapping_red_child_preserved():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    for key in ("checks", "items", "list", "findings"):
        raw = {"status": "ok", "globalIndex": 7, key: {"31": child}}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert not any(f["level"] == "green" for f in rows), key
    raw = {"checks": {"31": child}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert not any(f["level"] == "green" for f in rows)


def test_ok_root_checks_dict_malformed_or_empty_values_not_green():
    for checks in ({"31": []}, {"31": 1}, {"foo": {"bar": []}}):
        raw = {"status": "ok", "severity": "ok", "description": "x",
               "globalIndex": 7, "checks": checks}
        rows = drc_bridge.normalize_official_findings(raw)
        assert rows and not any(f["level"] == "green" for f in rows), checks
        assert any(f["level"] == "unknown" for f in rows), checks


def test_passed_true_with_checks_dict_explicit_red_not_green():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    raw = {"passed": True, "details": [], "checks": {"31": child}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert not any(f["level"] == "green" for f in rows)
    assert any(f.get("rule_id") == "OFFICIAL-DRC-PASSED-MISMATCH"
               and f["level"] == "unknown" for f in rows)


def test_passed_false_details_empty_checks_dict_red_preserved():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    for key in ("checks", "items"):
        raw = {"passed": False, "details": [], key: {"31": child}}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert not any(f["level"] == "green" for f in rows), key
        assert any(f.get("rule_id") == "OFFICIAL-DRC-PASSED-MISMATCH"
                   and f["level"] == "unknown" for f in rows), key


def test_failed_status_details_empty_checks_dict_red_preserved():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    raw = {"status": "failed", "details": [], "checks": {"31": child}}
    rows = drc_bridge.normalize_official_findings(raw)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows)
    assert not any(f["level"] == "green" for f in rows)
    assert any(f.get("rule_id") == "OFFICIAL-DRC-STATUS-ERROR"
               and f["level"] == "unknown" for f in rows)


def test_status_ok_details_empty_checks_red_preserved():
    child = {"severity": "error", "type": "clearance",
             "description": "independent clearance", "globalIndex": 31,
             "layer": "top", "net": "A"}
    for key, value in (("checks", {"31": child}), ("checks", [child]),
                       ("items", {"31": child})):
        raw = {"status": "ok", "details": [], key: value}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert not any(f["level"] == "green" for f in rows), key
        assert any(f["level"] == "unknown" for f in rows), key


def test_drc_matrix_all_roots_containers_preserve_red_and_no_ok_green():
    red_geo = {"severity": "error", "type": "clearance",
               "description": "independent clearance", "globalIndex": 31,
               "layer": "top", "net": "A"}
    strong = {"errorType": "Clearance Error", "globalIndex": 31,
              "description": "x"}
    roots = (
        ("full_ok", lambda k, v: {"status": "ok", "severity": "ok",
                                  "description": "x", "globalIndex": 7,
                                  k: v}),
        ("min_ok", lambda k, v: {"status": "ok", "globalIndex": 7, k: v}),
        ("warn", lambda k, v: {"severity": "warning",
                               "type": "track_dangling", "globalIndex": 34,
                               "description": "w", k: v}),
        ("passed_true", lambda k, v: {"passed": True, "details": [], k: v}),
        ("passed_false", lambda k, v: {"passed": False, "details": [], k: v}),
        ("failed", lambda k, v: {"status": "failed", "details": [], k: v}),
        ("bare", lambda k, v: {k: v}),
    )
    for _rn, rf in roots:
        for key in ("checks", "list", "items", "findings", "errors", "results"):
            for child in (red_geo, strong):
                for value in ([child], {"31": child}, {"items": [child]}):
                    rows = drc_bridge.normalize_official_findings(
                        rf(key, value))
                    assert any(f["level"] == "red"
                               and f.get("global_index") == 31
                               for f in rows), (_rn, key, child, value)
                    if _rn in ("full_ok", "min_ok"):
                        assert not any(f["level"] == "green" for f in rows), \
                            (_rn, key, child, value)
