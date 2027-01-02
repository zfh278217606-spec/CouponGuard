"""Invented source records only; no actual third-party H2 fixture in this patch."""
from collections import Counter
import copy,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import native_modern_pcb_source_evidence as m

def key(*a): return json.dumps(a,separators=(",",":"))
def rec(t,i,v):
    return {"type":t,"id":i,"inner":v,"line_no":1,"ticket":1,"deleted":False}
def doc(role,uuid,rows):
    a=[rec("DOCHEAD",None,{"docType":role,"uuid":uuid}),*rows]
    c=dict(Counter(r["type"]for r in a))
    return {"path":"fiction:"+uuid,"uuid":uuid,"kind":"pcb"if role=="PCB"else "blob",
        "doc_type":role,"format":"epru2-log","_records":a,"record_counts":c,"resolved_counts":dict(c),
        "bad_lines":0,"deleted_records":0,"superseded_records":0,"truncated":False}
def reconcile(d):
    c=dict(Counter(r["type"]for r in d["_records"]))
    d.update(record_counts=c,resolved_counts=dict(c))
def outline():
    r=[rec("LAYER",key("LAYER",11),{"layerType":"OUTLINE","layerName":"outline","use":True})]
    paths=[
      [95,0,"L",5,0],
      [5,0,"ARC",-90,0,5],
      [0,5,"L",0,25],
      [0,25,"ARC",-90,5,30],
      [5,30,"L",95,30],
      [95,30,"ARC",-90,100,25],
      [100,25,"L",100,5],
      [100,5,"ARC",-90,95,0]]
    r += [rec("POLY","shape"+str(i),{"layerId":11,"polyType":"NORMAL","groupId":"",
       "partitionId":None,"netName":"","locked":False,"width":1,"path":p})for i,p in enumerate(paths)]
    return doc("PCB","outline",r)

def test_independent_closed_source_quarter_arc_centerline_not_factory_geometry():
    d=outline();e=m.source_evidence([d]);o=e["rounded_outline_source"]
    assert o["source_outline_closed"] is True and o["source_quarter_arcs_tangent_verified"] is True
    assert o["source_centerline_envelope_mm"]=={"width":2.54,"height":.762}
    assert o["source_corner_radius_mm"]==.127 and not o["geometry_complete"] and not o["feeds_coupon"] 

def test_outline_wrong_sweep_gaps_non_numeric_or_other_shapes_fail_closed():
    for mod in (
        lambda d:d["_records"][3]["inner"]["path"].__setitem__(3,90),
        lambda d:d["_records"][2]["inner"]["path"].__setitem__(0,94),
        lambda d:d["_records"][2]["inner"]["path"].__setitem__(0,True),
        lambda d:d["_records"][2]["inner"].update(groupId="not-empty"),
        lambda d:d["_records"].append(rec("LINE","extra",{"layerId":11})),
    ):
        d=outline();mod(d);reconcile(d)
        o=m.source_evidence([d])["rounded_outline_source"]
        assert o["source_centerline_envelope_mm"] is None and o["status"]=="unknown"

def fixture_layers():
    r=[]
    for c in m.COPPER:
        role="TOP" if c==1 else "BOTTOM" if c==2 else "PLANE" if c==15 else "SIGNAL"
        r.append(rec("LAYER",key("LAYER",c),{"layerType":role,"layerName":"role"+str(c),"use":c in (1,2,15,16)}))
    for z,c in enumerate((1,15,16,2)):
        r.append(rec("LAYER_PHYS",key("LAYER_PHYS",c),{"thickness":1 if c in (1,2)else 0,"zIndex":z}))
    return doc("PCB","layers",r)

def test_source_logic_four_inner_zero_is_not_physical_stack_confirmation():
    o=m.source_evidence([fixture_layers()])["logical_physical_placeholder_source"]
    assert o["source_logical_enabled_copper_codes"]==[1,15,16,2]
    assert o["source_positive_physical_copper_codes"]==[1,2]
    assert o["source_zero_thickness_enabled_inner_codes"]==[15,16]
    assert not o["physical_stack_complete"] and not o["feeds_coupon"]

def test_layer_alias_conflict_disabled_role_or_bad_value_never_promoted():
    indices=lambda d:next(r for r in d["_records"] if r.get("id")==key("LAYER",15))
    for mut in (lambda r:r["inner"].update(layerId=True),
                lambda r:r["inner"].update(use=False),
                lambda r:r["inner"].update(enabled=False)):
        d=fixture_layers();mut(indices(d));o=m.source_evidence([d])["logical_physical_placeholder_source"]
        assert "source_logical_enabled_copper_codes" not in o

def fixture_alias():
    r=[rec("COMPONENT","c",{"attrs":{},"layerId":1})]
    for k,v in (("FootprintName","fp"),("Device","dev"),("Designator","R1")):
        r.append(rec("ATTR","attr"+k,{"parentId":"c","key":k,"value":v}))
    r += [rec("NET",key("NET","n"),{}),
          rec("PAD_NET",key("PAD_NET","c","1","p"),{"padNet":"n"}),
          rec("PAD_NET",key("PAD_NET","c","","poly"),{"padNet":"missing"})]
    b=doc("PCB","board",r)
    f=doc("FOOTPRINT","fp",[rec("PAD","p",{"num":"1","centerX":0,"centerY":10}),
                             rec("POLY","poly",{"layerId":1})])
    d=doc("DEVICE","dev",[rec("META",None,{"attributes":{"Footprint":"fp"}})])
    return b,f,d

def test_source_alias_identities_nonpad_net_anomaly_separate_from_pad_geometry():
    b,f,d=fixture_alias();o=m.source_evidence([b,f,d])["footprintname_pad_identity_source"]
    assert o["source_pad_identity_count"]==o["expected_source_pad_count"]==1
    assert o["source_nonpad_reference_count"]==1 and o["unknown_reference_count"]==1
    assert o["unclassified_source_pad_net_rows"]==0 and o["missing_expected_source_pad_count"]==0
    assert o["unknown_references"][0]["reason"]=="nonpad_source_net_undeclared"
    assert o["source_pad_identities"][0]["identity_only"] and "x_mm" not in o["source_pad_identities"][0]
    assert o["source_nonpad_references"][0]["copper_semantics"]=="unknown_not_a_pad_record"
    assert not o["geometry_complete"] and not o["net_continuity_verified"]

def test_conflicting_alias_device_duplicate_or_wrong_local_number_fail_closed():
    for fmut in (lambda b,f,d:next(r for r in d["_records"]if r["type"]=="META")["inner"]["attributes"].update(Footprint="wrong"),
                 lambda b,f,d:f["_records"].append(rec("POLY","p",{})),
                 lambda b,f,d:next(r for r in f["_records"]if r["type"]=="PAD")["inner"].update(num="9"),
                 lambda b,f,d:b["_records"].append(rec("ATTR","aliasdup",{"key":"FootprintName","parentId":"c","value":"wrong"}))):
        b,f,d=fixture_alias();fmut(b,f,d)
        for q in (b,f,d):reconcile(q)
        o=m.source_evidence([b,f,d])["footprintname_pad_identity_source"]
        assert o["source_pad_identity_count"]==0 and o["status"]=="unknown"
    b,f,d=fixture_alias()
    b["_records"].append(rec("ATTR","direct",{"key":"Footprint","parentId":"c","value":"wrong"}));reconcile(b)
    # Existing explicit Footprint path must not be silently overridden.
    assert m.source_evidence([b,f,d]) is None
