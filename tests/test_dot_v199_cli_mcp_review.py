"""v1.99：assembly/mpn 离线审查接入 CLI 与 MCP（release_allowed 恒 false）。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402


def _run_cli(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), *args],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=90)


def test_cli_assembly_and_mpn_review_exit_nonzero_no_release(tmp_path):
    asm = {"approved_install": ["R1"], "bom": ["R1"], "cpl": ["R1"],
           "text_dnp": [], "schematic_dnp": [], "pcb_dnp": []}
    p = tmp_path / "asm.json"
    p.write_text(json.dumps(asm), encoding="utf-8")
    r = _run_cli("--assembly-review", str(p))
    assert r.returncode == 3
    out = json.loads(r.stdout)
    assert out["release_allowed"] is False
    assert "findings" in out and out["findings"]

    mpn = {"approved": [{"ref": "R1", "mpn": "RC0603FR-0710KL",
                         "manufacturer": "Yageo",
                         "function_class": "resistor",
                         "package": "0603"}],
           "actual": [{"ref": "R1", "mpn": "RC0603FR-0710KL",
                       "manufacturer": "Yageo",
                       "function_class": "resistor",
                       "package": "0603"}]}
    p2 = tmp_path / "mpn.json"
    p2.write_text(json.dumps(mpn), encoding="utf-8")
    r2 = _run_cli("--mpn-review", str(p2))
    assert r2.returncode == 3
    out2 = json.loads(r2.stdout)
    assert out2["release_allowed"] is False
    assert any(f["rule_id"] == "MPN-EXACT-MATCH"
               for f in out2["findings"])

    # 冲突独立红仍退出 1；不因 release_allowed=false 吞红。
    p3 = tmp_path / "bad.json"
    p3.write_text("{bad", encoding="utf-8")
    assert _run_cli("--mpn-review", str(p3)).returncode == 2


def test_mcp_review_tools_available_and_safe():
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = [t["name"] for t in resp["result"]["tools"]]
    assert "review_assembly" in names and "review_mpn" in names

    resp = mcp_server.handle_request({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "review_mpn", "arguments": {"data": {
            "approved": [{"ref": "R1", "mpn": "RC0603FR-0710KL",
                          "manufacturer": "Yageo",
                          "function_class": "resistor",
                          "package": "0603"}],
            "actual": [{"ref": "R1", "mpn": "RC0603FR-0710KL",
                        "manufacturer": "Yageo",
                        "function_class": "resistor",
                        "package": "0603"}]}}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["release_allowed"] is False
    assert any(f["rule_id"] == "MPN-EXACT-MATCH"
               for f in payload["findings"])

    bad = mcp_server.handle_request({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "review_assembly", "arguments": {"data": []}}})
    assert bad["result"].get("isError") is True
