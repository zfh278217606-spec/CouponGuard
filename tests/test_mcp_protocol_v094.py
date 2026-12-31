"""v0.94：MCP 协议规范逐项核对修复（2025-06-18 基础协议）。

核对 JSON-RPC 2.0 + MCP 2025-06-18 后发现两处违规（v0.93 之前）：
1) 无 id 的请求方法（ping / tools/list / initialize / tools/call）
   被当成请求回了 `{"id": null, "result": ...}`——MCP 规定通知
   MUST NOT 带 id、接收方 MUST NOT 回包；
2) 请求 id 为 null / true / false / 1.5 / 数组 / 对象时照常执行
   并回显非法 id——MCP 规定请求 id MUST 是字符串或整数、MUST NOT 为 null。
现无 id 一律按通知处理不回包，非法 id 回 -32600 且响应 id 为 null。
"""
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402


def test_notifications_never_get_response():
    for method, params in (
            ("ping", None), ("tools/list", None), ("initialize", {}),
            ("tools/call", {"name": "list_rules", "arguments": {}}),
            ("unknown/method", None)):
        req = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            req["params"] = params
        assert mcp_server.handle_request(req) is None, method
    lines = [json.dumps({"jsonrpc": "2.0", "method": m}) + "\n"
             for m in ("ping", "tools/list")]
    stdout = io.StringIO()
    assert mcp_server.serve(stdin=io.StringIO("".join(lines)),
                            stdout=stdout) == 0
    assert stdout.getvalue() == ""  # 通知不回包
    # 通知与带 id 请求混发：只回带 id 的那条
    stdout = io.StringIO()
    mixed = "".join(lines) + \
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping"}) + "\n"
    mcp_server.serve(stdin=io.StringIO(mixed), stdout=stdout)
    out = stdout.getvalue().splitlines()
    assert len(out) == 1
    assert json.loads(out[0]) == {"jsonrpc": "2.0", "id": 3, "result": {}}


def test_invalid_request_ids_rejected_as_null_id_error():
    for bad in (None, True, False, 1.5, [1], {"a": 1}):
        resp = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": bad, "method": "ping"})
        assert resp["error"]["code"] == -32600, bad
        assert resp["id"] is None, bad
    for good in (0, 7, "abc"):
        resp = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": good, "method": "ping"})
        assert resp["result"] == {}, good
        assert resp["id"] == good


def test_invalid_request_bad_id_normalized_to_null():
    resp = mcp_server.handle_request({"jsonrpc": "2.0", "id": 1.5})
    assert resp["error"]["code"] == -32600
    assert resp["id"] is None
    resp = mcp_server.handle_request({"jsonrpc": "2.0", "method": 5})
    assert resp["error"]["code"] == -32600
    assert resp["id"] is None
