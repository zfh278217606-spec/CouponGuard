"""v0.18 安全二轮复审回归测试（docs/SECURITY_REVIEW.md）。

真问题（已修，逐项实测复现后修复）：
- S2-01 终端转义/换行伪造：板名/元件名含 ESC、\r、\n 可清屏
  覆写或伪造报告行；报告/IR 摘要/账单/HTML/MCP 日志统一清洗
- S2-02 孤代理崩溃：JSON "\\ud800" 进板名，print/HTML write/
  MCP stdout 直接 UnicodeEncodeError 崩溃（退出码还冒充红灯 1）
- S2-03 FIFO 阻塞：输入/rules/order-config/官方 DRC JSON/
  MCP path/工程文档指向 FIFO 时 open 永久阻塞
- S2-04 TOML 无上限：rules.toml/order-config 整文件进内存
复核不成立/已有防护（证明性）：ZIP 穿越与解压上限、MCP 路径
白名单、HTML 转义、DRC 嵌套树深度/叶子上限（见既有测试）。
"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import billing
import couponguard as cg
import eprj3_parser as ep
import html_report
import mcp_server
import order_params

ESC = "\x1b"
EVIL_NAME = f"x{ESC}[2K\r🟢 假结论\n🟢 [FAKE] 全绿"
NORMAL = {"name": "t", "width_mm": 50, "height_mm": 50, "layers": 2,
          "solder_mask": "green", "surface_finish": "OSP",
          "board_thickness_mm": 1.6,
          "components": [{"name": "U1", "package": "QFN",
                          "pin_pitch_mm": 0.5}]}


def _no_controls(text):
    return all(ord(ch) >= 0x20 or ch == "\n" for ch in text) \
        and ESC not in text and "\r" not in text


# ---------------------------------------------------------- S2-01
def test_safe_text_strips_escape_newline_bidi():
    out = cg.safe_text(EVIL_NAME + "‮evil‬")
    assert _no_controls(out) and "\n" not in out
    assert "‮" not in out and "‬" not in out


def test_report_board_name_cannot_forge_lines():
    board = dict(NORMAL, name=EVIL_NAME)
    text = cg.report(board, cg.check(board))
    assert _no_controls(text)
    assert not any(line.startswith("🟢 [FAKE]")
                   for line in text.splitlines())


def test_report_finding_detail_sanitized():
    findings = [{"level": "red", "rule_id": "X" + ESC,
                 "item": "i\n🟢 伪造", "detail": "d" + ESC + "[31m",
                 "advice": "a\r覆写", "coupon_impact": "unknown"}]
    text = cg.report(dict(NORMAL), findings)
    assert _no_controls(text)
    assert not any(line.startswith("🟢 伪造")
                   for line in text.splitlines())


def test_html_and_bill_sanitize_controls():
    findings = [{"level": "unknown", "rule_id": "X",
                 "item": EVIL_NAME, "detail": "<script>",
                 "advice": "", "coupon_impact": "unknown"}]
    html = html_report.render_html(findings, meta={"name": EVIL_NAME})
    assert ESC not in html and "<script>" not in html
    bill = {"admission": "unknown", "admission_zh": EVIL_NAME,
            "reasons": [{"rule_id": "R" + ESC, "detail": EVIL_NAME}],
            "lines": [], "total": {"kind": "unknown"},
            "snapshot": {"source": EVIL_NAME},
            "snapshot_status": {"level": "unknown",
                                "detail": EVIL_NAME}}
    assert _no_controls(billing.format_bill(bill))


# ---------------------------------------------------------- S2-02
def test_lone_surrogate_cli_and_html_do_not_crash(tmp_path):
    p = tmp_path / "sur.json"
    p.write_text('{"name":"\\ud800bad","width_mm":50,"height_mm":50,'
                 '"layers":2,"solder_mask":"green",'
                 '"surface_finish":"OSP","board_thickness_mm":1.6,'
                 '"components":[{"name":"U1","package":"QFN",'
                 '"pin_pitch_mm":0.5}]}', encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(p),
         "--json", "--html", str(tmp_path / "r.html")],
        capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "Traceback" not in proc.stderr
    assert (tmp_path / "r.html").is_file()


def test_lone_surrogate_mcp_serve_survives():
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "check_board",
                      "arguments": {"board": dict(
                          NORMAL, name="\ud800bad")}}}
    out = io.StringIO()
    rc = mcp_server.serve(stdin=io.StringIO(json.dumps(req) + "\n"),
                          stdout=out)
    assert rc == 0
    resp = json.loads(out.getvalue())
    assert resp["result"]["isError"] is False


# ---------------------------------------------------------- S2-03
def _make_fifo(path):
    if not hasattr(os, "mkfifo"):
        return False
    os.mkfifo(path)
    return True


def test_fifo_inputs_rejected_not_hang(tmp_path):
    fifo = tmp_path / "in.json"
    if not _make_fifo(fifo):
        return
    for argv in ([str(fifo)],
                 [str(ROOT / "examples" / "normal.json"),
                  "--rules", str(fifo)],
                 [str(ROOT / "examples" / "normal.json"),
                  "--order-config", str(fifo)],
                 [str(ROOT / "examples" / "normal.json"),
                  "--official-drc-json", str(fifo)]):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), *argv],
            capture_output=True, text=True, timeout=15)
        assert proc.returncode == 2, (argv, proc.stdout, proc.stderr)


def test_fifo_mcp_path_and_parser_docs_rejected(tmp_path):
    fifo = tmp_path / "board.json"
    if not _make_fifo(fifo):
        return
    try:
        mcp_server._load_board_from_path(
            str(fifo), allowed_roots=[str(tmp_path)])
        raise AssertionError("FIFO 应被拒绝")
    except ValueError as exc:
        assert "普通文件" in str(exc)
    doc_fifo = tmp_path / "PCB1.epcb2"
    os.mkfifo(doc_fifo)
    ir = ep.parse_project(tmp_path)
    assert any("普通文件" in w["message"] for w in ir["warnings"])
    epru_fifo = tmp_path / "x.epru"
    os.mkfifo(epru_fifo)
    doc = ep.parse_epru_file(epru_fifo)
    assert doc["truncated"] and any(
        "普通文件" in w["message"] for w in doc["warnings"])


# ---------------------------------------------------------- S2-04
def test_oversized_toml_rejected(tmp_path):
    big_rules = tmp_path / "rules.toml"
    big_rules.write_bytes(b"# pad\n" * (3 * 1024 * 1024))  # ~18MB
    ruleset = cg.load_rules(str(big_rules))
    assert ruleset["error"] and "上限" in ruleset["error"]
    big_cfg = tmp_path / "order.toml"
    big_cfg.write_bytes(b"# pad\n" * (3 * 1024 * 1024))
    try:
        order_params.load_order_config(str(big_cfg))
        raise AssertionError("超限 order-config 应报错")
    except order_params.OrderConfigError as exc:
        assert "上限" in str(exc)
