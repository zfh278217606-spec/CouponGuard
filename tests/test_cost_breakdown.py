"""v0.20：不能白嫖的部分（cost_breakdown）。

纯白嫖判定 free_possible 三态、non_free_items 逐项结构、
价格未官方核对保持 unknown 不编造、已核对快照才透传区间、
电路通问题不进费用清单、CLI 报告节与 --json 对象、MCP 字段。
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing  # noqa: E402
import cost_breakdown as cb  # noqa: E402
import couponguard as cg  # noqa: E402
import html_report  # noqa: E402
import mcp_server  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NORMAL = {"name": "正常板", "width_mm": 100, "height_mm": 62,
          "layers": 2, "solder_mask": "black", "surface_finish": "OSP",
          "board_thickness_mm": 1.6,
          "components": [{"name": "充电芯片", "package": "QFN",
                          "pin_pitch_mm": 0.5},
                         {"name": "电阻", "package": "0402"}]}
BGA = {"name": "BGA 板", "width_mm": 100, "height_mm": 62,
       "layers": 4, "solder_mask": "green", "surface_finish": "ENIG",
       "board_thickness_mm": 1.6,
       "components": [{"name": "BQ25630", "package": "BGA",
                       "bga_pitch_mm": 0.4}]}


def test_free_board_true_empty_lists():
    out = cb.build_cost_breakdown(cg.check(dict(NORMAL)))
    assert out["free_possible"] is True
    assert out["non_free_items"] == [] and out["unknown_items"] == []
    assert "已检费用项未见废券级/加钱项" in out["summary_for_ai"]
    assert out["price_status"] == "unverified_official"


def test_bga_trap_service_red_but_coupon_cost_unknown():
    findings = cg.check(dict(BGA))
    assert any(f["rule_id"] == "SMT-BGA-04" and f["level"] == "red"
               for f in findings)
    out = cb.build_cost_breakdown(findings)
    assert out["free_possible"] is None
    assert out["voucher_void_count"] == 0
    assert out["surcharge_count"] == 0
    assert out["non_free_items"] == []
    assert {i["rule_id"] for i in out["unknown_items"]} == {
        "SMT-BGA-04", "PCB-ENIG-FEE"}
    assert all(i["price"]["kind"] == "unknown" for i in out["unknown_items"])


def test_actual_board_size_void_non_free_items_structure_and_unknown_price():
    # 以已证的 PCB 规格红线替换原 BGA 废券假设；保留真实废券结构覆盖。
    out = cb.build_cost_breakdown(cg.check(dict(BGA, width_mm=101)))
    assert out["free_possible"] is False
    assert out["voucher_void_count"] == 1
    assert out["surcharge_count"] == 0
    assert [i["rule_id"] for i in out["non_free_items"]] == ["BRD-SIZE-100"]
    assert {i["rule_id"] for i in out["unknown_items"]} == {
        "SMT-BGA-04", "PCB-ENIG-FEE"}
    for item in out["non_free_items"]:
        assert set(item) == {"rule_id", "item", "reason", "category",
                             "price", "price_source", "fix_hint",
                             "fix_detail", "ai_decision_hint"}
        assert item["category"] in ("voucher_void", "surcharge")
        # 价格未官方核对：unknown，不编造金额
        assert item["price"]["kind"] == "unknown"
        assert "amount" not in item["price"]
        assert "官网计价器" in item["price_source"]
        assert "官网计价器" in item["ai_decision_hint"]
        assert item["fix_hint"]
    assert "不能纯白嫖" in out["summary_for_ai"]
    assert "BRD-SIZE-100" in out["summary_for_ai"]


def test_unknown_only_free_possible_none_not_false_green():
    board = {"width_mm": 50, "height_mm": 50, "components": []}
    out = cb.build_cost_breakdown(cg.check(board))
    assert out["free_possible"] is None
    assert out["non_free_items"] == []
    assert out["unknown_items"]
    assert all(i["category"] == "unknown"
               for i in out["unknown_items"])
    assert "待确认" in out["summary_for_ai"]
    # 空 findings 同样待确认，绝不假绿
    assert cb.build_cost_breakdown([])["free_possible"] is None
    assert cb.build_cost_breakdown(None)["free_possible"] is None


def test_circuit_problems_not_in_cost_list():
    findings = [
        {"level": "green", "rule_id": "BRD-SIZE-100", "item": "板框",
         "detail": "ok", "advice": "", "coupon_impact": "none"},
        {"level": "red", "rule_id": "ERC-PWR-001", "item": "电源短路",
         "detail": "VCC 与 GND 短路", "advice": "改原理图",
         "coupon_impact": "none"},
        {"level": "yellow", "rule_id": "PCB-VIA-PAD-OVERLAP",
         "item": "过孔与焊盘部分重叠", "detail": "咬边",
         "advice": "移孔", "coupon_impact": "unknown"},
    ]
    out = cb.build_cost_breakdown(findings)
    # 电路红灯不算不能白嫖；券影响未知的黄灯进待确认
    assert out["non_free_items"] == []
    assert [i["rule_id"] for i in out["unknown_items"]] == \
        ["PCB-VIA-PAD-OVERLAP"]
    assert out["free_possible"] is None
    assert "电路问题" in out["summary_for_ai"]


def test_verified_snapshot_price_range_passthrough():
    findings = cg.check(dict(BGA))
    prices = {"enig_fee": [80, 120],
              "_snapshot": {"source": "官网下单页（测试构造）",
                            "verified": True,
                            "verified_date": "2026-12-29",
                            "effective_from": "2026-12-01",
                            "effective_to": "2027-12-31",
                            "snapshot_id": "test"}}
    bill = billing.assess_smt(dict(BGA), findings, prices=prices,
                              today="2026-12-29")
    out = cb.build_cost_breakdown(findings, bill=bill)
    enig = [i for i in out["unknown_items"]
            if i["rule_id"] == "PCB-ENIG-FEE"][0]
    assert enig["price"] == {"kind": "range", "low": 80.0,
                             "high": 120.0, "currency": "CNY"}
    assert "官网下单页" in enig["price_source"]
    assert out["price_status"] == "verified_snapshot"
    # 未核对快照即使给了数字也不透传
    prices["_snapshot"]["verified"] = False
    bill = billing.assess_smt(dict(BGA), findings, prices=prices,
                              today="2026-12-29")
    out = cb.build_cost_breakdown(findings, bill=bill)
    assert all(i["price"]["kind"] == "unknown"
               for i in out["unknown_items"])


def test_report_section_and_format():
    text = cg.report(dict(BGA), cg.check(dict(BGA)))
    assert "不能白嫖的部分" in text
    assert "纯白嫖判定：⚪ 能否纯白嫖待确认" in text
    assert "经济型 SMT 不支持" in text
    actual_void = dict(BGA, width_mm=101)
    assert "纯白嫖判定：🔴 不能纯白嫖" in cg.report(actual_void, cg.check(actual_void))
    assert "给 AI 的一句话" in text
    assert "官网计价器" in cg.report(actual_void, cg.check(actual_void))
    free_text = cg.report(dict(NORMAL), cg.check(dict(NORMAL)))
    assert "纯白嫖判定：🟢 已检费用项未见废券/加钱" in free_text


def test_cli_json_object_with_cost_breakdown():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / "examples" / "bga-trap.json"), "--json"],
        capture_output=True, text=True)
    assert proc.returncode == 1
    assert "不能白嫖的部分" in proc.stdout
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    assert isinstance(payload["findings"], list)
    breakdown = payload["cost_breakdown"]
    assert breakdown["free_possible"] is None
    assert breakdown["non_free_items"] == []
    assert any(i["rule_id"] == "SMT-BGA-04" for i in breakdown["unknown_items"])
    assert breakdown["summary_for_ai"]


def test_mcp_check_board_cost_breakdown():
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(BGA)}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    breakdown = payload["cost_breakdown"]
    assert breakdown["free_possible"] is None
    assert breakdown["non_free_items"] == []
    assert {i["rule_id"] for i in breakdown["unknown_items"]} == \
        {"SMT-BGA-04", "PCB-ENIG-FEE"}
    assert "不能白嫖的部分" in payload["report"]


def test_html_cost_section_escaped():
    findings = cg.check(dict(BGA, width_mm=101))
    breakdown = cb.build_cost_breakdown(findings)
    breakdown["non_free_items"][0]["item"] = "<script>x</script>"
    breakdown["unknown_items"][0]["item"] = "<script>y</script>"
    html = html_report.render_html(findings,
                                   cost_breakdown=breakdown)
    assert "不能白嫖的部分" in html
    assert "<script>x</script>" not in html and "<script>y</script>" not in html
    assert "&lt;script&gt;" in html
