"""Opt-in native width receipt: existing anonymous source layout only."""
import contextlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import couponguard
import eprj3_parser
import mcp_server
import source_nominal_width_review as w
from test_native_line_source_geometry_evidence import doc

PROFILE=w.PROFILE_ID

def native_widths(tmp_path):
    # Existing anonymous source recipe, no actual sampled project or CAM.
    d=doc()
    rows=d["_records"]
    for r,width in zip([r for r in rows if r["type"]=="LINE"],[3.49,3.5,4,3]):
        r["inner"]["width"]=width
    text="".join(json.dumps(dict(type=r["type"],ticket=i,
               **({"id":r["id"]} if r["id"] is not None else {})),separators=(",",":"))
               +"||"+json.dumps(r["inner"],separators=(",",":"))+"|\n"for i,r in enumerate(rows,1))
    p=tmp_path/"anonymous-widths.epro2"
    with zipfile.ZipFile(p,"w",zipfile.ZIP_DEFLATED)as z:
        z.writestr("project2.json",json.dumps({"title":"anonymous width fixture"}))
        z.writestr("anonymous.epru",text)
    return p

def run_main(args):
    buf=io.StringIO()
    with contextlib.redirect_stdout(buf):
        code=couponguard.main(args)
    s=buf.getvalue()
    return code,json.loads(s[s.rindex("\n{")+1:]),s

def test_cli_optin_only_and_conditional_positive_boundary_negative(tmp_path):
    p=native_widths(tmp_path)
    code,old,_=run_main([str(p),"--json"])
    assert code==3
    assert "line_width_review" not in old
    code,new,text=run_main([str(p),"--json","--line-width-screen",
                            "--line-width-profile",PROFILE])
    assert code==3
    r=new.pop("line_width_review")
    assert new==old
    assert text.splitlines()[1].startswith("综合状态：⚪ 待确认")
    assert text.splitlines()[2].startswith("基础审查结论（不含独立名义线宽）：")
    assert text.index("综合状态：") < text.index("BoardIR — 工程")
    assert r["reference_relations"]=={"below_ordinary_reference":2,
        "reference_boundary_unknown":1,"within_nominal_width_reference_only":1}
    assert r["overall_status"]=="unknown" and r["coupon_impact"]=="unknown"
    assert r["coverage"]["raw_line_inventory_equivalence_proved"]
    for z in r["conditional_local_below_reference_records"]:
        assert z["record_id"] in text and z["source_line_no"] and len(z["source_nominal_endpoints_mm"])==2

def test_no_hypothetical_scope_is_always_unknown(tmp_path):
    p=native_widths(tmp_path)
    code,j,_=run_main([str(p),"--json","--line-width-screen"])
    assert code==3
    r=j["line_width_review"]
    assert all(x["rule_comparison_status"]=="unknown_actual_scope"for x in r["measurements"])
    assert r["reference_relations"]["below_ordinary_reference"]==2

def test_json_board_cannot_supply_native_receipt_and_red_wins():
    for name,code_expected in (("green-normal.json",3),("red-bga.json",1)):
        code,j,_=run_main([str(ROOT/"demo"/name),"--json","--line-width-screen"])
        assert code==code_expected
        r=j["line_width_review"]
        assert not r["measurements"] and r["overall_status"]=="unknown"
        assert not r["coverage"]["raw_line_inventory_equivalence_proved"]

def test_reproduced_snapshot_cannot_be_replaced_by_external_dict(tmp_path):
    p=native_widths(tmp_path)
    ir=eprj3_parser.parse_project(p)
    ir["schema"]="fabricated.schema"
    r=w.review_project(p,ir,PROFILE)
    assert not r["measurements"] and not r["coverage"]["raw_line_inventory_equivalence_proved"]

def test_mcp_profile_requires_true_optin_and_type_check():
    p={"board":{"name":"anonymous","components":[]},"line_width_profile":PROFILE}
    assert mcp_server._call_check_board(p,None).get("isError") is True
    p={"board":{"components":[]},"line_width_screen":1}
    assert mcp_server._call_check_board(p,None).get("isError") is True

def test_cli_profile_without_optin_rejected():
    assert couponguard.main([str(ROOT/"demo/green-normal.json"),"--line-width-profile",PROFILE])==2

def test_optin_report_prominent_composite_status_preserves_base(tmp_path):
    for name,code,status,base in (
        ("green-normal.json", 3, "⚪ 待确认", "🟢"),
        ("red-bga.json", 1, "🔴 有基础审查红灯", "🔴"),
    ):
        p=ROOT/"demo"/name
        h0=tmp_path/"base.html";h1=tmp_path/"optin.html"
        old_code,old,old_text=run_main([str(p),"--json","--html",str(h0)])
        assert old_code==(0 if code==3 else 1)
        assert "综合状态：" not in old_text and "基础审查结论（不含独立名义线宽）：" not in old_text
        new_code,new,new_text=run_main([str(p),"--json","--html",str(h1),"--line-width-screen"])
        assert new_code==code
        new.pop("line_width_review")
        assert new==old
        expected="综合状态："+status
        base_status="基础审查结论（不含独立名义线宽）："+base
        assert expected in new_text.splitlines()[1] and base_status in new_text.splitlines()[2]
        assert "独立线宽范围待确认" in new_text
        assert not any(line.startswith("结论：") for line in new_text.splitlines())
        before=h0.read_text(encoding="utf-8");after=h1.read_text(encoding="utf-8")
        assert "composite-verdict" not in before
        assert after.index(expected)<after.index(base_status)<after.index('<div class="cards">')
        assert "独立线宽范围待确认" in after
        assert "基础审查待确认清单" in after
        if base=="🟢":
            assert "基础审查无待确认项；独立线宽范围仍待确认" in after
        args={"path":str(p)}
        r0=mcp_server._call_check_board(args,None,allowed_roots=[ROOT])
        r1=mcp_server._call_check_board(dict(args,line_width_screen=True),None,allowed_roots=[ROOT])
        assert not r0.get("isError") and not r1.get("isError")
        x=json.loads(r0["content"][0]["text"]);y=json.loads(r1["content"][0]["text"])
        assert "综合状态：" not in x["report"]
        assert y["report"].splitlines()[1].startswith(expected)
        assert y["report"].splitlines()[2].startswith(base_status)
        assert y["base_verdict"]==x["verdict"] and y["verdict"]==("red" if base=="🔴" else "unknown")
        assert y["base_has_unknown"]==x["has_unknown"] and y["has_unknown"]
        for key,value in x.items():
            if key not in ("report","verdict","has_unknown"):
                assert y[key]==value
