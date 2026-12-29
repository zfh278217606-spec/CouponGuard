"""Synthetic CLI and local MCP probes; no vendor pricing or account requests."""
import copy,json,pathlib,subprocess,sys,datetime
import coupons,mcp_server
repo=pathlib.Path.cwd()
out=pathlib.Path(sys.argv[1])
base=json.loads((repo/'demo/green-normal.json').read_text())
base.update(order_amount_cny=200,quantity=5,board_category="original_functional",expiry_date="2099-01-01")
cases={
 "small_control":(base,["--coupon","jiepei240"]),
 "large_jiepei":(dict(base,width_mm=400,height_mm=100,order_amount_cny=226),["--coupon","jiepei240"]),
 "missing_quantity_category_expiry":({k:v for k,v in base.items() if k not in ("quantity","board_category","expiry_date")},["--coupon","jiepei240"]),
 "invalid_negative_order":(dict(base,order_amount_cny=-5,quantity=-2),["--coupon","jiepei240"]),
 "banned_invalid_expiry":(dict(base,is_keyboard=True,expiry_date="not a date"),["--coupon","jiepei240"]),
}
mech=copy.deepcopy(base)
mech.update(
 enclosure={"inner_width_mm":82,"inner_depth_mm":52,"inner_height_mm":12,"max_component_height_mm":8.5,"cutouts":[{"name":"USB","alignment_offset_mm":0.2}]},
 programming=[{"interface":"SWD","pins":4,"pitch_mm":1.27,"accessible":True}],
 mech_thresholds={"MECH-001":{"verified":True,"clearance_min_mm":0.5},"MECH-002":{"verified":True,"height_margin_min_mm":1.0,"cutout_offset_max_mm":0.5},"MECH-003":{"verified":True,"pitch_min_mm":1.0,"require_accessible":True}})
partial=copy.deepcopy(mech)
partial["programming"].append({"interface":"UART","pitch_mm":1.27,"accessible":"INVALID"})
del partial["enclosure"]["inner_depth_mm"]
del partial["enclosure"]["inner_height_mm"]
cases["mech_control"]=(mech,["--checks","mech"])
cases["mech_partial"]=(partial,["--checks","mech"])
report={"note":"Entirely synthetic inputs and logical demonstration, not verified coupon availability or actual hardware.", "cli":{}}
for name,(data,opts) in cases.items():
 p=out/(name+".json");p.write_text(json.dumps(data,ensure_ascii=False,indent=2))
 proc=subprocess.run([sys.executable,str(repo/"couponguard.py"),str(p),*opts,"--json"],capture_output=True,text=True)
 payload=json.loads(proc.stdout[proc.stdout.rfind("\n{")+1:])
 findings=[f for f in payload["findings"] if f["rule_id"].startswith(("COUPON-","BRD-SIZE","MECH-"))]
 cost=payload.get("cost_breakdown",{})
 report["cli"][name]={"exit":proc.returncode,"findings":findings,"free_possible":cost.get("free_possible"),"non_free_items":[{"rule_id":f["rule_id"],"category":f.get("category")} for f in cost.get("non_free_items",[])]}
 print(name,proc.returncode,cost.get("free_possible"),[(f["rule_id"],f["level"],f.get("coupon_impact")) for f in findings])
report["expiry_near"]=coupons.match_coupon(dict(base,expiry_date="2026-12-31"),"jiepei240",today=datetime.date(2026,12,29))
for check in ["panel","silkscreen","advanced","mech"]:
 r=mcp_server._call_check_board({"board":copy.deepcopy(base),"checks":[check]},None)
 report.setdefault("mcp",{})[check]=r
 print("MCP",check,r)
(out/"coupon-mech-probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
