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
