"""Scoped explicit-geometry revision audit v1; never order/fabrication authority.

Exact rational contact classification for same-layer same-net pad vs straight
round-ended track and concentric annular via. No inference from net names,
whole-board connectivity, stackup, nominal pours, filename or coupon inputs.
Input snapshots must provide stable object identities and declared geometry.
"""
import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path

VERSION = "1.0"
SCHEMA = "cg.contact_revision/v1"
MAX_BYTES = 8_000_000
MAX_OBJECTS = 1500
PAIR_BUDGET = 100_000
MAX_ENDPOINTS = 512

class EvidenceError(ValueError):
    pass

def require(cond, msg):
    if not cond: raise EvidenceError(msg)

def _num(v):
    require(type(v) in (int,float,Decimal), "missing_or_invalid_number")
    if type(v) is float:
        require(math.isfinite(v), "nonfinite_number")
    d = Decimal(str(v))
    require(d.is_finite() and abs(d)<=Decimal(10000), "number_outside_supported_bound")
    parts=d.as_tuple()
    require(len(parts.digits)<=64 and abs(parts.exponent)<=64,"overlong_numeric_representation")
    exact=Q(d)
    require((exact*1000000).denominator==1,"precision_beyond_1nm_grid")
    return exact

def _observed_area(v):
    require(type(v) in (int,float,Decimal),"invalid_observed_area")
    if type(v) is float:require(math.isfinite(v),"nonfinite_observed_area")
    d=Decimal(str(v))
    require(d.is_finite() and 0<=d<=Decimal(100000000),"invalid_observed_area")
    z=d.as_tuple();require(len(z.digits)<=64 and abs(z.exponent)<=64,"overlong_observed_area")
    q=Q(d);require((q*10**12).denominator==1,"observed_area_precision_beyond_1nm2")
    return q

def _positive(v):
    a=_num(v); require(0<a<=1000,"nonpositive_or_excessive_dimension"); return a

def _pt(v):
    require(isinstance(v,list) and len(v)==2,"invalid_xy")
    return (_num(v[0]),_num(v[1]))

def _id(v):
    require(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_.:/-]{1,120}",v) is not None,
            "invalid_stable_identity")
    return v

def _net(v):
    require(isinstance(v,str) and 0<len(v)<=160 and v.strip()==v
            and not any(ord(c)<32 for c in v), "unverified_net_identity")
    return v

def _layer(v):
    require(isinstance(v,str) and re.fullmatch(r"(?:F|B|In(?:[1-9]|[12][0-9]|3[0-2]))\.Cu",v) is not None,
            "unsupported_or_missing_layer")
    return v

def _mask_layer(v):
    require(v in ("F.Mask","B.Mask"),"invalid_mask_face"); return v

def _fields(g,required,allowed=()):
    require(isinstance(g,dict) and set(required)<=set(g)<=set(required)|set(allowed),
            "missing_or_conflicting_geometry_fields")

@dataclass(frozen=True)
class Pad:
    c: tuple
    hx: Q
    hy: Q
    r: Q

@dataclass(frozen=True)
class Track:
    a: tuple
    b: tuple
    r: Q
    start_id: str
    end_id: str

@dataclass(frozen=True)
class Via:
    c: tuple
    R: Q
    r: Q

@dataclass(frozen=True)
class Obj:
    id: str
    kind: str
    net: str
    layer: str
    geo: object

def parse_pad(g):
    require(isinstance(g,dict),"missing_geometry")
    t=g.get("shape")
    if t=="circle":
        _fields(g,("shape","center_mm","radius_mm"))
        r=_positive(g["radius_mm"]); return Pad(_pt(g["center_mm"]),r,r,r)
    require(t in ("rect","roundrect"),"unsupported_pad_shape")
    req=("shape","center_mm","size_mm","rotation_deg")+(("radius_mm",) if t=="roundrect" else ())
    _fields(g,req)
    s=g["size_mm"]; require(isinstance(s,list) and len(s)==2,"invalid_pad_size")
    a,b=_positive(s[0])/2,_positive(s[1])/2
    rot=_num(g["rotation_deg"]); require(rot in (0,90,180,270,-90,-180,-270),"noncardinal_pad_rotation")
    if rot%180==90:a,b=b,a
    r=_positive(g["radius_mm"]) if t=="roundrect" else Q(0)
    require(r<=min(a,b),"invalid_corner_radius")
    return Pad(_pt(g["center_mm"]),a,b,r)

def parse_obj(d):
    require(isinstance(d,dict),"invalid_object")
    ident=_id(d.get("id"));kind=d.get("kind");net=_net(d.get("net"));layer=_layer(d.get("layer"))
    require(d.get("geometry_complete") is True,"object_geometry_not_complete")
    g=d.get("geometry"); require(isinstance(g,dict),"missing_geometry")
    if kind=="pad":geo=parse_pad(g)
    elif kind=="track":
        _fields(g,("shape","start_mm","end_mm","width_mm","start_id","end_id"))
        require(g["shape"]=="capsule","unsupported_track_shape")
        a,b=_pt(g["start_mm"]),_pt(g["end_mm"])
        # Zero length track could be a point flash, but this contract is a
        # straight nondegenerate track. Do not invent an interpretation.
        require(a!=b,"zero_length_track")
        s,e=_id(g["start_id"]),_id(g["end_id"]); require(s.casefold()!=e.casefold(),"ambiguous_endpoint_ids")
        geo=Track(a,b,_positive(g["width_mm"])/2,s,e)
    elif kind=="via":
        _fields(g,("shape","center_mm","outer_diameter_mm","drill_diameter_mm","drill_center_mm"))
        require(g["shape"]=="annulus","unsupported_via_shape")
        c,hole=_pt(g["center_mm"]),_pt(g["drill_center_mm"])
        require(c==hole,"unsupported_eccentric_drill")
        R,r=_positive(g["outer_diameter_mm"])/2,_positive(g["drill_diameter_mm"])/2
        require(0<r<R,"invalid_annulus")
        geo=Via(c,R,r)
    else:raise EvidenceError("unsupported_copper_object_kind")
    return Obj(ident,kind,net,layer,geo)

def sq(p,q):return (p[0]-q[0])**2+(p[1]-q[1])**2

def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def on(a,b,c):
    return cross(a,b,c)==0 and min(a[0],b[0])<=c[0]<=max(a[0],b[0]) and min(a[1],b[1])<=c[1]<=max(a[1],b[1])

def intersects(a,b,c,d):
    k,l,m,n=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    return k*l<0 and m*n<0 or on(a,b,c) or on(a,b,d) or on(c,d,a) or on(c,d,b)

def point_segment2(p,a,b):
    v=(b[0]-a[0],b[1]-a[1]);den=v[0]**2+v[1]**2
    if not den:return sq(p,a)
    t=max(Q(0),min(Q(1),((p[0]-a[0])*v[0]+(p[1]-a[1])*v[1])/den))
    return sq(p,(a[0]+t*v[0],a[1]+t*v[1]))

def segment_segment2(a,b,c,d):
    if intersects(a,b,c,d):return Q(0)
    return min(point_segment2(a,c,d),point_segment2(b,c,d),point_segment2(c,a,b),point_segment2(d,a,b))

def core(p):
    return (p.c[0]-p.hx+p.r,p.c[1]-p.hy+p.r,p.c[0]+p.hx-p.r,p.c[1]+p.hy-p.r)

def corners(b):return [(b[0],b[1]),(b[2],b[1]),(b[2],b[3]),(b[0],b[3])]

def point_box2(p,b):
    return max(b[0]-p[0],Q(0),p[0]-b[2])**2+max(b[1]-p[1],Q(0),p[1]-b[3])**2

def segment_box2(a,b,box):
    if point_box2(a,box)==0 or point_box2(b,box)==0:return Q(0)
    c=corners(box)
    return min(segment_segment2(a,b,p,q)for p,q in zip(c,c[1:]+c[:1]))

def box_box2(a,b):
    return max(a[0]-b[2],b[0]-a[2],Q(0))**2+max(a[1]-b[3],b[1]-a[3],Q(0))**2

def _distance(d2,r):
    # Classification is exact rational. A floating rounded *display* distance
    # never feeds the logical predicate.
    v=math.sqrt(float(d2))-float(r)
    return round(v,12)

def _sum_contact(d2,r):
    if d2<r*r:return "positive_overlap"
    if d2==r*r:return "zero_area_touch"
    return "disjoint"

def annulus_contact(mincore2,maxcore2,round_radius,via):
    # Pad/core and track/core are compact convex sets. Their distances to
    # the via center cover a continuous interval. Positive area specifically
    # means inner radius < some interior distance < outer radius.
    outer=_sum_contact(mincore2,via.R+round_radius)
    rem=via.r-round_radius
    if rem<0:inner="outside_hole"
    elif maxcore2>rem*rem:inner="outside_hole"
    elif maxcore2==rem*rem:inner="touch_hole_boundary"
    else:inner="inside_drill_void"
    values={"outer_radial_threshold_gap_mm_display":_distance(mincore2,via.R+round_radius),
            "farthest_reach_beyond_drill_mm_display":round(math.sqrt(float(maxcore2))+float(round_radius-via.r),12)}
    if outer=="disjoint":
        return {"state":"disjoint","reason":"outside_outer_copper",**values}
    if inner=="inside_drill_void":
        return {"state":"disjoint","reason":"within_actual_drill_void",**values}
    if outer=="zero_area_touch" or inner=="touch_hole_boundary":
        return {"state":"zero_area_touch","reason":"annular_boundary_only",**values}
    return {"state":"positive_overlap","reason":"actual_annular_copper",**values}

def pad_track(p,t):
    d2=segment_box2(t.a,t.b,core(p));r=p.r+t.r
    return {"state":_sum_contact(d2,r),"reason":"straight_round_track_on_pad","signed_surface_gap_mm_display":_distance(d2,r)}

def pad_via(p,v):
    cb=core(p)
    return annulus_contact(point_box2(v.c,cb),max(sq(v.c,x)for x in corners(cb)),p.r,v)

def pad_pad(p,q):
    a,b=core(p),core(q);r=p.r+q.r;d2=box_box2(a,b)
    if r==0 and d2==0:
        state="positive_overlap" if min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1]) else "zero_area_touch"
    else:state=_sum_contact(d2,r)
    return {"state":state,"reason":"explicit_opening_or_pad_shape","signed_surface_gap_mm_display":_distance(d2,r)}

def relation(a,b):
    x,y=a.geo,b.geo
    if isinstance(y,Pad):x,y=y,x
    if isinstance(x,Pad):
        if isinstance(y,Track):return pad_track(x,y)
        if isinstance(y,Via):return pad_via(x,y)
        if isinstance(y,Pad):return pad_pad(x,y)
    if isinstance(x,Track) and isinstance(y,Track):
        d2=segment_segment2(x.a,x.b,y.a,y.b)
        return {"state":_sum_contact(d2,x.r+y.r),"reason":"round_track_pair"}
    if isinstance(x,Via) and isinstance(y,Track):x,y=y,x
    if isinstance(x,Track) and isinstance(y,Via):
        return annulus_contact(point_segment2(y.c,x.a,x.b),max(sq(y.c,x.a),sq(y.c,x.b)),x.r,y)
    if isinstance(x,Via) and isinstance(y,Via):
        # Two annular regions meet in positive area iff the outer discs
        # overlap and neither outer disc is wholly enclosed by other drill.
        d2=sq(x.c,y.c)
        if d2>(x.R+y.R)**2:return {"state":"disjoint","reason":"outside_outer_copper"}
        def hole(r,R):
            rem=r-R
            return "inside" if rem>0 and d2<rem*rem else "touch" if rem>=0 and d2==rem*rem else "outside"
        h1,h2=hole(x.r,y.R),hole(y.r,x.R)
        if "inside" in (h1,h2):return {"state":"disjoint","reason":"within_actual_drill_void"}
        if d2==(x.R+y.R)**2 or "touch" in (h1,h2):return {"state":"zero_area_touch","reason":"annular_boundary_only"}
        return {"state":"positive_overlap","reason":"actual_annular_copper_pair"}
    raise EvidenceError("unsupported_geometry_pair")

def anchor(p,pt):
    qx=abs(pt[0]-p.c[0])-p.hx+p.r;qy=abs(pt[1]-p.c[1])-p.hy+p.r
    out=max(qx,Q(0))**2+max(qy,Q(0))**2
    inner=min(max(qx,qy),Q(0))
    rr=p.r-inner
    if out<rr*rr:state="inside"
    elif out==rr*rr:state="boundary"
    else:state="outside"
    return {"state":state,"signed_inward_margin_mm_display":round(float(rr)-math.sqrt(float(out)),12)}

def erode(p,e):
    hx,hy=p.hx-e,p.hy-e
    if hx<=0 or hy<=0:return None
    return Pad(p.c,hx,hy,max(Q(0),p.r-e))

def _bbox(g):
    if isinstance(g,Pad):
        return (g.c[0]-g.hx,g.c[1]-g.hy,g.c[0]+g.hx,g.c[1]+g.hy)
    if isinstance(g,Via):
        return (g.c[0]-g.R,g.c[1]-g.R,g.c[0]+g.R,g.c[1]+g.R)
    return (min(g.a[0],g.b[0])-g.r,min(g.a[1],g.b[1])-g.r,
            max(g.a[0],g.b[0])+g.r,max(g.a[1],g.b[1])+g.r)

def _bounds_overlap(a,b):
    return a[0]<=b[2] and a[2]>=b[0] and a[1]<=b[3] and a[3]>=b[1]

def _empty(status="unknown"):
    return {"schema":"cg.contact_revision_report/v1","tool_version":VERSION,
            "status":status,"production_release":False,"feeds_coupon":False,
            "geometry_scope":"declared_explicit_same_net_same_layer_pad_to_track_or_annular_via_only",
            "not_compared_copper_contact_pairs":["track-track","via-track","pad-pad","via-via"],
            "findings":[],"scopes":{k:{"status":"unknown","reason":"not_evaluated"}for k in ("copper","mask","pour")},"compared_old_positive_contacts":0,
            "preserved_old_positive_contacts":0,"lost_old_positive_contacts":0,
            "old_internal_or_boundary_track_anchors":0,"retained_old_track_anchors":0,"lost_old_track_anchors":0,"unknown_old_track_anchors":0,"min_new_margin_of_compared_old_anchors_mm_display":None,
            "observed_endpoint_grouping":{"status":"unknown","reason":"not_evaluated"},"old_positive_contact_evidence":[],
            "has_unknown_evidence":True,"has_required_unknown_evidence":True,
            "status_scope":"Only comparable copper geometry and supplied optional evidence, never whole-board clearance.",
            "limitations":["No fabrication, electrical, thermal, material or coupon certification.",
              "Positive area is an exact classification under supplied ideal geometry, not area magnitude or process tolerance.",
              "Only pad↔track and pad↔annular via contact loss is compared; via↔track, track↔track, pad↔pad and via↔via revision contact changes are outside scope.",
              "Only cardinal-axis rectangles/roundrects and circles, straight capsules and concentric annuli are supported; arbitrary polygon/arc/oblique shape is unknown.",
              "Absent shape/layer/identity is unknown, not a zero-area contact. Other net/layer objects are not direct same-net copper.",
              "Optional engineering erosion checks apply only to nominal new pad geometry, not tracks, drill or manufacturing tolerances."]}

def _finding(out,code,level,ids=None,**fields):
    d={"code":code,"level":level}
    if ids is not None:d["ids"]=list(ids)
    d.update(fields);out["findings"].append(d)

def parse_snapshot(x,side,out):
    if not isinstance(x,dict) or x.get("schema")!=SCHEMA or x.get("coordinate_unit")!="mm" or x.get("stable_ids") is not True:
        _finding(out,"UNKNOWN_SNAPSHOT_CONTRACT","unknown",side=side,reason="schema_units_or_stable_identity_missing")
        return None
    if x.get("copper_complete") is not True:
        _finding(out,"UNKNOWN_COPPER_COMPLETENESS","unknown",side=side)
    raw=x.get("objects")
    if not isinstance(raw,list) or not raw or len(raw)>MAX_OBJECTS:
        _finding(out,"UNKNOWN_OBJECT_INVENTORY","unknown",side=side)
        return None
    times=Counter(d.get("id","").casefold()for d in raw if isinstance(d,dict) and isinstance(d.get("id"),str))
    parsed={}
    for d in raw:
        ident=d.get("id") if isinstance(d,dict) else None
        if isinstance(ident,str) and times[ident.casefold()]!=1:
            _finding(out,"UNKNOWN_DUPLICATE_IDENTITY","unknown",[ident],side=side)
            continue
        try:
            o=parse_obj(d);parsed[o.id]=o
        except EvidenceError as ex:
            _finding(out,"UNKNOWN_GEOMETRY_OR_IDENTITY","unknown",[ident] if isinstance(ident,str) else None,side=side,reason=str(ex))
    return parsed

def same_scope(a,b):
    return a.kind==b.kind and a.net==b.net and a.layer==b.layer

def graph_compare(old,new,A,B,out):
    if "observed_graph" not in old and "observed_graph" not in new:
        return {"status":"unknown","reason":"graph_evidence_not_supplied","native_connectivity_certified":False}
    def build(x,objs):
        g=x.get("observed_graph")
        require(isinstance(g,dict) and g.get("complete")is True and g.get("source")in ("native_engine_observation","synthetic_declared_graph"),"graph_contract_missing")
        es=g.get("edges");ep=g.get("endpoints")
        require(isinstance(es,list) and len(es)<=PAIR_BUDGET and isinstance(ep,list) and 1<=len(ep)<=MAX_ENDPOINTS,"graph_inventory_invalid")
        for i in ep: _id(i);require(i in objs,"graph_endpoint_missing")
        require(len(set(ep))==len(ep),"duplicate_graph_endpoint")
        parent={k:k for k in objs}
        def find(x):
            while parent[x]!=x:
                parent[x]=parent[parent[x]];x=parent[x]
            return x
        seen=set()
        for e in es:
            require(isinstance(e,list)and len(e)==2,"invalid_graph_edge")
            u,v=e;_id(u);_id(v)
            require(u!=v and u in objs and v in objs,"graph_edge_identity_missing")
            k=tuple(sorted((u,v)));require(k not in seen,"duplicate_graph_edge");seen.add(k)
            a,b=objs[u],objs[v]
            require(a.net==b.net and a.layer==b.layer,"graph_scope_conflict_or_unverified_cross_layer_bridge")
            # Graph remains caller-supplied observation, but reject any
            # same-layer edge contradicted by the provided exact geometry.
            require(relation(a,b)["state"]!="disjoint","graph_edge_contradicts_explicit_geometry")
            parent[find(u)]=find(v)
        pairs={tuple(sorted((u,v)))for u,v in combinations(ep,2)if find(u)==find(v)}
        return set(ep),pairs,g["source"]
    try:
        e,p,s=build(old,A);f,q,t=build(new,B)
        require(e==f and s==t and all(same_scope(A[k],B[k])for k in e),"graph_endpoint_or_source_changed")
    except EvidenceError as ex:
        _finding(out,"UNKNOWN_OBSERVED_GRAPH","unknown",reason=str(ex))
        return {"status":"unknown","reason":str(ex),"native_connectivity_certified":False}
    lost=sorted(p-q)
    if lost:_finding(out,"OBSERVED_ENDPOINT_PAIR_LOSS","review",pairs=lost,evidence="caller_declared_graph")
    return {"status":"compared_declared_graph","source":s,"native_connectivity_certified":False,
            "old_connected_endpoint_pairs":len(p),"new_connected_endpoint_pairs":len(q),
            "old_pairs_lost":lost,"all_old_observed_endpoint_pairs_preserved":not lost}

def mask_compare(old,new,out):
    if "mask_openings" not in old and "mask_openings" not in new:
        return {"status":"unknown","reason":"actual_mask_openings_not_supplied"}
    def build(x):
        require(x.get("mask_openings_complete")is True,"mask_opening_completeness_unknown")
        a=x.get("mask_openings")
        require(isinstance(a,list) and 1<=len(a)<=MAX_OBJECTS,"invalid_mask_opening_inventory")
        d={};ci=set()
        for v in a:
            require(isinstance(v,dict)and v.get("geometry_complete")is True,"mask_geometry_incomplete")
            k=_id(v.get("id"));require(k.casefold()not in ci,"duplicate_mask_identity")
            ci.add(k.casefold());d[k]=(_mask_layer(v.get("layer")),parse_pad(v.get("geometry")))
        return d
    try:
        A=build(old);B=build(new)
        require(set(A)==set(B)and all(A[k][0]==B[k][0]for k in A),"mask_identity_or_face_changed")
        faces=defaultdict(list)
        for k,(face,_)in A.items():faces[face].append(k)
        count=sum(len(v)*(len(v)-1)//2 for v in faces.values())
        require(count<=PAIR_BUDGET,"mask_pair_budget_exceeded")
        pairs=[(u,v)for ff in faces.values()for u,v in combinations(ff,2)]
    except EvidenceError as ex:
        _finding(out,"UNKNOWN_MASK_OPENINGS","unknown",reason=str(ex));return {"status":"unknown","reason":str(ex)}
    old_min=None;new_min=None
    for u,v in pairs:
        a=pad_pad(A[u][1],A[v][1]);b=pad_pad(B[u][1],B[v][1])
        # Never turn negative overlap into a numerical web.
        old_gap=max(0,a["signed_surface_gap_mm_display"]);new_gap=max(0,b["signed_surface_gap_mm_display"])
        old_min=old_gap if old_min is None else min(old_min,old_gap)
        new_min=new_gap if new_min is None else min(new_min,new_gap)
        if a["state"]=="disjoint" and b["state"]!="disjoint":
            _finding(out,"MASK_OPENING_WEB_LOSS","review",[u,v],old_state=a["state"],new_state=b["state"],old_nominal_web_mm=old_gap,new_nominal_web_mm=new_gap)
        elif a["state"]=="zero_area_touch" and b["state"]=="positive_overlap":
            _finding(out,"MASK_OPENING_OVERLAP_GAIN","review",[u,v],old_state=a["state"],new_state=b["state"])
        elif new_gap<old_gap:
            _finding(out,"MASK_OPENING_NARROWED","advisory",[u,v],old_nominal_web_mm=old_gap,new_nominal_web_mm=new_gap)
    return {"status":"compared_explicit_openings","pair_count":len(pairs),"old_min_nominal_web_mm":old_min,"new_min_nominal_web_mm":new_min,"manufacturer_rule_verified":False}

def pour_compare(old,new,A,B,out):
    if "observed_pour_contacts" not in old and "observed_pour_contacts" not in new:
        return {"status":"unknown","reason":"actual_refilled_contacts_not_supplied"}
    def build(x,objs):
        g=x.get("observed_pour_contacts")
        require(isinstance(g,dict)and g.get("complete")is True and g.get("source")in ("native_filled_geometry_observation","synthetic_filled_geometry_observation"),"filled_contact_contract_missing")
        rr=g.get("contacts");require(isinstance(rr,list)and len(rr)<=PAIR_BUDGET,"invalid_filled_contact_inventory")
        z={}
        for r in rr:
            require(isinstance(r,dict),"invalid_filled_contact")
            layer=_layer(r.get("layer"));net=_net(r.get("net"));zone=_id(r.get("zone_id"));it=_id(r.get("object_id"))
            require(it in objs and objs[it].net==net and objs[it].layer==layer and objs[it].kind in ("pad","via"),"filled_contact_identity_or_scope_conflict")
            key=(zone,it,layer,net);require(key not in z,"duplicate_filled_contact")
            v=_observed_area(r.get("area_mm2"));z[key]=v
        return z,g["source"]
    try:
        a,s=build(old,A);b,t=build(new,B)
        require(s==t,"filled_contact_source_changed")
    except EvidenceError as ex:
        _finding(out,"UNKNOWN_REFILLED_CONTACTS","unknown",reason=str(ex));return {"status":"unknown","reason":str(ex)}
    missing=lost=preserved=0
    for key,value in a.items():
        if value<=0:continue
        zone,it,layer,net=key
        if key not in b:
            missing+=1;_finding(out,"UNKNOWN_REFILLED_CONTACT_IDENTITY","unknown",[zone,it],layer=layer)
        elif b[key]==0:
            lost+=1;_finding(out,"OBSERVED_REFILLED_CONTACT_LOSS","review",[zone,it],layer=layer,old_observed_area_mm2=float(value),new_observed_area_mm2=0,source=s)
        else:preserved+=1
    return {"status":"unknown" if missing else "compared_supplied_actual_contact_observations","source":s,"old_positive_preserved":preserved,"old_positive_lost":lost,"missing_observation":missing,"thermal_performance_verified":False}

def compare(old,new,erosions=(Decimal("0.025"),Decimal("0.05"))):
    out=_empty()
    try:
        require(isinstance(erosions,(list,tuple))and len(erosions)<=4,"erosion_budget_exceeded")
        er=[_num(e)for e in erosions]
        require(all(0<e<=1 for e in er)and len(set(er))==len(er),"invalid_hypothetical_erosion")
    except EvidenceError as ex:
        _finding(out,"UNKNOWN_EROSION_SETTINGS","unknown",reason=str(ex));return out
    erosions=er
    A=parse_snapshot(old,"old",out);B=parse_snapshot(new,"new",out)
    if A is None or B is None:return out
    # Source inventory deletion is unknown rather than zero geometry. Explicit
    # comparable losses can still be reported even when unrelated evidence
    # is missing or malformed, and UNKNOWN remains visible.
    stable=set(A)&set(B)
    for k in sorted(set(A)-set(B)):
        _finding(out,"UNKNOWN_NEW_OBJECT_IDENTITY","unknown",[k])
    mismatched={k for k in stable if not same_scope(A[k],B[k])}
    for k in sorted(mismatched):_finding(out,"UNKNOWN_IDENTITY_SCOPE_CHANGED","unknown",[k])
    by=defaultdict(lambda:[[],[]])
    for a in A.values():
        by[(a.net,a.layer)][0 if a.kind=="pad" else 1].append(a)
    count=sum(len(x)*len(y)for x,y in by.values())
    if count>PAIR_BUDGET:
        _finding(out,"UNKNOWN_PAIR_BUDGET","unknown",potential_pairs=count)
        return out
    if not count:
        _finding(out,"UNKNOWN_NO_TARGET_PAIR_SCOPE","unknown",reason="no_same_net_layer_pad_track_or_annular_via_pair_in_old_inventory")
    boxes={k:_bbox(a.geo)for k,a in A.items()}
    for x,y in by.values():
        for p in x:
            for t in y:
                if not _bounds_overlap(boxes[p.id],boxes[t.id]):continue
                ids=[p.id,t.id]
                r=relation(p,t)
                if r["state"]!="positive_overlap":continue
                if (p.id not in stable or t.id not in stable or p.id in mismatched or t.id in mismatched):
                    _finding(out,"UNKNOWN_OLD_POSITIVE_CONTACT_COMPARISON","unknown",ids,old_relation=r)
                    continue
                np,nt=B[p.id],B[t.id]
                v=relation(np,nt);out["compared_old_positive_contacts"]+=1
                rec={"ids":ids,"old":r,"new":v,"layer":p.layer,"endpoint_observations":[],"hypothetical_contact_observations":[]}
                out["old_positive_contact_evidence"].append(rec)
                if v["state"]!="positive_overlap":
                    out["lost_old_positive_contacts"]+=1
                    _finding(out,"DIRECT_CONTACT_LOSS","review",ids,old_relation=r,new_relation=v,layer=p.layer,
                        note="Old positive geometric copper overlap no longer has positive area; not proof of whole-net disconnect.")
                else:
                    out["preserved_old_positive_contacts"]+=1
                    for e in erosions:
                        g=erode(np.geo,e)
                        ev=relation(Obj(np.id,"pad",np.net,np.layer,g),nt) if g else {"state":"no_positive_area","reason":"hypothetically_eroded_pad_empty"}
                        rec["hypothetical_contact_observations"].append({"hypothetical_pad_erosion_mm":float(e),"state":ev["state"]})
                        if ev["state"]!="positive_overlap":
                            _finding(out,"EROSION_SENSITIVITY","advisory",ids,aspect="direct_copper_contact",hypothetical_pad_erosion_mm=float(e),observed_nominal_new=v,hypothetical_new=ev,not_manufacturer_tolerance=True)
                if isinstance(t.geo,Track):
                    ends={t.geo.start_id:t.geo.a,t.geo.end_id:t.geo.b};newends={nt.geo.start_id:nt.geo.a,nt.geo.end_id:nt.geo.b}
                    for k,pt in ends.items():
                        aa=anchor(p.geo,pt)
                        prior_anchor=aa["state"]!="outside"
                        rr={"endpoint_id":k,"old":aa,"new":None,"hypothetical_observations":[]}
                        rec["endpoint_observations"].append(rr)
                        if prior_anchor:out["old_internal_or_boundary_track_anchors"]+=1
                        if k not in newends:
                            if prior_anchor:out["unknown_old_track_anchors"]+=1
                            _finding(out,"UNKNOWN_ENDPOINT_IDENTITY","unknown",ids,endpoint_id=k)
                            continue
                        bb=anchor(np.geo,newends[k]);rr["new"]=bb
                        if not prior_anchor:continue
                        marg=bb["signed_inward_margin_mm_display"]
                        oldmin=out["min_new_margin_of_compared_old_anchors_mm_display"]
                        out["min_new_margin_of_compared_old_anchors_mm_display"]=marg if oldmin is None else min(oldmin,marg)
                        if bb["state"]=="outside":
                            out["lost_old_track_anchors"]+=1
                            _finding(out,"ANCHOR_EXIT","review",ids,endpoint_id=k,old=aa,new=bb,only_local_anchor=True)
                        else:
                            out["retained_old_track_anchors"]+=1
                            for e in erosions:
                                g=erode(np.geo,e);h=anchor(g,newends[k])if g else {"state":"outside","reason":"hypothetically_eroded_pad_empty"}
                                rr["hypothetical_observations"].append({"hypothetical_pad_erosion_mm":float(e),**h})
                                if h["state"]=="outside":
                                    _finding(out,"EROSION_SENSITIVITY","advisory",ids,aspect="trace_endpoint",endpoint_id=k,hypothetical_pad_erosion_mm=float(e),observed_nominal_new=bb,hypothetical_new=h,not_manufacturer_tolerance=True)
    out["scopes"]["copper"]={"status":"unknown" if any(f["level"]=="unknown"for f in out["findings"])else "compared_explicit_geometry",
        "potential_same_net_layer_pad_to_track_via_pairs":count}
    out["observed_endpoint_grouping"]=graph_compare(old,new,A,B,out)
    out["scopes"]["mask"]=mask_compare(old,new,out)
    out["scopes"]["pour"]=pour_compare(old,new,A,B,out)
    levels={f["level"]for f in out["findings"]}
    out["status"]="observed_regression" if "review" in levels else "unknown" if "unknown" in levels else "no_regression_observed"
    out["has_required_unknown_evidence"]="unknown" in levels
    out["optional_unassessed_scopes"]=[name for name in ("mask","pour") if out["scopes"][name]["status"]=="unknown"]
    if out["observed_endpoint_grouping"]["status"]=="unknown":out["optional_unassessed_scopes"].append("observed_graph")
    out["has_unknown_evidence"]=out["has_required_unknown_evidence"] or bool(out["optional_unassessed_scopes"])
    return out

def _strict_pairs(pairs):
    r={}
    for k,v in pairs:
        require(k not in r,"duplicate_json_key")
        r[k]=v
    return r

def _constant(v):raise EvidenceError("nonfinite_json_number")

def read_json(path):
    p=Path(path)
    require(p.is_file()and p.stat().st_size<=MAX_BYTES,"input_file_unavailable_or_too_large")
    with p.open("rb")as f:raw=f.read(MAX_BYTES+1)
    require(len(raw)<=MAX_BYTES,"input_file_too_large")
    return json.loads(raw.decode("utf-8"),parse_float=Decimal,object_pairs_hook=_strict_pairs,parse_constant=_constant)

def main(argv=None):
    p=argparse.ArgumentParser(description="Scoped explicit geometry revision comparison (not production/coupon check)")
    p.add_argument("old");p.add_argument("new");p.add_argument("--json",action="store_true",help="emit JSON (default)")
    ses=p.add_mutually_exclusive_group()
    ses.add_argument("--erosion-mm",action="append",type=Decimal,help="hypothetical inward pad erosion, repeat up to 4; not a manufacturing tolerance")
    ses.add_argument("--no-sensitivity",action="store_true")
    args=p.parse_args(argv)
    try:
        er=() if args.no_sensitivity else args.erosion_mm if args.erosion_mm else (Decimal("0.025"),Decimal("0.05"))
        r=compare(read_json(args.old),read_json(args.new),er)
    except (EvidenceError,OSError,ValueError,TypeError,RecursionError,InvalidOperation,OverflowError) as ex:
        r=_empty();_finding(r,"UNKNOWN_INPUT","unknown",reason=str(ex))
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 1 if r["status"]=="observed_regression" else 3 if r["status"]=="unknown" else 0

if __name__=="__main__":
    raise SystemExit(main())
