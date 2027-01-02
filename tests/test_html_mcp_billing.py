"""v0.6 测试：HTML 报告 / MCP JSON-RPC / SMT 账单。

直接调处理函数与内存流，不起子进程。
"""
import io, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import billing, couponguard, html_report, mcp_server

NORMAL = {"name": "正常板", "width_mm": 100, "height_mm": 62, "layers": 2,
          "solder_mask": "black", "surface_finish": "OSP",
          "components": [{"name": "充电芯片", "package": "QFN",
                          "pin_pitch_mm": 0.5},
                         {"name": "电阻", "package": "0402"}]}
BGA = {"name": "BGA板", "width_mm": 100, "height_mm": 62, "layers": 4,
       "solder_mask": "green", "surface_finish": "ENIG",
       "components": [{"name": "BQ25630", "package": "BGA",
                       "bga_pitch_mm": 0.4}]}


def _findings(board):
    return couponguard.check(board)


# ---------- HTML ----------

def test_html_counts_and_verdict():
    out = html_report.render_html(_findings(BGA), meta={"name": "BGA板"})
    assert "经济型 SMT 不支持" in out
    assert "免费券大概率失效" not in out
    assert ">1</div><div>🔴 红灯" in out
    assert ">1</div><div>🟡 黄灯" in out
    assert "SMT-BGA-04" in out and "PCB-ENIG-FEE" in out


def test_html_escapes_injection():
    evil = [{"level": "red", "rule_id": "X<script>",
             "item": "<script>alert(1)</script>",
             "detail": '"><img src=x onerror=alert(1)>',
             "advice": "<b>改</b>", "coupon_impact": "unknown"}]
    out = html_report.render_html(evil, meta={"name": "<script>x</script>"})
    assert "<script>alert" not in out
    assert "<img" not in out
    assert "&lt;script&gt;" in out


def test_html_no_external_links():
    bill = billing.assess_smt(BGA, _findings(BGA))
    out = html_report.render_html(_findings(BGA), bill=bill,
                                  meta={"name": "BGA板",
                                        "rules_version": "2026-12-29"})
    assert "http://" not in out and "https://" not in out
    assert "src=" not in out and "href=" not in out
    assert "<style>" in out and "@media print" in out


def test_html_bill_and_gray_list():
    board = dict(NORMAL, solder_mask="", surface_finish="")
    findings = _findings(board)
    bill = billing.assess_smt(board, findings)
    out = html_report.render_html(findings, bill=bill, meta={"name": "正常板"})
    assert "费用账单" in out and "可经济型 SMT" in out
    assert "待确认清单" in out and "PCB-BLK-2L" in out
    assert "待确认" in out  # 价格未知不写 0


# ---------- MCP ----------

def _rpc(method, params=None, req_id=1):
    return mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": req_id, "method": method,
         "params": params or {}})


def test_mcp_initialize_known_version():
    resp = _rpc("initialize", {"protocolVersion": "2025-03-26"})
    assert resp["result"]["protocolVersion"] == "2025-03-26"
    assert resp["result"]["serverInfo"]["name"] == "couponguard"


def test_mcp_initialize_unknown_version_falls_back():
    resp = _rpc("initialize", {"protocolVersion": "1999-01-01"})
    assert resp["result"]["protocolVersion"] == \
        mcp_server.SUPPORTED_PROTOCOL_VERSIONS[0]


def test_mcp_tools_list():
    resp = _rpc("tools/list")
    names = [t["name"] for t in resp["result"]["tools"]]
    assert names == ["check_board", "review_assembly", "review_mpn", "explain_rule", "list_rules"]
    for tool in resp["result"]["tools"]:
        assert tool["inputSchema"]["type"] == "object"


def test_mcp_check_board_dict_and_bill():
    resp = _rpc("tools/call", {"name": "check_board",
                               "arguments": {"board": BGA, "bill": True}})
    result = resp["result"]
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    assert payload["has_red"] is True
    assert payload["bill"]["admission"] == "standard"


def test_mcp_check_board_missing_input_is_tool_error():
    resp = _rpc("tools/call", {"name": "check_board", "arguments": {}})
    assert resp["result"]["isError"] is True
    assert "error" not in resp  # 工具错误不走协议 error


def test_mcp_explain_and_list_rules():
    resp = _rpc("tools/call", {"name": "explain_rule",
                               "arguments": {"rule_id": "SMT-BGA-04"}})
    rule = json.loads(resp["result"]["content"][0]["text"])
    assert rule["condition"]["threshold"] == 0.5
    resp = _rpc("tools/call", {"name": "explain_rule",
                               "arguments": {"rule_id": "NOPE"}})
    assert resp["result"]["isError"] is True
    resp = _rpc("tools/call", {"name": "list_rules", "arguments": {}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert len(payload["rules"]) == 12


def test_mcp_protocol_errors():
    resp = _rpc("no/such/method")
    assert resp["error"]["code"] == -32601
    resp = _rpc("tools/call", {"name": "nope", "arguments": {}})
    assert resp["error"]["code"] == -32602
    resp = _rpc("tools/call", {"name": "check_board", "arguments": "x"})
    assert resp["error"]["code"] == -32602
    # 通知无响应
    assert mcp_server.handle_request(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_mcp_serve_memory_stream():
    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
        + "not json\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        + "\n")
    stdout = io.StringIO()
    assert mcp_server.serve(stdin=stdin, stdout=stdout) == 0
    lines = [json.loads(x) for x in stdout.getvalue().splitlines()]
    assert lines[0]["result"] == {}
    assert lines[1]["error"]["code"] == -32700
    assert len(lines) == 2  # 通知不回包


# ---------- 账单 ----------

def test_bill_economic():
    bill = billing.assess_smt(NORMAL, _findings(NORMAL))
    assert bill["admission"] == "economic"
    assert bill["lines"][0]["item"] == "经济型 SMT"
    # 无核对价格：未知价不冒充 0，合计未知
    assert bill["lines"][0]["price"]["kind"] == "unknown"
    assert bill["total"]["kind"] == "unknown"
    assert bill["snapshot_status"]["level"] == "unknown"


def test_bill_standard_with_surcharge_line():
    bill = billing.assess_smt(BGA, _findings(BGA))
    assert bill["admission"] == "standard"
    assert any(r["rule_id"] == "SMT-BGA-04" for r in bill["reasons"])
    items = {line["rule_id"] for line in bill["lines"]}
    assert "PCB-ENIG-FEE" in items  # 沉金加钱行关联 rule_id


def test_bill_unknown_when_no_components():
    bill = billing.assess_smt({"name": "空板"}, None)
    assert bill["admission"] == "unknown"
    bill = billing.assess_smt(None, [])
    assert bill["admission"] == "unknown"


def test_bill_board_only_derivation():
    bill = billing.assess_smt(BGA)  # 无 findings 时从元件兜底
    assert bill["admission"] == "standard"
    bill = billing.assess_smt(NORMAL)
    assert bill["admission"] == "economic"


def test_bill_range_propagation():
    prices = {"smt_economic": [50, 80],
              "_snapshot": {"verified": True, "verified_date": "2026-12-29",
                            "effective_to": "2027-12-31",
                            "snapshot_id": "test-1", "source": "测试快照"}}
    bill = billing.assess_smt(NORMAL, _findings(NORMAL), prices=prices,
                              today="2026-12-29")
    assert bill["total"] == {"kind": "range", "low": 50.0, "high": 80.0,
                             "currency": "CNY"}
    assert bill["snapshot_status"]["level"] == "green"
    # 任一行未知 -> 合计未知
    total = billing.add_prices([billing.Money(10), billing.UnknownPrice()])
    assert isinstance(total, billing.UnknownPrice)
    total = billing.add_prices([billing.PriceRange(1, 2), billing.Money(3)])
    assert (total.low, total.high) == (4.0, 5.0)


def test_bill_expired_snapshot_gray():
    prices = {"smt_economic": 60,
              "_snapshot": {"verified": True, "verified_date": "2026-01-01",
                            "effective_to": "2026-06-30",
                            "snapshot_id": "old-1", "source": "旧快照"}}
    bill = billing.assess_smt(NORMAL, _findings(NORMAL), prices=prices,
                              today="2026-12-29")
    assert bill["snapshot_status"]["level"] == "unknown"
    assert bill["snapshot_status"]["expired"] is True
    assert bill["lines"][0]["price"]["kind"] == "unknown"  # 过期价不用
    assert "过期" in billing.format_bill(bill)
