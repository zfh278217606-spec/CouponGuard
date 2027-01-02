"""v0.29：MCP check_board 接 coupon 券种参数。

口径与 CLI --coupon（v0.28）一致：id/中文名/别名可解析，
不认识的券种报错（CLI 退出码 2 / MCP isError），按所选券
判定适用/不适用/待确认，finding 并入报告与费用清单，
cost_breakdown 与结果顶层带 coupon_type；不传不匹配。
"""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOARD = {"width_mm": 50, "height_mm": 50, "quantity": 5, "is_panel": False,
         "components": [{"designator": "R1", "package": "R0805"}]}
FULL = {"solder_mask": "green", "surface_finish": "OSP",
        "layers": 2, "board_thickness_mm": 1.6}


def _call(args):
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board", "arguments": args}})
    result = resp["result"]
    if result["isError"]:
        return True, result["content"][0]["text"]
    return False, json.loads(result["content"][0]["text"])


def _by_rule(payload, rule_id):
    return [f for f in payload["findings"] if f["rule_id"] == rule_id]


def test_mcp_coupon_schema_and_version():
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = {t["name"]: t for t in resp["result"]["tools"]}
    props = tools["check_board"]["inputSchema"]["properties"]
    assert props["coupon"]["type"] == "string"
    assert "enig" in props["coupon"]["description"]
    assert mcp_server.SERVER_INFO["version"] == "1.99.90"  # v0.64 预期更新


def test_mcp_coupon_enig_applicable_surcharge():
    board = dict(BOARD, eda_native=True, enig_area_ratio=10)
    err, payload = _call({"board": board, **FULL,
                          "surface_finish": "ENIG", "coupon": "enig"})
    assert not err
    f = _by_rule(payload, "COUPON-ENIG")
    assert f and f[0]["level"] == "green"  # v1.12 政策适用
    assert f[0]["coupon_impact"] == "none"
    assert payload["coupon_type"] == "enig"
    assert payload["cost_breakdown"]["coupon_type"] == "enig"
    assert "所选券种：enig" in payload["report"]


def test_mcp_coupon_alias_and_mismatch_red():
    # 中文别名解析；OSP 板拿沉金券不适用红灯（同 CLI）
    err, payload = _call({"board": dict(BOARD, eda_native=True),
                          **FULL, "coupon": "沉金券"})
    assert not err
    assert payload["coupon_type"] == "enig"
    f = _by_rule(payload, "COUPON-ENIG")
    assert f and f[0]["level"] == "red"
    assert f[0]["coupon_impact"] == "voucher_void"
    assert payload["has_red"] is True
    assert payload["verdict"] == "red"


def test_mcp_coupon_unknown_is_tool_error():
    for bad in ("不存在的券", "", 123, ["osp"]):
        err, text = _call({"board": dict(BOARD), **FULL,
                           "coupon": bad})
        assert err and "不认识的券种" in text, bad


def test_mcp_no_coupon_no_match():
    err, payload = _call({"board": dict(BOARD), **FULL})
    assert not err
    assert payload["coupon_type"] is None
    assert payload["cost_breakdown"]["coupon_type"] is None
    assert not [f for f in payload["findings"]
                if f["rule_id"].startswith("COUPON-")]


def test_mcp_coupon_missing_data_grey():
    # 缺 eda_native 标记：适用性待确认灰灯，不假绿
    err, payload = _call({"board": dict(BOARD), **FULL,
                          "coupon": "osp"})
    assert not err
    f = _by_rule(payload, "COUPON-OSP")
    assert f and f[0]["level"] == "unknown"
    assert payload["has_unknown"] is True


def test_mcp_coupon_general_threshold_from_board():
    err, payload = _call({"board": dict(
        BOARD, prior_month_paid_cny=10), **FULL, "coupon": "general"})
    assert not err
    assert _by_rule(payload, "COUPON-GENERAL")[0]["level"] == "red"
    err, payload = _call({"board": dict(
        BOARD, prior_month_paid_cny=20, prior_month_shipped=True),
        **FULL, "coupon": "通用券"})
    assert not err
    assert payload["coupon_type"] == "general"
    assert _by_rule(payload, "COUPON-GENERAL")[0]["level"] == "green"


def test_mcp_coupon_matches_cli():
    # 同一输入同一券种：MCP 与 CLI 的券种 finding 与
    # coupon_type 口径一致
    normal = str(ROOT / "examples" / "normal.json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = couponguard.main([normal, "--coupon", "enig", "--json"])
    out = buf.getvalue()
    cli = json.loads(out[out.rfind("\n{") + 1:])
    err, payload = _call({"path": normal, "coupon": "enig"})
    assert not err and code == 1
    cli_f = [f for f in cli["findings"]
             if f["rule_id"] == "COUPON-ENIG"][0]
    mcp_f = _by_rule(payload, "COUPON-ENIG")[0]
    assert mcp_f["level"] == cli_f["level"] == "red"
    assert mcp_f["coupon_impact"] == cli_f["coupon_impact"]
    assert payload["coupon_type"] == \
        cli["cost_breakdown"]["coupon_type"] == "enig"
