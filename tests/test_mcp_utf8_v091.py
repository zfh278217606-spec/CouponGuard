"""v0.91：MCP 服务端 Windows 非 UTF-8 控制台输出崩溃修复。

真实客户端联调（Antigravity CLI）发现：默认 cp936 控制台下
check_board 响应含 emoji（🔴）时 stdout.write 抛
UnicodeEncodeError，服务端崩溃、客户端等 3 分钟超时；
中文入参也会按 cp936 解码错位。修复：emit 直接写 UTF-8
字节（stdout.buffer），main 启动时把 stdio 统一切到 UTF-8。
"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402

SAMPLE = "examples/bga-trap.json"


def test_emit_utf8_bytes_on_gbk_text_stream():
    # 模拟 Windows 默认 cp936 文本流：修复前 emoji 写不出去直接
    # 抛 UnicodeEncodeError；修复后字节流是合法 UTF-8 且含 emoji
    raw = io.BytesIO()
    stdout = io.TextIOWrapper(raw, encoding="gbk", write_through=True)
    lines = (json.dumps({"jsonrpc": "2.0", "id": 1,
                         "method": "initialize", "params": {}}) + "\n" +
             json.dumps({"jsonrpc": "2.0", "id": 2,
                         "method": "tools/call",
                         "params": {"name": "check_board",
                                    "arguments": {"path": SAMPLE}}}) + "\n")
    mcp_server.serve(stdin=io.StringIO(lines), stdout=stdout,
                     allowed_roots=[str(ROOT)])
    data = raw.getvalue().decode("utf-8")
    out = [ln for ln in data.splitlines() if ln.strip()]
    assert len(out) == 2
    resp = json.loads(out[1])
    assert resp["id"] == 2
    text = resp["result"]["content"][0]["text"]
    assert resp["result"]["isError"] is False
    assert "🔴" in text
    assert json.loads(text)["verdict"] == "red"


def test_subprocess_gbk_stdio_no_crash_and_chinese_input():
    # 子进程强制 PYTHONIOENCODING=gbk、去掉 PYTHONUTF8：
    # 输出含 emoji 不崩、退出码 0；中文券种入参按 UTF-8 正确解析
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "gbk"
    env.pop("PYTHONUTF8", None)
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"path": SAMPLE}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {
                        "board": {"width_mm": 50, "height_mm": 50,
                                  "components": [
                                      {"designator": "R1",
                                       "package": "R0805"}]},
                        "solder_mask": "green",
                        "surface_finish": "OSP",
                        "layers": 2, "coupon": "沉金券"}}},
    ]
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n"
                   for r in reqs).encode("utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server.py"),
         "--allow-root", str(ROOT)],
        input=data, capture_output=True, timeout=60, env=env,
        cwd=str(ROOT))
    assert proc.returncode == 0, proc.stderr.decode(
        "utf-8", "replace")[-600:]
    out = [ln for ln in proc.stdout.decode("utf-8").splitlines()
           if ln.strip()]
    assert len(out) == 3
    r2 = json.loads(out[1])
    assert r2["id"] == 2
    rep = json.loads(r2["result"]["content"][0]["text"])
    assert rep["verdict"] == "red"
    r3 = json.loads(out[2])
    rep3 = json.loads(r3["result"]["content"][0]["text"])
    assert rep3["coupon_type"] == "enig"
