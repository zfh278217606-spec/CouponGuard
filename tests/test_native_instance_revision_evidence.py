"""Invented native documents; no actual sampled project data."""
import copy,json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import couponguard
import eprj3_parser as p
import native_modern_pcb_source_evidence as n
import nominal_outline_review as nr
import native_instance_revision_evidence as rev

def key(*a):return json.dumps(a,separators=(",",":"))
def doc(role,uid,rows):
    raw=[("DOCHEAD",None,{"docType":role,"uuid":uid}),*rows]
    s=[json.dumps(dict(type=t,ticket=i,**({"id":rid}if rid is not None else {})))+
       "||"+(json.dumps(v)if v is not None else "")+"|"for i,(t,rid,v)in enumerate(raw,1)]
    return p.parse_epru2_lines(s,source="invented-"+uid+".epru")
def shape(w=2000,h=1000):
    return {"layerId":11,"netName":"","groupId":0,"partitionId":"","locked":True,
        "polyType":"BOARD_OUTLINE","width":2,"path":[10,0,"L",w-10,0,w,10,w,h,0,h,0,10,10,0]}
def rows(w=2000):
    return [
        ("CANVAS","CANVAS",{"originX":0,"originY":0,"unit":"mm"}),
        ("LAYER",key("LAYER",11),{"layerType":"OUTLINE","layerName":"outline","use":True}),
        ("LAYER",key("LAYER",1),{"layerType":"TOP","layerName":"top","use":True}),
        ("POLY","profile",shape(w)),
        ("NET",key("NET","fiction-net"),{}),
        ("PAD_NET",key("PAD_NET","part","1","localpad"),{"padNet":"fiction-net"}),
        ("COMPONENT","part",{"layerId":1,"attrs":{}}),
        ("ATTR","ref",{"layerId":1,"parentId":"part","key":"Footprint","value":"inventedboard_part"}),
        ("ATTR","devref",{"layerId":1,"parentId":"part","key":"Device","value":"inventeddevice"}),
        ("ATTR","des",{"layerId":1,"parentId":"part","key":"Designator","value":"X1"}),
    ]
def fp(uid,dimension,kind="ELLIPSE",extra=()):
    f={"padType":kind,"width":dimension,"height":dimension,**({"radius":0}if kind=="RECT"else {})}
    return doc("FOOTPRINT",uid,[
        ("LAYER",key("LAYER",11),{"layerType":"OUTLINE","layerName":"outline","use":True}),
        ("LAYER",key("LAYER",1),{"layerType":"TOP","layerName":"top","use":True}),
        ("PAD","localpad",{"layerId":1,"num":"1","centerX":0,"centerY":0,"padAngle":0,
            "padOffsetX":0,"padOffsetY":0,"padType":"NORMAL","hole":None,"specialPad":[],
            "netName":"","defaultPad":f}),*extra])
def docs(br=None,explicit=None,device=None):
    return [doc("PCB","inventedboard",rows()if br is None else br),
            explicit or fp("inventedboard_part",60,"RECT"),fp("defaultlib",20),
            device or doc("DEVICE","inventeddevice",[("META","META",{"attributes":{"Footprint":"defaultlib"}})])]
def result(br=None,**kwargs):return n.source_evidence(docs(br,**kwargs))
def finding(ev,board=None):
    return nr.finding({n.FIELD:ev},board or {"surface_finish":"OSP","layers":4,"is_panel":False},
                       "osp",couponguard.load_rules(),"FR4")

def test_single_exact_outline_existing_reader_and_conflicting_local_pad_source():
    br=rows()+[("PAD_NET",key("PAD_NET","old","7","deleted"),None)]
    r=result(br);o=r["straight_outline_source"];f=r["explicit_instance_footprint_conflict_source"]
    assert o["source_segment_count"]==6 and o["nominal_review_source_scope"]["verified"]
    assert o["source_centerline_envelope_mm"]=={"width":50.8,"height":25.4}
    assert o["nominal_review_source_scope"]["resolver"]["deleted_type_counts"]=={"PAD_NET":1}
    assert f["source_identity_count"]==1 and f["local_nominal_size_conflict_count"]==1
    assert f["local_nominal_shape_conflict_count"]==1
    i=f["identities"][0]
    assert i["explicit_footprint_uuid"]=="inventedboard_part" and i["device_default_footprint_uuid"]=="defaultlib"
    assert i["explicit_local_geometry"]["local_nominal_width_mm"]=="1.5240"
    assert i["source_transform_unverified"] and i["metadata_conflict_retained"]
    assert not f["geometry_complete"] and not f["net_continuity_verified"]
    x=finding(r);v=x["nominal_outline_review"]
    assert v["comparison_status"]=="inside_nominal_interval" and x["level"]=="unknown"
    assert v["source_segment_count"]==6 and x["coupon_impact"]=="unknown"
    assert v["actual_account_eligibility"]=="unknown" and v["manufacturing_release"]=="unknown"
    x=finding(result(rows(w=5000)))
    assert x["level"]=="yellow" and x["nominal_outline_review"]["comparison_status"]=="violated"
    assert x["coupon_impact"]=="unknown"

def test_alternate_outline_rejects_invalid_or_incomplete_source():
    # Keep all original mutation variants executable under stdlib unittest adapter.
    for kind in ["open","duplicate_vertex","bowtie","bool","multi","unknown_layer",
    "active_panel","extra_geometry","unit","library_outline","layer_replacement","dead_outline","live_dead_collision","semantic_live_dead_collision","semantic_duplicate_live"]:
        br=rows();kw={}
        v=br[3][2]
        if kind=="open":v["path"][-1]=1
        elif kind=="duplicate_vertex":v["path"][7:9]=v["path"][5:7]
        elif kind=="bowtie":v["path"]=[0,0,"L",60,60,20,60,60,0,0,60,0,0]
        elif kind=="bool":v["path"][0]=True
        elif kind=="multi":br.append(("POLY","cutout",shape()))
        elif kind=="unknown_layer":br.append(("LAYER",key("LAYER",91),{"layerType":"BOARD_OUTLINE","use":True}))
        elif kind=="active_panel":br.append(("PANELIZE","PANELIZE",{"on":True,"row":2,"column":2}))
        elif kind=="extra_geometry":br.append(("UNKNOWN_SHAPE","unrecognized",{"layerId":11}))
        elif kind=="unit":br[0][2]["unit"]="unknown"
        elif kind=="library_outline":kw["explicit"]=fp("inventedboard_part",60,"RECT",[("POLY","extra",shape())])
        elif kind=="layer_replacement":br[6][2]["layerIdReplacements"]={"1":11}
        elif kind=="dead_outline":br.append(("POLY","dead-outline",None))
        elif kind=="live_dead_collision":br.insert(0,("PAD_NET",key("PAD_NET","part","1","localpad"),None))
        elif kind=="semantic_live_dead_collision":
            br.append(("PAD_NET",json.dumps(["PAD_NET","part","1","localpad"]),None))
        elif kind=="semantic_duplicate_live":
            br.append(("PAD_NET",key("PAD_NET","old","7","gone"),None))
            br.append(("PAD_NET",json.dumps(["PAD_NET","part","1","localpad"]),{"padNet":"fiction-net"}))
        r=result(br,**kw)
        assert r and not r.get("straight_outline_source",{}).get("source_outline_closed",False), kind
        assert finding(r)["level"]=="unknown", kind

def test_conflicting_pad_source_never_uses_fallback_or_fabricated_identity():
    # Keep all original mutation variants executable under stdlib unittest adapter.
    for kind in ["duplicate_attr","embedded_attr","wrong_num","nonpad_ref",
    "wrong_default","extra_footprint_identity","missing_declared_net"]:
        br=rows();kw={}
        if kind=="duplicate_attr":br.append(("ATTR","other",{"layerId":1,"parentId":"part","key":"Footprint","value":"defaultlib"}))
        elif kind=="embedded_attr":br[6][2]["attrs"]["Footprint"]="defaultlib"
        elif kind=="wrong_num":br[5]=("PAD_NET",key("PAD_NET","part","2","localpad"),{"padNet":"fiction-net"})
        elif kind=="nonpad_ref":br[5]=("PAD_NET",key("PAD_NET","part","1","notpad"),{"padNet":"fiction-net"})
        elif kind=="wrong_default":kw["device"]=doc("DEVICE","inventeddevice",[("META","META",{"attributes":{"Footprint":"absent"}})])
        elif kind=="extra_footprint_identity":kw["explicit"]=fp("inventedboard_part",60,"RECT",[
            ("PAD","extra-pad",{"layerId":1,"num":"2"})])
        elif kind=="missing_declared_net":br[5][2]["padNet"]="other-net"
        r=result(br,**kw);f=r["explicit_instance_footprint_conflict_source"]
        assert not f["source_identity_count"] and f["source_unknown_count"]>=1, kind

def test_unsupported_pad_geometry_keeps_known_local_identity_but_not_geometry():
    r=result(explicit=fp("inventedboard_part",60,"UNKNOWN"))
    f=r["explicit_instance_footprint_conflict_source"]
    assert f["source_identity_count"]==1 and f["local_geometry_compared_count"]==0
    i=f["identities"][0]
    assert i["explicit_local_geometry"]is None and i["default_nominal_size_conflict"]is None

def test_forged_source_receipt_not_used_as_size():
    r=result();r["straight_outline_source"]["source_path"][-1]+=1
    assert rev.verify_outline_receipt(r["straight_outline_source"]) is None
    assert finding(r)["nominal_outline_review"]["reason"]=="unverified_single_closed_source_outline"
