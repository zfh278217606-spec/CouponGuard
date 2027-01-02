"""Wholly invented anonymous coordinates. No imported hardware or native PCB."""
from copy import deepcopy
from pathlib import Path
import json,sys,subprocess
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import contact_revision as c

def pad(i="p",x=0,y=0,w=2,h=2,net="anon",layer="F.Cu",rot=0,r=None):
    return dict(id=i,kind="pad",net=net,layer=layer,geometry_complete=True,
       geometry=dict(shape="rect" if r is None else "roundrect",center_mm=[x,y],
                     size_mm=[w,h],rotation_deg=rot,**({"radius_mm":r}if r is not None else {})))
def circle(i="p",x=0,y=0,r=.2,net="anon",layer="F.Cu"):
    a=pad(i,x,y,net=net,layer=layer);a["geometry"]=dict(shape="circle",center_mm=[x,y],radius_mm=r);return a
def track(i="t",a=(.8,0),b=(2.2,0),w=.1,net="anon",layer="F.Cu"):
    return dict(id=i,kind="track",net=net,layer=layer,geometry_complete=True,
       geometry=dict(shape="capsule",start_mm=list(a),end_mm=list(b),width_mm=w,start_id=i+"s",end_id=i+"e"))
def via(i="v",x=0,y=0,D=2,d=1,net="anon",layer="F.Cu"):
    return dict(id=i,kind="via",net=net,layer=layer,geometry_complete=True,
       geometry=dict(shape="annulus",center_mm=[x,y],outer_diameter_mm=D,drill_diameter_mm=d,drill_center_mm=[x,y]))
def snap(*objs,**kwargs):
    return dict(schema=c.SCHEMA,coordinate_unit="mm",stable_ids=True,copper_complete=True,objects=list(objs),**kwargs)
def find(r,code):
    return [f for f in r["findings"]if f["code"]==code]
def graph(edges):
    return dict(complete=True,source="synthetic_declared_graph",endpoints=["p","t"],edges=edges)
def check_loss(a,b):
    o=c.compare(a,b)
    assert o["status"]=="observed_regression" and find(o,"DIRECT_CONTACT_LOSS"),o
    return o

def test_old_contact_loss_despite_preserved_declared_alternate_topology():
    a=snap(pad(),track(),track("u",a=(0,0),b=(1.3,0)),observed_graph=graph([["p","t"],["p","u"],["u","t"]]))
    b=snap(pad(w=1,h=1),track(),track("u",a=(0,0),b=(1.3,0)),observed_graph=graph([["p","u"],["u","t"]]))
    o=check_loss(a,b);assert [x["ids"]for x in find(o,"DIRECT_CONTACT_LOSS")]==[["p","t"]]
    assert find(o,"ANCHOR_EXIT")[0]["endpoint_id"]=="ts"
    assert o["observed_endpoint_grouping"]["all_old_observed_endpoint_pairs_preserved"] is True
    assert not o["production_release"] and not o["feeds_coupon"]

def test_unchanged_positive_and_endpoint_id_reversal():
    a=snap(pad(),track());b=deepcopy(a)
    t=b["objects"][1]["geometry"];t["start_mm"],t["end_mm"]=t["end_mm"],t["start_mm"];t["start_id"],t["end_id"]=t["end_id"],t["start_id"]
    o=c.compare(a,b);assert o["status"]=="no_regression_observed" and o["preserved_old_positive_contacts"]==1
    assert not find(o,"ANCHOR_EXIT")
    assert o["scopes"]["mask"]["status"]=="unknown"
    t["end_id"]="renamed"
    o=c.compare(a,b);assert o["status"]=="unknown" and find(o,"UNKNOWN_ENDPOINT_IDENTITY")

def test_round_track_stroke_reaches_but_not_centerline_and_exact_tangency():
    a=snap(pad(),track(a=(1.2,0),b=(2,0),w=.6));b=snap(pad(w=1.8),track(a=(1.2,0),b=(2,0),w=.6))
    o=check_loss(a,b);assert o["old_positive_contact_evidence"][0]["new"]["state"]=="zero_area_touch"
    assert not find(o,"ANCHOR_EXIT")

def test_real_annulus_not_disk_and_inner_or_outer_tangency():
    a=snap(circle(x=.7,r=.1),via());b=snap(circle(x=0,r=.1),via())
    o=check_loss(a,b);assert find(o,"DIRECT_CONTACT_LOSS")[0]["new_relation"]["reason"]=="within_actual_drill_void"
    # Disk-only overlap is not old copper inside declared drill.
    o=c.compare(b,b);assert o["compared_old_positive_contacts"]==0
    o=c.compare(snap(circle(x=0,r=.5),via()),snap(circle(x=0,r=.5),via()))
    assert o["compared_old_positive_contacts"]==0
    o=check_loss(a,snap(circle(x=1.1,r=.1),via()));assert o["old_positive_contact_evidence"][0]["new"]["state"]=="zero_area_touch"

def test_corner_rounding_cardinal_and_precision_exact():
    a=snap(pad(w=2,h=1),track(a=(.75,0),b=(1.5,0),w=.2))
    b=snap(pad(w=2,h=1,rot=90),track(a=(.75,0),b=(1.5,0),w=.2));check_loss(a,b)
    # Rounded corner is not full bounding rectangle.
    x=snap(pad(r=.5),track(a=(.91,.91),b=(1.2,1.2),w=.02))
    assert c.compare(x,x)["compared_old_positive_contacts"]==0
    a=snap(pad(),track(a=(1.049999,0),b=(2,0),w=.1))
    b=snap(pad(),track(a=(1.05,0),b=(2,0),w=.1))
    assert check_loss(a,b)["old_positive_contact_evidence"][0]["new"]["state"]=="zero_area_touch"

def test_sensitivity_hypothesis_is_not_nominal_regression():
    a=snap(pad(),track(a=(1.025,0),b=(1.5,0),w=.1))
    b=snap(pad(w=1.99,h=2),track(a=(1.025,0),b=(1.5,0),w=.1))
    o=c.compare(a,b)
    assert o["status"]=="no_regression_observed"
    rr=[x for x in find(o,"EROSION_SENSITIVITY")if x["aspect"]=="direct_copper_contact"]
    assert rr and all(x["not_manufacturer_tolerance"]for x in rr)
    assert not find(c.compare(a,b,()),"EROSION_SENSITIVITY")

def test_missing_and_ambiguous_evidence_never_claims_loss_or_clear():
    a=snap(pad(),track())
    variants=[]
    b=deepcopy(a);b["stable_ids"]=False;variants.append(b)
    b=deepcopy(a);b["coordinate_unit"]="inch";variants.append(b)
    b=deepcopy(a);b["copper_complete"]=False;variants.append(b)
    b=deepcopy(a);b["objects"].append(deepcopy(b["objects"][1]));variants.append(b)
    b=deepcopy(a);b["objects"].append(track("T"));variants.append(b)
    b=deepcopy(a);b["objects"].pop();variants.append(b)
    b=deepcopy(a);b["objects"][1]["layer"]="B.Cu";variants.append(b)
    b=deepcopy(a);b["objects"][1]["net"]="different";variants.append(b)
    b=deepcopy(a);b["objects"][1]["geometry_complete"]=False;variants.append(b)
    b=deepcopy(a);b["objects"][0]["geometry"]["size_mm"]=[True,2];variants.append(b)
    b=deepcopy(a);b["objects"][0]["geometry"]["center_mm"]=[Decimal("0.000000001"),0];variants.append(b)
    b=deepcopy(a);b["objects"][0]["geometry"]["shape"]="polygon";variants.append(b)
    for b in variants:
        o=c.compare(a,b);assert o["status"]=="unknown",o
        assert not find(o,"DIRECT_CONTACT_LOSS")
    a=snap(circle(x=.7,r=.1),via());b=deepcopy(a);b["objects"][1]["geometry"]["drill_center_mm"]=[.01,0]
    assert c.compare(a,b)["status"]=="unknown"
    b=deepcopy(a);b["objects"][1]["geometry"]["drill_diameter_mm"]=2
    assert c.compare(a,b)["status"]=="unknown"

def test_partial_evidence_does_not_swallow_other_known_loss():
    a=snap(pad(),track(),track("z",a=(4,0),b=(5,0),net="different"))
    b=snap(pad(w=1,h=1),track(),track("z",a=(4,0),b=(5,0),net="different"))
    b["objects"][-1]["geometry_complete"]=False
    o=check_loss(a,b);assert o["has_required_unknown_evidence"] and find(o,"UNKNOWN_GEOMETRY_OR_IDENTITY")

def test_contradictory_observed_graph_unknown_not_preserved():
    a=snap(pad(),track(),observed_graph=graph([["p","t"]]))
    b=snap(pad(w=1,h=1),track(),observed_graph=graph([["p","t"]]))
    o=check_loss(a,b);assert o["observed_endpoint_grouping"]["status"]=="unknown"

def maskobj(i,x,w=1):
    return {"id":i,"layer":"F.Mask","geometry_complete":True,
            "geometry":pad(x=x,w=w,h=1)["geometry"]}
def test_explicit_mask_and_filled_contacts_separate():
    a=snap(pad(),track(),mask_openings_complete=True,mask_openings=[maskobj("m1",0),maskobj("m2",1.5)])
    b=deepcopy(a);b["mask_openings"][1]["geometry"]["center_mm"]=[1,0]
    o=c.compare(a,b);assert find(o,"MASK_OPENING_WEB_LOSS")
    assert o["lost_old_positive_contacts"]==0
    b=deepcopy(a);b["mask_openings_complete"]=False
    assert c.compare(a,b)["status"]=="unknown"
    a=snap(pad(),track(),observed_pour_contacts={"complete":True,"source":"synthetic_filled_geometry_observation",
       "contacts":[{"zone_id":"zone","object_id":"p","net":"anon","layer":"F.Cu","area_mm2":Decimal("0.000012345678")}]})
    b=deepcopy(a);b["observed_pour_contacts"]["contacts"][0]["area_mm2"]=0
    o=c.compare(a,b);assert find(o,"OBSERVED_REFILLED_CONTACT_LOSS")
    assert o["lost_old_positive_contacts"]==0
    b["observed_pour_contacts"]["contacts"].clear()
    assert c.compare(a,b)["status"]=="unknown"

def test_cli_actual_json_and_duplicate_keys(tmp_path):
    a=tmp_path/"old.json";b=tmp_path/"new.json"
    a.write_text(json.dumps(snap(pad(),track())));b.write_text(json.dumps(snap(pad(w=1,h=1),track())))
    q=subprocess.run([sys.executable,str(ROOT/"contact_revision.py"),str(a),str(b),"--json"],capture_output=True,text=True)
    assert q.returncode==1 and find(json.loads(q.stdout),"DIRECT_CONTACT_LOSS")
    b.write_text('{"schema":"cg.contact_revision/v1","coordinate_unit":"mm","coordinate_unit":"inch"}')
    q=subprocess.run([sys.executable,str(ROOT/"contact_revision.py"),str(a),str(b),"--json"],capture_output=True,text=True)
    assert q.returncode==3 and find(json.loads(q.stdout),"UNKNOWN_INPUT")

def test_zero_applicable_relation_scope_unknown_and_readable():
    a=snap(track(),via(x=3))
    o=c.compare(a,a)
    assert o["status"]=="unknown" and find(o,"UNKNOWN_NO_TARGET_PAIR_SCOPE")
    assert "via-track" in o["not_compared_copper_contact_pairs"]
    a=snap(pad(net="one"),track(net="two"))
    assert c.compare(a,a)["status"]=="unknown"

def test_positive_preserved_endpoint_margin_evidence_and_optional_omission():
    a=snap(pad(),track(a=(0,0),b=(1.6,0)))
    o=c.compare(a,a)
    assert o["status"]=="no_regression_observed"
    assert o["old_internal_or_boundary_track_anchors"]==o["retained_old_track_anchors"]==1
    assert o["min_new_margin_of_compared_old_anchors_mm_display"]==1
    ev=o["old_positive_contact_evidence"][0]
    assert len(ev["endpoint_observations"])==2 and len(ev["hypothetical_contact_observations"])==2
    assert o["has_unknown_evidence"] and not o["has_required_unknown_evidence"]
    assert set(o["optional_unassessed_scopes"])=={"mask","pour","observed_graph"}
