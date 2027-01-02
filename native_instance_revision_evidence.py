"""Independent explicit native revision / straight-outline evidence.

Source declarations only. No new physical PAD, copper connectivity, actual
fabrication dimensions, coupon eligibility, or manufactured-board authority.
The native renderer's documented instance-Footprint precedence motivates
inspection, not proof of all input geometry (easyeda-pro-viewer f7d4487,
src/core/render/pcb.ts). This independent checker does not use its heuristic
fallback or stale copper-cache rendering.
"""
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import math

D=Decimal
UNIT=D("0.0254")
MAX_DOC_ROWS=100_000
MAX_EDGE=512
TOMBSTONE_SCOPE={"NET","PAD_NET","RULE_SELECTOR"}
GEOMETRY={"LINE","ARC","POLY","POUR","FILL","REGION","PAD","VIA",
          "STRING","TEXT","COMPONENT","ATTR"}
META={"ACTIVE_LAYER","CANVAS","DOCHEAD","ELE_PLACEHOLDER","LAYER","LAYER_PHYS",
      "META","NET","PAD_NET","PREFERENCE","PRIMITIVE","RULE","RULE_SELECTOR",
      "RULE_TEMPLATE","SILK_OPTS"}
OUTLINE_ROLES={"OUTLINE","BOARDOUTLINE","BOARD_OUTLINE","PCB_OUTLINE","BOARD_SHAPE","BOARDSHAPE"}
COPPER={1,2,*range(15,47)}


def _native():
    import native_modern_pcb_source_evidence as n
    return n


def _num(v):
    if type(v) not in (int,float) or abs(v)>100000 or not math.isfinite(v):
        return None
    return D(str(v))


def _scope():
    return {"candidate_only":True,"geometry_complete":False,
            "physical_validation":"per_input_cam_not_checked","feeds_coupon":False,
            "net_continuity_verified":False,"status":"unknown"}


def _digest(v):
    try:
        return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,
            separators=(",",":"),allow_nan=False).encode()).hexdigest()
    except (ValueError,TypeError,UnicodeError,RecursionError):
        return None



def _semantic_reduced_key(typ,raw):
    """Exact parsed keyed-ID structure, not string formatting. Recheck the
    actual source live+deleted ledger for the three limited native types."""
    n=_native()
    if not n._text(raw):return None
    try:k=json.loads(raw)
    except (ValueError,TypeError,RecursionError):return None
    if not isinstance(k,list)or not k or k[0]!=typ:return None
    if typ=="NET" and len(k)==2 and n._text(k[1],empty=True):
        return tuple(k)
    if typ=="PAD_NET" and len(k)==4 and n._text(k[1])and n._text(k[2],empty=True)and n._text(k[3]):
        return tuple(k)
    if (typ=="RULE_SELECTOR" and len(k)==2 and isinstance(k[1],list) and len(k[1])==2
        and k[1][0]=="NET" and n._text(k[1][1],empty=True)):
        return (typ,"NET",k[1][1])
    return None

def _active_doc(d, permitted_deleted=frozenset()):
    """Permit only audited final-reduction tombstones in an explicit closed
    type scope, *not* on the historic native evidence path. The parser's
    resolve_records counts every duplicate normalized segment/id as
    superseded, even if its latest state is a deletion; zero proves no
    active/deleted key collision in this single DOCHEAD segment.
    """
    n=_native();rows=d.get("_records")
    if (not isinstance(rows,list) or len(rows)>MAX_DOC_ROWS or
        d.get("format")!="epru2-log" or d.get("bad_lines") or d.get("truncated")
        or d.get("superseded_records")!=0 or d.get("strict_json_errors")
        or d.get("binding_parse_errors") or d.get("outline_parse_error") or d.get("warnings")):
        return None
    if any(not isinstance(r,dict) or not n._text(r.get("type")) or
           r.get("deleted") is not False or not isinstance(r.get("inner"),dict)
           for r in rows):
        return None
    cnt=Counter(r["type"]for r in rows)
    if cnt["DOCHEAD"]!=1 or dict(cnt)!=d.get("resolved_counts"):
        return None
    rc=d.get("record_counts");nd=d.get("deleted_records")
    if (not isinstance(rc,dict) or type(nd)is not int or nd<0 or
        any(not n._text(k) or type(v)is not int or v<cnt[k] for k,v in rc.items()) or
        set(cnt)-set(rc)):
        return None
    delta={k:v-cnt[k]for k,v in rc.items()if v!=cnt[k]}
    if sum(delta.values())!=nd or not set(delta)<=set(permitted_deleted):
        return None
    ids=[r.get("id")for r in rows if r["type"]!="DOCHEAD"]
    if any(not n._text(i)for i in ids) or len(ids)!=len(set(ids)):
        return None
    if delta:
        dead=d.get("_deleted_key_evidence")
        if (not isinstance(dead,list) or len(dead)!=nd or
            any(not isinstance(r,dict) or set(r)!={"type","id"} or not n._text(r.get("type"))for r in dead)
            or dict(Counter(r["type"]for r in dead))!=delta):
            return None
        # Internal keyed JSON text can vary in spaces/escape spelling even
        # when the semantic ID is equal. Do not use superseded count alone.
        tk=set(delta)
        dead_key=[_semantic_reduced_key(r["type"],r["id"])for r in dead]
        live_key=[_semantic_reduced_key(r["type"],r["id"])for r in rows if r["type"]in tk]
        if (None in dead_key or None in live_key or len(dead_key)!=len(set(dead_key)) or
            len(live_key)!=len(set(live_key)) or set(dead_key)&set(live_key)):
            return None
    h=next(r["inner"]for r in rows if r["type"]=="DOCHEAD")
    if not n._text(d.get("uuid")) or h.get("uuid")!=d["uuid"] or h.get("docType")!=d.get("doc_type"):
        return None
    return {"deleted_type_counts":delta,"resolved_record_count":len(rows),
            "live_ids_unique":True,"superseded_records":0,
            "source_reducer_no_live_deleted_id_collision":True,
            "normalized_live_deleted_semantic_key_disjoint":True,
            "deleted_key_ledger_sha256":_digest(d.get("_deleted_key_evidence"))if delta else None,
            "scope":"single_doc_resolved_live_records_no_superseded_ids"}


def _library_index(docs):
    n=_native();out=defaultdict(list)
    for d in docs:
        if isinstance(d,dict) and n._text(d.get("uuid")):
            out[d["uuid"]].append(d)
    return out


def _library(libs,uid,role):
    if not _native()._text(uid) or len(libs.get(uid,[]))!=1:return None
    d=libs[uid][0]
    return d if d.get("doc_type")==role and _active_doc(d) is not None else None


def _attrs_components(rows):
    n=_native();c={};attrs=defaultdict(lambda:defaultdict(list))
    for r in rows:
        v=r["inner"]
        if r["type"]=="COMPONENT":
            if not n._text(r["id"]) or r["id"] in c:return None,None
            c[r["id"]]=v
        elif r["type"]=="ATTR":
            if n._text(v.get("parentId")) and n._text(v.get("key")):
                attrs[v["parentId"]][v["key"]].append(r)
    return c,attrs


def _ref(a,embedded,key):
    """No alias guessing or suffix matching. Exact active ATTR identity and
    absence of competing embedded/ref aliases; old identity remains intact."""
    n=_native()
    normalized=lambda v:"".join(x for x in v.casefold()if x.isalnum())
    aliases={"Footprint":{"footprint","footprintref","footprintid","footprintname","封装"},
             "Device":{"device","deviceref","deviceid","devicename","器件"},
             "Designator":{"designator","refdes","reference","位号"}}
    normalized_aliases={normalized(v)for v in aliases[key]}
    if (not isinstance(embedded,dict) or
        any(not isinstance(k,str) or normalized(k)in normalized_aliases for k in embedded) or
        any(k!=key and normalized(k)in normalized_aliases for k in a)):
        return None
    v=a.get(key,[])
    if len(v)!=1 or not n._text(v[0]["inner"].get("value")):return None
    return v[0]["inner"]["value"],v[0]["id"]


def _flat_polyline(path):
    """Bounded simple closed flat L path, exact Decimal arithmetic only."""
    if (not isinstance(path,list)or len(path)<13 or len(path)>2*(MAX_EDGE+1)+1
        or path[2]!="L" or (len(path)-3)%2):
        return None
    raw=path[:2]+path[3:];vals=[_num(x)for x in raw]
    if any(x is None for x in vals):return None
    pts=list(zip(vals[::2],vals[1::2]))
    if pts[0]!=pts[-1] or len(set(pts[:-1]))!=len(pts)-1:return None
    edges=list(zip(pts,pts[1:]))
    if not 4<len(edges)<=MAX_EDGE or any(a==b for a,b in edges):return None
    # Use the existing already-tested outline topology authority first.
    import eprj3_parser
    err=eprj3_parser._outline_chain_error([[tuple(float(x)for x in q)for q in pts]])
    if err:return None
    area=sum(a[0]*b[1]-a[1]*b[0]for a,b in edges)
    if area==0:return None
    cross=lambda a,b,c:(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a,b,c):
        return cross(a,b,c)==0 and all(min(a[i],b[i])<=c[i]<=max(a[i],b[i])for i in (0,1))
    def intersect(a,b,c,d):
        x,y,z,t=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
        return ((x>0>y or y>0>x) and (z>0>t or t>0>z)) or any(
            on(u,v,w)for u,v,w in ((a,b,c),(a,b,d),(c,d,a),(c,d,b)))
    for i,(a,b)in enumerate(edges):
        for j in range(i+1,len(edges)):
            c,e=edges[j]
            if j==i+1:
                if on(a,b,e) or on(c,e,a):return None
            elif i==0 and j==len(edges)-1:
                if on(a,b,c) or on(c,e,b):return None
            elif intersect(a,b,c,e):
                return None
    dims=[max(v)-min(v)for v in zip(*pts)]
    if min(dims)<=0:return None
    return pts,dims


def verify_outline_receipt(shape):
    """Revalidate the raw path/receipt for the optional nominal-size reader."""
    if not isinstance(shape,dict)or shape.get("source_outline_closed")is not True:
        return None
    proof=shape.get("nominal_review_source_scope")
    if (not isinstance(proof,dict)or proof.get("verified")is not True
        or proof.get("version")!="single_native_flat_line_outline_scan/v1"
        or proof.get("pcb_outline_record_count")!=1 or proof.get("panel_document_count")!=0
        or shape.get("candidate_only")is not True or shape.get("feeds_coupon")is not False
        or shape.get("source_unit_basis")!="candidate_epru2_mil_calibration_not_per_input_cam"):
        return None
    raw=shape.get("source_path");got=_flat_polyline(raw)
    width=_num(shape.get("source_stroke_units"))
    if got is None or width is None or width<=0 or not _native()._text(shape.get("source_record_id")):
        return None
    pts,dims=got
    receipt=shape.get("source_centerline_envelope_mm")
    if (not isinstance(receipt,dict)or [receipt.get("width"),receipt.get("height")]!=[float(v*UNIT)for v in dims]
        or shape.get("source_segment_count")!=len(pts)-1
        or proof.get("outline_source_ids")!=[shape["source_record_id"]]):
        return None
    return [v*UNIT for v in dims],width*UNIT,len(pts)-1


def _logical_valid(rows):
    layers=_native()._layers(rows,"LAYER")
    if layers is None or 11 not in layers:return None
    if layers[11][1].get("layerType")!="OUTLINE" or layers[11][1].get("use")is not True:
        return None
    for c,(_,v)in layers.items():
        role=v.get("layerType")
        if not _native()._text(role) or (c!=11 and role.upper()in OUTLINE_ROLES):return None
    return layers


def _geometry_scope(rows,layers,allow_outline):
    """Known outline/non-outline records only; copper caches are never
    assigned guessed geometry or mechanical outline semantics."""
    ids=[];cache_orphans=0;live_pour={}
    for r in rows:
        if r["type"]=="POUR":
            v=r["inner"];lid=v.get("layerId")
            if type(lid)is not int or lid not in COPPER or lid not in layers:return None
            live_pour[r["id"]]=lid
    for r in rows:
        t,v=r["type"],r["inner"];lid=v.get("layerId")
        if t in GEOMETRY:
            if "layer" in v or "layerCode" in v:return None
            # Native VIA can have no single copper layer: it is a drill/span,
            # not an outline POLY. Never infer its electrical geometry here.
            if not(t=="VIA" and "layerId"not in v):
                if type(lid)is not int or lid not in layers:return None
            if lid==11 or (isinstance(v.get("polyType"),str)and v["polyType"].upper()in OUTLINE_ROLES):
                if not allow_outline or t!="POLY"or lid!=11 or v.get("polyType")!="BOARD_OUTLINE":
                    return None
                ids.append(r["id"])
            if t=="COMPONENT"and (v.get("layerIdReplacements")is not None or
                ("footprintPrimitives"in v and v["footprintPrimitives"]is not False)):
                return None
        elif t=="POURED":
            k=_native()._key(r,"POURED",2)
            if not k or not _native()._text(k[1]) or set(v)!={"pourFill"} or not isinstance(v["pourFill"],list):
                return None
            if k[1]not in live_pour:cache_orphans+=1
        elif t=="LAYER_FILL":
            k=_native()._key(r,t,2)
            if not k or type(k[1])is not int or k[1]not in COPPER:return None
        elif t=="PANELIZE":
            # Only disabled explicit single-piece authoring preference is
            # tolerated; this does not assert actual order is single-piece.
            if (not allow_outline or v.get("on")is not False or type(v.get("row"))is not int or
                type(v.get("column"))is not int or v["row"]!=1 or v["column"]!=1 or
                any(not isinstance(v.get(x),dict)or v[x].get("on")is not False
                    for x in ("horizontalStamp","verticalStamp"))):
                return None
        elif t in META:
            if t not in ("ACTIVE_LAYER","LAYER")and "layerId"in v:return None
        else:return None
    return ids,cache_orphans


def _outline(docs,d,rows,libs,reducer):
    ev={**_scope(),"unknown_reason":"unverified_single_flat_source_outline",
        "source_centerline_envelope_mm":None}
    layers=_logical_valid(rows)
    if layers is None:return ev
    sc=_geometry_scope(rows,layers,True)
    if sc is None or len(sc[0])!=1:return ev
    rid=sc[0][0];r=next(q for q in rows if q["id"]==rid)
    v=r["inner"];path=v.get("path");width=_num(v.get("width"))
    if (v.get("netName")!=""or v.get("partitionId") not in ("",None)or
        type(v.get("groupId"))not in (int,str)or v["groupId"] not in ("",0)or
        type(v.get("locked"))is not bool or width is None or width<=0):
        return ev
    got=_flat_polyline(path)
    if got is None or _digest(r) is None:return ev
    pts,dims=got
    canvases=[r["inner"]for r in rows if r["type"]=="CANVAS"]
    if (len(canvases)!=1 or canvases[0].get("unit")not in ("mm","mil")or
        any(_num(canvases[0].get(k))is None for k in ("originX","originY"))):
        return ev
    if any(x.get("kind")=="panel" for x in docs):return ev
    c,a=_attrs_components(rows)
    if c is None:return ev
    used=set()
    for cid,val in c.items():
        f=_ref(a[cid],val.get("attrs"),"Footprint")
        # No Device fallback for checking whether a footprint may carry
        # extra mechanical geometry.
        if not f:return ev
        used.add(f[0])
    for fp in used:
        q=_library(libs,fp,"FOOTPRINT")
        if q is None:return ev
        ll=_logical_valid(q["_records"])
        if ll is None:return ev
        qs=_geometry_scope(q["_records"],ll,False)
        if qs is None or qs[0] or qs[1]:return ev
    # Reuse the current production topology/size reader, demanding its
    # unrounded centerline envelope agrees with this exact source scan.
    import eprj3_parser
    warns=[];old=eprj3_parser._extract_outline(docs,warns)
    actual=[v*UNIT for v in dims]
    if (warns or not isinstance(old,dict)or old.get("source_document")!=d.get("path")or
        any(type(old.get(k))not in (int,float)or not math.isfinite(old[k])
            or abs(D(str(old[k]))-target)>D("0.000001")
            for k,target in zip(("width_mm_exact","height_mm_exact"),actual))):
        return ev
    ev.update({"unknown_reason":"source_single_flat_centerline_not_cam_or_factory",
        "source_outline_closed":True,"source_segment_count":len(pts)-1,
        "source_centerline_envelope_mm":{"width":float(actual[0]),"height":float(actual[1])},
        "source_unit_basis":"candidate_epru2_mil_calibration_not_per_input_cam",
        "source_record_id":rid,"source_record_sha256":_digest(r),"source_path":path,
        "source_stroke_units":v["width"],"source_document":d["path"],
        "nominal_review_source_scope":{"verified":True,"version":"single_native_flat_line_outline_scan/v1",
            "pcb_outline_record_count":1,"outline_source_ids":[rid],"panel_document_count":0,
            "source_component_count":len(c),"checked_referenced_footprint_count":len(used),
            "source_canvas_display_unit":canvases[0]["unit"],"source_canvas_unit_is_not_coordinate_unit":True,
            "existing_outline_reader_envelope_agrees":True,"unresolved_poured_cache_count_not_copper_proof":sc[1],
            "resolver":reducer}})
    return ev


def _pad_local_fields(r):
    v=r["inner"];p=v.get("defaultPad")
    if (v.get("padType")!="NORMAL"or v.get("hole")is not None or v.get("specialPad")!=[]or
        type(v.get("layerId"))is not int or v["layerId"]not in (1,2) or
        v.get("netName")!=""or not isinstance(p,dict)or p.get("padType")not in ("ELLIPSE","RECT")or
        any(_num(v.get(k))is None for k in ("centerX","centerY","padAngle","padOffsetX","padOffsetY"))):
        return None
    w,h=_num(p.get("width")),_num(p.get("height"))
    if w is None or h is None or min(w,h)<=0 or _digest(r) is None:return None
    kind=p["padType"]
    if kind=="ELLIPSE" and w==h:
        if set(p)!={"padType","width","height"}:return None
        shape="circle"
    elif kind=="RECT" and _num(p.get("radius"))==0:
        if set(p)!={"padType","width","height","radius"}:return None
        shape="rectangle"
    else:return None
    return {"local_pad_layer_code":v["layerId"],"local_center_mil":[v["centerX"],v["centerY"]],
            "local_pad_offset_mil":[v["padOffsetX"],v["padOffsetY"]],"local_pad_angle_deg":v["padAngle"],
            "local_nominal_shape":shape,"local_nominal_width_mm":str(w*UNIT),
            "local_nominal_height_mm":str(h*UNIT),"local_nominal_width_mil":str(w),
            "local_nominal_height_mil":str(h),"through_hole":False,
            **({"local_nominal_diameter_mm":str(w*UNIT)}if shape=="circle"else {}),
            "source_pad_record_sha256":_digest(r)}


def _explicit_revision_pads(d,rows,libs,reducer):
    ev={**_scope(),"unknown_reason":"source_explicit_footprint_default_conflict_only",
        "source_explicit_revision_candidates":0,"source_identity_count":0,"source_unknown_count":0,
        "identities":[],"unknown_references":[],"local_nominal_geometry_only":True,"resolver":reducer}
    n=_native();c,a=_attrs_components(rows)
    if c is None:return ev
    groups=defaultdict(list);nets=Counter();bad=False
    for r in rows:
        if r["type"]=="PAD_NET":
            k=n._key(r,"PAD_NET",4)
            if not k or not all(n._text(x)for x in k[1:]):bad=True;break
            groups[k[1]].append((k,r))
        elif r["type"]=="NET":
            k=n._key(r,"NET",2)
            if not k or not n._text(k[1],empty=True):bad=True;break
            nets[k[1]]+=1
    if bad or any(v!=1 for v in nets.values())or set(groups)-set(c)or sum(map(len,groups.values()))>10_000:return ev
    unknown=ev["unknown_references"]
    for cid,ci in c.items():
        a0=a[cid];emb=ci.get("attrs")
        candidates=a0.get("Footprint",[])
        exact=d["uuid"]+"_"+cid
        if not any(r["inner"].get("value")==exact for r in candidates):continue
        ev["source_explicit_revision_candidates"]+=1
        f,de,design=(_ref(a0,emb,k)for k in ("Footprint","Device","Designator"))
        ref={"component_id":cid,"explicit_footprint_uuid":exact}
        def fail(reason):unknown.append({**ref,"reason":reason})
        if not(f and f[0]==exact and de and design):fail("conflicting_or_ambiguous_instance_refs");continue
        fp,device=_library(libs,f[0],"FOOTPRINT"),_library(libs,de[0],"DEVICE")
        if fp is None or device is None:fail("missing_or_ambiguous_explicit_or_device_library");continue
        metas=[r for r in device["_records"]if r["type"]=="META"]
        if len(metas)!=1 or not isinstance(metas[0]["inner"].get("attributes"),dict):
            fail("ambiguous_device_default");continue
        attrs=metas[0]["inner"]["attributes"];default=attrs.get("Footprint")
        if not n._text(default)or any(k!="Footprint"and "".join(x for x in k.casefold()if x.isalnum())in (
             "footprint","footprintname","footprintref","footprintid","封装")and v!=default for k,v in attrs.items()):
            fail("ambiguous_device_default");continue
        if default==f[0]:fail("no_conflicting_device_default_in_source");continue
        alt=_library(libs,default,"FOOTPRINT")
        if alt is None:fail("missing_or_ambiguous_device_default_footprint_library");continue
        # Deliberately restrict this alternate evidence to a complete single
        # local PAD identity and matching PAD_NET record. No guessed generic
        # multi-pad transform, N/PTH, empty/duplicate or non-PAD references.
        pads=[r for r in fp["_records"]if r["type"]=="PAD"]
        altpads=[r for r in alt["_records"]if r["type"]=="PAD"]
        pp=groups.get(cid,[])
        if len(pads)!=1 or len(altpads)!=1 or len(pp)!=1:
            fail("not_single_explicit_and_default_pad_net_bijection");continue
        p,b=pads[0],altpads[0];k,r=pp[0]
        net=r["inner"].get("padNet")
        if (p["id"]!=k[3] or p["inner"].get("num")!=k[2]or
            not n._text(net)or nets[net]!=1 or not n._text(k[2])or
            b["inner"].get("num")!=k[2]or b["id"]!=k[3]):
            fail("pad_net_or_default_counterpart_identity_unverified");continue
        ec,dc=_pad_local_fields(p),_pad_local_fields(b)
        # A verified exact source PAD identity remains useful even if its
        # local geometry is unsupported. Keep shape/dimension comparison unknown.
        gc=(ec is not None and dc is not None)
        if not gc:fail("unsupported_local_pad_geometry")
        ev["identities"].append({**ref,"designator":design[0],"device_uuid":de[0],
            "device_default_footprint_uuid":default,"explicit_ref_attr_id":f[1],
            "device_ref_attr_id":de[1],"device_meta_record_id":metas[0]["id"],
            "pad_net_record_id":r["id"],"source_local_pad_id":p["id"],"source_pad_number":k[2],
            "source_net_name":net,"explicit_local_geometry":ec,"device_default_local_geometry":dc,
            "local_geometry_comparison_status":"source_nominal_only"if gc else "unknown",
            "default_nominal_size_conflict":(any(ec[key]!=dc[key]for key in
                ("local_nominal_width_mm","local_nominal_height_mm"))if gc else None),
            "default_local_shape_conflict":(ec["local_nominal_shape"]!=dc["local_nominal_shape"]if gc else None),
            "source_transform_unverified":True,"identity_scope":"explicit_instance_local_source_only",
            "metadata_conflict_retained":True})
    ev.update(source_identity_count=len(ev["identities"]),source_unknown_count=len(unknown),
        local_nominal_size_conflict_count=sum(q["default_nominal_size_conflict"]is True for q in ev["identities"]),
        local_nominal_shape_conflict_count=sum(q["default_local_shape_conflict"]is True for q in ev["identities"]),
        local_geometry_compared_count=sum(q["local_geometry_comparison_status"]=="source_nominal_only"for q in ev["identities"]),
        identities_sha256=_digest(ev["identities"]))
    return ev


def source_evidence(docs,clean_input=True):
    n=_native()
    if not isinstance(docs,list):return None
    pcbs=[d for d in docs if isinstance(d,dict)and d.get("kind")=="pcb"]
    if len(pcbs)!=1 or pcbs[0].get("format")!="epru2-log":return None
    d=pcbs[0];rows=d.get("_records")
    if not isinstance(rows,list)or len(rows)>MAX_DOC_ROWS or not n._text(d.get("uuid")):return None
    flat=any(isinstance(r,dict)and r.get("type")=="POLY"and isinstance(r.get("inner"),dict)and
        r["inner"].get("layerId")==11 and r["inner"].get("polyType")=="BOARD_OUTLINE"and
        isinstance(r["inner"].get("path"),list)and len(r["inner"]["path"])>=13 and
        r["inner"]["path"][2]=="L"for r in rows)
    rev=any(isinstance(r,dict)and r.get("type")=="ATTR"and isinstance(r.get("inner"),dict)and
        r["inner"].get("key")=="Footprint"and n._text(r["inner"].get("parentId"))and
        r["inner"].get("value")==d["uuid"]+"_"+r["inner"]["parentId"]for r in rows)
    if not(flat or rev):return None
    ev={"kind":n.FIELD,**_scope(),"source_document":d.get("path"),"pcb_uuid":d.get("uuid")}
    if flat:ev["straight_outline_candidate_present"]=True
    if rev:ev["explicit_instance_revision_candidate_present"]=True
    libs=_library_index(docs);reducer=_active_doc(d,TOMBSTONE_SCOPE)
    if clean_input is not True or reducer is None or d.get("doc_type")!="PCB"or len(libs[d["uuid"]])!=1:
        ev["instance_revision_scope_unknown_reason"]="incomplete_or_unverified_active_source"
        return ev
    if flat:ev["straight_outline_source"]=_outline(docs,d,rows,libs,reducer)
    if rev:ev["explicit_instance_footprint_conflict_source"]=_explicit_revision_pads(d,rows,libs,reducer)
    return ev
