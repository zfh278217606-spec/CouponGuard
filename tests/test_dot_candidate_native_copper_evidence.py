"""Strict source declaration evidence; not layer count order authority."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json,sys,tempfile
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import eprj3_parser as ep
import native_copper_evidence as e

def fixture():
    rs=[{"type":"DOCHEAD","id":"head","inner":{"docType":"PCB","uuid":"sample"}}]
    for c in sorted(e.COPPER_CODES):
        role,name=e._role(c)
        rs.append({"type":"LAYER","id":json.dumps(["LAYER",c]),"inner":{
                   "layerType":role,"layerName":name,"use":c in (1,2,15,16)}})
    for c,z in [(1,4),(15,6),(16,8),(2,10)]:
        rs.append({"type":"LAYER_PHYS","id":json.dumps(["LAYER_PHYS",c]),"inner":{
                   "thickness":1.378,"zIndex":z,"material":None}})
    rs.append({"type":"NET","id":json.dumps(["NET","A"]),"inner":{}})
    for c in (1,2,15,16):
        rs.append({"type":"LINE","id":f"line{c}","inner":{"layerId":c,
            "netName":"A","startX":0,"startY":0,"endX":10,"endY":0,"width":1}})
    rs.append({"type":"POUR","id":"p1","inner":{"layerId":15,"netName":"A"}})
    return rs

def doc(rs):
    counts=Counter(x["type"]for x in rs)
    return {"kind":"pcb","path":"a","format":"epru2-log",
            "record_counts":dict(counts),"resolved_counts":dict(counts),"_records":rs}

def rec(rs,t,c):
    return next(x for x in rs if x["type"]==t and json.loads(x["id"])[1]==c)
def call(rs):return e.source_evidence([doc(rs)])
def reject(rs):
    a=call(rs);assert a and a["declared_copper_count_candidate"] is None and not a["ordered_copper_records"],a

def test_source_roles_order_candidate_only():
    a=call(fixture());assert a["declared_copper_count_candidate"]==4
    assert [x["source_layer_code"]for x in a["ordered_copper_records"]]==[1,15,16,2]
    assert a["status"]=="unknown" and a["feeds_coupon"] is False
    assert a["geometry_complete"] is False and a["stack_complete"] is False
    assert not a["net_continuity_verified"] and a["disabled_copper_template_slots"]==30
    r=fixture();rec(r,"LAYER",15)["inner"]["show"]=False
    assert call(r)["declared_copper_count_candidate"]==4

def test_malformed_declarations_never_candidate_count():
    f=[
     lambda r:r.append(deepcopy(rec(r,"LAYER",15))),
     lambda r:r.append(deepcopy(rec(r,"LAYER_PHYS",15))),
     lambda r:rec(r,"LAYER",15).__setitem__("id",'["LAYER","15"]'),
     lambda r:rec(r,"LAYER",15)["inner"].update(layerId=16),
     lambda r:rec(r,"LAYER",15)["inner"].update(use=1),
     lambda r:rec(r,"LAYER",15)["inner"].pop("use"),
     lambda r:rec(r,"LAYER",15)["inner"].update(layerType="TOP"),
     lambda r:rec(r,"LAYER",15)["inner"].update(layerName="Inner2"),
     lambda r:r.remove(rec(r,"LAYER",17)),
     lambda r:r.remove(rec(r,"LAYER_PHYS",15)),
     lambda r:rec(r,"LAYER",15)["inner"].update(use=False),
     lambda r:rec(r,"LAYER",1)["inner"].update(use=False),
     lambda r:rec(r,"LAYER",17)["inner"].update(use=True),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(thickness=0),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(thickness=-1),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(thickness=True),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(thickness=float("inf")),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(thickness=10**80),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(zIndex=8),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(zIndex=11),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(material="FR4"),
     lambda r:rec(r,"LAYER_PHYS",15)["inner"].update(layerId=16),
     lambda r:r.append({"type":"LAYER_PHYS","id":'["LAYER_PHYS",17]',"inner":{"thickness":1.,"zIndex":7}}),
     lambda r:r.append({"type":"LAYER","id":'["LAYER",99]',"inner":{"layerType":"SIGNAL","layerName":"Inner99","use":True}}),
     lambda r:next(x for x in r if x["type"]=="LINE")["inner"].update(layerId=17),
     lambda r:next(x for x in r if x["type"]=="LINE")["inner"].update(layerId="15"),
     lambda r:r.append(deepcopy(r[0])),
    ]
    for n,m in enumerate(f):
        rs=fixture();m(rs)
        try:reject(rs)
        except AssertionError as exc:raise AssertionError((n,exc))from exc

def test_disabled_zero_physical_placeholder_not_counted():
    r=fixture();r.append({"type":"LAYER_PHYS","id":'["LAYER_PHYS",17]',
                          "inner":{"thickness":0,"zIndex":7}})
    a=call(r);assert a["declared_copper_count_candidate"]==4
    assert not any(x["source_layer_code"]==17 for x in a["ordered_copper_records"])

def test_input_gates_and_unmatched_net_is_not_continuity():
    d=doc(fixture())
    assert e.source_evidence([d,d]) is None
    for k in ["bad_lines","truncated","strict_json_errors","superseded_records","deleted_records"]:
        a=deepcopy(d);a[k]=1
        assert e.source_evidence([a])["declared_copper_count_candidate"]is None
    a=deepcopy(d);a["record_counts"]["LAYER"]+=1
    assert e.source_evidence([a])["declared_copper_count_candidate"]is None
    assert e.source_evidence([d],False)["declared_copper_count_candidate"]is None
    r=fixture();next(x for x in r if x["type"]=="LINE")["inner"]["netName"]="unknown"
    ev=call(r);lr=ev["ordered_copper_records"][0]["source_record_counts"]
    assert lr["line_records"]==1 and not lr.get("line_with_source_net_name")
    assert ev["declared_copper_count_candidate"]==4 and not ev["net_continuity_verified"]

def test_parser_candidate_never_feeds_order():
    rs=fixture()
    with tempfile.TemporaryDirectory()as tmp:
        p=Path(tmp)/"candidate.epru"
        lines=[json.dumps({"type":r["type"],"id":r["id"],"ticket":i})+"||"+json.dumps(r["inner"])+"|" for i,r in enumerate(rs,1)]
        p.write_text("\n".join(lines)+"\n")
        ir=ep.parse_project(p)
        ev=ir[e.FIELD]
        assert ev["declared_copper_count_candidate"]==4 and not ev["feeds_coupon"]
        assert ir["board"]["layers"] is None
        assert ir["layer_count_candidate"]["copper_layer_count"]is None
        b=ep.board_to_check_input(ir);assert b["layers"]is None and e.FIELD not in b
