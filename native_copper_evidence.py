"""Source-only epru2 logical/physical copper declaration evidence.

Calibrated on a single original public board: codes 1,15,16,2 correlate to
all 428 same-commit copper Gerber LINE segments. Not CAM or stack completeness,
material, thickness-unit, connectivity or coupon authority. No order changes.
"""
import json
import math
from collections import Counter

FIELD = "native_copper_layer_source_evidence"
COPPER_CODES = {1,2,*range(15,47)}
SHAPES = {"LINE","ARC","PAD","POLY","FILL","POUR","POURED","REGION"}

def _key(r):
    try:
        key = json.loads(r.get("id"))
    except (TypeError, ValueError, RecursionError):
        return None
    return key if isinstance(key,list) and len(key)==2 and key[0]==r.get("type") else None

def _id_code(r):
    k=_key(r)
    return k[1] if k and type(k[1]) is int else None

def _role(c):
    return ("TOP","Top Layer") if c==1 else ("BOTTOM","Bottom Layer") if c==2 else ("SIGNAL","Inner"+str(c-14))

def _num(v):
    return type(v) in (int,float) and abs(v)<=100000 and math.isfinite(v)

def source_evidence(docs, clean_input=True):
    d=[x for x in docs if x.get("kind")=="pcb"]
    if len(d)!=1 or d[0].get("format")!="epru2-log":
        return None
    d=d[0]
    rows=d.get("_records") or []
    ev={"kind":FIELD,"status":"unknown","candidate_only":True,
        "feeds_coupon":False,"layout_unverified":True,"geometry_complete":False,
        "stack_complete":False,"source_document":d.get("path"),
        "declared_copper_count_candidate":None,"ordered_copper_records":[],
        "unknown_reasons":["source_only_not_cam_stack_or_coupon_authority"]}
    def reject(reason):
        ev["unknown_reasons"].append(reason)
        return ev
    if (not clean_input or d.get("bad_lines") or d.get("truncated") or
            d.get("strict_json_errors") or d.get("superseded_records") or
            d.get("deleted_records")):
        return reject("input_incomplete_or_superseded")
    heads=[r for r in rows if r.get("type")=="DOCHEAD"]
    if (len(heads)!=1 or not isinstance(heads[0].get("inner"),dict) or
            heads[0]["inner"].get("docType")!="PCB" or
            d.get("record_counts",{}).get("DOCHEAD")!=1):
        return reject("unverified_board_dochead")
    logical={};physical={}
    for t,bucket in (("LAYER",logical),("LAYER_PHYS",physical)):
        matches=[r for r in rows if r.get("type")==t]
        if (not matches or len(matches)!=d.get("record_counts",{}).get(t)
                or len(matches)!=d.get("resolved_counts",{}).get(t)):
            return reject("unverified_raw_layer_record_count")
        for r in matches:
            c=_id_code(r);v=r.get("inner")
            if (type(c) is not int or not isinstance(v,dict) or c in bucket or
                    ("layerId" in v and (type(v["layerId"]) is not int or v["layerId"]!=c))):
                return reject("ambiguous_layer_source_identity")
            bucket[c]=r
    if not COPPER_CODES<=set(logical):
        return reject("missing_logical_template_slots")
    enabled=set()
    for c,r in logical.items():
        v=r["inner"];role=v.get("layerType");name=v.get("layerName")
        if c not in COPPER_CODES:
            if isinstance(role,str) and role.strip().upper() in {"TOP","BOTTOM","SIGNAL","PLANE"}:
                return reject("unexpected_copper_role")
            continue
        if (role,name)!=_role(c) or type(v.get("use")) is not bool:
            return reject("unverified_copper_role_or_enablement")
        if v["use"]:
            enabled.add(c)
    if not {1,2}<=enabled:
        return reject("missing_outer_enabled_copper")
    ordered=[1]+sorted(enabled-{1,2})+[2]
    if set(ordered[1:-1])!=set(range(15,15+len(ordered)-2)):
        return reject("noncontiguous_enabled_inner_copper")
    phys_enabled=set();z_seen=set()
    for c,r in physical.items():
        v=r["inner"];th=v.get("thickness");z=v.get("zIndex")
        if not _num(th) or th<0 or type(z) is not int or z<0 or z in z_seen:
            return reject("invalid_physical_layer_record")
        z_seen.add(z)
        if c not in COPPER_CODES:
            # Other physical entries are raw declarations only; do not
            # infer materials or order thickness from them.
            continue
        if th>0:
            if v.get("material") not in (None,"","COPPER"):
                return reject("conflicting_positive_copper_material")
            phys_enabled.add(c)
    if phys_enabled!=enabled:
        return reject("logical_physical_copper_mismatch")
    if sorted(enabled,key=lambda c:physical[c]["inner"]["zIndex"])!=ordered:
        return reject("physical_copper_order_conflict")
    for r in rows:
        if r.get("type") not in SHAPES:
            continue
        v=r.get("inner")
        if not isinstance(v,dict):
            return reject("malformed_geometry_record")
        c=v.get("layerId")
        # Non-copper object roles, including MULTI=12, are not promoted.
        if type(c) is int and c in COPPER_CODES-enabled:
            return reject("explicit_geometry_on_disabled_copper")
        if type(c) is not int and c is not None:
            return reject("unverified_geometry_layer_alias")
    nets=set()
    for r in rows:
        if r.get("type")=="NET":
            k=_key(r)
            if k and isinstance(k[1],str) and k[1]:
                nets.add(k[1])
    # These are string joins/counts, NOT proof of physical continuity.
    net_counts={c:Counter()for c in ordered}
    for r in rows:
        t=r.get("type")
        if t not in ("LINE","POUR"):
            continue
        v=r["inner"]
        c=v.get("layerId");name=v.get("netName")
        if type(c) is not int or c not in enabled:
            continue
        kind="line" if t=="LINE" else "pour"
        net_counts[c][kind+"_records"]+=1
        if isinstance(name,str) and name and name in nets:
            net_counts[c][kind+"_with_source_net_name"]+=1
    ev["declared_copper_count_candidate"]=len(ordered)
    ev["source_net_record_names"]=len(nets)
    ev["ordered_copper_records"]=[
        {"source_layer_code":c,"source_logical_role":_role(c)[0],
         "source_logical_name":_role(c)[1],
         "source_enabled":True,"physical_positive_thickness_record":True,
         "physical_z_index":physical[c]["inner"]["zIndex"],
         "physical_thickness_unit_verified":False,
         "source_layer_id":logical[c]["id"],
         "source_phys_id":physical[c]["id"],
         "source_record_counts":dict(net_counts[c])}
        for c in ordered]
    ev["disabled_copper_template_slots"]=len(COPPER_CODES-enabled)
    ev["candidate_from"]="explicit_logical_enabled_and_positive_physical_source_records"
    ev["net_continuity_verified"]=False
    return ev
