"""Source-only straight copper segment evidence for a narrow epru2 layout.

Actual public CAD/CAM calibration exists for two explicit four-layer designs
using direct board coordinates. It is not per-input CAM verification, a joined
trace path, connectivity, complete geometry, stack, or coupon authority.
No raw third-party fixture or data are embedded in this module.
"""
import hashlib
import json
import math
import re
from collections import Counter

FIELD = "native_line_source_geometry_evidence"
LEGACY_VIA_FIELD = "native_legacy_via_source_geometry_evidence"
MIGRATED_SUTURE_FIELD = "native_unrepresented_suture_via_source_geometry_evidence"
_LEGACY_VERSION = "3.2.206"
_LEGACY_LAYOUT = "epru2-3.2.206-legacy-eid"
COPPER = {1, 2, *range(15, 47)}
TARGET = [1, 15, 16, 2]
TOMBSTONE_TYPES = {"NET", "PAD_NET", "RULE_SELECTOR"}
KNOWN_NONCOPPER = {"OUTLINE", "TOP_SILK", "BOT_SILK", "TOP_PASTE_MASK",
                   "BOT_PASTE_MASK", "TOP_SOLDER_MASK", "BOT_SOLDER_MASK",
                   "DOCUMENT", "TOP_ASSEMBLY", "BOT_ASSEMBLY",
                   "MECHANICAL", "DRILL_DRAWING", "HOLE"}
LINE_KEYS = {"partitionId", "groupId", "netName", "layerId", "startX",
             "startY", "endX", "endY", "width", "locked", "zIndex"}
MAX_ROWS = 100_000
MAX_LINES = 10_000
MAX_TEXT = 512
MAX_UNITS = 100_000
UNIT = 0.0254


def _num(v):
    # Bound before isfinite/float conversion, rejecting bool, huge int and
    # numeric strings without overflow or implicit geometry conversion.
    return type(v) in (int, float) and abs(v) <= MAX_UNITS and math.isfinite(v)


def _text(v, *, empty=False):
    return (type(v) is str and len(v) <= MAX_TEXT and v == v.strip()
            and (empty or bool(v)) and not any(ord(c) < 32 or ord(c) == 127 for c in v))


def _key(r, typ):
    raw = r.get("id")
    if not _text(raw) or len(raw) > MAX_TEXT:
        return None
    try:
        key = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return None
    return key if type(key) is list and len(key) == 2 and key[0] == typ else None


def _id_layer(r, typ):
    k = _key(r, typ)
    return k[1] if k and type(k[1]) is int else None


def _record_counts(d, key):
    c = d.get(key)
    if not isinstance(c, dict) or any(not _text(k) or type(v) is not int
                                     or v < 0 or v > MAX_ROWS for k, v in c.items()):
        return None
    return Counter({k: v for k, v in c.items() if v})


def _legacy_record_identity(rid, body):
    """Older documented e+integer and zIndex identity, not inferred order."""
    match = re.fullmatch(r"e(0|[1-9][0-9]{0,8})", rid) if type(rid) is str else None
    return (match is not None and type(body.get("zIndex")) is int
            and body["zIndex"] == int(match.group(1)))


def _legacy_canvas(rows, raw, resolved, deleted):
    canvases = [r for r in rows if r.get("type") == "CANVAS"]
    if (raw != resolved or deleted != 0 or len(canvases) != 1
            or raw["CANVAS"] != 1 or canvases[0].get("id") != "CANVAS"):
        return None
    canvas = canvases[0].get("inner")
    if (not isinstance(canvas, dict) or canvas.get("unit") not in ("mil", "mm")
            or not all(_num(canvas.get(k)) for k in ("originX", "originY"))):
        return None
    # Manufacturer PCB format declares primitive dimensions in mil regardless
    # of CANVAS display unit. The origin only describes a display reference;
    # no guessed origin shift is applied to absolute source geometry.
    return {"display_unit": canvas["unit"],
            "display_origin_units": [canvas["originX"], canvas["originY"]]}


def _line_receipt(rows):
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _line_reduced_semantic_key(typ, raw):
    # Keep this input-critical gate INSIDE the two exact producer-pinned
    # modules. Do not call any unpinned helper. The three closed keyed types
    # use the same conservative semantics as shape review; H1's actual
    # REGION selector IDs are the one documented local additional shape.
    # No arbitrary nested selectors and no rules-to-copper conversion.
    if not _text(raw):
        return None
    try:
        k = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    if type(k) is not list or not k or k[0] != typ:
        return None
    if typ == "NET" and len(k) == 2 and _text(k[1], empty=True):
        return tuple(k)
    if (typ == "PAD_NET" and len(k) == 4 and _text(k[1])
            and _text(k[2], empty=True) and _text(k[3])):
        return tuple(k)
    if (typ == "RULE_SELECTOR" and len(k) == 2 and type(k[1]) is list
            and len(k[1]) == 2):
        role, value = k[1]
        if role == "NET" and _text(value, empty=True):
            return (typ, role, value)
        # TRuleSelectorWire / Design Rule System: ["REGION", primitive id].
        # Accept only the known primitive identity forms, never arbitrary
        # nested selector expressions or reliance on unverified rule values.
        if (role == "REGION" and _text(value) and
                re.fullmatch(r"(?:[0-9a-f]{16}|e(?:0|[1-9][0-9]{0,8}))", value)):
            return (typ, role, value)
    return None


def _closed_tombstone_semantics(d, rows, gaps):
    """Only an actual closed, disjoint private ledger is 'unrelated'.

    Called after source record counts and no raw history have been checked.
    Exact raw duplicate IDs are not sufficient: JSON spaces/escapes may
    differ yet refer to the same NET, PAD_NET, or keyed rule selector.
    Preserve existing no-tombstone and narrow legacy paths.
    """
    if not gaps:
        return True
    dead = d.get("_deleted_key_evidence")
    if (not isinstance(dead, list) or len(dead) != sum(gaps.values())
            or any(not isinstance(r, dict) or set(r) != {"type", "id"}
                   or not _text(r.get("type")) or not _text(r.get("id")) for r in dead)
            or Counter(r["type"] for r in dead) != gaps):
        return False
    touched = set(gaps)
    dead_keys = [_line_reduced_semantic_key(r["type"], r["id"]) for r in dead]
    live_keys = [_line_reduced_semantic_key(r["type"], r.get("id"))
                 for r in rows if r["type"] in touched]
    return (None not in dead_keys and None not in live_keys
            and len(set(dead_keys)) == len(dead_keys)
            and len(set(live_keys)) == len(live_keys)
            and not set(dead_keys) & set(live_keys))


def summary(ev):
    """Small identical CLI and MCP receipt; per-segment records in BoardIR."""
    return {k: v for k, v in ev.items()
            if k not in ("segments", "unresolved_line_records", "excluded_line_records")}


def source_evidence(docs, clean_input=True):
    if not isinstance(docs, list):
        return None
    pcbs = [d for d in docs if isinstance(d, dict) and d.get("kind") == "pcb"]
    if not any(d.get("format") == "epru2-log" for d in pcbs):
        return None
    ev = {"kind": FIELD, "status": "unknown", "candidate_only": True,
          "feeds_coupon": False, "layout_unverified": True,
          "geometry_complete": False, "traces_complete": False,
          "nets_complete": False, "net_continuity_verified": False,
          "physical_validation": "per_input_cam_not_checked",
          "geometry_scope": "explicit_single_board_straight_copper_source_segments_only",
          "source_unit": "mil", "coordinate_unit": "mm",
          "unit_basis": "calibrated_epru2_board_absolute_linear_field_layout",
          "source_document": None, "pcb_uuid": None,
          "source_line_count": None, "candidate_segment_count": 0,
          "unresolved_line_count": None, "excluded_noncopper_line_count": 0,
          "source_arc_records_unresolved": None,
          "segments": [], "unresolved_line_records": [],
          "excluded_line_records": [],
          "segments_sha256": _line_receipt([]),
          "unknown_reasons": ["source_only_not_complete_trace_or_physical_proof"]}

    def fail(reason):
        ev["unknown_reasons"].append(reason)
        return ev

    if len(pcbs) != 1 or pcbs[0].get("format") != "epru2-log":
        return fail("mixed_or_multiple_pcb_documents")
    d = pcbs[0]
    ev["source_document"] = d.get("path") if _text(d.get("path")) else None
    ev["pcb_uuid"] = d.get("uuid") if _text(d.get("uuid")) else None
    if (not ev["source_document"] or not ev["pcb_uuid"] or
            sum(isinstance(x, dict) and x.get("uuid") == ev["pcb_uuid"] for x in docs) != 1
            or d.get("doc_type") != "PCB"):
        return fail("invalid_or_ambiguous_pcb_identity")
    if (clean_input is not True or d.get("bad_lines") or d.get("truncated")
            or d.get("strict_json_errors") or d.get("superseded_records")
            or d.get("warnings") or d.get("binding_parse_errors")):
        return fail("input_incomplete_or_superseded")
    rows = d.get("_records")
    if (not isinstance(rows, list) or len(rows) > MAX_ROWS or
            any(not isinstance(r, dict) or not _text(r.get("type")) or
                r.get("deleted") is not False for r in rows)):
        return fail("invalid_or_unbounded_live_records")
    raw = _record_counts(d, "record_counts")
    resolved = _record_counts(d, "resolved_counts")
    if raw is None or resolved is None or resolved != Counter(r["type"] for r in rows):
        return fail("live_record_counts_conflict")
    ev["source_line_count"] = resolved["LINE"]
    ev["unresolved_line_count"] = resolved["LINE"]
    ev["source_arc_records_unresolved"] = resolved["ARC"]
    if resolved["LINE"] > MAX_LINES:
        return fail("line_budget_exceeded")
    # Modern export has unrelated empty-body tombstones. Reconcile all
    # counts; do not allow removed LINE/ARC/layer/geometry or hidden history.
    deleted = d.get("deleted_records")
    gaps = raw - resolved
    if (type(deleted) is not int or deleted < 0 or resolved - raw or
            any(k not in TOMBSTONE_TYPES for k in gaps) or sum(gaps.values()) != deleted):
        return fail("unresolved_record_history")
    if not _closed_tombstone_semantics(d, rows, gaps):
        return fail("unverified_or_conflicting_tombstone_semantic_keys")
    ev["unrelated_tombstone_counts"] = dict(sorted(gaps.items()))
    heads = [r for r in rows if r["type"] == "DOCHEAD"]
    if (len(heads) != 1 or raw["DOCHEAD"] != 1 or
            not isinstance(heads[0].get("inner"), dict) or
            heads[0]["inner"].get("docType") != "PCB" or
            heads[0]["inner"].get("uuid") != ev["pcb_uuid"]):
        return fail("unverified_board_dochead")

    # A strictly observed older native snapshot uses e+integer, groupId="",
    # partitionId=null and explicit user-defined inner-layer names. Preserve
    # modern strict profile for every other version; do not infer physical
    # stack, CAM alignment, or use of a particular supply from a custom name.
    legacy = heads[0]["inner"].get("editVersion") == _LEGACY_VERSION
    legacy_canvas = _legacy_canvas(rows, raw, resolved, deleted) if legacy else None
    if legacy and legacy_canvas is None:
        return fail("unverified_legacy_snapshot_or_canvas")
    # Explicit layer roles, not guessed numeric slots or order data. The
    # narrow calibrated scope is exactly four source-declared copper roles.
    by_layer = {}
    phys = {}
    for r in rows:
        t = r["type"]
        if t not in ("LAYER", "LAYER_PHYS"):
            continue
        bucket = by_layer if t == "LAYER" else phys
        c = _id_layer(r, t)
        v = r.get("inner")
        if (type(c) is not int or c <= 0 or c > 1_000_000 or not isinstance(v, dict)
                or c in bucket or ("layerId" in v and
                                   (type(v["layerId"]) is not int or v["layerId"] != c))):
            return fail("ambiguous_layer_identity")
        bucket[c] = v
    if not COPPER <= set(by_layer):
        return fail("missing_logical_template_slots")
    active = set()
    inner_aliases = {}
    for c, v in by_layer.items():
        role, name = v.get("layerType"), v.get("layerName")
        if not _text(role) or not _text(name):
            return fail("invalid_layer_role_or_name")
        if c not in COPPER:
            if role in ("TOP", "BOTTOM", "SIGNAL", "PLANE"):
                return fail("unexpected_copper_role")
            continue
        ok_role = (role == "TOP" and name == "Top Layer" if c == 1 else
                   role == "BOTTOM" and name == "Bottom Layer" if c == 2 else
                   role in ("SIGNAL", "PLANE") and
                   (name == "Inner" + str(c - 14)
                    or (v.get("use") is True and _text(name))))
        if (not ok_role or type(v.get("use")) is not bool or
                any(k in v and (type(v[k]) is not bool or v[k] != v["use"])
                    for k in ("used", "enabled"))):
            return fail("unverified_copper_role_or_enablement")
        if v["use"]:
            active.add(c)
            if c not in (1, 2) and name != "Inner" + str(c - 14):
                inner_aliases[c] = name
    if active != set(TARGET):
        return fail("outside_calibrated_four_copper_source_scope")
    if legacy and len({by_layer[c]["layerName"].casefold() for c in active}) != len(active):
        return fail("ambiguous_legacy_active_copper_names")
    # TLayerWire defines layerName as a unique display alias, not a role,
    # stack position, or net assignment. For modern custom inner aliases,
    # enforce uniqueness across the entire logical table and retain the
    # preexisting positive LAYER_PHYS, material, order, and enabled checks.
    # Only explicit active inner roles use this path; disabled or outer
    # aliases, unknown roles, and ambiguous IDs are still rejected.
    if inner_aliases and not legacy:
        names = Counter(v["layerName"].casefold() for v in by_layer.values())
        if any(n != 1 for n in names.values()):
            return fail("ambiguous_modern_inner_layer_alias")
    pos = set()
    zs = set()
    for c, v in phys.items():
        th, z = v.get("thickness"), v.get("zIndex")
        if not _num(th) or th < 0 or type(z) is not int or z < 0 or z in zs:
            return fail("invalid_physical_layer_record")
        zs.add(z)
        if c not in COPPER or th == 0:
            continue
        if any(k in v and v[k] is not True for k in ("use", "used", "enabled")):
            return fail("conflicting_positive_physical_layer_enablement")
        # Positive material strings are layout evidence only: allowed
        # spellings are bounded; never infer physical copper thickness.
        mat = v.get("material")
        allowed = (None, "", "COPPER", "Outer layer thickness 1oz") if c in (1, 2) else (
            None, "", "COPPER", "Inner layer thickness")
        if mat not in allowed:
            return fail("unverified_positive_copper_material_label")
        pos.add(c)
    if legacy:
        # A legacy LAYER_PHYS zero thickness is an unresolved placeholder,
        # not evidence that a declared copper role or its own LINE is absent.
        # Require matching source identities and unambiguous order declarations;
        # neither positive nor zero thickness is a measured/complete stack.
        if (not active <= set(phys) or not pos <= active
                or sorted(active, key=lambda c: phys[c]["zIndex"]) != TARGET):
            return fail("logical_physical_copper_scope_conflict")
        ev["source_physical_declaration_zero_placeholders"] = sorted(active - pos)
        ev["physical_stack_verified"] = False
    elif pos != active or sorted(pos, key=lambda c: phys[c]["zIndex"]) != TARGET:
        return fail("logical_physical_copper_scope_conflict")
    ev["source_declared_layer_roles"] = [
        {"layer_code": c, "role": by_layer[c]["layerType"],
         "name": by_layer[c]["layerName"]} for c in TARGET]

    if inner_aliases and not legacy:
        ev["source_active_inner_layer_aliases"] = [
            {"layer_code": c, "display_alias": name}
            for c, name in sorted(inner_aliases.items())]
        ev["physical_stack_verified"] = False

    # Exact live same-board NET identities, not inferred labels.
    nets = {}
    for r in rows:
        if r["type"] != "NET":
            continue
        k = _key(r, "NET")
        if not k or not _text(k[1], empty=True) or k[1] in nets:
            return fail("ambiguous_live_net_identity")
        nets[k[1]] = r["id"]
    if legacy:
        ev["source_layout"] = _LEGACY_LAYOUT
        ev["source_coordinate_frame"] = "native_absolute_mil"
        ev["canvas_display"] = legacy_canvas
        ev["unit_basis"] = "manufacturer_PCB_mil_dimensions_canvas_display_only"
    ids = Counter(r.get("id") for r in rows if type(r.get("id")) is str)
    for r in rows:
        if r["type"] != "LINE":
            continue
        i = r.get("inner")
        rid = r.get("id")
        ref = {"record_id": rid if _text(rid) else None,
               "line_no": r.get("line_no") if type(r.get("line_no")) is int else None}
        reason = None
        if (not _text(rid) or ids[rid] != 1 or type(r.get("ticket")) is not int
                or not (0 <= r["ticket"] <= 1_000_000_000_000_000)
                or type(r.get("line_no")) is not int or r["line_no"] <= 0):
            reason = "invalid_or_duplicate_line_identity"
        elif not isinstance(i, dict) or set(i) != LINE_KEYS:
            reason = "unverified_line_field_layout"
        elif legacy and not _legacy_record_identity(rid, i):
            reason = "unverified_legacy_line_identity"
        elif type(i["layerId"]) is not int or i["layerId"] not in by_layer:
            reason = "ambiguous_line_layer"
        else:
            layer = i["layerId"]
            role = by_layer[layer].get("layerType")
            ref["layer_code"] = layer
            if layer not in COPPER:
                if role in KNOWN_NONCOPPER:
                    ev["excluded_line_records"].append({
                        **ref, "reason": "declared_noncopper_layer", "role": role})
                    continue
                reason = "unsupported_noncopper_or_multi_layer_role"
            elif layer not in active or role not in ("TOP", "BOTTOM", "SIGNAL"):
                reason = "disabled_or_unverified_plane_line_role"
            elif ((i["partitionId"] is not None or type(i["groupId"]) is not str
                   or i["groupId"] != "" or not _legacy_record_identity(rid, i))
                  if legacy else
                  (i["partitionId"] != "" or type(i["partitionId"]) is not str
                   or type(i["groupId"]) is not int or i["groupId"] != 0)):
                reason = "unverified_group_partition_or_rendering_layout"
            elif (i["locked"] is not False or type(i["zIndex"]) is not int
                  or not (-1 <= i["zIndex"] <= 1_000_000_000)):
                reason = "unverified_group_partition_or_rendering_layout"
            elif not _text(i["netName"]) or i["netName"] not in nets:
                reason = "missing_unique_live_net"
            elif not all(_num(i[k]) for k in ("startX", "startY", "endX", "endY", "width")) \
                    or i["width"] <= 0:
                reason = "invalid_or_unbounded_endpoint_or_width"
            elif (i["startX"], i["startY"]) == (i["endX"], i["endY"]):
                reason = "zero_length_line"
            elif legacy and math.hypot(i["endX"] - i["startX"],
                                      i["endY"] - i["startY"]) < 0.1:
                reason = "legacy_degenerate_line_below_source_0_1mil"
            elif (round(i["width"] * UNIT, 6) <= 0 or
                  tuple(round(i[k] * UNIT, 6) for k in ("startX", "startY")) ==
                  tuple(round(i[k] * UNIT, 6) for k in ("endX", "endY"))):
                reason = "geometry_below_candidate_coordinate_resolution"
        if reason:
            ev["unresolved_line_records"].append({**ref, "reason": reason})
            continue
        pts = [[i["startX"], i["startY"]], [i["endX"], i["endY"]]]
        ev["segments"].append({
            "source_id": [ev["pcb_uuid"], rid], "record_id": rid,
            "ticket": r["ticket"], "line_no": r["line_no"],
            "net": i["netName"], "net_source_id": nets[i["netName"]],
            "layer_code": i["layerId"], "layer": by_layer[i["layerId"]]["layerName"],
            "source_role": by_layer[i["layerId"]]["layerType"],
            "points_units": pts, "width_units": i["width"],
            "points_mm": [[round(v * UNIT, 6) for v in p] for p in pts],
            "width_mm": round(i["width"] * UNIT, 6),
            "source_binding": "declared_board_absolute_linear_segment",
            "physical_validation": "per_input_cam_not_checked"})
    ev["candidate_segment_count"] = len(ev["segments"])
    ev["unresolved_line_count"] = len(ev["unresolved_line_records"])
    ev["excluded_noncopper_line_count"] = len(ev["excluded_line_records"])
    ev["segments_by_layer"] = dict(sorted(Counter(
        r["layer_code"] for r in ev["segments"]).items()))
    ev["segments_sha256"] = _line_receipt(ev["segments"])
    if ev["unresolved_line_count"]:
        ev["unknown_reasons"].append("one_or_more_lines_unresolved")
    if ev["source_arc_records_unresolved"]:
        ev["unknown_reasons"].append("arc_source_geometry_not_in_scope")
    return ev


_LEGACY_VIA_KEYS = {"layerId", "groupId", "locked", "zIndex", "partitionId",
                    "netName", "centerX", "centerY", "holeDiameter",
                    "viaDiameter", "viaType", "topSolderExpansion",
                    "bottomSolderExpansion", "unusedInnerLayers"}


def legacy_via_summary(ev):
    return {k: v for k, v in ev.items()
            if k not in ("vias", "unresolved_via_records")}


def legacy_via_source_evidence(docs, line_evidence):
    """Narrow old native NOMINAL VIA receipt, never the primary via geometry.

    Shared source snapshot/role/net validation is from source_evidence; no
    need for LINE candidates to be complete. MULTI layerId 12 is a declared
    source role, not a start/end layer or plated/through proof. Unlike newer
    empty ruleName format, this old layout lacks ruleName entirely. Keep all
    candidates separate from IR.vias, ring/anchor/VIP, and coupon checks.
    """
    if (not isinstance(line_evidence, dict)
            or line_evidence.get("source_layout") != _LEGACY_LAYOUT):
        return None
    d = next((d for d in docs if d.get("kind") == "pcb"
              and d.get("path") == line_evidence.get("source_document")
              and d.get("uuid") == line_evidence.get("pcb_uuid")), None)
    if not d:
        return None
    rows = d.get("_records")
    raw = _record_counts(d, "record_counts")
    resolved = _record_counts(d, "resolved_counts")
    if (not isinstance(rows, list) or len(rows) > MAX_ROWS or raw is None
            or resolved is None or raw != resolved or d.get("deleted_records") != 0
            or d.get("superseded_records") or d.get("bad_lines") or d.get("warnings")
            or resolved != Counter(r["type"] for r in rows)):
        return None
    vias = [r for r in rows if r["type"] == "VIA"]
    ev = {"kind": LEGACY_VIA_FIELD, "status": "unknown", "candidate_only": True,
          "feeds_coupon": False, "feeds_main_via_geometry": False,
          "layout_unverified": True, "geometry_complete": False,
          "physical_validation": "per_input_cam_not_checked",
          "source_layout": _LEGACY_LAYOUT, "source_unit": "mil",
          "coordinate_unit": "mm", "source_coordinate_frame": "native_absolute_mil",
          "unit_basis": "manufacturer_PCB_mil_dimensions_canvas_display_only",
          "source_document": d["path"], "pcb_uuid": d["uuid"],
          "source_via_count": len(vias), "candidate_via_count": 0,
          "unresolved_via_count": len(vias), "via_span_verified": False,
          "plating_verified": False, "vias": [], "unresolved_via_records": [],
          "vias_sha256": _line_receipt([]),
          "unknown_reasons": ["source_only_not_drill_or_span_or_physical_proof"]}
    def fail(reason):
        ev["unknown_reasons"].append(reason)
        return ev
    if not vias:
        return ev
    if len(vias) > MAX_LINES:
        return fail("via_budget_exceeded")
    multi = [r for r in rows if r["type"] == "LAYER" and _id_layer(r, "LAYER") == 12]
    if (len(multi) != 1 or not isinstance(multi[0].get("inner"), dict)
            or multi[0]["inner"].get("layerType") != "MULTI"
            or multi[0]["inner"].get("use") is not True):
        return fail("unverified_legacy_via_source_multi_role")
    nets = {}
    for r in rows:
        if r["type"] != "NET":
            continue
        k = _key(r, "NET")
        if not k or not _text(k[1], empty=True) or k[1] in nets:
            return fail("ambiguous_live_net_identity")
        nets[k[1]] = r["id"]
    ids = Counter(r.get("id") for r in rows if type(r.get("id")) is str)
    centers = Counter(tuple(round(r["inner"][k]*UNIT, 6)
                            for k in ("centerX", "centerY")) for r in vias
                      if isinstance(r.get("inner"), dict)
                      and all(_num(r["inner"].get(k)) for k in ("centerX", "centerY")))
    for r in vias:
        i, rid = r.get("inner"), r.get("id")
        ref = {"record_id": rid if _text(rid) else None,
               "line_no": r.get("line_no") if type(r.get("line_no")) is int else None}
        reason = None
        if (not _text(rid) or ids[rid] != 1 or r.get("deleted") is not False
                or type(r.get("ticket")) is not int or not 0 <= r["ticket"] <= 10**15
                or type(r.get("line_no")) is not int or r["line_no"] <= 0):
            reason = "invalid_or_duplicate_via_identity"
        elif not isinstance(i, dict) or set(i) != _LEGACY_VIA_KEYS:
            reason = "unverified_legacy_via_field_layout"
        elif not _legacy_record_identity(rid, i):
            reason = "unverified_legacy_via_identity"
        elif (type(i["layerId"]) is not int or i["layerId"] != 12
              or i["viaType"] != "NORMAL" or type(i["groupId"]) is not str
              or i["groupId"] != "" or i["partitionId"] is not None
              or i["locked"] is not False or i["unusedInnerLayers"] != []
              or i["topSolderExpansion"] is not None
              or i["bottomSolderExpansion"] is not None):
            reason = "unverified_legacy_via_variant"
        elif not _text(i["netName"]) or i["netName"] not in nets:
            reason = "missing_unique_live_net"
        elif (not all(_num(i[k]) for k in ("centerX", "centerY", "holeDiameter", "viaDiameter"))
              or not 0 < i["holeDiameter"] < i["viaDiameter"]):
            reason = "invalid_or_unbounded_nominal_via_diameters"
        elif centers[tuple(round(i[k]*UNIT, 6) for k in ("centerX", "centerY"))] != 1:
            reason = "ambiguous_nominal_via_center"
        elif not 0 < round(i["holeDiameter"]*UNIT, 6) < round(i["viaDiameter"]*UNIT, 6):
            reason = "geometry_below_candidate_coordinate_resolution"
        if reason:
            ev["unresolved_via_records"].append({**ref, "reason": reason})
            continue
        ev["vias"].append({"source_id": [d["uuid"], rid], "record_id": rid,
            "ticket": r["ticket"], "line_no": r["line_no"],
            "net": i["netName"], "net_source_id": nets[i["netName"]],
            "source_layer_code": 12, "source_layer_role": "MULTI",
            "source_via_type": "NORMAL", "rule_name_missing": True,
            "center_units": [i["centerX"], i["centerY"]],
            "center_mm": [round(i[k]*UNIT, 6) for k in ("centerX", "centerY")],
            "hole_diameter_units": i["holeDiameter"], "pad_diameter_units": i["viaDiameter"],
            "hole_diameter_mm": round(i["holeDiameter"]*UNIT, 6),
            "pad_diameter_mm": round(i["viaDiameter"]*UNIT, 6),
            "via_span": {"declared": "unknown", "span_unknown": True,
                         "start_layer_code": None, "end_layer_code": None},
            "plated": None, "physical_validation": "per_input_cam_not_checked"})
    ev["candidate_via_count"] = len(ev["vias"])
    ev["unresolved_via_count"] = len(ev["unresolved_via_records"])
    ev["vias_sha256"] = _line_receipt(ev["vias"])
    if ev["unresolved_via_count"]:
        ev["unknown_reasons"].append("one_or_more_legacy_vias_unresolved")
    return ev


# TPcbVia's modern body may preserve migrated e+number IDs and optional
# zIndex, a render-sort field (not the layer span). This independent receipt
# NEVER adds records to the existing main via list. Use the same board/raw
# identity, units, and strict snapshots as the source LINE and legacy VIA
# receipts. Existing normal/hex stitching vias are not counted twice.
_MIGRATED_SUTURE_KEYS = {
    "partitionId", "groupId", "netName", "ruleName", "centerX", "centerY",
    "holeDiameter", "viaDiameter", "viaType", "topSolderExpansion",
    "bottomSolderExpansion", "locked", "unusedInnerLayers",
}
_EID = re.compile(r"e(0|[1-9][0-9]{0,8})")


def migrated_suture_summary(ev):
    return {k: v for k, v in ev.items()
            if k not in ("vias", "unresolved_via_records")}


def _migrated_suture_record_identity(rid, body):
    match = _EID.fullmatch(rid) if type(rid) is str else None
    return match is not None and ("zIndex" not in body or
           (type(body["zIndex"]) is int and body["zIndex"] == int(match.group(1))))


def migrated_suture_source_evidence(docs, line_evidence, main_vias):
    """Additional board-local migrated SUTURE identity and nominal geometry.

    Only live, unambiguous board evidence is eligible; an existing main-via
    identity is excluded rather than merged. Coverage is a set union of
    source record IDs, not a count of manufactured holes or a DRC input.
    Source layers, geometry, plating and span retain their old authority.
    """
    if (not isinstance(line_evidence, dict) or
            line_evidence.get("source_layout") == _LEGACY_LAYOUT or
            not isinstance(line_evidence.get("source_declared_layer_roles"), list)
            or [x.get("layer_code") for x in line_evidence["source_declared_layer_roles"]]
            != TARGET or not isinstance(main_vias, list)):
        return None
    matches = [d for d in docs if d.get("kind") == "pcb"
               and d.get("path") == line_evidence.get("source_document")
               and d.get("uuid") == line_evidence.get("pcb_uuid")]
    if len(matches) != 1:
        return None
    d = matches[0]
    rows = d.get("_records")
    raw, resolved = _record_counts(d, "record_counts"), _record_counts(d, "resolved_counts")
    if (not isinstance(rows, list) or len(rows) > MAX_ROWS or raw is None
            or resolved is None or resolved != Counter(r["type"] for r in rows)
            or any(d.get(k) for k in ("superseded_records", "bad_lines", "truncated",
                                      "strict_json_errors", "warnings", "binding_parse_errors"))):
        return None
    deleted, gaps = d.get("deleted_records"), raw - resolved
    if (type(deleted) is not int or deleted < 0 or resolved - raw or
            any(k not in TOMBSTONE_TYPES for k in gaps) or sum(gaps.values()) != deleted
            or not _closed_tombstone_semantics(d, rows, gaps)):
        return None
    vias = [r for r in rows if r["type"] == "VIA"]
    if not any(isinstance(r.get("inner"), dict) and r["inner"].get("viaType") == "SUTURE"
               and isinstance(r.get("id"), str) and _EID.fullmatch(r["id"])
               for r in vias):
        return None
    ev = {"kind": MIGRATED_SUTURE_FIELD, "status": "unknown", "candidate_only": True,
          "feeds_coupon": False, "feeds_main_via_geometry": False,
          "layout_unverified": True, "geometry_complete": False,
          "physical_validation": "per_input_cam_not_checked",
          "source_unit": "mil", "coordinate_unit": "mm",
          "unit_basis": "manufacturer_PCB_mil_dimensions_canvas_display_only",
          "source_document": d["path"], "pcb_uuid": d["uuid"],
          "source_via_count": len(vias), "existing_main_source_identity_count": None,
          "unrepresented_suture_record_count": None, "candidate_via_count": 0,
          "unresolved_via_count": None, "covered_source_identity_union_count": None,
          "uncovered_source_via_record_count": None,
          "coverage_scope": "unique_live_source_ids_union_not_physical_holes",
          "normalized_live_deleted_semantic_key_disjoint": True,
          "deleted_key_ledger_sha256": _line_receipt(d["_deleted_key_evidence"]) if gaps else None,
          "via_span_verified": False, "plating_verified": False,
          "vias": [], "unresolved_via_records": [], "vias_sha256": _line_receipt([]),
          "unknown_reasons": ["source_only_not_drill_or_span_or_physical_proof"]}

    def fail(reason):
        ev["unknown_reasons"].append(reason)
        return ev

    if len(vias) > MAX_LINES:
        return fail("via_budget_exceeded")
    nets = {}
    for r in rows:
        if r["type"] == "NET":
            k = _key(r, "NET")
            if not k or not _text(k[1], empty=True) or k[1] in nets:
                return fail("ambiguous_live_net_identity")
            nets[k[1]] = r["id"]
    ids = Counter(r.get("id") for r in rows if _text(r.get("id")))
    main_counts = Counter(v["id"] for v in main_vias if isinstance(v, dict)
                          and _text(v.get("id")) and v.get("document") == d["path"]
                          and v.get("pcb_uuid") == d["uuid"])
    main_raw = {v["id"]: v for v in main_vias if isinstance(v, dict)
                and _text(v.get("id")) and v.get("document") == d["path"]
                and v.get("pcb_uuid") == d["uuid"] and main_counts[v["id"]] == 1}
    covered_main_ids = set()
    for r in vias:
        rid, i = r.get("id"), r.get("inner")
        if (not _text(rid) or ids[rid] != 1 or rid not in main_raw or
                not isinstance(i, dict) or r.get("deleted") is not False):
            continue
        v = main_raw[rid]
        if (all(_num(i.get(k)) for k in ("centerX","centerY","holeDiameter","viaDiameter"))
                and i["centerX"] == v.get("x_mil") and i["centerY"] == v.get("y_mil")
                and i["holeDiameter"] == v.get("hole_diameter_mil")
                and i["viaDiameter"] == v.get("pad_diameter_mil")
                and _text(i.get("netName")) and v.get("net") == i["netName"]):
            covered_main_ids.add(rid)
    # Missing main source IDs are never promoted by virtue of CAD count.
    # They must pass the exact migrated SUTURE geometry field layout below.
    target = [r for r in vias if isinstance(r.get("inner"), dict)
              and r["inner"].get("viaType") == "SUTURE"
              and (not _text(r.get("id")) or r["id"] not in covered_main_ids)]
    ev["existing_main_source_identity_count"] = len(covered_main_ids)
    ev["existing_main_source_identity_sha256"] = _line_receipt(sorted(covered_main_ids))
    ev["unrepresented_suture_record_count"] = len(target)
    centers = Counter(tuple(round(r["inner"][k]*UNIT, 6) for k in ("centerX", "centerY"))
                      for r in vias if isinstance(r.get("inner"), dict)
                      and all(_num(r["inner"].get(k)) for k in ("centerX", "centerY")))
    for r in target:
        i, rid = r["inner"], r.get("id")
        ref = {"record_id": rid if _text(rid) else None,
               "line_no": r.get("line_no") if type(r.get("line_no")) is int else None}
        reason = None
        if (not _text(rid) or ids[rid] != 1 or main_counts[rid] or
                r.get("deleted") is not False or type(r.get("ticket")) is not int
                or not 0 <= r["ticket"] <= 10**15
                or type(r.get("line_no")) is not int or r["line_no"] <= 0):
            reason = "invalid_or_ambiguous_unrepresented_source_id"
        elif set(i) not in (_MIGRATED_SUTURE_KEYS, _MIGRATED_SUTURE_KEYS | {"zIndex"}):
            reason = "unverified_migrated_suture_field_layout"
        elif not _migrated_suture_record_identity(rid, i):
            reason = "unverified_migrated_suture_identity"
        elif (i["partitionId"] != "" or type(i["groupId"]) is not int or i["groupId"] != 0
              or i["ruleName"] != "" or i["locked"] is not False
              or i["unusedInnerLayers"] != [] or i["topSolderExpansion"] is not None
              or i["bottomSolderExpansion"] is not None):
            reason = "unverified_migrated_suture_variant"
        elif not _text(i["netName"]) or i["netName"] not in nets:
            reason = "missing_unique_live_net"
        elif (not all(_num(i[k]) for k in ("centerX", "centerY", "holeDiameter", "viaDiameter"))
              or not 0 < i["holeDiameter"] < i["viaDiameter"]):
            reason = "invalid_or_unbounded_nominal_via_diameters"
        elif centers[tuple(round(i[k]*UNIT, 6) for k in ("centerX", "centerY"))] != 1:
            reason = "ambiguous_nominal_via_center"
        elif not 0 < round(i["holeDiameter"]*UNIT, 6) < round(i["viaDiameter"]*UNIT, 6):
            reason = "geometry_below_candidate_coordinate_resolution"
        if reason:
            ev["unresolved_via_records"].append({**ref, "reason": reason})
            continue
        ev["vias"].append({"source_id": [d["uuid"], rid], "record_id": rid,
            "ticket": r["ticket"], "line_no": r["line_no"],
            "net": i["netName"], "net_source_id": nets[i["netName"]],
            "source_via_type": "SUTURE", "source_rule_name": "",
            "source_z_index": i.get("zIndex"), "source_z_index_present": "zIndex" in i,
            "source_binding": "migrated_eid_modern_suture_nominal",
            "center_units": [i["centerX"], i["centerY"]],
            "center_mm": [round(i[k]*UNIT, 6) for k in ("centerX", "centerY")],
            "hole_diameter_units": i["holeDiameter"], "pad_diameter_units": i["viaDiameter"],
            "hole_diameter_mm": round(i["holeDiameter"]*UNIT, 6),
            "pad_diameter_mm": round(i["viaDiameter"]*UNIT, 6),
            "via_span": {"declared": "unknown", "span_unknown": True,
                         "start_layer_code": None, "end_layer_code": None},
            "plated": None, "physical_validation": "per_input_cam_not_checked"})
    ev["candidate_via_count"] = len(ev["vias"])
    ev["unresolved_via_count"] = len(ev["unresolved_via_records"])
    ev["vias_sha256"] = _line_receipt(ev["vias"])
    union = covered_main_ids | {q["record_id"] for q in ev["vias"]}
    ev["covered_source_identity_union_count"] = len(union)
    ev["covered_source_identity_union_sha256"] = _line_receipt(sorted(union))
    ev["uncovered_source_via_record_count"] = len(vias) - len(union)
    if ev["uncovered_source_via_record_count"]:
        ev["unknown_reasons"].append("one_or_more_source_via_records_uncovered")
    return ev
