"""Repro v0.26; invented thresholds/data purely for logic testing, not vendor constraints."""
import copy,json,subprocess,sys
from pathlib import Path
repo=Path.cwd()
out=Path(sys.argv[1])
base=json.loads((repo/'demo/green-normal.json').read_text())
base.update({
 "silkscreen":[{"refdes":"R1","line_width_mm":.15,"char_height_mm":1,"pad_clearance_mm":.2,"edge_clearance_mm":.5}],
 "solder_mask_openings":[{"refdes":"U1","opening_clearance_mm":.05,"bridge_width_mm":.1}],
 "polarity":[{"refdes":"D1","marker_present":True,"rotation_deg":90,"expected_rotation_deg":90}],
 "diff_pairs":[{"name":"PAIR1","skew_mm":.1,"spacing_mm":.15}],
 "crystal":[{"refdes":"Y1","distance_to_mcu_mm":3,"load_cap_pf":12,"guard_ring":True}],
 "thermal":[{"refdes":"U1","power_w":1.5,"thermal_vias":9,"copper_area_mm2":120,"temp_rise_c":18}],
 "esd":[{"interface":"USB-C","tvs_present":True,"distance_to_connector_mm":2}],
 "test_points":[{"net":"VCC","diameter_mm":1,"spacing_mm":2.54}],
 "silkscreen_thresholds":{
   "SILK-001":{"verified":True,"line_width_min_mm":.1,"char_height_min_mm":.8,"pad_clearance_min_mm":.1,"edge_clearance_min_mm":.3},
   "SILK-002":{"verified":True,"opening_clearance_min_mm":.03,"bridge_width_min_mm":.08},
   "SILK-003":{"verified":True,"require_marker":True,"angle_tolerance_deg":5}},
 "advanced_thresholds":{
   "ADV-001":{"verified":True,"skew_max_mm":.5,"spacing_min_mm":.1},
   "ADV-002":{"verified":True,"distance_max_mm":5,"require_guard_ring":True,"load_cap_min_pf":8,"load_cap_max_pf":16},
   "ADV-003":{"verified":True,"thermal_vias_min":4,"copper_area_min_mm2":50,"temp_rise_max_c":30},
   "ADV-004":{"verified":True,"require_tvs":True,"distance_max_mm":5},
   "ADV-005":{"verified":True,"diameter_min_mm":.8,"spacing_min_mm":1}}})
partial=copy.deepcopy(base)
for k,record in {
 "silkscreen":{"refdes":"R2","line_width_mm":.15},
 "solder_mask_openings":{"refdes":"U2","opening_clearance_mm":.05},
 "polarity":{"refdes":"D2","marker_present":True,"rotation_deg":180},
 "diff_pairs":{"name":"PAIR2","skew_mm":.1},
 "crystal":{"refdes":"Y2","load_cap_pf":12},
 "thermal":{"refdes":"U2","power_w":3},
 "esd":{"interface":"HDMI","distance_to_connector_mm":2},
 "test_points":{"net":"GND","diameter_mm":1}}.items():
    partial[k].append(record)
invalid=copy.deepcopy(partial)
for key,fields in {
 "silkscreen":{"char_height_mm":-1,"pad_clearance_mm":-1},
 "solder_mask_openings":{"bridge_width_mm":-1},
 "polarity":{"expected_rotation_deg":"invalid"},
 "diff_pairs":{"spacing_mm":-1},
 "crystal":{"distance_to_mcu_mm":-1,"guard_ring":"invalid"},
 "thermal":{"thermal_vias":-1,"copper_area_mm2":-1,"temp_rise_c":-1},
 "esd":{"tvs_present":"invalid"},
 "test_points":{"spacing_mm":-1}}.items():
    invalid[key][-1].update(fields)
red=copy.deepcopy(base)
red["diff_pairs"][0]["skew_mm"]=2
del red["advanced_thresholds"]["ADV-001"]["spacing_min_mm"]
red["polarity"][0]["marker_present"]=False
del red["silkscreen_thresholds"]["SILK-003"]["angle_tolerance_deg"]
cap=copy.deepcopy(base)
cap["crystal"]=[{"refdes":"Y1","load_cap_pf":12}]
del cap["advanced_thresholds"]["ADV-002"]["load_cap_min_pf"]
del cap["advanced_thresholds"]["ADV-002"]["load_cap_max_pf"]
cap["esd"][0]["tvs_present"]=False
cases={"complete_control":base,"partial_second_entry":partial,"invalid_second_entry":invalid,"known_red_missing_other_threshold":red,"cap_only_masks_other_red":cap}
report={"note":"Synthetic logic test. All thresholds are illustrative, not verified vendor limits.","cases":{}}
for name,data in cases.items():
    p=out/(name+".json")
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    proc=subprocess.run([sys.executable,str(repo/'couponguard.py'),str(p),'--checks','silkscreen,advanced','--json'],capture_output=True,text=True)
    payload=json.loads(proc.stdout[proc.stdout.rfind("\n{")+1:])
    findings=[f for f in payload["findings"] if f["rule_id"].startswith(("ADV-","SILK-","ADVANCED-","SILKSCREEN-"))]
    report["cases"][name]={"exit":proc.returncode,"findings":findings}
    print(name,proc.returncode,[(f["rule_id"],f["level"]) for f in findings])
(out/"advanced-partial-probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
