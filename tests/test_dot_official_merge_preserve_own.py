"""Actual mixed reports must not silently erase self-owned finding instances."""
import copy
import json
from pathlib import Path
import sys
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge


def _leaf(gi=31, severity="error", **more):
    row = {"errorType": "Clearance", "errorObjType": "Track",
           "errorInfo": "anonymous same diagnostic", "globalIndex": gi,
           "pos": {"x": 100, "y": 200},
           "objs": [{"uuid": "anonymous-track"}], "severity": severity}
    row.update(more)
    return row


def _raw(*rows):
    return {"passed": False, "details": [{"name": "Clearance Error",
            "count": len(rows), "list": list(rows)}]}


def _normalize(raw):
    return drc_bridge.normalize_official_findings(raw, strict_json=True,
                                                   for_merge=True)


def _assert_no_private_marker(rows):
    assert not any("_official_merge_raw_sha256" in row
                   or "_official_merge_source_scope" in row
                   for row in rows), rows


def test_pending_unsupported_and_green_never_erase_own_rows():
    own = [{"level": "unknown", "rule_id": "SMT-PITCH-CANDIDATE",
            "item": "封装几何间距候选 · " + ref, "detail": "same evidence",
            "coupon_impact": "unknown"} for ref in ("C1", "C2", "U1")]
    own += [dict(own[0]), {"level": "red", "rule_id": "LOCAL-A",
                           "category": "clearance", "x_mm": 2, "y_mm": 3},
            {"level": "yellow", "rule_id": "LOCAL-B",
             "category": "clearance", "x_mm": 2, "y_mm": 3}]
    for official in (
        drc_bridge.check_official_drc(probe_result={"available": False,
            "reason": "synthetic unavailable probe"}),
        drc_bridge.check_official_drc(probe_result={"available": True,
            "path": "synthetic", "reason": "synthetic pending probe"}),
        _normalize({"audit_placeholder": "synthetic unrecognized"}),
        _normalize({"passed": True, "details": []}), [],
    ):
        assert drc_bridge.merge_official_findings(own, official) == own + official


def test_exact_same_native_leaf_only_dedupes_and_no_fingerprint_leaks():
    row = _leaf()
    raw = _raw(row, copy.deepcopy(row))
    normalized = _normalize(raw)
    ordinary = drc_bridge.normalize_official_findings(raw, strict_json=True)
    assert len(ordinary) == len(normalized) == 2
    assert all("_official_merge_raw_sha256" not in row for row in ordinary)
    assert all("_official_merge_raw_sha256" in row for row in normalized)
    # Even similar declared own coordinates/index cannot prove shared identity.
    local = {"level": "red", "rule_id": "DFM-X", "category": "clearance",
             "global_index": 31, "pos": {"x": 100, "y": 200}}
    out = drc_bridge.merge_official_findings([local], normalized)
    assert out == [local, ordinary[0]]
    _assert_no_private_marker(out)
    # Historical direct API stays unchanged and no raw provenance is guessed.
    assert drc_bridge.merge_official_findings([], ordinary) == ordinary


def test_same_idx_different_raw_unshown_or_public_evidence_not_deduped():
    row = _leaf()
    variants = [dict(row, globalIndex=32),
                dict(row, errorInfo="other"),
                dict(row, severity="warning"),
                dict(row, pos={"x": 100.001, "y": 200}),
                dict(row, objs=[{"uuid": "other-obj"}]),
                dict(row, opaque_identity_extra="not rendered")]
    for changed in variants:
        raw = _raw(row, changed)
        normalized = _normalize(raw)
        ordinary = drc_bridge.normalize_official_findings(raw)
        assert len(normalized) == len(ordinary) == 2
        assert drc_bridge.merge_official_findings([], normalized) == ordinary
        # Once an index's evidence conflicts, do not delete repeats of it.
        raw = _raw(row, changed, row)
        expected = drc_bridge.normalize_official_findings(raw)
        if changed.get("globalIndex") == 31:
            assert drc_bridge.merge_official_findings([], _normalize(raw)) == expected


def test_missing_invalid_conflicting_truncated_index_or_unknown_batch_preserved():
    original = _leaf()
    for row in [dict(original, globalIndex=None), dict(original, globalIndex=True),
                dict(original, globalIndex=-1), dict(original, globalIndex="31"),
                dict(original, global_index=32),
                dict(original, errorInfo="x"*600),
                dict(original, objs=[{"uuid": str(i)} for i in range(51)])]:
        raw = _raw(row, copy.deepcopy(row))
        assert drc_bridge.merge_official_findings([], _normalize(raw)) == \
            drc_bridge.normalize_official_findings(raw)
    raw = _raw(original, original)
    raw["details"][0]["count"] = 3  # known red rows plus mismatch gray
    rows = drc_bridge.normalize_official_findings(raw)
    assert len(rows) == 3 and any(r["level"] == "unknown" for r in rows)
    assert drc_bridge.merge_official_findings([], _normalize(raw)) == rows


def _run_foc(args):
    board = ROOT / "benchmark/samples/simplefoc-shield-v4-epro2-2a5743bc/SimpleFOCShield_v4.epro2"
    p = subprocess.run([sys.executable, "-B", str(ROOT / "couponguard.py"),
                        str(board), "--layers", "4", "--solder-mask", "green",
                        "--surface-finish", "OSP", "--board-thickness", "1.6",
                        "--quantity", "5", "--json", "--bill", *args],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 3, (p.returncode, p.stdout[-1000:], p.stderr)
    return json.loads(p.stdout[p.stdout.rfind("\n{")+1:])


def test_public_foc_same_original_with_unsupported_official_keeps_25_instances():
    base = _run_foc([])
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "anonymous-unsupported.json"
        f.write_text(json.dumps({"audit_placeholder": "synthetic unsupported envelope"}))
        with_bridge = _run_foc(["--official-drc-json", str(f)])
    findings = base["findings"]
    assert len(findings) == 35
    pitch = [f for f in findings if f["rule_id"] == "SMT-PITCH-CANDIDATE"]
    assert len(pitch) == len({f["item"] for f in pitch}) == 25
    assert with_bridge["findings"][:len(findings)] == findings
    assert len(with_bridge["findings"]) == len(findings) + 1
    assert with_bridge["findings"][-1]["rule_id"] == "OFFICIAL-UNKNOWN"
    assert with_bridge["extraction"] == base["extraction"]
    _assert_no_private_marker(with_bridge["findings"])



def test_multiple_reports_and_unknown_wrapper_never_share_global_index():
    leaf = _leaf(19)
    a = dict(_raw(leaf), report_id="report-A", board_id="board-A")
    b = dict(_raw(leaf), report_id="report-B", board_id="board-B")
    c = dict(_raw(leaf), report_id="report-B", board_id="board-A")
    for raw in ([a, b], {"results": [a, b]}, [a, c],
                {"result": _raw(leaf, leaf)},
                dict(_raw(leaf, leaf), extra_wrapper={"reports": [a,b]})):
        ordinary = drc_bridge.normalize_official_findings(raw)
        merged = drc_bridge.merge_official_findings([], _normalize(raw))
        assert merged == ordinary, (raw, merged, ordinary)
        assert len([f for f in merged if f["level"] == "red"]) == 2
        _assert_no_private_marker(merged)
    # A single identified native report can still collapse exact copies within
    # its own direct classification list; different raw normalize calls cannot.
    single = dict(_raw(leaf, leaf), report_id="report-A", board_id="board-A")
    merged = drc_bridge.merge_official_findings([], _normalize(single))
    assert len(merged) == 1 and merged[0]["global_index"] == 19
    separate = _normalize(a) + _normalize(b)
    assert len(drc_bridge.merge_official_findings([], separate)) == 2


def test_same_named_classification_lists_distinct_scope_or_unknown_identity():
    leaf = _leaf(19)
    node = _raw(leaf)["details"][0]
    for cats in ([node, copy.deepcopy(node)],
                 [dict(node, report_id="A"), dict(node, report_id="B")],
                 [dict(node, board_id="A"), dict(node, board_id="B")]):
        raw = {"passed": False, "details": cats}
        ordinary = drc_bridge.normalize_official_findings(raw)
        merged = drc_bridge.merge_official_findings([], _normalize(raw))
        assert merged == ordinary
        assert len([f for f in merged if f["level"] == "red"]) == 2
        _assert_no_private_marker(merged)
    # Complete raw duplicates within each of two distinct native lists may
    # collapse locally; the same GI in the other list is not the same identity.
    other = dict(leaf, objs=[{"uuid": "other-source-track"}])
    raw = {"passed": False, "details": [_raw(leaf, leaf)["details"][0],
                                        _raw(other, other)["details"][0]]}
    merged = drc_bridge.merge_official_findings([], _normalize(raw))
    assert len(merged) == 2
    assert {x["objs"][0]["uuid"] for x in merged} == {
        "anonymous-track", "other-source-track"}
    _assert_no_private_marker(merged)


def test_leaf_extra_report_identity_not_merged_even_same_raw():
    leaf = _leaf(19, report_id="unbound-other-report")
    raw = _raw(leaf, leaf)
    ordinary = drc_bridge.normalize_official_findings(raw)
    assert len(ordinary) == 2
    assert drc_bridge.merge_official_findings([], _normalize(raw)) == ordinary
