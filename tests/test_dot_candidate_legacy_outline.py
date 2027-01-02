"""Narrow RAW array 1.7 evidence and mandatory no-authority controls."""
from pathlib import Path
from copy import deepcopy
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import eprj3_parser as ep
import legacy_outline_evidence as e

def fixture():
    return [["DOCTYPE","PCB","1.7"],
            ["LAYER",11,"OUTLINE","Board Outline Layer",3],
            ["LAYER",12,"MULTI","Multi-Layer",3],
            ["POLY","e1",0,"",11,10,["R",3000,2400,5500,3900,-90,0],1],
            ["FILL","e2",0,"",12,1,0,[[100,-100,"L",400,-100,400,50,100,50,100,-100]],0],
            ["FILL","e3",0,"",12,1,0,[[600,-200,"L",900,-200,900,50,600,50,600,-200]],0],
            ["FILL","e4",0,"GND",15,0,2,[[0,0,"L",10,0,10,10,0,0]],0]]

def asdoc(raw):
    return {"kind":"pcb","path":"PCB/anon.epcb","format":"epru-array",
            "_array_records":[{"type":r[0],"fields":r,"line_no":i}
                              for i,r in enumerate(raw,1)]}

def call(raw):
    return e.source_evidence([asdoc(raw)])

def assert_no_outer(v):
    a=call(v)
    assert a is None or a["outer"] is None, a
    if a:
        assert a["status"]=="unknown" and not a["feeds_coupon"]

def assert_no_cuts(v):
    a=call(v)
    assert a["outer"] and a["status"]=="unknown" and not a["feeds_coupon"]
    assert a["internal_profile_status"]=="unknown" and not a["internal_profiles"],a

def test_source_anchored_rectangle_and_netted_fill_not_a_cut():
    a=call(fixture());assert a["status"]=="unknown" and not a["feeds_coupon"]
    assert a["outer"]["points_mm"]==[[76.2,60.96],[76.2,-78.74],
        [-22.86,-78.74],[-22.86,60.96],[76.2,60.96]]
    assert a["outer"]["size_mm"]==[99.06,139.7]
    assert [r["source_id"]for r in a["internal_profiles"]]==["e2","e3"]
    assert all(r["geometry_role"]=="possible_internal_cut_profile" and
               r["feeds_coupon"] is False for r in a["internal_profiles"])

def test_other_cardinal_rotations_anchor_not_center():
    for rot, expected in [(0, [[0.,0.],[25.4,0.],[25.4,-12.7],[0.,-12.7],[0.,0.]]),
                          (90,[[0.,0.],[0.,25.4],[12.7,25.4],[12.7,0.],[0.,0.]]),
                          (180,[[0.,0.],[-25.4,0.],[-25.4,12.7],[0.,12.7],[0.,0.]])]:
        r=fixture()[:4];r[3][6]=["R",0,0,1000,500,rot,0]
        assert call(r)["outer"]["points_mm"]==expected

def test_outline_conflicts_and_invalid_geometry():
    bad=[
        lambda v:v.append(deepcopy(v[3])),
        lambda v:v.pop(3),
        lambda v:v.append(["LINE","e5",0,"",11,10,0,0,3,3]),
        lambda v:v.append(["LINE","e5",11,0,0,5,5]),
        lambda v:v.append(["ARC","e5",0,"","011",10,0,0,3,3]),
        lambda v:v.append(["FILL","e5",0,"",11,1,0,[],0]),
        lambda v:v.append(["LAYER","011","TOP","foo",3]),
        lambda v:v.append(["LAYER",13,"outline","foo",3]),
        lambda v:v[1].__setitem__(4,0),
        lambda v:v[3][6].__setitem__(3,-5),
        lambda v:v[3][6].__setitem__(3,True),
        lambda v:v[3][6].__setitem__(3,0),
        lambda v:v[3][6].__setitem__(4,-5),
        lambda v:v[3][6].__setitem__(5,45),
        lambda v:v[3][6].__setitem__(6,10),
        lambda v:v[3][6].pop(),
        lambda v:v[3][6].__setitem__(0,"ARC"),
        lambda v:v[3][6].__setitem__(1,10**80),
        lambda v:v[3][6].__setitem__(2,float("nan")),
        lambda v:v[3][6].__setitem__(3,1e-12),
        lambda v:v[3].__setitem__(4,"11"),
        lambda v:v[3].__setitem__(7,False),
        lambda v:v[3].__setitem__(1,"wrong"),
        lambda v:v.append(["LINE","E0001",0,"",2,10,0,0,20,20]),
        lambda v:v[0].__setitem__(2,"1.8"),
        lambda v:v.insert(0,["DOCTYPE","PCB","1.7"]),
    ]
    for n,f in enumerate(bad):
        v=fixture();f(v)
        try: assert_no_outer(v)
        except AssertionError as exc:raise AssertionError((n,exc)) from exc

def test_internal_profile_negative_controls():
    bad=[
        lambda v:v[4].__setitem__(3,"GND"),
        lambda v:v[4].__setitem__(5,0),
        lambda v:v[4].__setitem__(6,2),
        lambda v:v[4].__setitem__(8,1),
        lambda v:v[4].__setitem__(4,"12"),
        lambda v:v[4][7].append(v[4][7][0][:]),
        lambda v:v[4][7][0].__setitem__(2,"ARC"),
        lambda v:v[4][7][0].__setitem__(-1,-99),
        lambda v:v[4][7][0].__setitem__(0,False),
        lambda v:v[4][7][0].__setitem__(0,float("inf")),
        lambda v:v[4].__setitem__(7,[[100,0,"L",400,100,100,100,400,0,100,0]]),
        lambda v:v[4].__setitem__(7,[[100,0,"L",400,0,200,0,400,100,100,100,100,0]]),
        lambda v:v[4].__setitem__(7,[[100,0,"L",400,0,400,0,400,100,100,100,100,0]]),
        lambda v:v[4].__setitem__(7,[[100,0,"L",400,0,400,100,100,100,100,0]]),
        lambda v:v[4].__setitem__(7,[[3000,0,"L",2900,0,2900,100,3000,100,3000,0]]),
        lambda v:v[4].__setitem__(7,[[3100,0,"L",3200,0,3200,100,3100,100,3100,0]]),
        lambda v:v[4].__setitem__(7,[[650,-100,"L",700,-100,700,0,650,0,650,-100]]),
        lambda v:v[4].__setitem__(7,[[300,-150,"L",700,-150,700,0,300,0,300,-150]]),
        lambda v:v[4].__setitem__(7,[[400,-100,"L",600,-100,600,50,400,50,400,-100]]),
        lambda v:v[4].__setitem__(7,deepcopy(v[5][7])),
        lambda v:v.append(deepcopy(v[4])),
        lambda v:v.append(["POLY","e99",0,"",12,1,["R",0,0,20,20,0,0],1]),
        lambda v:v.append(["LAYER","012","MULTI","Multi-Layer",3]),
        lambda v:v[2].__setitem__(4,0),
    ]
    # index13 is a valid isolated convex polygon: test separately.
    for n,f in enumerate(bad):
        v=fixture();f(v)
        if n==13:
            assert len(call(v)["internal_profiles"])==2
        else:
            try: assert_no_cuts(v)
            except AssertionError as exc:raise AssertionError((n,exc)) from exc

def test_no_coupon_or_geometry_authority_and_input_failure():
    d=asdoc(fixture())
    assert e.source_evidence([d,d]) is None
    for flag in ("bad_lines","truncated","strict_json_errors","outline_parse_error"):
        q=deepcopy(d);q[flag]=1
        assert e.source_evidence([q])["outer"] is None
    assert e.source_evidence([d],False)["outer"] is None
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"anonymous.epru"
        f.write_text("\n".join(json.dumps(r)for r in fixture())+"\n")
        ir=ep.parse_project(f); assert ir[e.FIELD]["outer"]
        assert ir["board"]["width_mm"] is None and ir["board"]["height_mm"] is None
        assert ir[e.FIELD]["geometry_complete"] is False
        b=ep.board_to_check_input(ir)
        assert e.FIELD not in b and b["width_mm"] is None and b["height_mm"] is None
