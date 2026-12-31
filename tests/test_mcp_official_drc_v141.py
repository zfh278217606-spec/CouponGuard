"""v1.41：MCP check_board 正式支持 official_drc_json（对象/数组或
受 --allow-root 白名单约束的 JSON 文件路径），与 CLI --official-drc-json
同口径聚合官方 DRC 结果；MCP schema 公开该字段，不再“只能真实拒绝”。
"""
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import mcp_server  # noqa: E402

LEAF = {"category": "unconnected", "message": "net A", "component": "U1"}
BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5,
         "is_panel": False, "eda_native": True,
         "components": [{"package": "0402"}]}
DRC = {"ok": True, "value": {"board": "x", "result": [],
                             "errors": [LEAF]}}


def _call(args, allowed_roots=None):
    res = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board", "arguments": args}},
        allowed_roots=allowed_roots)
    return res["result"]


def _payload(result):
    assert result["isError"] is False, result
    txt = result["content"][0]["text"]
    return json.loads(txt[txt.find("{"):])


def test_mcp_official_drc_object_matches_cli():
    pl = _payload(_call({"board": BOARD, "official_drc_json": DRC}))
    off = [(f["level"], f["rule_id"]) for f in pl["findings"]
           if f["rule_id"].startswith("OFFICIAL-")]
    assert off == [("red", "OFFICIAL-UNCONNECTED"),
                   ("unknown", "OFFICIAL-DRC-CONFLICT")], off
    assert pl["has_red"] is True and pl["has_unknown"] is True
    assert pl["verdict"] == "red"
    # 与 CLI --official-drc-json 同口径：官方 findings 完全一致
    with tempfile.TemporaryDirectory() as td:
        bp = Path(td) / "b.json"
        dp = Path(td) / "drc.json"
        bp.write_text(json.dumps(BOARD, ensure_ascii=False), encoding="utf-8")
        dp.write_text(json.dumps(DRC), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(bp),
             "--official-drc-json", str(dp), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert proc.returncode == 1, proc.returncode
        i = proc.stdout.find('{\n  "findings"')
        cli = json.loads(proc.stdout[i:])
        cli_off = [f for f in cli["findings"]
                   if f["rule_id"].startswith("OFFICIAL-")]
        mcp_off = [f for f in pl["findings"]
                   if f["rule_id"].startswith("OFFICIAL-")]
        assert mcp_off == cli_off


def test_mcp_official_drc_path_allow_root_and_errors():
    with tempfile.TemporaryDirectory() as td:
        dp = Path(td) / "drc.json"
        dp.write_text(json.dumps(DRC), encoding="utf-8")
        pl = _payload(_call({"board": BOARD, "official_drc_json": str(dp)},
                            allowed_roots=[td]))
        assert any(f["rule_id"] == "OFFICIAL-UNCONNECTED"
                   and f["level"] == "red" for f in pl["findings"])
        # 白名单外拒绝
        other = str(Path(td) / "other")
        r = _call({"board": BOARD, "official_drc_json": str(dp)},
                  allowed_roots=[other])
        assert r["isError"] is True
        assert "不在允许范围内" in r["content"][0]["text"]
        # 畸形 JSON / 非标准常量 / 类型错误均 isError
        bad = Path(td) / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        for val in (str(bad), True, 123, "", "   ", []):
            if val == []:
                # 空数组是合法官方结果形态（空结果）；用字符串路径测
                continue
            r = _call({"board": BOARD, "official_drc_json": val},
                      allowed_roots=[td])
            assert r["isError"] is True, val
        nanp = Path(td) / "nan.json"
        nanp.write_text('{"ok": true, "value": NaN}', encoding="utf-8")
        r = _call({"board": BOARD, "official_drc_json": str(nanp)},
                  allowed_roots=[td])
        assert r["isError"] is True
        assert "非标准 JSON 常量" in r["content"][0]["text"]
        # 空数组对象合法：不因官方空结果崩，正常返回 payload
        pl2 = _payload(_call({"board": BOARD, "official_drc_json": []}))
        assert pl2["findings"]


def test_mcp_schema_lists_official_drc_json():
    tools = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tool = [t for t in tools["result"]["tools"]
            if t["name"] == "check_board"][0]
    prop = tool["inputSchema"]["properties"]["official_drc_json"]
    assert set(prop["type"]) == {"object", "array", "string"}
    assert "allow-root" in prop["description"]
    assert "--official-drc-json" in prop["description"]


# v1.45.2：源文件和发行包读取同一份离线 DRC，MCP 另测内联对象。
def _cli_results(tmp_path, raw):
    bp, dp = tmp_path / "board.json", tmp_path / "drc.json"
    bp.write_text(json.dumps(BOARD), encoding="utf-8")
    dp.write_text(raw, encoding="utf-8")
    for entry in ("couponguard.py", "dist/couponguard.pyz"):
        yield subprocess.run(
            [sys.executable, str(ROOT / entry), str(bp),
             "--official-drc-json", str(dp), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=30)


def _official(payload):
    return [f for f in payload["findings"]
            if f["rule_id"].startswith("OFFICIAL-")]


def _compare_finite(raw, tmp_path, code):
    expected = drc_bridge.check_official_drc(raw=raw)
    for proc in _cli_results(tmp_path, json.dumps(raw)):
        assert proc.returncode == code, (proc.args, proc.stderr)
        start = proc.stdout.index('{\n  "findings"')
        assert _official(json.loads(proc.stdout[start:])) == expected
    for arg in (raw, str(tmp_path / "drc.json")):
        result = _call({"board": BOARD, "official_drc_json": arg}, [tmp_path])
        assert _official(_payload(result)) == expected
    return expected


def test_drc_fractional_coordinates_keep_red_and_mm(tmp_path):
    leaf = dict(LEAF, x=12.345, y=6.789, unit="mm")
    findings = _compare_finite({"passed": False, "details": [leaf]},
                               tmp_path, 1)
    assert len(findings) == 1
    f = findings[0]
    assert (f["rule_id"], f["level"]) == ("OFFICIAL-UNCONNECTED", "red")
    assert (f["x_mm"], f["y_mm"]) == (12.345, 6.789)


def test_drc_finite_aux_preserves_pass(tmp_path):
    raw = {"passed": True, "details": [], "aux": 0.25,
           "extra": [1.25e-8, -0.0, 1e308, "1e999", None, True, 10 ** 400]}
    findings = _compare_finite(raw, tmp_path, 0)
    assert [(f["rule_id"], f["level"]) for f in findings] == [
        ("OFFICIAL-DRC", "green")]


def test_drc_exponent_overflow_rejected_even_in_unused_fields(tmp_path):
    for raw in ('{"passed":true,"details":[],"aux":1e999}',
                '{"passed":true,"details":[],"aux":[{"nested":-1e999}]}',
                '[{"category":"unconnected","pos":{"x":1e999,"y":0}}]'):
        for proc in _cli_results(tmp_path, raw):
            assert proc.returncode == 2, (proc.args, proc.stderr)
            assert "非有限数值" in proc.stderr and '"findings"' not in proc.stdout
        for arg in (json.loads(raw), str(tmp_path / "drc.json")):
            result = _call({"board": BOARD, "official_drc_json": arg}, [tmp_path])
            assert result["isError"] is True
            assert "非有限数值" in result["content"][0]["text"]


def test_drc_stdio_overflow_is_tool_error_then_next_request_succeeds():
    # 发送原始指数，避免 json.dumps 把 inf 重写成非法字面量 Infinity。
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "check_board", "arguments": {
               "board": BOARD, "official_drc_json": {
                   "passed": True, "details": [], "aux": [0.25]}}}}
    first = json.dumps(req).replace("[0.25]", "[1e999]")
    req["id"] = 2
    out = io.StringIO()
    mcp_server.serve(stdin=io.StringIO(first + "\n" + json.dumps(req) + "\n"),
                     stdout=out)
    bad, good = map(json.loads, out.getvalue().splitlines())
    assert bad["id"] == 1 and bad["result"]["isError"] is True
    assert "非有限数值" in bad["result"]["content"][0]["text"]
    assert good["id"] == 2
    assert _official(_payload(good["result"]))[0]["level"] == "green"


def test_drc_direct_invalid_values_never_pass():
    for value, reason in ((float("nan"), "非有限数值"),
                          (float("inf"), "非有限数值"),
                          (-float("inf"), "非有限数值"),
                          ({1: "x"}, "对象键必须是字符串"),
                          ((1, 2), "不支持的值类型")):
        raw = {"passed": True, "details": [], "aux": [value]}
        finding, = drc_bridge.check_official_drc(raw=raw)
        assert finding["level"] == "unknown" and reason in finding["detail"]
        result = _call({"board": BOARD, "official_drc_json": raw})
        assert result["isError"] is True and reason in result["content"][0]["text"]
