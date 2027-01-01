"""v1.67：tools/mcp_stdio_probe.py 真管道 MCP 探针（可复现证据）。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "mcp_stdio_probe.py"


def test_stdio_probe_success_and_failure():
    pr = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(ROOT),
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=90)
    assert pr.returncode == 0, (pr.returncode, pr.stdout, pr.stderr)
    data = json.loads(pr.stdout.strip().splitlines()[-1])
    assert data["ok"] is True and data["protocolVersion"] == "2025-06-18"
    assert data["server_info"]["name"] == "couponguard"
    assert data["server_info"]["version"] == "1.99.47"
    assert data["tools"] == ["check_board", "review_assembly", "review_mpn", "explain_rule", "list_rules"]
    assert data["isError"] is False and data["has_red_bga"] is True
    bad = subprocess.run(
        [sys.executable, str(SCRIPT), "--example", "does-not-exist.json"],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=90)
    assert bad.returncode != 0
    b = json.loads(bad.stdout.strip().splitlines()[-1])
    assert b["ok"] is False and b.get("error")
