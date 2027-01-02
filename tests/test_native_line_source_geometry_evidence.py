"""Narrow source-only segment contract; all test boards here are invented.
Real private reciprocal-license inputs are not included in the code patch."""
import copy
import json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import native_line_evidence as m


def record(t, rid, body, i):
    return {"type": t, "id": rid, "inner": body, "ticket": i,
            "line_no": i + 1, "deleted": False}


def key(t, v):
    return json.dumps([t, v], separators=(",", ":"))


def doc(plane=False):
    uuid = "invented-board"
    r = [record("DOCHEAD", None, {"uuid": uuid, "docType": "PCB"}, 0)]
    for c in sorted(m.COPPER):
        role = ("TOP" if c == 1 else "BOTTOM" if c == 2 else
                "PLANE" if c == 15 and plane else "SIGNAL")
        name = "Top Layer" if c == 1 else "Bottom Layer" if c == 2 else "Inner" + str(c - 14)
        r.append(record("LAYER", key("LAYER", c), {
            "layerType": role, "layerName": name, "use": c in m.TARGET}, len(r)))
    for z, c in enumerate(m.TARGET):
        r.append(record("LAYER_PHYS", key("LAYER_PHYS", c),
                        {"thickness": 1, "zIndex": z}, len(r)))
    for c, role, name in [(3, "TOP_SILK", "Top Silkscreen Layer"),
                          (11, "OUTLINE", "Board Outline Layer")]:
        r.append(record("LAYER", key("LAYER", c), {
            "layerType": role, "layerName": name, "use": True}, len(r)))
    r.append(record("NET", key("NET", "my_net"), {}, len(r)))
    for j, layer in enumerate([1, 16, 2] if plane else [1, 15, 16, 2]):
        r.append(record("LINE", f"generic-{j}", {
            "layerId": layer, "netName": "my_net", "startX": -10 + j * 10,
            "startY": 2, "endX": 10 + j * 10, "endY": 2,
            "width": 5, "groupId": 0, "partitionId": "",
            "locked": False, "zIndex": -1}, len(r)))
    count = dict(Counter(a["type"] for a in r))
    return {"path": "generic#1", "kind": "pcb", "doc_type": "PCB",
            "uuid": uuid, "format": "epru2-log", "_records": r,
            "record_counts": dict(count), "resolved_counts": dict(count),
            "deleted_records": 0, "superseded_records": 0, "bad_lines": 0,
            "truncated": False}


def line(d):
    return next(q for q in d["_records"] if q["type"] == "LINE")


def recount(d):
    d["record_counts"] = d["resolved_counts"] = dict(Counter(q["type"] for q in d["_records"]))


def accepted(d):
    return m.source_evidence([d])


def conservative(x):
    assert x["status"] == "unknown" and x["candidate_only"] is True
    assert all(x[k] is False for k in (
        "feeds_coupon", "geometry_complete", "traces_complete", "nets_complete",
        "net_continuity_verified"))


def test_invented_source_segments_have_raw_and_mm_identity_and_no_authority():
    d = doc()
    x = accepted(d)
    conservative(x)
    assert x["candidate_segment_count"] == x["source_line_count"] == 4
    assert x["unresolved_line_count"] == 0
    assert x["segments"][0]["points_mm"] == [[-.254, .0508], [.254, .0508]]
    assert x["segments"][0]["width_mm"] == .127
    assert x["segments"][0]["source_id"] == ["invented-board", "generic-0"]
    assert x["segments"][0]["net_source_id"] == key("NET", "my_net")
    assert x["segments_sha256"] == m._line_receipt(x["segments"])
    assert not any(k in m.summary(x) for k in ("segments", "unresolved_line_records", "excluded_line_records"))


def test_modern_plane_without_lines_and_accounted_unrelated_tombstones():
    d = doc(plane=True)
    for k, v in (("NET", 1), ("PAD_NET", 2), ("RULE_SELECTOR", 1)):
        d["record_counts"][k] = d["record_counts"].get(k, 0) + v
    d["deleted_records"] = 4
    d["_deleted_key_evidence"] = [
        {"type":"NET","id":key("NET","removed-net")},
        {"type":"PAD_NET","id":json.dumps(["PAD_NET","removed-part","","removed-local-1"])},
        {"type":"PAD_NET","id":json.dumps(["PAD_NET","removed-part","","removed-local-2"])},
        {"type":"RULE_SELECTOR","id":json.dumps(["RULE_SELECTOR",["NET","removed-net"]])},
    ]
    x = accepted(d)
    conservative(x)
    assert x["candidate_segment_count"] == 3
    assert x["unrelated_tombstone_counts"] == {"NET": 1, "PAD_NET": 2, "RULE_SELECTOR": 1}


def test_bad_geometry_values_local_unknown_and_no_false_zero_segment():
    for field, val in (
        ("width", True), ("width", "6"), ("width", 0), ("width", -2),
        ("width", 10**500), ("startX", float("inf")), ("endY", float("nan")),
        ("startX", None), ("endX", "10"), ("endX", False),
        ("width", 1e-12), ("layerId", "1"), ("layerId", True),
        ("netName", False), ("netName", ""), ("netName", "absent"),
        ("groupId", True), ("groupId", 2), ("partitionId", "sub"),
        ("locked", True), ("zIndex", "1"),
    ):
        d = doc()
        line(d)["inner"][field] = val
        x = accepted(d)
        conservative(x)
        assert x["candidate_segment_count"] == 3, (field, val, x)
        assert x["unresolved_line_count"] == 1
        assert not any(v["record_id"] == "generic-0" for v in x["segments"])
    d = doc()
    i = line(d)["inner"]
    i.update(endX=i["startX"], endY=i["startY"])
    assert accepted(d)["unresolved_line_count"] == 1
    d = doc()
    i = line(d)["inner"]
    i.update(endX=i["startX"] + 1e-12, endY=i["startY"])
    assert accepted(d)["unresolved_line_records"][0]["reason"] == "geometry_below_candidate_coordinate_resolution"


def test_non_copper_outline_arc_and_plane_never_enter_source_tracks():
    d = doc(plane=True)
    for c in (3, 11, 15, 17):
        r = copy.deepcopy(line(d))
        r["id"] = f"extra-{c}"
        r["inner"]["layerId"] = c
        d["_records"].append(r)
    d["_records"].append(record("ARC", "my-arc", {}, 99))
    recount(d)
    x = accepted(d)
    conservative(x)
    assert x["candidate_segment_count"] == 3
    assert x["excluded_noncopper_line_count"] == 2
    assert x["unresolved_line_count"] == 2
    assert x["source_arc_records_unresolved"] == 1


def test_conflicts_history_layer_net_and_malformed_scope_fail_closed():
    mods = [
        lambda d: d.update(deleted_records=1),
        lambda d: d.update(superseded_records=1),
        lambda d: d.update(bad_lines=1),
        lambda d: d.update(truncated=True),
        lambda d: d["record_counts"].update(LINE=5),
        lambda d: d["_records"].append(record("NET", key("NET", "my_net"), {}, 99)),
        lambda d: d["_records"].append(record("LAYER", key("LAYER", 1), {}, 99)),
        lambda d: next(r["inner"] for r in d["_records"] if r["id"] == key("LAYER", 1)).update(layerId=True),
        lambda d: next(r["inner"] for r in d["_records"] if r["id"] == key("LAYER", 1)).update(enabled=False),
        lambda d: next(r["inner"] for r in d["_records"] if r["id"] == key("LAYER_PHYS", 15)).update(thickness=0),
        lambda d: next(r["inner"] for r in d["_records"] if r["id"] == key("LAYER", 3)).update(layerType=[]),
    ]
    for mod in mods:
        d = doc()
        n = len(d["_records"])
        mod(d)
        if len(d["_records"]) != n:
            recount(d)
        x = accepted(d)
        conservative(x)
        assert x["candidate_segment_count"] == 0
    d = doc()
    assert m.source_evidence([d], clean_input=False)["candidate_segment_count"] == 0
    assert m.source_evidence([d, copy.deepcopy(d)])["candidate_segment_count"] == 0
    d2 = copy.deepcopy(d)
    d2.update(kind="blob")
    assert m.source_evidence([d, d2])["candidate_segment_count"] == 0


def test_source_line_ids_duplicates_and_wrong_shape_never_accepted():
    d = doc()
    line(d)["id"] = "generic-1"
    x = accepted(d)
    assert x["candidate_segment_count"] == 2 and x["unresolved_line_count"] == 2
    d = doc()
    line(d)["inner"]["unknown_transform"] = None
    assert accepted(d)["unresolved_line_count"] == 1
    d = doc()
    d["_records"].append(record("DOCUMENT", "generic-0", {}, 100))
    recount(d)
    assert accepted(d)["unresolved_line_count"] == 1


def test_unique_active_inner_display_alias_does_not_supply_net_or_stack():
    d = doc()
    def layer(document, code, kind="LAYER"):
        return next(r["inner"] for r in document["_records"] if r["id"] == key(kind, code))
    layer(d, 15)["layerName"] = "alternate display alias"
    layer(d, 16)["layerName"] = "power-colored display"
    x = accepted(d)
    conservative(x)
    assert x["candidate_segment_count"] == 4 and x["physical_stack_verified"] is False
    assert x["source_active_inner_layer_aliases"] == [
        {"layer_code": 15, "display_alias": "alternate display alias"},
        {"layer_code": 16, "display_alias": "power-colored display"}]
    assert x["segments"][1]["layer"] == "alternate display alias"
    assert x["segments"][1]["net"] == "my_net"
    for code, kind, changes in [
        (16, "LAYER", {"layerName": "ALTERNATE DISPLAY ALIAS"}),
        (3, "LAYER", {"layerName": "alternate display alias"}),
        (1, "LAYER", {"layerName": "outer alias"}),
        (17, "LAYER", {"layerName": "disabled alias"}),
        (15, "LAYER", {"used": False}),
        (15, "LAYER", {"layerType": "GROUND"}),
        (15, "LAYER", {"layerId": 16}),
        (15, "LAYER", {"use": False}),
        (15, "LAYER_PHYS", {"thickness": 0}),
        (15, "LAYER_PHYS", {"zIndex": 8}),
        (15, "LAYER_PHYS", {"material": "unverified metal"}),
    ]:
        q = copy.deepcopy(d)
        layer(q, code, kind).update(changes)
        bad = accepted(q)
        conservative(bad)
        assert bad["candidate_segment_count"] == 0, (code, kind, changes)


def _migrated_suture_fixture():
    d = doc()
    source = d["_records"]
    body = dict(partitionId="", groupId=0, netName="my_net", ruleName="",
                viaType="SUTURE", centerX=11, centerY=-45,
                holeDiameter=10, viaDiameter=20, topSolderExpansion=None,
                bottomSolderExpansion=None, locked=False, unusedInnerLayers=[])
    for j, (rid, fields) in enumerate([
        ("0123456789abcdef", {}),
        ("fedcba9876543210", {"viaType": "NORMAL", "centerX": 21}),
        ("e100", {"zIndex": 100, "centerX": 31}),
        ("e101", {"centerX": 41}),
    ]):
        source.append(record("VIA", rid, dict(body, **fields), len(source)))
    recount(d)
    return d


def _serialize_fixture(tmp_path, document):
    import zipfile
    import eprj3_parser as parser
    p = tmp_path / "invented_mixed_native.epro2"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("invented.epru", "".join(json.dumps({
            "type": r["type"], "id": r["id"], "ticket": r["ticket"]}) + "||" +
            json.dumps(r["inner"]) + "|\n" for r in document["_records"]))
    return parser.parse_project(p)


def test_migrated_suture_nominal_receipt_deduplicates_main_identity(tmp_path):
    d = _migrated_suture_fixture()
    ir = _serialize_fixture(tmp_path, d)
    main = ir["vias"]
    assert [r["id"] for r in main] == ["0123456789abcdef", "fedcba9876543210"]
    e = ir[m.MIGRATED_SUTURE_FIELD]
    assert e["status"] == "unknown" and e["candidate_only"] is True
    assert not e["feeds_coupon"] and not e["feeds_main_via_geometry"]
    assert not e["geometry_complete"] and not e["plating_verified"] and not e["via_span_verified"]
    assert (e["source_via_count"], e["existing_main_source_identity_count"],
            e["candidate_via_count"], e["covered_source_identity_union_count"]) == (4,2,2,4)
    assert e["uncovered_source_via_record_count"] == e["unresolved_via_count"] == 0
    assert [(r["record_id"], r["source_z_index_present"]) for r in e["vias"]] == [
        ("e100", True), ("e101", False)]
    assert all(r["plated"] is None and r["via_span"]["span_unknown"] for r in e["vias"])
    assert e["vias"][0]["center_mm"] == [.7874, -1.143]
    assert e["vias"][0]["hole_diameter_mm"] == .254
    assert ir["geometry_complete"] is False and ir["board"]["layers"] is None
    assert "vias" not in m.migrated_suture_summary(e)
    assert e["covered_source_identity_union_sha256"] == m._line_receipt(sorted(
        [r["id"] for r in main] + ["e100", "e101"]))


def test_migrated_suture_invalid_or_ambiguous_candidate_not_promoted(tmp_path):
    d = _migrated_suture_fixture()
    for changes in [
        {"zIndex": 101}, {"zIndex": None}, {"zIndex": True}, {"holeDiameter": 0},
        {"viaDiameter": 9}, {"centerY": "10"}, {"centerX": 11}, {"netName": "invented-undeclared"},
        {"ruleName": "some-other-layer-rule"}, {"layerId": 15}, {"unusedInnerLayers": [15]},
        {"groupId": False}, {"partitionId": None}, {"locked": True}, {"plated": True}
    ]:
        q = copy.deepcopy(d)
        next(r["inner"] for r in q["_records"] if r["id"] == "e100").update(changes)
        ir = _serialize_fixture(tmp_path, q)
        e = ir[m.MIGRATED_SUTURE_FIELD]
        assert e["candidate_via_count"] == 1, changes
        # Duplicate center also invalidates the preexisting hex SUTURE
        # under its unchanged center guard; both identities stay uncovered.
        assert e["uncovered_source_via_record_count"] == (2 if changes == {"centerX": 11} else 1), changes
        assert e["vias"][0]["record_id"] == "e101" and ir["geometry_complete"] is False
    q = copy.deepcopy(d)
    q["_records"].append(record("STRING", "e100", {}, len(q["_records"])))
    recount(q)
    # Native log resolution detects cross-kind reused identity/history;
    # the complete snapshot is rejected, not repaired by row selection.
    ir = _serialize_fixture(tmp_path, q)
    assert m.MIGRATED_SUTURE_FIELD not in ir
    assert ir[m.FIELD]["candidate_segment_count"] == 0 and ir["geometry_complete"] is False
    # A non-unique physical role is not validated by the candidate itself.
    q = copy.deepcopy(d)
    next(r["inner"] for r in q["_records"] if r["id"] == key("LAYER_PHYS",15))["thickness"] = 0
    ir = _serialize_fixture(tmp_path, q)
    assert m.MIGRATED_SUTURE_FIELD not in ir and len(ir["vias"]) == 2



def test_closed_line_tombstone_semantic_keys_reject_spaces_or_live_conflicts():
    d = _migrated_suture_fixture()
    d["record_counts"] = dict(d["record_counts"])
    # A prior exact count is no longer enough absent the private raw ledger.
    d["deleted_records"] = 1
    d["record_counts"]["NET"] += 1
    assert accepted(d)["candidate_segment_count"] == 0
    d["_deleted_key_evidence"] = [{"type":"NET","id":json.dumps(["NET","my_net"])}]
    bad = accepted(d)
    assert bad["candidate_segment_count"] == 0
    assert "unverified_or_conflicting_tombstone_semantic_keys" in bad["unknown_reasons"]
    d["_deleted_key_evidence"][0]["id"] = json.dumps(["NET","removed-net"])
    ok = accepted(d)
    assert ok["candidate_segment_count"] == 4
    # H1 known REGION-selector key form stays valid as a disjoint tombstone;
    # duplicate semantic keys across whitespace and a live alias still reject.
    d["deleted_records"] = 1
    d["record_counts"]["NET"] -= 1
    d["record_counts"]["RULE_SELECTOR"] = 1
    rk = ["RULE_SELECTOR",["REGION","1234567890abcdef"]]
    d["_deleted_key_evidence"] = [{"type":"RULE_SELECTOR","id":json.dumps(rk)}]
    assert accepted(d)["candidate_segment_count"] == 4
    d["_records"].append(record("RULE_SELECTOR",json.dumps(rk,separators=(",",":")),{},90))
    d["resolved_counts"]["RULE_SELECTOR"] = 1
    d["record_counts"]["RULE_SELECTOR"] = 2
    assert accepted(d)["candidate_segment_count"] == 0
    # Unknown nested selector forms cannot pass the narrow evidence scope.
    d["_records"].pop();d["resolved_counts"].pop("RULE_SELECTOR")
    d["record_counts"]["RULE_SELECTOR"] = 1
    d["_deleted_key_evidence"] = [{"type":"RULE_SELECTOR","id":json.dumps(["RULE_SELECTOR",["AND",["NET","n"],["LAYER",15]]])}]
    assert accepted(d)["candidate_segment_count"] == 0
