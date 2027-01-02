#!/usr/bin/env python3
"""Standalone source-nominal trace-width review, no CG production changes.

Only actual parser-produced BoardIR, one selected source PCB; never converted
geometry, source reconstruction, coupon/billing/whole-board pass or EDA DRC.
"""
import collections,hashlib,importlib,json,math,stat
from pathlib import Path
from decimal import Decimal as D

SCHEMA="cg.source_nominal_line_width/v3-candidate"
BOARD_SCHEMA="couponguard.board_ir/0.3-prototype"
FORMAL_PARENT="7134bf028c9fb65ec4d1d3bdd9df3a1131de2491"
FORMAL_PARENT_PYZ_SHA="2679cbbafdf792289e767b77c5cd44663106392963cb4b011687f9737b0f95d0"
PROFILE_ID="jlc-cn-fr4-4l-1oz-nominal"
# Exact newline-normalized producer code of this isolated candidate based
# on actual 7134bf0. The two pinned modules themselves contain the strict
# source-only LINE/SUTURE ledger check; no unpinned validator is consulted.
# Do not relax these digests. Verify the packed member bytes independently.
_PRODUCER_SHA={
    "eprj3_parser":"cc5752480efc6ba2c275b75cf96f1a86b9aff5c7d079afe070350fb6a7a8630e",
    "native_line_evidence":"8815e67cc8bd3a93751fe4231d8423fd36606c798f9cbd10d1cb46a9a8e2a38a",
}
_TOKEN=object()
class _Rejected(ValueError):pass
class _VerifiedSource:
 pass
FIELD="native_line_source_geometry_evidence"
TARGET={1,15,16,2}
MIL=D("0.0254")
GUARD=D("0.000001")  # 1nm numeric guard for parser's 6-place mm receipt, NOT fabrication.
LOW=D("3.5")*MIL # 0.0889
HIGH=D("0.09")    # official paired metric representation
BGA_LOW=3*MIL    # 0.0762, special local capability; not assumed
PROFILE={
 "id":"JLC-CN-FR4-4L-FINISHED1OZ-ORDINARY-WIDTH-REFERENCE",
 "version":"2027-01-02-prototype",
 "property":"nominal_explicit_straight_copper_segment_width",
 "source_urls":[
    "https://www.jlc.com/portal/vtechnology.html",
    "https://www.jlc.com/mkt/sicengpcb"],
 "source_access_date":"2027-01-02",
 "source_basis":"official multilayer 1oz minimum ordinary width in metric and rounded mil representation",
 "applicable_scenario":{"factory":"JLC China domestic guidance","material":"FR-4","layers":4,
                        "local_finished_copper_weight_oz":1,"process":"ordinary multilayer; local BGA exception unverified"},
 "ordinary_reference_mm_bracket":[str(LOW),str(HIGH)],
 "comparison":"upper nominal interval strictly below lower bracket => below ordinary reference; lower strictly above upper bracket => within nominal width reference only; other near-boundary unknown",
 "bga_local_reference_mm":str(BGA_LOW),
 "bga_exception_scope":"only local BGA, eligibility not determined by this consumer",
 "not_use_as_free_coupon_rule":True,
 "coupon_conditions_source_url":"https://www.jlc.com/portal/server_guide_65083.html",
 "coupon_width_specific_threshold_verified":False,
 "actual_board_material_and_finished_copper_verified":False,
 "manufacturer_fabrication_tolerance_not_numeric_guard":"official plant table states ±20% width tolerance, not used to widen nominal design threshold",
 "excluded_other_manufacturing_conditions":["trace spacing","BGA local entitlement","unmasked/coil copper","special HDI processes","inner or outer actual finished copper","2oz conflicting official page values","current order and price"],
 "release_allowed":False
}

def _strict_pairs(pairs):
 out={}
 for k,v in pairs:
  if k in out:raise _Rejected("duplicate_evidence_json_key")
  out[k]=v
 return out
def _strict_constant(_):
 raise _Rejected("nonfinite_evidence_json")
def canonical(x):
 # Python BoardIR can have integer dict keys; JSON transport converts them
 # to strings. Compare exact normalized JSON structure without treating
 # integer-key sort order as different semantics, and reject collisions.
 raw=json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False)
 normalized=json.loads(raw,object_pairs_hook=_strict_pairs,parse_constant=_strict_constant)
 return json.dumps(normalized,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def file_sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def num(v):
 if type(v) not in (int,float) or abs(v)>100_000 or not math.isfinite(v):raise ValueError("nonfinite_bool_or_unbounded")
 return D(str(v))
def text(v):
 return type(v)is str and v.strip()==v and 0<len(v)<=1024 and not any(ord(c)<32 for c in v)
def width_value(r):
 raw=num(r.get("width_units"));exact=raw*MIL;parsed=num(r.get("width_mm"))
 if raw<=0 or abs(exact-parsed)>GUARD:raise ValueError("invalid_width_or_conversion")
 return raw,exact,parsed
def checked_points(raw,out):
 if not isinstance(raw,list)or not isinstance(out,list)or len(raw)!=2 or len(out)!=2:raise ValueError("not_exactly_one_straight_segment")
 a=[];b=[]
 for rp,mp in zip(raw,out):
  if not isinstance(rp,list)or not isinstance(mp,list)or len(rp)!=2 or len(mp)!=2:raise ValueError("wrong_coordinate_shape")
  rr=tuple(num(x)*MIL for x in rp); pp=tuple(num(x)for x in mp)
  if any(abs(x-y)>GUARD for x,y in zip(rr,pp)):raise ValueError("coordinate_conversion_mismatch")
  a.append(rr);b.append(pp)
 if a[0]==a[1]or b[0]==b[1]:raise ValueError("degenerate_line")
 return True
def relation(lo,hi):
 if hi<LOW:return "below_ordinary_reference"
 if lo>HIGH:return "within_nominal_width_reference_only"
 return "reference_boundary_unknown"
def bga_relation(lo,hi):
 if hi<BGA_LOW:return "below_cited_local_bga_reference_too"
 if lo>BGA_LOW:return "above_cited_local_bga_reference_not_entitlement"
 return "near_local_bga_reference_unknown"
def strict_int(v):return type(v)is int and 0<=v<=100_000

def _trusted_producer():
 """Actual in-product source/zipapp modules, explicitly pinned producer."""
 product_root=Path(__file__).resolve().parent
 observed={}
 for name,expected in _PRODUCER_SHA.items():
  mod=importlib.import_module(name)
  origin=getattr(getattr(mod,"__spec__",None),"origin",None)
  if not isinstance(origin,str)or Path(origin).resolve().parent!=product_root:
   raise _Rejected("producer_runtime_origin_mismatch")
  loader=mod.__spec__.loader
  if loader is None or not callable(getattr(loader,"get_data",None)):
   raise _Rejected("producer_runtime_loader_unsupported")
  b=loader.get_data(origin)
  normalized=b.replace(b"\r\n",b"\n")
  if b"\r"in normalized or hashlib.sha256(normalized).hexdigest()!=expected:
   raise _Rejected("unsupported_producer_module_digest")
  observed[name]=expected
 return importlib.import_module("eprj3_parser"),observed

def _raw_inventory(ir,raw_doc,parser):
 """Read exact resolved native records from the same attached input.
 Not an IR heuristic and not callable on user-provided receipt JSON.
 """
 if ir.get("schema")!=BOARD_SCHEMA:raise _Rejected("unsupported_board_ir_schema")
 d=[x for x in ir.get("documents",[])if isinstance(x,dict)and x.get("kind")=="pcb"]
 if len(d)!=1:raise _Rejected("ambiguous_pcb_document_identity")
 d=d[0]
 for k in ("path","uuid","format","kind","doc_type","record_counts","resolved_counts",
           "bad_lines","truncated","strict_json_errors","binding_parse_errors","superseded_records","deleted_records"):
  if d.get(k)!=raw_doc.get(k):raise _Rejected("raw_document_identity_conflict")
 if raw_doc.get("bad_lines")or raw_doc.get("truncated")or raw_doc.get("strict_json_errors")or raw_doc.get("binding_parse_errors"):
  raise _Rejected("unverified_source_record_census")
 fmt=d.get("format")
 if fmt=="epru2-log":
  rows=raw_doc.get("_records")
  if not isinstance(rows,list)or len(rows)>100000:raise _Rejected("source_record_budget")
  identify=lambda r:r.get("id")
  layers={}
  for r in rows:
   if r.get("type")!="LAYER":continue
   k=json.loads(r.get("id",""))
   v=r.get("inner")
   if (not isinstance(k,list)or len(k)!=2 or k[0]!="LAYER"or type(k[1])is not int or
       k[1] in layers or not isinstance(v,dict)or
       ("layerId"in v and (type(v["layerId"])is not int or v["layerId"]!=k[1])) or
       type(v.get("use"))is not bool or not text(v.get("layerName"))or not text(v.get("layerType"))):
    raise _Rejected("unverified_raw_layer_identity")
   layers[k[1]]={"name":v["layerName"],"role":v["layerType"],"enabled":v["use"]}
 elif fmt=="epru-array":
  rows=raw_doc.get("_array_records")
  if not isinstance(rows,list)or len(rows)>100000:raise _Rejected("source_record_budget")
  identify=lambda r:r["fields"][1]if len(r.get("fields",[]))>1 else None
  layers={}
  for r in rows:
   if r.get("type")!="LAYER":continue
   v=parser._parse_layer_record(r.get("fields",[]))
   if not isinstance(v,dict):continue # unrelated malformed layer never counts as enabled
   code=v.get("code");role=v.get("layer_type")
   if type(code)is not int or code in layers or not text(role)or not text(v.get("name")):
    raise _Rejected("unverified_array_layer_identity")
   layers[code]={"name":v["name"],"role":role,"enabled":v.get("status")=="enabled",
                 "status":v.get("status"),"format":v.get("layout")}
 else:raise _Rejected("unsupported_source_format")
 # Roles are independently read from native layer records. Reject self-
 # consistent but wrong source scope codes, even if receipt names agree.
 if any(not isinstance(r,dict)for r in rows):raise _Rejected("invalid_raw_record")
 copper=set(getattr(parser,"EPRU_COPPER_LAYERS"))
 if {c for c,v in layers.items()if c in copper and v["enabled"]}!=TARGET:
  raise _Rejected("not_explicit_raw_four_layer_scope")
 for c in TARGET:
  v=layers[c]
  if not ((c==1 and v["role"]=="TOP")or(c==2 and v["role"]=="BOTTOM")or(c in (15,16)and v["role"]in ("SIGNAL","PLANE"))):
   raise _Rejected("unverified_raw_four_layer_role")
 if any(c not in copper and v["role"]in ("TOP","BOTTOM","SIGNAL","PLANE")for c,v in layers.items()):
  raise _Rejected("unexpected_raw_copper_role")
 # Global record identity across LINE/ARC/other kinds in the actual board.
 ids=collections.Counter(x for r in rows if text(x:=identify(r)))
 records={}
 for r in rows:
  if r.get("type")not in ("LINE","ARC"):continue
  rid=identify(r)
  if not text(rid)or ids[rid]!=1 or rid in records:raise _Rejected("ambiguous_raw_line_or_arc_identity")
  records[rid]=r
 raw_lines={k for k,v in records.items()if v["type"]=="LINE"}
 raw_arcs=set(records)-raw_lines
 if (len(raw_lines)!=d["resolved_counts"].get("LINE",0)or len(raw_arcs)!=d["resolved_counts"].get("ARC",0)
      or d["record_counts"].get("LINE",0)!=len(raw_lines)
      or d["record_counts"].get("ARC",0)!=len(raw_arcs)):
  raise _Rejected("raw_line_or_arc_census_conflict")
 return {"format":fmt,"document":d["path"],"document_uuid":d.get("uuid"),
         "records":records,"layers":{str(k):v for k,v in layers.items()},
         "line_ids":sorted(raw_lines),"arc_ids":sorted(raw_arcs)}

def _load_native_project(project,expected_ir):
 """Only an actual native input previously authorized and parsed by the
 product CLI/MCP. Reread and independently reproduce its wire BoardIR;
 no caller-submitted external IR/receipt may supply missing information.
 """
 if not isinstance(project,(str,Path))or not isinstance(expected_ir,dict):
  raise _Rejected("actual_native_project_required_not_board_json")
 original_path=Path(project)
 path=original_path.resolve()
 if path.suffix.lower()not in (".epro",".epro2")or not path.is_file()or not stat.S_ISREG(path.stat().st_mode):
  raise _Rejected("only_regular_native_archive_supported")
 if path.stat().st_size>128*1024*1024:raise _Rejected("source_archive_budget")
 source_sha=file_sha(path)
 parser,modules=_trusted_producer()
 ir=parser.parse_project(original_path)
 if not isinstance(ir,dict)or ir.get("schema")!=BOARD_SCHEMA or ir.get("project",{}).get("source_kind")!="epro-archive":
  raise _Rejected("unsupported_board_ir_producer")
 wire_sha=digest(ir)
 if wire_sha!=digest(expected_ir):raise _Rejected("product_board_ir_input_snapshot_conflict")
 arc=parser.parse_epro_archive(original_path)
 ds=[d for d in arc[1]if isinstance(d,dict)and d.get("kind")=="pcb"]
 if len(ds)!=1 or arc[2]:raise _Rejected("unverified_archive_pcb_document")
 raw=_raw_inventory(ir,ds[0],parser)
 parser_again,modules_again=_trusted_producer()
 if parser_again is not parser or modules_again!=modules or original_path.resolve()!=path or file_sha(path)!=source_sha:
  raise _Rejected("native_input_or_producer_changed")
 snap=_VerifiedSource()
 snap._token=_TOKEN;snap.ir=ir;snap.raw=raw;snap.ir_sha=wire_sha;snap.raw_sha=digest(raw)
 snap.source_path=path;snap.source_sha=source_sha;snap.modules=modules
 return snap

def review_project(project,expected_ir,profile=None):
 """Internal product hook; only actual native input and reproduced IR.
 A hypothetical profile is never evidence of actual order or material.
 """
 try:
  if profile is not None and profile!=PROFILE_ID:raise _Rejected("unknown_nominal_width_profile")
  snap=_load_native_project(project,expected_ir)
  return _review_snapshot(snap,profile is not None)
 except _Rejected as exc:
  return _unknown(str(exc))
 except Exception: # Invalid or unavailable requested evidence is gray, not crash/green
  return _unknown("native_source_parse_or_canonical_failure")

def _unknown(reason):
 return {"schema":SCHEMA,"action":"independent_source_nominal_line_width",
         "overall_status":"unknown","manufacturing_release_allowed":False,
         "coupon_impact":"unknown","actual_coupon_eligibility":"unknown","actual_price":"unknown",
         "actual_material_and_stack":"unknown","electric_continuity":"unknown","geometry_complete":False,
         "measurements":[],"coverage":{"raw_line_inventory_equivalence_proved":False},
         "rule_profile":PROFILE,"rule_profile_sha256":digest(PROFILE),
         "reasons":[reason]}


def _review_snapshot(snapshot,hypothetical_profile_only=False):
 # Private in-process object, never deserialized from a receipt. Recheck
 # sealed content to detect accidental mutation before local review.
 try:
  if (type(snapshot)is not _VerifiedSource or snapshot._token is not _TOKEN or
      digest(snapshot.ir)!=snapshot.ir_sha or digest(snapshot.raw)!=snapshot.raw_sha or
      file_sha(snapshot.source_path)!=snapshot.source_sha or type(hypothetical_profile_only)is not bool):
   return _unknown("locked_snapshot_required_or_mutated")
 except (ValueError,TypeError,AttributeError,OSError,OverflowError,RecursionError):
  return _unknown("locked_snapshot_required_or_malformed")
 ir=snapshot.ir; source_sha=snapshot.source_sha
 raw=snapshot.raw; raw_records=raw["records"]; raw_layers={int(k):v for k,v in raw["layers"].items()}
 raw_line_ids=set(raw["line_ids"]);raw_arc_ids=set(raw["arc_ids"])

 out={"schema":SCHEMA,"action":"independent_source_nominal_line_width","source_sha256":source_sha,
      "cg_board_ir_schema":ir.get("schema"),"scope":{"mode":"hypothetical_nominal_reference_profile_only" if hypothetical_profile_only else "actual_order_unknown",
        "source_only":True,"converted_evidence_used":False,"manufacturing_capability_not_coupon_rule":True,
        "declared_profile_conditions_are_not_actual_order_fact":True},
      "rule_profile":PROFILE,"rule_profile_sha256":digest(PROFILE),"source_to_mm_factor":str(MIL),
      "numeric_guard_mm":str(GUARD),"overall_status":"unknown","manufacturing_release_allowed":False,
      "coupon_impact":"unknown","actual_coupon_eligibility":"unknown","actual_price":"unknown",
      "actual_material_and_stack":"unknown","electric_continuity":"unknown","geometry_complete":False,
      "measurements":[],"unresolved_line_records":[],"excluded_noncopper_line_records":[],
      "unreviewed_arcs_count":None,"reasons":[],"physical_validation":"source_nominal_not_per_input_cam",
      "coverage":{"raw_line_inventory_equivalence_proved":False},
      "verified_native_producer":{"formal_parent_git":FORMAL_PARENT,"formal_parent_pyz_reference_sha256":FORMAL_PARENT_PYZ_SHA,
                         "normalized_producer_modules":snapshot.modules,
                         "source_reread_wire_board_ir_sha256":snapshot.ir_sha,
                         "raw_line_arc_and_layer_inventory_sha256":snapshot.raw_sha,
                         "actual_source_path_only":True,"external_ir_or_receipt_accepted":False},
      "raw_line_ids_sha256":digest(sorted(raw_line_ids))}
 docs=[d for d in ir.get("documents",[])if isinstance(d,dict)and d.get("kind")=="pcb"]
 if len(docs)!=1 or not text(docs[0].get("path")):
  out["reasons"].append("ambiguous_pcb_document_identity");return out
 d=docs[0];out["document"]={"path":d["path"],"uuid":d.get("uuid"),"format":d.get("format"),
                            "bad_lines":d.get("bad_lines"),"truncated":d.get("truncated"),
                            "superseded_records":d.get("superseded_records"),"deleted_records":d.get("deleted_records")}
 counts=d.get("resolved_counts")
 if (not isinstance(counts,dict)or any(not strict_int(v)for v in counts.values())or
     d.get("bad_lines")or d.get("truncated")or d.get("strict_json_errors")or d.get("binding_parse_errors")):
  out["reasons"].append("unverified_source_record_census");return out
 out["resolved_source_line_count"]=counts.get("LINE",0)
 out["unreviewed_arcs_count"]=counts.get("ARC",0)
 # These source record types are *unreviewed*, not counts of actual copper
 # regions or individual defects; POLY may be board edge/silk/mechanical.
 out["other_unreviewed_source_record_type_counts"]={k:counts.get(k,0)for k in ("POLY","POUR","POURED","FILL","REGION","LAYER_FILL")}
 if (d.get("format")=="epru2-log"):
  ev=ir.get(FIELD)
  if (not isinstance(ev,dict)or ev.get("pcb_uuid")!=d.get("uuid")or not text(ev.get("pcb_uuid"))or
      ev.get("source_document")!=d["path"]or ev.get("source_unit")!="mil"or ev.get("coordinate_unit")!="mm"or
      ev.get("geometry_scope")!="explicit_single_board_straight_copper_source_segments_only"or
      ev.get("candidate_only")is not True or ev.get("feeds_coupon")is not False or
      ev.get("physical_validation")!="per_input_cam_not_checked"or ev.get("kind")!=FIELD or
      ev.get("status")!="unknown"or ev.get("layout_unverified")is not True or
      ev.get("geometry_complete")is not False or ev.get("traces_complete")is not False or
      ev.get("nets_complete")is not False or ev.get("net_continuity_verified")is not False or
      ("physical_stack_verified"in ev and ev["physical_stack_verified"]is not False) or
      ev.get("unit_basis")not in ("manufacturer_PCB_mil_dimensions_canvas_display_only","calibrated_epru2_board_absolute_linear_field_layout")):
   out["reasons"].append("unsupported_native_source_receipt");return out
  segs=ev.get("segments"); unresolved=ev.get("unresolved_line_records");excl=ev.get("excluded_line_records")
  if (not all(isinstance(q,list)for q in (segs,unresolved,excl))or len(segs)>10000 or
      digest(segs)!=ev.get("segments_sha256")or
      ev.get("source_line_count")!=counts.get("LINE",0)or
      ev.get("candidate_segment_count")!=len(segs)or ev.get("unresolved_line_count")!=len(unresolved)or
      ev.get("excluded_noncopper_line_count")!=len(excl)or
      sum(map(len,(segs,unresolved,excl)))!=counts.get("LINE",0)or
      ev.get("source_arc_records_unresolved")!=out["unreviewed_arcs_count"]):
   out["reasons"].append("native_source_receipt_or_coverage_mismatch");return out
  roles=ev.get("source_declared_layer_roles")
  if not isinstance(roles,list)or any(not isinstance(r,dict) or type(r.get("layer_code"))is not int for r in roles):
   out["reasons"].append("source_layer_scope_unknown");return out
  role_map={r["layer_code"]:(r.get("name"),r.get("role"))for r in roles}
  if (len(roles)!=len(role_map)or set(role_map)!=TARGET or any(
      role_map[c]!=(raw_layers[c]["name"],raw_layers[c]["role"]) for c in TARGET)):
   out["reasons"].append("not_explicit_four_layer_source_scope_or_raw_role_conflict");return out
  # Source receipt partition must equal independently enumerated raw LINE IDs.
  # Cardinality alone is not enough: repeated identity across categories
  # creates a real evidence conflict even if counts happen to add up.
  flat=[q.get("record_id")if isinstance(q,dict)else None for a in (segs,unresolved,excl)for q in a]
  if (any(not text(rid)for rid in flat)or len(set(flat))!=len(flat)or set(flat)!=raw_line_ids):
   out["reasons"].append("native_raw_line_partition_identity_conflict");return out
  for r in excl:
   v=raw_records[r["record_id"]].get("inner");c=v.get("layerId")if isinstance(v,dict)else None
   role=raw_layers.get(c,{}).get("role")if type(c)is int else None
   if (c is None or c in TARGET or role not in {"OUTLINE","TOP_SILK","BOT_SILK","TOP_PASTE_MASK",
          "BOT_PASTE_MASK","TOP_SOLDER_MASK","BOT_SOLDER_MASK","DOCUMENT","TOP_ASSEMBLY",
          "BOT_ASSEMBLY","MECHANICAL","DRILL_DRAWING","HOLE"}or r.get("layer_code")!=c or r.get("role")!=role):
    out["reasons"].append("excluded_line_raw_role_conflict");return out
  out["source_path"]="native_epru2_source_receipt"
  out["native_source_segment_receipt_sha256"]=ev["segments_sha256"]
  out["source_copper_roles"]=roles
  out["unresolved_line_records"]=list(unresolved);out["excluded_noncopper_line_records"]=list(excl)
  ids=collections.Counter(r.get("record_id")for r in segs if isinstance(r,dict)and text(r.get("record_id")))
  def rows():
   for r in segs:
    rid=r.get("record_id")if isinstance(r,dict) else None
    try:
     if (not text(rid)or ids[rid]!=1 or r.get("source_id")!=[d["uuid"],rid]or
         r.get("source_binding")!="declared_board_absolute_linear_segment"or
         r.get("physical_validation")!="per_input_cam_not_checked"or
         type(r.get("layer_code"))is not int or r["layer_code"]not in role_map or
         role_map[r["layer_code"]]!=(r.get("layer"),r.get("source_role"))or
         r.get("source_role")not in("TOP","BOTTOM","SIGNAL")):raise ValueError("invalid_source_line_identity_or_scope")
     q=raw_records.get(rid);v=q.get("inner")if isinstance(q,dict)else None
     if (not isinstance(v,dict)or q.get("type")!="LINE"or q.get("deleted")is not False or
         r.get("ticket")!=q.get("ticket")or r.get("line_no")!=q.get("line_no")or
         r["layer_code"]!=v.get("layerId")or r.get("net")!=v.get("netName")or
         r.get("width_units")!=v.get("width")or
         r.get("points_units")!=[[v.get("startX"),v.get("startY")],[v.get("endX"),v.get("endY")]]):
      raise ValueError("raw_line_body_or_semantic_provenance_conflict")
     checked_points(r.get("points_units"),r.get("points_mm"))
     yield r,rid
    except (ValueError,TypeError,KeyError,AttributeError)as exc:
     out["unresolved_line_records"].append({"record_id":rid,"reason":str(exc)})
 elif d.get("format")=="epru-array":
  traces=ir.get("traces")
  cc=(ir.get("board",{}).get("layers_candidate")or{}).get("epru_logical_enabled_copper_layers")
  if not isinstance(traces,list)or len(traces)>10000 or not isinstance(cc,list)or set(cc)!=TARGET or len(cc)!=4:
   out["reasons"].append("unsupported_or_missing_array_four_layer_scope");return out
  out["source_path"]="primary_array_real-epro_lines"
  out["source_copper_codes_declared"]=cc
  out["primary_traces_complete_flag"]=ir.get("traces_complete")
  out["primary_trace_list_sha256"]=digest(traces)

  trace_ids=[r.get("id") if isinstance(r,dict) else None for r in traces]
  if (any(not text(rid)for rid in trace_ids)or len(set(trace_ids))!=len(trace_ids)
       or not set(trace_ids)<=raw_line_ids|raw_arc_ids):
   out["reasons"].append("array_trace_partition_identity_conflict");return out
  trace_map={r["id"]:r for r in traces}
  def rows():
   for rid in sorted(raw_line_ids,key=lambda k:raw_records[k].get("line_no",0)):
    r=trace_map.get(rid)
    q=raw_records[rid];f=q.get("fields")
    try:
     if (q.get("type")!="LINE"or not isinstance(f,list)or len(f)<10 or f[0]!="LINE"or f[1]!=rid):
      raise ValueError("raw_array_kind_or_identity_unverified")
     c=f[4]
     if not isinstance(r,dict):
      # Only explicit raw noncopper role may be classified as excluded.
      v=raw_layers.get(c,{})if type(c)is int else {}
      if type(c)is int and c not in TARGET and v.get("role")in ("OUTLINE","TOP_SILK","BOT_SILK","DOCUMENT","MECHANICAL"):
       out["excluded_noncopper_line_records"].append({"record_id":rid,"layer_code":c,"role":v["role"],"reason":"explicit_raw_noncopper_line"})
       continue
      raise ValueError("raw_line_missing_primary_trace")
     # Actual older parser deliberately omits 'kind' for straight LINE.
     # It is accepted only by matching an independently enumerated raw
     # LINE type/identity/body, not by defaulting absent kind to line.
     if ("kind"in r and r["kind"]!="line")or r.get("document")!=d["path"]or r.get("layout")!="real-epro"or type(f[2])is not int or f[2]!=0:
      raise ValueError("unverified_array_line_kind_or_layout")
     if type(c)is not int or type(r.get("layer_code"))is not int or r["layer_code"]!=c:
      raise ValueError("array_raw_layer_alias_conflict")
     raw_role=raw_layers.get(c,{})
     if c not in (1,2) or not raw_role.get("enabled")or raw_role.get("role")!={1:"TOP",2:"BOTTOM"}[c]or r.get("layer")!={1:"TopLayer",2:"BottomLayer"}[c]:
      raise ValueError("unverified_array_outer_copper_layer_alias")
     expected_net=f[3].strip() if isinstance(f[3],str)and f[3].strip() else None
     if (r.get("width_units")!=f[9]or r.get("points_units")!=[[f[5],f[6]],[f[7],f[8]]] or
         r.get("net")!=expected_net):
      raise ValueError("raw_array_line_body_or_semantic_provenance_conflict")
     checked_points(r.get("points_units"),r.get("points"))
     yield r,rid
    except (ValueError,TypeError,KeyError,AttributeError)as exc:
     out["unresolved_line_records"].append({"record_id":rid,"reason":str(exc)})
   # ARC is explicitly excluded from width consumer, but do not accept
   # a primary ARC with falsified absent kind / LINE classification.
   for rid in raw_arc_ids:
    if rid in trace_map and (trace_map[rid].get("kind")!="arc"or trace_map[rid].get("document")!=d["path"]):
     out["reasons"].append("array_arc_kind_conflict")

 else:
  out["reasons"].append("unsupported_source_format");return out
 for r,rid in rows():
  try:
   raw,w,parsed=width_value(r)
   lo,hi=w-GUARD,w+GUARD
   comp=relation(lo,hi)
   out["measurements"].append({
    "entity_key":[source_sha,d.get("uuid")or d["path"],"LINE",rid],
    "record_id":rid,"layer_code":r["layer_code"],"layer":r["layer"],
    "source_reference_kind":out["source_path"],"trace_kind":"LINE",
    "trace_kind_provenance":"independently_matched_locked_native_record_type",
    "raw_record_sha256":digest(raw_records[rid]),"source_line_no":raw_records[rid].get("line_no"),
    "source_nominal_endpoints_mm":r.get("points_mm")if out["source_path"]=="native_epru2_source_receipt" else r.get("points"),
    "source_coordinate_frame":"native_absolute_mil_to_mm_no_cam_origin_shift",
    "width_source_mil":str(raw),
    "nominal_width_mm_exact":str(w),"parser_width_mm":str(parsed),"numeric_guard_mm":str(GUARD),
    "nominal_interval_mm":[str(lo),str(hi)],
    "comparison_to_ordinary_published_reference":comp,
    "comparison_to_cited_local_bga_reference":bga_relation(lo,hi),
    "rule_comparison_status":comp if hypothetical_profile_only else "unknown_actual_scope",
    "evidence_scope":"source_declared_nominal_only",
    "local_bga_exception_eligibility":"unknown",
    "coupon_impact":"unknown","manufacturing_release_allowed":False})
  except (ValueError,TypeError,KeyError)as exc:
   out["unresolved_line_records"].append({"record_id":rid,"reason":str(exc)})
 n=out["resolved_source_line_count"];m=len(out["measurements"]);excluded=len(out["excluded_noncopper_line_records"])
 ids=[q.get("record_id") for a in (out["measurements"],out["unresolved_line_records"],out["excluded_noncopper_line_records"])for q in a]
 partition_equivalent=(all(text(rid)for rid in ids)and len(ids)==len(set(ids))and set(ids)==raw_line_ids and len(ids)==n and "array_arc_kind_conflict"not in out["reasons"])
 if not partition_equivalent:
  out["reasons"].append("line_source_coverage_gap_or_identity_conflict")
  out["measurements"]=[]
  m=0
 out["coverage"]={"source_resolved_LINE_records":n,"reviewed_nominal_copper_LINE_records":m,
                  "excluded_known_noncopper_LINE_records":excluded,
                  "unresolved_line_records_reported":len(out["unresolved_line_records"]),
                  "unaccounted_source_line_records":max(n-m-excluded-len(out["unresolved_line_records"]),0),
                  "raw_line_inventory_equivalence_proved":partition_equivalent,
                  "raw_LINE_id_partition_sha256":digest(sorted(ids)) if partition_equivalent else None,
                  "complete_physical_geometry":False,"complete_actual_drc_or_manufacturing":False}
 summary=collections.Counter(r["comparison_to_ordinary_published_reference"]for r in out["measurements"])
 out["reference_relations"]=dict(summary)
 by_layer={}
 for row in out["measurements"]:
  c=row["layer_code"];z=by_layer.setdefault(str(c),{"layer":row["layer"],"count":0,"minimum_nominal_mm":None,
     "ordinary_reference_below_count":0,"near_boundary_count":0})
  z["count"]+=1
  w=D(row["nominal_width_mm_exact"])
  if z["minimum_nominal_mm"] is None or w<D(z["minimum_nominal_mm"]):z["minimum_nominal_mm"]=str(w)
  if row["comparison_to_ordinary_published_reference"]=="below_ordinary_reference":z["ordinary_reference_below_count"]+=1
  if row["comparison_to_ordinary_published_reference"]=="reference_boundary_unknown":z["near_boundary_count"]+=1
 out["by_layer"]=by_layer
 out["all_checked_source_nominal_widths_sha256"]=digest(out["measurements"])
 if out["measurements"]:out["minimum_nominal_width_mm"]=str(min(D(v["nominal_width_mm_exact"])for v in out["measurements"]))
 out["conditional_local_below_reference_records"]=[v for v in out["measurements"]if v["comparison_to_ordinary_published_reference"]=="below_ordinary_reference"]
 out["reasons"].extend(["finished_copper_stack_and_actual_order_not_verified","bga_local_exception_not_evaluated",
                        "other_copper_geometry_and_spacing_not_evaluated","not_a_free_coupon_criterion"])
 return out

def format_composite_status(base_has_red):
 """Opt-in display only: never downgrade a base red or imply overall pass."""
 if base_has_red:
  return "🔴 有基础审查红灯；独立名义线宽及实际工艺范围仍待确认"
 return "⚪ 待确认（独立名义线宽及实际工艺范围待核；基础结论不代表综合放行）"

def format_review(result):
 """Independent human-readable section; old coupon/DFM checks unchanged."""
 if not isinstance(result,dict):result=_unknown("invalid_width_evidence")
 cov=result.get("coverage")or{};rel=result.get("reference_relations")or{}
 scope=(result.get("scope")or{}).get("mode")
 profile_note=("已明确选择假设普通FR-4四层1oz名义参考；实际材料/铜厚/订单未证"
     if scope=="hypothetical_nominal_reference_profile_only"
     else "实际工艺/材料/完成铜厚适用性未知；以下仅名义参考")
 lines=["","独立单段线宽名义筛查（不替代DRC/制造/电气或实际券审核）",
        f"⚪ 独立线宽范围待确认；{profile_note}",
        "嘉立创普通多层1oz参考0.0889–0.09mm，BGA局部3mil例外未核；来源 https://www.jlc.com/portal/vtechnology.html （2027-01-02核对）",
        f"已读取名义铜直线 {cov.get('reviewed_nominal_copper_LINE_records','待确认')} / 原LINE记录 {cov.get('source_resolved_LINE_records','待确认')}；"
        f"低于普通参考 {rel.get('below_ordinary_reference',0) if result.get('measurements') else '待确认'}，"
        f"临界待核 {rel.get('reference_boundary_unknown',0) if result.get('measurements') else '待确认'}；"
        f"其余仅名义范围内 {rel.get('within_nominal_width_reference_only',0) if result.get('measurements') else '待确认'}。",
        f"原直线ID分区核验 {'是' if cov.get('raw_line_inventory_equivalence_proved') is True else '待确认'}；"
        f"未解直线 {cov.get('unresolved_line_records_reported','待确认')}，未审ARC {result.get('unreviewed_arcs_count','待确认')}。"]
 if result.get("minimum_nominal_width_mm") is not None:
  lines.append(f"最窄来源名义宽 {result['minimum_nominal_width_mm']}mm；数值筛查留量±{result.get('numeric_guard_mm','?')}mm（非制造公差）。")
 others=result.get("other_unreviewed_source_record_type_counts")
 if isinstance(others,dict):
  lines.append("未审其它源记录（不是铜实体/缺陷数）："+"，".join(f"{k}={v}" for k,v in sorted(others.items())))
 for r in result.get("conditional_local_below_reference_records",[]):
  lines.append(f"🟡 低于普通参考（局部条件）：原ID {r['record_id']}，层 {r['layer']}({r['layer_code']})，"
               f"来源名义宽 {r['nominal_width_mm_exact']}mm；源端点mm {r['source_nominal_endpoints_mm']}（非CAM配准），"
               f"原行 {r['source_line_no']}；例外/实际工艺待核。")
 if result.get("reasons"):
  lines.append("未确认范围："+ "；".join(str(v) for v in result["reasons"]))
 return "\n".join(lines)
