"""Synthetic native logs only. No actual H2/Gerber source in public patch."""
import copy
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import couponguard
import eprj3_parser
import native_modern_pcb_source_evidence as native
import nominal_outline_review as review

def native_rows(w=4000, h=1000, radius=20, stroke=1):
    paths = [
        [w-radius,0,"L",radius,0],
        [radius,0,"ARC",-90,0,radius],
        [0,radius,"L",0,h-radius],
        [0,h-radius,"ARC",-90,radius,h],
        [radius,h,"L",w-radius,h],
        [w-radius,h,"ARC",-90,w,h-radius],
        [w,h-radius,"L",w,radius],
        [w,radius,"ARC",-90,w-radius,0],
    ]
    rows = [
        ("DOCHEAD",None,{"docType":"PCB","uuid":"fictional-nominal-screen"}),
        ("CANVAS",None,{"originX":0,"originY":0,"unit":"mm"}),
        ("LAYER",'["LAYER",11]',{"layerType":"OUTLINE","layerName":"outline","use":True}),
    ]
    rows += [("POLY","fictional-seg-"+str(i),{
        "layerId":11,"polyType":"NORMAL","netName":"","groupId":"","partitionId":None,
        "locked":False,"width":stroke,"path":p}) for i,p in enumerate(paths)]
    return rows

def raw_lines(rows):
    return [json.dumps(dict(type=t,ticket=i,**({"id":rid} if rid is not None else {})))+
            "||"+json.dumps(body)+"|" for i,(t,rid,body) in enumerate(rows,1)]

def src(rows, *extra_docs):
    d=eprj3_parser.parse_epru2_lines(raw_lines(rows),source="fictional.epru")
    return {native.FIELD:native.source_evidence([d,*extra_docs])}

ORDER = {"surface_finish":"OSP","layers":4,"is_panel":False}

def f(rows, coupon="osp", material="FR-4", board=ORDER, rules=None):
    return review.finding(src(rows),board,coupon,couponguard.load_rules() if rules is None else rules,material)

def e(r):
    assert r["coupon_impact"]=="unknown"
    a=r["nominal_outline_review"]
    assert a["feeds_coupon"] is False and a["actual_price"]=="unknown"
    assert a["manufacturing_release"]=="unknown" and a["actual_account_eligibility"]=="unknown"
    return a

SCOPE_BOUNDS = [
    (4000,1000,"violated"), (1000,4000,"violated"),
    (300,1000,"violated"), (1000,300,"violated"),
    (4000,300,"violated"), (1000,1000,"inside_nominal_interval"),
    (3937.008,1000,"boundary_unknown"), (3936,1000,"boundary_unknown"),
    (3938,1000,"boundary_unknown"),
    (393.7,1000,"boundary_unknown"), (393,1000,"boundary_unknown"),
    (394,1000,"boundary_unknown"), (3935,1000,"inside_nominal_interval"),
    (3940,1000,"violated"), (391,1000,"violated"), (396,1000,"inside_nominal_interval"),
]


def test_exact_scope_bounds():
    for w,h,expected in SCOPE_BOUNDS:
        r=f(native_rows(w,h))
        a=e(r)
        assert a["comparison_status"]==expected
        assert (r["level"]=="yellow") == (expected=="violated")
        assert a["comparison_guard_mm"]==0.0264
        assert a["source_closed_loops"]==1
        if expected=="violated":
            assert a["violations"] and all(v.get("minimum_nominal_excess_mm", v.get("minimum_nominal_shortfall_mm",0))>0
                                          for v in a["violations"])

SCOPE_MISSING = [
  (None,None,ORDER,"ordinary_jlc_coupon_scope_not_selected"),
  ("jiepei400","FR-4",ORDER,"ordinary_jlc_coupon_scope_not_selected"),
  ("event","FR-4",ORDER,"ordinary_jlc_coupon_scope_not_selected"),
  ("color_silkscreen","FR-4",ORDER,"ordinary_jlc_coupon_scope_not_selected"),
  ("osp",None,ORDER,"ordinary_fr4_material_scope_unconfirmed"),
  ("osp","flex",ORDER,"ordinary_fr4_material_scope_unconfirmed"),
  ("osp",False,ORDER,"ordinary_fr4_material_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"surface_finish":"ENIG"},"ordinary_surface_finish_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"surface_finish":"HASL"},"ordinary_surface_finish_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"surface_finish":None},"ordinary_surface_finish_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"layers":None},"ordinary_pcb_layer_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"layers":True},"ordinary_pcb_layer_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"layers":8},"ordinary_pcb_layer_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"is_panel":True},"single_piece_order_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"is_panel":None},"single_piece_order_scope_unconfirmed"),
  ("osp","FR4",{**ORDER,"width_mm":45},"declared_dimensions_conflict_with_nominal_source"),
]


def test_scope_missing_never_claim_rule_violation():
    for coupon,material,order,reason in SCOPE_MISSING:
        r=f(native_rows(),coupon,material,board=order);a=e(r)
        assert r["level"]=="unknown" and a["reason"]==reason
        assert a["comparison_status"]=="unknown"
        assert a["nominal_centerline_mm"]=={"width":101.6,"height":25.4}

def test_explicit_enig_and_general_and_consistent_declaration():
    for coupon in ("enig","general"):
        r=f(native_rows(),coupon,"FR4",board={**ORDER,"surface_finish":"ENIG",
                                               "width_mm":101.6,"height_mm":25.4})
        assert e(r)["comparison_status"]=="violated"
    assert e(f(native_rows(),"general","FR4"))["comparison_status"]=="violated"

RULE_MUTATIONS = [
  lambda r:r["rules"]["BRD-SIZE-100"]["condition"].update(threshold=50),
  lambda r:r["rules"]["BRD-SIZE-MIN"]["condition"].update(unit="mil"),
  lambda r:r["rules"]["BRD-SIZE-100"].update(verified=False),
  lambda r:r["rules"]["BRD-SIZE-100"].update(source_url="https://example.invalid"),
  lambda r:r["rules"]["BRD-SIZE-100"].update(version="other"),
  lambda r:r["rules"]["BRD-SIZE-MIN"].update(effective_to="2028-01-01"),
  lambda r:r["conflicts"].update({"BRD-SIZE-100":"conflict"}),
]


def test_version_scope_must_match_verified_rules():
    for mut in RULE_MUTATIONS:
        rules=copy.deepcopy(couponguard.load_rules());mut(rules)
        r=f(native_rows(),rules=rules)
        assert r["level"]=="unknown" and e(r)["reason"]=="verified_active_rule_scope_unconfirmed"

def bad_geometry(kind):
    rows=native_rows()
    if kind=="open_chain": rows[3][2]["path"][0]+=1
    if kind=="angle": rows[4][2]["path"][3]=90
    if kind=="string_layer": rows[3][2]["layerId"]="11"
    if kind=="extra_string_layer": rows.append(("STRING","another",{"layerId":11}))
    if kind=="extra_circle":
        rows.append(("CIRCLE","unknown-vocabulary",{"centerX":0,"centerY":0,"radius":4,"layerId":11}))
    if kind=="second_ring":
        for t,k,v in native_rows(500,500)[3:]:
            q=copy.deepcopy(v)
            for i in (0,1,len(q["path"])-2,len(q["path"])-1):q["path"][i]+=5000
            rows.append((t,"unique-extra-"+k,q))
    if kind=="unit": rows[1][2]["unit"]="unsupported"
    if kind=="bad_role":rows[2][2]["layerType"]="SIGNAL"
    if kind=="extra_outline_role":
        rows.append(("LAYER",'["LAYER",99]',{"layerType":"BOARD_OUTLINE","layerName":"other-outline","use":True}))
    if kind=="undeclared_geometry_layer": rows.append(("LINE","other-line",{"layerId":99}))
    if kind=="layer_fill_outline": rows.append(("LAYER_FILL",'["LAYER_FILL",11]',{"fill":[]}))
    if kind=="bad_poured_reference":rows.append(("POURED",'["POURED","not-existing"]',{"pourFill":[]}))
    if kind=="inline_fp":rows.append(("COMPONENT","another",{"layerId":1,"footprintPrimitives":True}))
    return rows

BAD_GEOMETRY_KINDS = ["open_chain","angle","string_layer","extra_string_layer","extra_circle",
                      "second_ring","unit","bad_role","layer_fill_outline","bad_poured_reference",
                      "inline_fp","extra_outline_role","undeclared_geometry_layer"]


def test_wrong_geometry_even_if_some_segments_exist_is_not_a_nominal_violation():
    for kind in BAD_GEOMETRY_KINDS:
        r=f(bad_geometry(kind));a=e(r)
        assert r["level"]=="unknown" and a["reason"]=="unverified_single_closed_source_outline"

def test_panel_document_and_footprint_outline_disallowed():
    q=eprj3_parser.parse_epru2_lines(raw_lines([("DOCHEAD",None,{"docType":"PANEL","uuid":"p"})]))
    assert q["kind"]=="panel"
    a=review.finding(src(native_rows(),q),ORDER,"osp",couponguard.load_rules(),"FR4")
    assert e(a)["reason"]=="unverified_single_closed_source_outline"
    l=eprj3_parser.parse_epru2_lines(raw_lines([
       ("DOCHEAD",None,{"docType":"FOOTPRINT","uuid":"lib"}),
       ("POLY","outline-of-lib",{"layerId":11})]))
    a=review.finding(src(native_rows(),l),ORDER,"osp",couponguard.load_rules(),"FR4")
    assert e(a)["reason"]=="unverified_single_closed_source_outline"

def test_fabricated_json_receipt_is_never_read_as_parsed_source():
    assert review.finding(None,src(native_rows()),"osp",couponguard.load_rules(),None) is None
    a=review.finding(None,src(native_rows()),"osp",couponguard.load_rules(),"FR4")
    assert e(a)["reason"]=="unverified_single_closed_source_outline"

def test_real_cli_module_and_mcp_synthetic_log(tmp_path):
    p=tmp_path/"invented.epru";p.write_text("\n".join(raw_lines(native_rows()))+"\n")
    flags=["--coupon","osp","--source-outline-material","FR4","--layers","4",
           "--surface-finish","osp","--is-panel","false"]
    command=[sys.executable,str(ROOT/"couponguard.py"),str(p),"--json","--dump-ir",*flags]
    run=subprocess.run(command,capture_output=True,text=True,check=False)
    assert run.returncode==3,run.stderr
    data=run.stdout.split("--- BoardIR JSON ---\n",1)
    dec=data[0];j=json.loads(dec[dec.rindex("\n{")+1:]);ir=json.loads(data[1])
    f1=next(f for f in j["findings"]if f["rule_id"]==review.RULE)
    assert e(f1)["comparison_status"]=="violated"
    assert ir["board"]["width_mm"] is None and ir["board"]["height_mm"] is None
    assert any(x["rule_id"]=="BRD-SIZE-ERR" and x["level"]=="unknown"for x in j["findings"])
    assert j["cost_breakdown"]["voucher_void_count"]==0
    assert j["cost_breakdown"]["free_possible"] is None
    req={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"check_board",
      "arguments":{"path":str(p),"coupon":"osp","source_outline_material":"FR4",
                   "layers":4,"surface_finish":"OSP","is_panel":False}}}
    m=subprocess.run([sys.executable,str(ROOT/"mcp_server.py"),"--allow-root",str(tmp_path)],
                     input=json.dumps(req)+"\n",capture_output=True,text=True)
    response=json.loads(m.stdout)
    payload=json.loads(response["result"]["content"][0]["text"])
    f2=next(f for f in payload["findings"]if f["rule_id"]==review.RULE)
    assert f1==f2 and payload["verdict"]=="unknown" and not payload["has_red"]
