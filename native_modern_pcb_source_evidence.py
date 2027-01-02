"""Source-only native PCB outline, layer placeholders and footprint-name identities.

This deliberately does not populate board dimensions/layers, physical pads,
the primary extraction numerator, stack or connectivity authority. It retains
explicit source evidence (and conflicting evidence) for independent review.
"""
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import math

FIELD = "native_modern_pcb_source_evidence"
COPPER = {1, 2, *range(15, 47)}
MAX_RECORDS = 100_000
MAX_BINDINGS = 10_000


def _text(v, empty=False):
    return (type(v) is str and len(v) <= 512 and v.strip() == v
            and (empty or bool(v)) and not any(ord(c) < 32 or ord(c) == 127 for c in v))


def _num(v):
    return type(v) in (int, float) and abs(v) <= 100_000 and math.isfinite(v)


def _hash(v):
    return hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _key(r, typ, n):
    raw = r.get("id")
    if not _text(raw):
        return None
    try:
        a = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    return a if isinstance(a, list) and len(a) == n and a[0] == typ else None


def _scope():
    return {"status": "unknown", "candidate_only": True, "feeds_coupon": False,
            "geometry_complete": False, "physical_validation": "per_input_cam_not_checked",
            "net_continuity_verified": False}


def _clean_doc(d):
    rows = d.get("_records")
    if (not isinstance(rows, list) or len(rows) > MAX_RECORDS or
            d.get("bad_lines") or d.get("truncated") or d.get("deleted_records")
            or d.get("superseded_records") or d.get("strict_json_errors")
            or d.get("binding_parse_errors") or d.get("warnings") or
            any(not isinstance(r, dict) or not _text(r.get("type"))
                or r.get("deleted") is not False for r in rows)):
        return False
    count = Counter(r["type"] for r in rows)
    return (dict(count) == d.get("resolved_counts") == d.get("record_counts")
            and count["DOCHEAD"] == 1)


def _layers(rows, typ):
    out = {}
    for r in rows:
        if r["type"] != typ:
            continue
        k = _key(r, typ, 2)
        v = r.get("inner")
        if (not k or type(k[1]) is not int or k[1] <= 0 or k[1] in out
                or not isinstance(v, dict) or ("layerId" in v and
                (type(v["layerId"]) is not int or v["layerId"] != k[1]))):
            return None
        out[k[1]] = (r, v)
    return out


def _outline(rows, logical):
    # Only a closed four-line/four-quarter-arc NORMAL outline. No generic
    # claim that other poly encodings, incomplete arcs or cutting shapes are valid.
    ev = {**_scope(), "unknown_reason": "unverified_outline_source_geometry",
          "source_centerline_envelope_mm": None}
    if logical is None or 11 not in logical or logical[11][1].get("layerType") != "OUTLINE" \
            or logical[11][1].get("use") is not True:
        return ev
    shapes = [r for r in rows if r["type"] in ("LINE", "POLY", "ARC", "POUR",
              "POURED", "FILL", "REGION", "PAD", "VIA") and
              isinstance(r.get("inner"), dict) and r["inner"].get("layerId") == 11]
    ev["source_outline_record_count"] = len(shapes)
    if len(shapes) != 8 or any(r["type"] != "POLY" for r in shapes):
        ev["unknown_reason"] = "unsupported_outline_shape_count_or_kind"
        return ev
    ids = Counter(r.get("id") for r in rows if type(r.get("id")) is str)
    D = lambda x: Decimal(str(x))
    seg = []
    for r in shapes:
        v = r["inner"]
        p = v.get("path")
        rid = r.get("id")
        if (not _text(rid) or ids[rid] != 1 or type(v.get("layerId")) is not int
                or v.get("polyType") != "NORMAL" or v.get("netName") != ""
                or v.get("groupId") != "" or v.get("partitionId") is not None
                or v.get("locked") is not False or not _num(v.get("width"))
                or v["width"] <= 0 or not isinstance(p, list)):
            return ev
        if len(p) == 5 and p[2] == "L":
            vals = [p[0], p[1], p[3], p[4]]
            kind = "line"
        elif len(p) == 6 and p[2] == "ARC" and type(p[3]) in (int, float) and p[3] == -90:
            vals = [p[0], p[1], p[4], p[5]]
            kind = "arc"
        else:
            return ev
        if not all(_num(x) for x in vals):
            return ev
        a, b = (D(vals[0]), D(vals[1])), (D(vals[2]), D(vals[3]))
        if a == b:
            return ev
        seg.append({"id": rid, "a": a, "b": b, "kind": kind, "raw_path": p,
                    "source_width_units": v["width"]})
    if Counter(s["kind"] for s in seg) != {"line": 4, "arc": 4}:
        return ev
    out = {s["a"]: s for s in seg}
    ends = {s["b"] for s in seg}
    if len(out) != 8 or len(ends) != 8 or set(out) != ends:
        ev["unknown_reason"] = "outline_endpoints_do_not_close"
        return ev
    ordered, pos = [], seg[0]["a"]
    while len(ordered) < 8:
        s = out[pos]
        if s in ordered:
            return ev
        ordered.append(s)
        pos = s["b"]
    if pos != ordered[0]["a"]:
        return ev
    sub = lambda a, b: (a[0] - b[0], a[1] - b[1])
    cw = lambda a: (a[1], -a[0])
    positive_collinear = lambda a, b: (a[0] * b[1] == a[1] * b[0] and
                                       a[0] * b[0] + a[1] * b[1] > 0)
    radii = set()
    axis_lines = []
    for i, s in enumerate(ordered):
        prev, nxt = ordered[(i-1) % 8], ordered[(i+1) % 8]
        v = sub(s["b"], s["a"])
        if s["kind"] == "line":
            if (v[0] != 0 and v[1] != 0) or prev["kind"] != "arc" or nxt["kind"] != "arc":
                return ev
            axis_lines.append(v)
            continue
        # The quarter sweep has two diagonal circle-center candidates.
        # Require exactly one satisfying declared clockwise quarter rotation
        # AND both adjacent line direction tangents. No bbox-only shortcut.
        a, b = s["a"], s["b"]
        if not abs(v[0]) == abs(v[1]) > 0:
            return ev
        if prev["kind"] != "line" or nxt["kind"] != "line":
            return ev
        centers = []
        for center in ((a[0], b[1]), (b[0], a[1])):
            ra, rb = sub(a, center), sub(b, center)
            if (cw(ra) == rb and
                positive_collinear(sub(prev["b"], prev["a"]), cw(ra)) and
                positive_collinear(cw(rb), sub(nxt["b"], nxt["a"]))):
                centers.append(center)
        if len(centers) != 1:
            ev["unknown_reason"] = "unverified_quarter_arc_tangents"
            return ev
        s["center"] = centers[0]
        radii.add(abs(v[0]))
    if len(radii) != 1:
        return ev
    # Closed, alternating rounded rectangle; axis-aligned quarter arcs
    # have all x/y extrema at endpoints. Require four edge directions and
    # distinct extrema. Envelope is mathematical source centerline only.
    if len({(int(v[0] > 0)-int(v[0] < 0), int(v[1] > 0)-int(v[1] < 0))
            for v in axis_lines}) != 4:
        return ev
    xs, ys = [s["a"][0] for s in ordered], [s["a"][1] for s in ordered]
    w, h = max(xs)-min(xs), max(ys)-min(ys)
    radius = next(iter(radii))
    if min(w, h) <= 2*radius:
        return ev
    # Verify endpoints sit on the expected four straight edge spans rather
    # than an arbitrary closed loop of four axes and four quarter arcs.
    expected = {(min(xs)+radius,min(ys)),(max(xs)-radius,min(ys)),
                (min(xs)+radius,max(ys)),(max(xs)-radius,max(ys)),
                (min(xs),min(ys)+radius),(min(xs),max(ys)-radius),
                (max(xs),min(ys)+radius),(max(xs),max(ys)-radius)}
    if set(out) != expected:
        return ev
    unit = Decimal("0.0254")
    ev.update({"unknown_reason": "source_quarter_arc_centerline_only_not_cam_or_factory",
               "source_outline_closed": True, "source_quarter_arcs_tangent_verified": True,
               "source_unit_basis": "candidate_epru2_mil_calibration_not_per_input_cam",
               "source_centerline_envelope_mm": {"width": float(w*unit),
                                                "height": float(h*unit)},
               "source_corner_radius_mm": float(radius*unit),
               "source_segments": [{"source_id": s["id"], "kind": s["kind"],
                                    "raw_path": s["raw_path"],
                                    "source_width_units": s["source_width_units"],
                                    **({"derived_arc_center_units":[float(x) for x in s["center"]]}
                                       if "center" in s else {})} for s in ordered]})
    return ev


def _layer_placeholder(logical, physical):
    ev = {**_scope(), "unknown_reason": "unverified_logical_physical_layer_declarations",
          "physical_stack_complete": False}
    if logical is None or physical is None or not COPPER <= set(logical):
        return ev
    active = set()
    for c, (r, v) in logical.items():
        role, name = v.get("layerType"), v.get("layerName")
        if not _text(role) or not _text(name):
            return ev
        if c not in COPPER:
            if role in ("TOP", "BOTTOM", "SIGNAL", "PLANE"):
                return ev
            continue
        if (type(v.get("use")) is not bool or
            any(k in v and (type(v[k]) is not bool or v[k] != v["use"])
                for k in ("enabled", "used")) or
            not (role == "TOP" if c == 1 else role == "BOTTOM" if c == 2
                 else role in ("SIGNAL","PLANE"))):
            return ev
        if v["use"]:
            active.add(c)
    if active != {1, 2, 15, 16} or not active <= set(physical):
        return ev
    z_seen = set()
    pos, zero = set(), set()
    for c, (_, v) in physical.items():
        t, z = v.get("thickness"), v.get("zIndex")
        if not _num(t) or t < 0 or type(z) is not int or z < 0 or z in z_seen:
            return ev
        z_seen.add(z)
        if c not in COPPER:
            continue
        if t > 0:
            pos.add(c)
        else:
            zero.add(c)
    if pos != {1,2} or not {15,16} <= zero or sorted(active,key=lambda c:physical[c][1]["zIndex"])!=[1,15,16,2]:
        return ev
    ev.update({"unknown_reason": "four_logical_enabled_roles_but_two_inner_zero_thickness_declarations",
               "source_logical_enabled_copper_codes":[1,15,16,2],
               "source_positive_physical_copper_codes":sorted(pos),
               "source_zero_thickness_enabled_inner_codes":[15,16],
               "source_records":[{"layer_code":c,"logical_id":logical[c][0]["id"],
                                  "physical_id":physical[c][0]["id"],
                                  "logical_name":logical[c][1]["layerName"],
                                  "logical_role":logical[c][1]["layerType"],
                                  "source_raw_thickness":physical[c][1]["thickness"],
                                  "source_thickness_unit_verified":False,
                                  "source_z_order":physical[c][1]["zIndex"]}
                                 for c in (1,15,16,2)]})
    return ev


def _pads(docs, d, rows):
    ev = {**_scope(), "unknown_reason": "unverified_footprintname_source_identity",
          "source_pad_identity_count":0, "source_nonpad_reference_count":0,
          "unknown_reference_count":None, "expected_source_pad_count":None,
          "unclassified_source_pad_net_rows":None,
          "source_pad_identities":[], "source_nonpad_references":[], "unknown_references":[]}
    uuids = defaultdict(list)
    for q in docs:
        if isinstance(q, dict) and _text(q.get("uuid")):
            uuids[q["uuid"]].append(q)
    def library(uuid, role):
        if not _text(uuid) or len(uuids.get(uuid, [])) != 1:
            return None
        x = uuids[uuid][0]
        if x.get("doc_type") != role or not _clean_doc(x):
            return None
        head = next(r.get("inner") for r in x["_records"] if r["type"] == "DOCHEAD")
        if not isinstance(head,dict) or head.get("uuid") != uuid or head.get("docType") != role:
            return None
        return x
    comps={}
    for r in rows:
        if r["type"]!="COMPONENT":
            continue
        if not _text(r.get("id")) or r["id"] in comps or not isinstance(r.get("inner"),dict):
            return ev
        comps[r["id"]]=r["inner"]
    attrs=defaultdict(lambda:defaultdict(list))
    for r in rows:
        if r["type"]=="ATTR" and isinstance(r.get("inner"),dict):
            v=r["inner"]
            if _text(v.get("parentId")) and _text(v.get("key")):
                attrs[v["parentId"]][v["key"]].append(v.get("value"))
    def one(a,k):
        vals=a.get(k,[])
        return vals[0] if len(vals)==1 and _text(vals[0]) else None
    named_nets=Counter()
    for r in rows:
        if r["type"]=="NET":
            k=_key(r,"NET",2)
            if not k or not _text(k[1],empty=True):
                return ev
            named_nets[k[1]]+=1
    if any(v!=1 for v in named_nets.values()):
        return ev
    groups=defaultdict(list)
    for r in rows:
        if r["type"]!="PAD_NET":
            continue
        k=_key(r,"PAD_NET",4)
        if not k or not _text(k[1]) or not _text(k[2],empty=True) or not _text(k[3]):
            return ev
        groups[k[1]].append((k,r))
    if sum(map(len,groups.values()))>MAX_BINDINGS:
        return ev
    ev["source_pad_net_record_count"]=sum(map(len,groups.values()))
    expected=set();matched=set();valid_comp=0
    for cid,ci in comps.items():
        a=attrs[cid]; fp=one(a,"FootprintName"); dev=one(a,"Device")
        # Direct Footprint has existing authority. Never replace with alias.
        orig=ci.get("attrs")
        if (a.get("Footprint") or not fp or not dev or not isinstance(orig,dict)
            or any(k in orig and orig[k]!=v for k,v in (("FootprintName",fp),("Device",dev),("Footprint",fp)))):
            ev["unknown_references"].append({"component_id":cid,"reason":"unverified_or_conflicting_alias"})
            continue
        lib,device=library(fp,"FOOTPRINT"),library(dev,"DEVICE")
        if lib is None or device is None:
            ev["unknown_references"].append({"component_id":cid,"reason":"missing_or_ambiguous_library_or_device"})
            continue
        md=[r["inner"] for r in device["_records"] if r["type"]=="META" and isinstance(r.get("inner"),dict)]
        if (len(md)!=1 or not isinstance(md[0].get("attributes"),dict) or
                md[0]["attributes"].get("Footprint")!=fp or
                ("FootprintName"in md[0]["attributes"] and md[0]["attributes"]["FootprintName"]!=fp)):
            ev["unknown_references"].append({"component_id":cid,"reason":"device_default_conflicts_with_explicit_alias"})
            continue
        local={}
        for r in lib["_records"]:
            rid=r.get("id")
            if rid is None:
                continue
            if not _text(rid) or rid in local:
                local=None
                break
            local[rid]=r
        if local is None:
            ev["unknown_references"].append({"component_id":cid,"reason":"ambiguous_local_record_identity"})
            continue
        real=[r for r in local.values() if r["type"]=="PAD"]
        if any(not isinstance(r.get("inner"),dict) or not _text(r["inner"].get("num")) for r in real):
            ev["unknown_references"].append({"component_id":cid,"reason":"malformed_local_pad_number"})
            continue
        if len({r["inner"]["num"] for r in real})!=len(real):
            ev["unknown_references"].append({"component_id":cid,"reason":"ambiguous_local_pad_number"})
            continue
        valid_comp+=1
        expected.update((cid,r["id"],r["inner"]["num"]) for r in real)
        local_ids=Counter(k[3] for k,r in groups.get(cid,[]))
        for k,r in groups.get(cid,[]):
            _,_,num,pid=k; lp=local.get(pid)
            ref={"source_id":[d["uuid"],cid,fp,pid],"component_id":cid,"footprint_uuid":fp,
                 "device_uuid":dev,"local_id":pid,"designator":one(a,"Designator"),
                 "pad_net_record_id":r["id"]}
            body=r.get("inner")
            if (local_ids[pid]!=1 or lp is None or not isinstance(body,dict)
                    or not _text(body.get("padNet"),empty=True)):
                ev["unknown_references"].append({**ref,"reason":"ambiguous_local_identity_or_pad_net"})
                continue
            net=body["padNet"]
            if lp["type"]=="PAD":
                if not isinstance(lp.get("inner"),dict) or lp["inner"].get("num")!=num or not num:
                    ev["unknown_references"].append({**ref,"reason":"local_pad_number_conflict"})
                    continue
                q=lp["inner"]
                geom={"raw_local_center_units":[q.get("centerX"),q.get("centerY")]} if all(
                    _num(q.get(k)) for k in ("centerX","centerY")) else {}
                ev["source_pad_identities"].append({**ref,"source_number":num,
                    "source_net_name":net or None,"net_source_state":(
                        "empty" if not net else "unique_live_net" if named_nets[net]==1 else "undeclared"),
                    "local_record_type":"PAD", "identity_only":True,
                    "source_transform_unverified":True,**geom})
                matched.add((cid,pid,num))
                if net and named_nets[net]!=1:
                    ev["unknown_references"].append({**ref,"reason":"pad_source_net_undeclared"})
            elif lp["type"] in ("POLY","FILL","STRING") and num=="":
                ev["source_nonpad_references"].append({**ref,"source_number":"",
                    "local_record_type":lp["type"],"source_net_name":net or None,
                    "copper_semantics":"unknown_not_a_pad_record","net_source_state":(
                        "empty" if not net else "unique_live_net" if named_nets[net]==1 else "undeclared")})
                if net and named_nets[net]!=1:
                    ev["unknown_references"].append({**ref,"reason":"nonpad_source_net_undeclared"})
            else:
                ev["unknown_references"].append({**ref,"reason":"unverified_nonpad_or_number"})
    for cid in groups.keys()-comps.keys():
        ev["unknown_references"].append({"component_id":cid,"reason":"orphan_pad_net_component"})
    for cid,pid,num in sorted(expected-matched):
        ev["unknown_references"].append({"component_id":cid,"local_id":pid,"source_number":num,
                                         "reason":"expected_local_pad_has_no_matched_row"})
    ev.update({"unknown_reason":"source_identity_only_no_board_pad_transform_or_electrical_proof",
               "source_component_count":len(comps),"source_confirmed_alias_component_count":valid_comp,
               "expected_source_pad_count":len(expected),"source_pad_identity_count":len(ev["source_pad_identities"]),
               "source_nonpad_reference_count":len(ev["source_nonpad_references"]),
               "nonpad_type_counts":dict(Counter(r["local_record_type"]for r in ev["source_nonpad_references"])),
               "unknown_reference_count":len(ev["unknown_references"]),
               "unclassified_source_pad_net_rows":ev["source_pad_net_record_count"]-len(ev["source_pad_identities"])-len(ev["source_nonpad_references"]),
               "missing_expected_source_pad_count":len(expected-matched),
               "pad_identity_list_sha256":_hash(ev["source_pad_identities"]),
               "nonpad_reference_list_sha256":_hash(ev["source_nonpad_references"])})
    return ev


# A more restrictive consumer-only source scope. A source-only outline may
# remain a useful candidate even if this completeness guard is not satisfied.
# Do not alter the original dimensions/primary geometry or prior evidence.
def _nominal_review_scope(docs, rows, outline, pad_evidence):
    result = {"version": "single_native_outline_scan/v1", "verified": False}
    if outline.get("source_outline_closed") is not True:
        return result
    panel_count = sum(isinstance(d, dict) and d.get("kind") == "panel" for d in docs)
    result["panel_document_count"] = panel_count
    if panel_count:
        return result
    logical = _layers(rows, "LAYER")
    if logical is None:
        return result
    # Explicit additional PCB outline roles or layer aliases must not be
    # concealed under a different numeric layer ID.
    outline_roles = {"OUTLINE", "BOARDOUTLINE", "BOARD_OUTLINE", "PCB_OUTLINE", "BOARD_SHAPE", "BOARDSHAPE"}
    for code, (_, layer) in logical.items():
        role = layer.get("layerType")
        if not _text(role) or (code != 11 and role.upper() in outline_roles):
            return result
    known_geometry = {"LINE", "POLY", "FILL", "POUR", "VIA", "PAD", "STRING", "COMPONENT", "ATTR"}
    known_meta = {"ACTIVE_LAYER", "CANVAS", "DOCHEAD", "LAYER", "LAYER_PHYS",
                  "META", "NET", "PAD_NET", "PREFERENCE", "PRIMITIVE", "RULE", "SILK_OPTS"}
    # All PCB record types must be accounted for. A future shape vocabulary
    # or an additional outline-layer record is not silently ignored.
    known = known_geometry | known_meta | {"POURED", "LAYER_FILL"}
    ids = []
    # Bounded linear lookup, not a scan per poured record.
    pour_layers = defaultdict(list)
    for r in rows:
        if r["type"] == "POUR" and isinstance(r.get("id"), str) and isinstance(r.get("inner"), dict):
            pour_layers[r["id"]].append(r["inner"].get("layerId"))
    for r in rows:
        t, v = r["type"], r.get("inner")
        if t not in known or not isinstance(v, dict):
            return result
        if t in known_geometry:
            c = v.get("layerId")
            if type(c) is not int or c <= 0 or c not in logical or "layer" in v or "layerCode" in v:
                return result
            if c == 11:
                if t != "POLY":
                    return result
                ids.append(r.get("id"))
            if t == "COMPONENT" and v.get("footprintPrimitives") is not False:
                return result
        elif t == "LAYER_FILL":
            k = _key(r, t, 2)
            if not k or type(k[1]) is not int or k[1] not in COPPER:
                return result
        elif t == "POURED":
            k = _key(r, t, 2)
            if not k or not _text(k[1]):
                return result
            layers = pour_layers[k[1]]
            if len(layers) != 1 or type(layers[0]) is not int or layers[0] not in COPPER:
                return result
        elif t not in ("ACTIVE_LAYER", "LAYER") and "layerId" in v:
            return result
    if len(ids) != 8 or sorted(ids) != sorted(s["source_id"] for s in outline["source_segments"]):
        return result
    result["pcb_outline_record_count"] = len(ids)
    canvases = [r["inner"] for r in rows if r["type"] == "CANVAS"]
    if (len(canvases) != 1 or canvases[0].get("unit") not in ("mm", "mil") or
            not all(_num(canvases[0].get(k)) for k in ("originX", "originY"))):
        return result
    # CANVAS unit is a display option, not a native coordinate-unit field.
    # Require all placed components to have verified local library binding,
    # and conservatively reject any footprint geometry on the outline layer.
    ncomp = sum(r["type"] == "COMPONENT" for r in rows)
    if ncomp and (not isinstance(pad_evidence, dict) or
                  pad_evidence.get("source_confirmed_alias_component_count") != ncomp):
        return result
    libcount = 0
    for d in docs:
        if not isinstance(d, dict) or d.get("doc_type") != "FOOTPRINT":
            continue
        if not _clean_doc(d):
            return result
        libcount += 1
        local_logical = _layers(d["_records"], "LAYER")
        if local_logical is None or any(
                not _text(v.get("layerType")) or (code != 11 and
                v["layerType"].upper() in outline_roles)
                for code, (_,v) in local_logical.items()):
            return result
        for r in d["_records"]:
            t, v = r["type"], r.get("inner")
            if t not in known_geometry | known_meta or not isinstance(v, dict):
                return result
            if t in known_geometry:
                c = v.get("layerId")
                if type(c) is not int or c <= 0 or c == 11 or c not in local_logical or "layer" in v or "layerCode" in v:
                    return result
    result.update(verified=True, pcb_outline_record_count=8,
                  outline_source_ids=sorted(ids), checked_footprint_document_count=libcount,
                  source_component_count=ncomp, source_canvas_display_unit=canvases[0]["unit"],
                  source_canvas_unit_is_not_coordinate_unit=True)
    return result


def _historical_source_evidence(docs, clean_input=True):
    if not isinstance(docs,list):
        return None
    pcbs=[d for d in docs if isinstance(d,dict) and d.get("kind")=="pcb"]
    if len(pcbs)!=1 or pcbs[0].get("format")!="epru2-log":
        return None
    d=pcbs[0]
    rows=d.get("_records")
    if not isinstance(rows,list) or len(rows)>MAX_RECORDS:
        return None
    # Opt in only to the observed alternate source forms. Previous direct
    # FOOTPRINT, normal board outline and valid positive stack stay untouched.
    outline_form=any(isinstance(r,dict) and r.get("type")=="POLY"
        and isinstance(r.get("inner"),dict) and r["inner"].get("layerId")==11
        and r["inner"].get("polyType")=="NORMAL" for r in rows)
    alias_form=any(isinstance(r,dict) and r.get("type")=="ATTR"
        and isinstance(r.get("inner"),dict) and r["inner"].get("key")=="FootprintName"
        for r in rows) and not any(isinstance(r,dict) and r.get("type")=="ATTR"
        and isinstance(r.get("inner"),dict) and r["inner"].get("key")=="Footprint" for r in rows)
    phy_form=all(any(isinstance(r,dict) and r.get("type")=="LAYER_PHYS"
        and (k:=_key(r,"LAYER_PHYS",2)) and k[1]==c and isinstance(r.get("inner"),dict)
        and r["inner"].get("thickness")==0 for r in rows) for c in (15,16))
    if not (outline_form or alias_form or phy_form):
        return None
    ev={"kind":FIELD,**_scope(),"source_document":d.get("path"),"pcb_uuid":d.get("uuid")}
    if outline_form:
        ev["rounded_outline_candidate_present"]=True
    if (clean_input is not True or not _clean_doc(d) or not _text(d.get("uuid"))
            or sum(isinstance(x,dict) and x.get("uuid")==d["uuid"] for x in docs)!=1):
        ev["scope_unknown_reason"]="input_incomplete_or_ambiguous_pcb"
        return ev
    h=next(r.get("inner")for r in rows if r["type"]=="DOCHEAD")
    if not isinstance(h,dict) or h.get("docType")!="PCB" or h.get("uuid")!=d["uuid"]:
        ev["scope_unknown_reason"]="unverified_dochead"
        return ev
    logical=_layers(rows,"LAYER")
    physical=_layers(rows,"LAYER_PHYS")
    if outline_form:
        ev["rounded_outline_source"]=_outline(rows,logical)
    if phy_form:
        ev["logical_physical_placeholder_source"]=_layer_placeholder(logical,physical)
    if alias_form:
        ev["footprintname_pad_identity_source"]=_pads(docs,d,rows)
    if outline_form:
        ev["rounded_outline_source"]["nominal_review_source_scope"] = _nominal_review_scope(
            docs, rows, ev["rounded_outline_source"], ev.get("footprintname_pad_identity_source"))
    return ev


def source_evidence(docs, clean_input=True):
    old = _historical_source_evidence(docs, clean_input)
    import native_instance_revision_evidence as revision
    new = revision.source_evidence(docs, clean_input)
    if new is None:
        return old
    if old is None:
        return new
    # Preserve the existing source receipts/unknowns byte-for-byte. The
    # optional alternative source scopes have their own independent gates.
    for k in ("straight_outline_candidate_present", "straight_outline_source",
              "explicit_instance_revision_candidate_present",
              "explicit_instance_footprint_conflict_source",
              "instance_revision_scope_unknown_reason"):
        if k in new:
            old[k] = new[k]
    return old

def summary(ev):
    out=dict(ev)
    k="footprintname_pad_identity_source"
    if k in out:
        out[k]={a:b for a,b in out[k].items() if a not in (
            "source_pad_identities","source_nonpad_references","unknown_references")}
    k="explicit_instance_footprint_conflict_source"
    if k in out:
        receipt=out[k]
        # Complete source identity list is always in BoardIR. Keep a bounded
        # preview with counts and digest in ordinary JSON/stdio extraction.
        out[k]={a:b for a,b in receipt.items()if a not in ("identities","unknown_references")}
        out[k]["source_identity_preview"]=receipt.get("identities",[])[:100]
        out[k]["source_unknown_preview"]=receipt.get("unknown_references",[])[:100]
        out[k]["source_identity_preview_is_complete"]=len(receipt.get("identities",[]))<=100
        out[k]["source_unknown_preview_is_complete"]=len(receipt.get("unknown_references",[]))<=100
    return out
