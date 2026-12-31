#!/usr/bin/env python3
"""CouponGuard MCP stdio 可复现探针（纯标准库）。

通过真实管道启动 mcp_server.py，发送 initialize / notifications/initialized /
tools/list / tools/call check_board，并校验响应字段与红灯结论。
输出单行 JSON 摘要，退出码 0 表示协议链路与样本结论均符合预期。

用法（仓库根目录）:
    python tools/mcp_stdio_probe.py
    python tools/mcp_stdio_probe.py --example examples/bga-trap.json \
        --allow-root .
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_probe(python, server, allow_root, example, timeout=60):
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18",
                    "clientInfo": {"name": "stdio-probe", "version": "1.0"},
                    "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"path": str(example)}}},
    ]
    payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reqs)
    env = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
           "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
           "PATH": __import__("os").environ.get("PATH", "")}
    proc = subprocess.run(
        [python, str(server), "--allow-root", str(allow_root)],
        input=payload, capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(ROOT), timeout=timeout, env=env)
    lines = [x for x in proc.stdout.splitlines() if x.strip()]
    if proc.returncode != 0:
        raise RuntimeError(f"server rc={proc.returncode} stderr={proc.stderr[-300:]!r}")
    if len(lines) != 3:
        raise RuntimeError(f"expected 3 response lines, got {len(lines)}: {lines!r}")
    resps = [json.loads(x) for x in lines]
    if [r.get("id") for r in resps] != [1, 2, 3]:
        raise RuntimeError(f"unexpected ids: {[r.get('id') for r in resps]}")
    for r in resps:
        if "error" in r:
            raise RuntimeError(f"JSON-RPC error: {r['error']!r}")
    init = resps[0]["result"]
    if not init.get("protocolVersion") or "tools" not in init.get("capabilities", {}):
        raise RuntimeError(f"bad initialize: {init!r}")
    tools = [t["name"] for t in resps[1]["result"].get("tools", [])]
    if not {"check_board", "explain_rule", "list_rules"} <= set(tools):
        raise RuntimeError(f"missing tools: {tools!r}")
    call = resps[2]["result"]
    if call.get("isError") is not False:
        raise RuntimeError(f"check_board returned isError: {call!r}")
    text = json.dumps(call, ensure_ascii=False)
    if "SMT-BGA-04" not in text or "🔴" not in text:
        raise RuntimeError(f"expected red BGA conclusion, got: {text[:400]!r}")
    return {
        "ok": True,
        "server_info": init.get("serverInfo"),
        "protocolVersion": init.get("protocolVersion"),
        "tools": tools,
        "isError": call.get("isError"),
        "has_red_bga": "SMT-BGA-04" in text and "🔴" in text,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--server", default=str(ROOT / "mcp_server.py"))
    ap.add_argument("--allow-root", default=str(ROOT))
    ap.add_argument("--example", default=str(ROOT / "examples" / "bga-trap.json"))
    ap.add_argument("--timeout", type=int, default=60)
    a = ap.parse_args(argv)
    try:
        out = run_probe(a.python, a.server, a.allow_root, a.example, a.timeout)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
