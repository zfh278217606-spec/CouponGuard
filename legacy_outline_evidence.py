"""Conservative source-only evidence for one observed legacy ARRAY PCB 1.7 shape.

Calibrated by public BrewHA source/CAM: POLY layer 11 anchor (not center),
local width along +x, height along -y; source mils. Real CAM corroborates -90.
FILL layer 12 MULTI kind 1, no net, closed single L path *may* be a cut.
Never interpret arbitrary FILL as copper-free/cut; not an order/DRC authority.
"""
from decimal import Decimal
import math
import re
import unicodedata

SCALE = 100_000_000
LIMIT = 10_000_000
SHAPES = {"POLY", "LINE", "ARC", "FILL", "REGION", "POUR", "PATH",
          "RECT", "CIRCLE", "SOLIDREGION", "OUTLINE", "BOARD_OUTLINE"}
FIELD = "legacy_array_r_fill_source_evidence"


def _integer(v, target):
    return type(v) is int and v == target


def _num(v):
    """Exact bounded units, reject fractional precision beyond observed family."""
    if type(v) not in (int, float) or abs(v) >= LIMIT:
        return None
    if type(v) is float and not math.isfinite(v):
        return None
    d = Decimal(str(v))*SCALE
    return int(d) if d == d.to_integral_value() else None


def _token(v, n):
    # Include malformed aliases in conflict detection, never use as proof.
    return (type(v) in (int, float) and v == n or
            isinstance(v, str) and re.fullmatch(r"\+?0*"+str(n)+r"(?:\.0+)?", v.strip()) is not None)


def _id(v):
    return (v if isinstance(v, str) and
            re.fullmatch(r"e[1-9][0-9]{0,11}", v) else None)


def _id_key(v):
    if not isinstance(v, (int, str)):
        return None
    t = unicodedata.normalize("NFKC", str(v)).strip().lower()
    t = "".join(c for c in t if c not in "\u200b\u200c\u200d\ufeff")
    return re.sub(r"[0-9]+", lambda m: m.group().lstrip("0") or "0", t)


def _cross(a, b, c):
    return ((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))


def _on(a, b, c):
    return (_cross(a,b,c)==0 and min(a[0],b[0])<=c[0]<=max(a[0],b[0])
            and min(a[1],b[1])<=c[1]<=max(a[1],b[1]))


def _intersect(a,b,c,d):
    k,l,m,n = _cross(a,b,c),_cross(a,b,d),_cross(c,d,a),_cross(c,d,b)
    return ((k*l<0 and m*n<0) or _on(a,b,c) or _on(a,b,d)
            or _on(c,d,a) or _on(c,d,b))


def _edges(p):
    return list(zip(p,p[1:]+p[:1]))


def _simple(p):
    if len(p)<3 or len(set(p))!=len(p):
        return False
    area2=sum(a[0]*b[1]-a[1]*b[0] for a,b in _edges(p))
    if not area2:
        return False
    for i, b in enumerate(p):
        a,c=p[i-1],p[(i+1)%len(p)]
        if (_cross(a,b,c)==0 and
                (a[0]-b[0])*(c[0]-b[0])+(a[1]-b[1])*(c[1]-b[1])>0):
            return False  # adjacent backtracking/overlapping edges
    ee=_edges(p)
    return not any(_intersect(*ee[i],*ee[j]) for i in range(len(ee))
                   for j in range(i+2,len(ee))
                   if not (i==0 and j==len(ee)-1))


def _inside(pt,p):
    winding=0
    for a,b in _edges(p):
        if a[1]<=pt[1]<b[1] and _cross(a,b,pt)>0:
            winding+=1
        elif b[1]<=pt[1]<a[1] and _cross(a,b,pt)<0:
            winding-=1
    return bool(winding)


def _overlapping(a,b):
    return (any(_intersect(*s,*t) for s in _edges(a) for t in _edges(b))
            or _inside(a[0],b) or _inside(b[0],a))


def _mm(x):
    return float(Decimal(x)*Decimal("0.0254")/SCALE)


def _bbox(p):
    return tuple((min(x[i] for x in p),max(x[i] for x in p))
                 for i in (0,1))


def _geometry(record,p,doc,role):
    bb=_bbox(p)
    return {"source_id": record["fields"][1],
            "source_line": record.get("line_no"),
            "source_document": doc["path"], "geometry_role":role,
            "coordinate_unit":"mm",
            "points_mm":[[_mm(x),_mm(y)] for x,y in p+[p[0]]],
            "bbox_mm":[[_mm(x),_mm(y)] for x,y in bb],
            "size_mm":[_mm(y-x) for x,y in bb],
            "geometry_complete":False,"feeds_coupon":False}


def source_evidence(docs, clean_input=True):
    """Emit RAW source candidates only; no board outline or coupon input writes."""
    boards=[d for d in docs if d.get("kind")=="pcb"]
    if len(boards)!=1 or boards[0].get("format")!="epru-array":
        return None
    doc=boards[0]
    rows=doc.get("_array_records") or []
    def rr(t):
        return [r for r in rows if r.get("type")==t]
    def fields(r):
        return r["fields"]
    def layer_hit(r,n):
        f=fields(r)
        return (len(f)>4 and _token(f[4],n) or
                (r["type"] in {"POLY","LINE","ARC"} and
                 not (len(f)>4 and _integer(f[2],0) and
                      isinstance(f[3],str)) and
                 any(_token(v,n) for v in f[2:4])) or
                any(isinstance(v,dict) and
                    (_token(v.get("layerId"),n) or _token(v.get("layer"),n))
                    for v in f[2:]))
    geoms=[r for r in rows if r.get("type") in SHAPES]
    outrows=[r for r in geoms if layer_hit(r,11)]
    if not any(r["type"]=="POLY" and len(fields(r))>6 and
               isinstance(fields(r)[6],list) and
               fields(r)[6][:1]==["R"] for r in outrows):
        return None
    ev={"kind":FIELD, "status":"unknown", "candidate_only":True,
        "layout_unverified":True,"geometry_complete":False,
        "feeds_coupon":False,"outer":None, "internal_profiles":[],
        "internal_profile_status":"unknown","unknown_reasons":[]}
    def stop(reason):
        ev["unknown_reasons"].append(reason)
        return ev
    if (not clean_input or doc.get("bad_lines") or doc.get("truncated") or
            doc.get("strict_json_errors") or doc.get("outline_parse_error")):
        return stop("input_incomplete")
    if (len(rr("DOCTYPE"))!=1 or
            fields(rr("DOCTYPE")[0])!=["DOCTYPE","PCB","1.7"]):
        return stop("unverified_legacy_doctype")
    # Raw rather than last-write-wins: duplicate geometry / layer authority
    # is ambiguous. Never select one successful subset of outer boundaries.
    def layer(code, name, title):
        a=[r for r in rr("LAYER") if
           len(fields(r))>1 and (_token(fields(r)[1],code) or
           any(_id_key(v)==_id_key(name) for v in fields(r)[2:3]))]
        return (len(a)==1 and len(fields(a[0]))>=5 and
                _integer(fields(a[0])[1],code) and
                fields(a[0])[2:4]==[name,title] and
                _integer(fields(a[0])[4],3))
    if not layer(11,"OUTLINE","Board Outline Layer"):
        return stop("unverified_outline_layer")
    if (len(outrows)!=1 or
            any(r["type"] in {"OUTLINE","BOARD_OUTLINE"} or layer_hit(r,7)
                for r in geoms)):
        return stop("competing_outline_geometry")
    id_counts={}
    for r in geoms:
        f=fields(r)
        if len(f)>1:
            k=_id_key(f[1]);id_counts[k]=id_counts.get(k,0)+1
    def identified(f):
        return _id(f[1]) and id_counts.get(_id_key(f[1]))==1
    r=outrows[0];f=fields(r)
    if not (len(f)==8 and f[0]=="POLY" and identified(f) and
            _integer(f[2],0) and f[3]=="" and _integer(f[4],11) and
            _num(f[5]) is not None and f[5]>0 and _integer(f[7],1)):
        return stop("unverified_outline_record")
    a=f[6]
    if not isinstance(a,list) or len(a)!=7 or a[0]!="R":
        return stop("unverified_rect_encoding")
    v=[_num(n) for n in a[1:]]
    if None in v:
        return stop("invalid_rect_number")
    x,y,w,h,ang,rad=v
    if (w<=0 or h<=0 or max(_mm(w),_mm(h))>10000 or rad!=0 or
            abs(ang)>360*SCALE or ang%(90*SCALE)!=0):
        return stop("unverified_rect_geometry")
    cs,sn={0:(1,0),90:(0,1),180:(-1,0),270:(0,-1)}[(ang//SCALE)%360]
    outer=[(x,y),(x+w*cs,y+w*sn),
           (x+w*cs+h*sn,y+w*sn-h*cs),(x+h*sn,y-h*cs)]
    if any(abs(c)>=LIMIT*SCALE for p in outer for c in p):
        return stop("rect_extent_out_of_range")
    ev["outer"]=_geometry(r,outer,doc,"anchored_orthogonal_outer_centerline")
    ev["outer"]["source_rotation_deg"]=ang//SCALE
    ev["outer"]["source_stroke_mm"]=_mm(_num(f[5]))
    ev["unknown_reasons"].append("source_only_not_cam_or_board_authority")
    # Keep internal profiles a separate provisional field. We cannot infer
    # all Multi-Layer FILL records are cuts, even when exact shape matches.
    if not layer(12,"MULTI","Multi-Layer"):
        return stop("unverified_multi_layer")
    multi=[r for r in geoms if layer_hit(r,12)]
    if not multi:
        return stop("no_internal_profiles_in_observed_encoding")
    if len(multi)>64:
        return stop("internal_profile_budget")
    extracted=[]
    bb=_bbox(outer); np=0
    for r in multi:
        f=fields(r)
        if not (len(f)==9 and r["type"]=="FILL" and identified(f) and
                _integer(f[2],0) and f[3]=="" and _integer(f[4],12) and
                _integer(f[5],1) and _integer(f[6],0) and
                _integer(f[8],0) and isinstance(f[7],list) and len(f[7])==1):
            return stop("unverified_multi_geometry_record")
        a=f[7][0]
        if not (isinstance(a,list) and 9<=len(a)<=131 and a[2]=="L"
                and (len(a)-1)%2==0):
            return stop("unverified_internal_path")
        vv=[_num(n) for n in a[:2]+a[3:]]
        if None in vv:
            return stop("invalid_internal_coordinate")
        p=list(zip(vv[::2],vv[1::2]))
        if p[0]!=p[-1]:
            return stop("open_internal_path")
        p=p[:-1];np+=len(p)
        if np>512:
            return stop("internal_profile_budget")
        if not _simple(p):
            return stop("invalid_internal_polygon")
        if not all(bb[0][0]<x<bb[0][1] and bb[1][0]<y<bb[1][1] for x,y in p):
            return stop("profile_not_strictly_inside_outer")
        if any(_overlapping(p,old) for _,old in extracted):
            return stop("ambiguous_overlapping_internal_profiles")
        extracted.append((r,p))
    ev["internal_profiles"]=[_geometry(r,p,doc,"possible_internal_cut_profile")
                             for r,p in extracted]
    ev["internal_profile_status"]="source_candidates_only"
    ev["unknown_reasons"].append("multilayer_fill_semantics_unconfirmed")
    return ev
