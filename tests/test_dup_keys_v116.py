"""v1.16：JSON 同名重复键拒绝（dot 15:33：prior_month_shipped
false→true 被后值吞导致假绿；与前日期重复键同类，P2）。

默认 json 解析同名键后值静默覆盖前值：同一 JSON 文本里
"prior_month_shipped": false 后跟 true 会被当 true 判绿。
v1.16：CLI 输入 JSON、MCP path 读取、MCP stdio 请求行统一加
object_pairs_hook 拒绝重复键（递归所有对象）：
  - CLI exit 2，stderr 点名重复键；
  - MCP stdio 返回 -32700 Parse error 并点名重复键；
  - MCP path 工具报错 isError 点名重复键；
  - 唯一键行为不变。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": False, "prior_month_paid_cny": 25,
        "components": [{"package": "0402"}]}


def _raw(extra_tail):
    return json.dumps(BASE)[:-1] + ", " + extra_tail + "}"


def _cli(raw):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "board.json"
        p.write_text(raw, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "general"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_cli_rejects_duplicate_prior_month_shipped():
    # 唯一键 true → 通用券绿（对照）
    ok = _cli(_raw('"prior_month_shipped": true'))
    assert ok.returncode == 0, ok.stdout[-300:]
    assert "COUPON-GENERAL" in ok.stdout
    # 同名键 false 后跟 true：旧版取后值判绿；现拒绝 exit 2
    bad = _cli(_raw('"prior_month_shipped": false, '
                    '"prior_month_shipped": true'))
    assert bad.returncode == 2, (bad.returncode, bad.stdout[-300:])
    err = bad.stderr
    assert "重复键" in err and "prior_month_shipped" in err


def test_cli_rejects_nested_duplicate_and_unique_nested_ok():
    # 嵌套对象重复键（components 内 package 两次）同样拒绝
    raw = json.dumps(dict(BASE, eda_native=True,
                          prior_month_shipped=None))[:-1] + \
        '}'
    raw = raw.replace('"package": "0402"',
                      '"package": "0402", "package": "BGA"')
    bad = _cli(raw)
    assert bad.returncode == 2
    assert "重复键" in bad.stderr and "package" in bad.stderr
    # 顶层重复键即使不在券字段也拒绝
    bad2 = _cli(_raw('"quantity": 5, "quantity": 6'))
    assert bad2.returncode == 2 and "quantity" in bad2.stderr


def test_mcp_stdio_rejects_duplicate_key_in_request():
    req = ('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":'
           '{"name":"check_board","arguments":{"coupon":"general",'
           '"board":' + _raw('"prior_month_shipped": false, '
                             '"prior_month_shipped": true') + '}}}')
    proc = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server.py")],
        input=req + "\n", capture_output=True, text=True,
        encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr[-300:]
    out = [l for l in proc.stdout.splitlines() if l.strip()]
    assert len(out) == 1
    resp = json.loads(out[0])
    assert resp.get("error", {}).get("code") == -32700
    assert "重复键" in resp["error"]["message"]
    assert "prior_month_shipped" in resp["error"]["message"]


def test_mcp_path_and_unique_keys():
    with tempfile.TemporaryDirectory() as td:
        okp = Path(td) / "ok.json"
        okp.write_text(_raw('"prior_month_shipped": true'),
                       encoding="utf-8")
        resp = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"path": str(okp),
                                      "coupon": "general"}}},
            allowed_roots=[str(Path(td))])
        assert "result" in resp and resp["result"]["isError"] is False
        assert "COUPON-GENERAL" in resp["result"]["content"][0]["text"]
        badp = Path(td) / "bad.json"
        badp.write_text(_raw('"prior_month_shipped": false, '
                             '"prior_month_shipped": true'),
                        encoding="utf-8")
        resp2 = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"path": str(badp),
                                      "coupon": "general"}}},
            allowed_roots=[str(Path(td))])
        assert resp2["result"]["isError"] is True
        txt = resp2["result"]["content"][0]["text"]
        assert "重复键" in txt and "prior_month_shipped" in txt
    # 直接调用 hook：重复键 ValueError；唯一键原样
    assert couponguard._reject_duplicate_json_keys(
        [("a", 1), ("b", 2)]) == {"a": 1, "b": 2}
    try:
        couponguard._reject_duplicate_json_keys([("a", 1), ("a", 2)])
    except ValueError as exc:
        assert "a" in str(exc)
    else:
        raise AssertionError("duplicate keys not rejected")
