"""Invented legacy epru2 fields only; no public board geometry copied."""
import copy
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import native_line_evidence as m
import eprj3_parser
import couponguard
from test_native_line_source_geometry_evidence import doc, key, recount, record


def fixture():
    d = doc(plane=True)
    d["_records"][0]["inner"]["editVersion"] = "3.2.206"
    rows = d["_records"]
    rows.append(record("CANVAS", "CANVAS", {"unit": "mm", "originX": 84, "originY": -62}, len(rows)))
    rows.append(record("LAYER", key("LAYER", 12), {"layerType": "MULTI", "layerName": "Multi-Layer", "use": True}, len(rows)))
    for r in rows:
        if r["id"] == key("LAYER", 15):
            r["inner"]["layerName"] = "MY_PLANE"
        elif r["id"] == key("LAYER", 16):
            r["inner"]["layerName"] = "MY_SIGNAL"
        elif r["id"] in (key("LAYER_PHYS", 15), key("LAYER_PHYS", 16)):
            r["inner"]["thickness"] = 0
    for j, r in enumerate(x for x in rows if x["type"] == "LINE"):
        r["id"] = "e" + str(j)
        r["inner"].update(groupId="", partitionId=None, zIndex=j)
    for j in (70, 71):
        rows.append(record("VIA", "e" + str(j), {
            "layerId": 12, "groupId": "", "locked": False, "zIndex": j,
            "partitionId": None, "netName": "my_net", "centerX": j+2.5,
            "centerY": -14.25, "holeDiameter": 8.6, "viaDiameter": 18,
            "viaType": "NORMAL", "topSolderExpansion": None,
            "bottomSolderExpansion": None, "unusedInnerLayers": []}, len(rows)))
    recount(d)
    return d


def run(d):
    line = m.source_evidence([d])
    via = m.legacy_via_source_evidence([d], line)
    return line, via


def first(d, t):
    return next(r for r in d["_records"] if r["type"] == t)


def test_old_raw_source_roles_centers_diameters_separate_no_authority():
    d = fixture(); line, via = run(d)
    assert line["source_layout"] == via["source_layout"] == "epru2-3.2.206-legacy-eid"
    assert line["source_physical_declaration_zero_placeholders"] == [15,16]
    assert line["physical_stack_verified"] is False
    assert line["candidate_segment_count"] == line["source_line_count"] == 3
    assert line["segments"][0]["points_mm"] == [[-.254, .0508], [.254, .0508]]
    assert line["source_coordinate_frame"] == "native_absolute_mil"
    assert line["canvas_display"] == {"display_unit":"mm", "display_origin_units":[84,-62]}
    assert via["candidate_via_count"] == via["source_via_count"] == 2
    p = via["vias"][0]
    assert p["center_units"] == [72.5, -14.25]
    assert p["center_mm"] == [1.8415, -.36195]
    assert p["hole_diameter_mm"] == .21844 and p["pad_diameter_mm"] == .4572
    assert p["source_layer_code"] == 12 and p["source_layer_role"] == "MULTI"
    assert p["rule_name_missing"] and p["plated"] is None
    assert p["via_span"] == {"declared":"unknown", "span_unknown":True,
                            "start_layer_code":None, "end_layer_code":None}
    for evidence in (line,via):
        assert evidence["status"] == "unknown" and evidence["candidate_only"]
        assert evidence["feeds_coupon"] is evidence["geometry_complete"] is False
        assert evidence["physical_validation"] == "per_input_cam_not_checked"
    assert not via["feeds_main_via_geometry"]
    assert "vias" not in m.legacy_via_summary(via)
    assert "segments" not in m.summary(line)


def test_scope_ambiguity_history_display_and_source_layers_not_guessed():
    for change in [
        lambda d: d["_records"][0]["inner"].update(editVersion="3.2.205"),
        lambda d: first(d,"CANVAS")["inner"].update(unit="MM"),
        lambda d: first(d,"CANVAS")["inner"].update(originX=True),
        lambda d: d.update(superseded_records=1),
        lambda d: d.update(bad_lines=1),
        lambda d: d.update(deleted_records=1),
        lambda d: next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER",16)).update(layerName="MY_PLANE"),
        lambda d: next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER_PHYS",16)).update(zIndex=1),
        lambda d: next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER",16)).update(layerId=15),
        lambda d: next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER",16)).update(use=False),
        lambda d: next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER",16)).update(layerType="MULTI"),
    ]:
        d=fixture();change(d);line,via=run(d)
        assert line["candidate_segment_count"] == 0 and via is None
    d=fixture();line=m.source_evidence([d,copy.deepcopy(d)]);assert line["candidate_segment_count"]==0
    assert m.legacy_via_source_evidence([d,copy.deepcopy(d)],line) is None


def test_malformed_legacy_lines_local_unknown_vias_independent():
    for name,val in [("groupId",0),("partitionId",""),("zIndex",99),
                     ("layerId",15),("netName","missing"),("width",True),
                     ("startX",False),("endX",float("inf")),("locked",True),
                     ("unit","mm")]:
        d=fixture();first(d,"LINE")["inner"][name]=val;line,via=run(d)
        assert line["candidate_segment_count"]==2 and line["unresolved_line_count"]==1
        assert via["candidate_via_count"]==2
    d=fixture();r=first(d,"LINE")["inner"];r.update(endX=r["startX"]+.05,endY=r["startY"])
    assert run(d)[0]["unresolved_line_count"]==1


def test_malformed_legacy_vias_local_unknown_lines_independent():
    for name,val in [("ruleName",""),("groupId",0),("partitionId",""),("layerId",1),
                     ("layerId",12.0),("viaType","SUTURE"),("locked",True),
                     ("unusedInnerLayers",[15]),("holeDiameter",18),("holeDiameter",True),
                     ("viaDiameter",-1),("centerX",None),("netName","missing"),
                     ("zIndex",1),("plated",True),("unit","mm"),("bottomSolderExpansion",2)]:
        d=fixture();first(d,"VIA")["inner"][name]=val;line,via=run(d)
        assert line["candidate_segment_count"]==3
        assert via["candidate_via_count"]==1 and via["unresolved_via_count"]==1
    d=fixture();ds=[r for r in d["_records"]if r["type"]=="VIA"]
    ds[1]["inner"]["centerX"]=ds[0]["inner"]["centerX"]+1e-7
    assert run(d)[1]["candidate_via_count"]==0  # rounded nominal center collision
    d=fixture();next(r["inner"]for r in d["_records"]if r["id"]==key("LAYER",12)).update(layerType="OTHER")
    line,via=run(d); assert line["candidate_segment_count"]==3 and via["candidate_via_count"]==0


def test_invented_native_archive_preserves_primary_extraction_and_no_coupon(tmp_path):
    d = fixture(); p = tmp_path/"anonymous-old-source.epro2"
    native = []
    for r in d["_records"]:
        outer = {k:r[k] for k in ("type","ticket","id") if r[k] is not None}
        native.append(json.dumps(outer)+"||"+json.dumps(r["inner"])+"|\n")
    with zipfile.ZipFile(p,"w")as z:z.writestr("anonymous.epru","".join(native))
    ir=eprj3_parser.parse_project(p)
    assert ir[m.FIELD]["candidate_segment_count"]==3
    assert ir[m.LEGACY_VIA_FIELD]["candidate_via_count"]==2
    assert not ir.get("vias") and not ir.get("traces") and not ir.get("pads")
    assert ir["geometry_complete"] is False and ir["board"]["layers"] is None
    assert ir["stats"]["extraction_by_type"]["VIA"]["extracted"]==0
    assert ir["stats"]["extraction_by_type"]["LINE"]["extracted"]==0
    receipt=couponguard.extraction_summary(ir)
    assert receipt[m.FIELD]["candidate_segment_count"]==3
    assert receipt[m.LEGACY_VIA_FIELD]["candidate_via_count"]==2
    assert "segments" not in receipt[m.FIELD] and "vias" not in receipt[m.LEGACY_VIA_FIELD]
