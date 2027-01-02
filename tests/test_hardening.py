"""v0.9 硬化测试：Gemini 对抗审查 24 条推演逐项对照真实代码。

真问题（已修）：空元件/未检元件假绿、空报告绿、规则错类型
假绿、meta 崩溃、深嵌套 RecursionError、4k7 截断、0x144 截断、
DFM 非法条目被吞、负阈值恒绿、账单 NaN/负价、去重洗白、
符号链接穿越、MCP 任意路径/超长行、坏行不进 findings。
推演不成立（证明性测试）：HTML XSS（全转义）、Zip Slip
（无解压代码）、mil→mm 换算、阈值恰等于的边界判定。
"""
import io
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import billing
import couponguard as cg
import dfm
import drc_bridge
import eprj3_parser as ep
import erc
import html_report
import mcp_server
import power
import trace

NORMAL = {"name": "t", "width_mm": 50, "height_mm": 50, "layers": 2,
          "solder_mask": "green", "surface_finish": "OSP",
          "via_in_pad": False,
          "components": [{"name": "U1", "package": "QFN",
                          "pin_pitch_mm": 0.5}]}


def levels(findings):
    return [(f["level"], f["rule_id"]) for f in findings]


# ---------------------------------------------------------- 聚合假绿
def test_empty_components_not_green():
    out = cg.check(dict(NORMAL, components=[]))
    assert ("unknown", "IR-COMP-UNKNOWN") in levels(out)
    out = cg.check({k: v for k, v in NORMAL.items() if k != "components"})
    assert ("unknown", "IR-COMP-UNKNOWN") in levels(out)
    out = cg.check(dict(NORMAL, components="U1"))
    assert any(f["level"] == "unknown" for f in out)


def test_unchecked_and_bad_components_grey():
    out = cg.check(dict(NORMAL, components=[{"name": "U1"}, 42]))
    assert levels(out).count(("unknown", "IR-COMP-UNKNOWN")) == 2


def test_empty_report_not_green():
    assert "待确认" in cg.report(NORMAL, [])
    assert "可放心下单" not in cg.report(NORMAL, [])
    assert "可放心下单" not in html_report.render_html([])
    bad = [{"level": "purple", "rule_id": "X", "item": "i", "detail": "d"}]
    assert "可放心下单" not in html_report.render_html(bad)
    assert "可放心下单" not in cg.report(NORMAL, bad)


def test_board_not_dict_grey_not_crash():
    assert cg.check("x")[0]["level"] == "unknown"
    assert cg.check(None)[0]["level"] == "unknown"
    assert cg.check(NORMAL, rules={"rules": {}})[0]["level"] == "unknown"
    assert cg.check(NORMAL, rules={"rules": [], "error": None})[0][
        "level"] == "unknown"


def test_invalid_layers_color_finish_grey():
    for patch in ({"layers": 2.9}, {"layers": -1}, {"layers": 99},
                  {"layers": "x"}, {"solder_mask": "purple2"},
                  {"surface_finish": "XYZ"}, {"solder_mask": 123}):
        out = cg.check(dict(NORMAL, **patch))
        assert any(f["level"] == "unknown" for f in out), patch
    # 哑光黑 4 层不得绕过阻焊颜色规则（v0.96 官网：单/四/六层仅绿油）
    out = cg.check(dict(NORMAL, solder_mask="matte black", layers=4))
    assert ("red", "PCB-BLK-2L") in levels(out)
    # v1.51（dot 00:43）：字符串尺寸类型非法，规则/券评估一致灰灯；
    # 数值尺寸仍正常绿。
    out = cg.check(dict(NORMAL, layers=2, width_mm=50))
    assert all(f["level"] == "green" for f in out)
    out_str = cg.check(dict(NORMAL, layers=2, width_mm="50"))
    assert any(f["level"] == "unknown" and f["rule_id"] == "BRD-SIZE-ERR"
               for f in out_str), out_str


def test_invalid_pitch_grey_not_green_or_red():
    for val in (float("nan"), float("inf"), -0.4, 0, 15.7, "abc"):
        out = cg.check(dict(NORMAL, components=[
            {"name": "U1", "bga_pitch_mm": val}]))
        assert ("unknown", "SMT-BGA-04") in levels(out), val


def test_threshold_equality_boundaries():
    # 恰等于：板框 100 绿、BGA 0.4 红、引脚 0.4 不红（既有设计证明）
    out = cg.check(dict(NORMAL, width_mm=100, height_mm=100))
    assert ("green", "BRD-SIZE-100") in levels(out)
    out = cg.check(dict(NORMAL, components=[
        {"name": "U1", "bga_pitch_mm": 0.4}]))
    assert ("red", "SMT-BGA-04") in levels(out)
    out = cg.check(dict(NORMAL, components=[
        {"name": "U1", "package": "QFN", "pin_pitch_mm": 0.4}]))
    assert ("red", "SMT-PIN-04") not in levels(out)


def test_cli_exit_codes(tmp_path):
    grey = tmp_path / "grey.json"
    grey.write_text(json.dumps(dict(NORMAL, components=[])),
                    encoding="utf-8")
    proc = subprocess.run([sys.executable, str(ROOT / "couponguard.py"),
                           str(grey)], capture_output=True, text=True)
    assert proc.returncode == 3  # 无红有灰
    missing = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(tmp_path / "nope.json")], capture_output=True, text=True)
    assert missing.returncode == 2 and "Traceback" not in missing.stderr
    bad = tmp_path / "bad.json"
    bad.write_text('{"width_mm": NaN}', encoding="utf-8")
    proc = subprocess.run([sys.executable, str(ROOT / "couponguard.py"),
                           str(bad)], capture_output=True, text=True)
    assert proc.returncode == 2


# ---------------------------------------------------------- 规则文件
def _rules_text(tmp_path, mutate):
    text = (ROOT / "rules.toml").read_text(encoding="utf-8")
    path = tmp_path / "rules.toml"
    path.write_text(mutate(text), encoding="utf-8")
    return path


def test_rules_wrong_types_rejected(tmp_path):
    cases = [
        lambda t: t.replace("threshold = 2,", 'threshold = "2",'),
        lambda t: t.replace("threshold = 0.4,", 'threshold = "abc",', 1),
        lambda t: t.replace("threshold = 100.0", "threshold = -5"),
        lambda t: t.replace("priority = 100", 'priority = "high"', 1),
        lambda t: t.replace('severity = "red"', 'severity = "purple"', 1),
        lambda t: t.replace('rule_id = "BRD-SIZE-100"', "rule_id = 123"),
        lambda t: t.replace('effective_to = ""',
                            'effective_to = "2020-01-01"', 1),
        lambda t: t.replace('effective_from = "2026-12-29"',
                            'effective_from = "not-a-date"', 1),
        lambda t: t.replace("[meta]", 'meta = "x"\n[meta2]'),
    ]
    for mutate in cases:
        rs = cg.load_rules(_rules_text(tmp_path, mutate))
        assert rs["error"], mutate
        assert cg.check(NORMAL, rules=rs)[0]["level"] == "unknown"


def test_rules_duplicate_conflict_grey_not_green(tmp_path):
    # 同 rule_id 同优先级内容不同：未决冲突灰灯（设计如此，非假绿）
    text = (ROOT / "rules.toml").read_text(encoding="utf-8")
    dup = text.split("[[rules]]")[1]
    path = tmp_path / "rules.toml"
    path.write_text(text + "\n[[rules]]" + dup.replace(
        "threshold = 100.0", "threshold = 10.0"), encoding="utf-8")
    rs = cg.load_rules(path)
    assert not rs["error"] and "BRD-SIZE-100" in rs["conflicts"]
    out = cg.check(NORMAL, rules=rs)
    assert ("unknown", "BRD-SIZE-100") in levels(out)


# ---------------------------------------------------------- 解析器
def test_parser_deep_nesting_bad_line_not_crash():
    deep = "[" * 20000 + "]" * 20000
    rec, warn = ep.parse_record_line(
        '{"type":"X","id":1}||{"a":' + deep + "}|")
    assert rec is None and warn
    rec, warn = ep.parse_record_line(
        '{"type":"X","id":1}||{"pitch":NaN}|')
    assert rec is None and warn  # NaN 字面量拒绝


def test_parser_symlink_escape_skipped(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    outside = tmp_path / "outside.epcb2"
    outside.write_text('{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n',
                       encoding="utf-8")
    (proj / "link.epcb2").symlink_to(outside)
    ir = ep.parse_project(proj)
    assert ir["stats"]["documents"] == 0
    assert ep.parse_warning_finding(ir)["level"] == "unknown"


def test_parser_bad_lines_become_grey_finding(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "PCB1.epcb2").write_text(
        '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'
        "这不是记录行\n", encoding="utf-8")
    ir = ep.parse_project(proj)
    assert ir["stats"]["bad_lines"] == 1
    finding = ep.parse_warning_finding(ir)
    assert finding and finding["level"] == "unknown"
    assert any(u["field"] == "parse_completeness" for u in ir["unknowns"])


def test_parser_long_line_and_bad_encoding(tmp_path):
    doc = tmp_path / "PCB1.epcb2"
    doc.write_bytes(b'{"type":"X","id":1}||{"a":"' + b"x" * 100 + b'"}|\n'
                    b"\xff\xfe bad bytes\n")
    parsed = ep.parse_document(doc)
    assert parsed["bad_lines"] >= 1
    assert any("UTF-8" in w["message"] for w in parsed["warnings"])


def test_mil_to_mm_conversion():
    # 3937mil ≈ 99.9998mm 板框应判绿侧；4000mil=101.6mm 超限
    outline_pts = [[0, 0], [4000, 0], [4000, 2000], [0, 2000]]
    doc = {"kind": "pcb", "path": "p.epcb2", "_records": [
        {"type": "POLY", "line_no": 1,
         "inner": {"polyType": "BOARD_OUTLINE", "layerId": 11,
                   "path": outline_pts}}]}
    outline = ep._extract_outline([doc], [])
    assert outline["width_mm"] == round(4000 * 0.0254, 3) == 101.6
    assert outline["height_mm"] == 50.8


def test_no_zip_extraction_code():
    # v0.11 起 .epro 工程包用 zipfile 只读成员（不落盘）；
    # v0.21 起 couponguard.py 用 zipfile 只读 zipapp 内嵌
    # rules.toml 单一条目（带大小上限，不落盘）。
    # Zip Slip 防线：全仓无 extract/extractall 解压落盘 API，
    # tarfile 仍禁用，zipfile 只允许出现在这两处只读场景
    # （穿越/上限行为见 tests/test_dot_evidence.py）。
    for py in ROOT.glob("*.py"):
        src = py.read_text(encoding="utf-8")
        assert "tarfile" not in src, py.name
        assert ".extract(" not in src and "extractall" not in src, py.name
        if py.name not in ("eprj3_parser.py", "couponguard.py"):
            assert "zipfile" not in src, py.name


# ---------------------------------------------------------- ERC/电源
def test_erc_parse_fixes():
    assert erc._parse_ohms("4k7") == 4700
    assert erc._parse_ohms("4.7k") == 4700
    assert erc._parse_ohms("-4700") is None
    assert erc._parse_ohms(float("nan")) is None
    assert erc._parse_addr("0x144") is None
    assert erc._parse_addr("0x44") == 0x44
    assert erc._parse_addr(0x100) is None


def test_erc_unknown_device_with_address_checked():
    ir = {"components": [
        {"designator": "U1", "device_name": "MPU6050",
         "i2c_address": "0x68", "i2c_bus": "I2C1"},
        {"designator": "U2", "device_name": "DS3231", "i2c_bus": "I2C1"}]}
    out = erc.check_i2c_address(ir)
    assert any(f["level"] == "red" for f in out)
    ir2 = {"components": [{"designator": "U1", "device_name": "MPU6050",
                           "i2c_address": "garbage"}]}
    assert erc.check_i2c_address(ir2)[0]["level"] == "unknown"


def test_erc_alias_string_not_iterated_as_chars():
    ir = {"nets": [{"name": "3V3", "aliases": "GND"}]}
    # aliases 非列表忽略，不误报也不崩溃；单网无短路证据绿
    out = erc.check_power_short(ir)
    assert out[0]["level"] == "green"
    ir2 = {"nets": [{"name": "3V3", "aliases": ["GND"]}]}
    assert erc.check_power_short(ir2)[0]["level"] == "red"


def test_power_invalid_optional_fields_grey():
    ir = {"power": {"traces": [{"current_a": 2, "width_mm": 2,
                                "temp_rise_c": "abc"}]}}
    assert power.check_trace_width(ir)[0]["level"] == "unknown"
    ir = {"power": {"traces": [{"current_a": 2, "width_mm": 2,
                                "copper_oz": -1}]}}
    assert power.check_trace_width(ir)[0]["level"] == "unknown"
    # 去耦距离 0 是合法最优，不灰
    ir = {"power": {"decoupling": [{"component": "C1",
                                    "distance_mm": 0}]}}
    assert power.check_decoupling(ir)[0]["level"] == "green"
    # BQ 标注非布尔灰灯
    ir = {"components": [{"designator": "U1", "device_name": "BQ25640"}],
          "power": {"bq25640": {"vbus": "yes"}}}
    assert any(f["level"] == "unknown" for f in power.check_bq25640(ir))


# ---------------------------------------------------------- DFM/trace
def test_dfm_bad_entries_not_swallowed():
    out = dfm.check_dfm({"holes": [123], "pads": [],
                         "mask_openings": [], "fiducials": []})
    assert ("unknown", "DFM-VIP-01") in levels(out)
    out = dfm.check_dfm({"holes": [], "pads": [None],
                         "mask_openings": [], "fiducials": []})
    assert ("unknown", "DFM-AR-01") in levels(out)


def test_dfm_negative_threshold_strict_grey():
    ir = {"width_mm": 100, "height_mm": 100,
          "holes": [{"x_mm": 1, "y_mm": 1, "hole_diameter_mm": 0.3}],
          "pads": [], "mask_openings": [], "fiducials": []}
    out = dfm.check_dfm(ir, thresholds={
        "DFM-VIP-01": {"threshold_mm": -5, "verified": True}})
    assert out[0]["level"] == "unknown"
    out = dfm.check_dfm(ir, thresholds={
        "DFM-VIP-01": {"threshold_mm": float("nan"), "verified": True}})
    assert out[0]["level"] == "unknown"


def test_dfm_eccentricity_invalid_grey():
    ir = {"holes": [], "mask_openings": [], "fiducials": [],
          "pads": [{"pad_diameter_mm": 0.6, "hole_diameter_mm": 0.3,
                    "eccentricity_mm": "abc"}]}
    out = dfm.check_dfm(ir)
    assert ("unknown", "DFM-AR-01") in levels(out)


def test_trace_segment_count_mismatch_grey():
    ir = {"traces": [{"net": "N", "points": [[0, 0], [1, 0], [2, 0],
                                             [3, 0]],
                      "segments": [{"width_mm": 0.2},
                                   {"width_mm": 0.2}]}],
          "pads": [{"x_mm": 0, "y_mm": 0}, {"x_mm": 3, "y_mm": 0}]}
    out = trace.check_traces(ir)
    assert ("unknown", "DFM-TRC-003") in levels(out)


def test_trace_degenerate_and_nan_grey():
    ir = {"traces": [{"net": "N", "points": [[0, 0], [0, 0], [1, 0]],
                      "segments": [{"width_mm": 0.2},
                                   {"width_mm": 0.2}]}],
          "pads": [{"x_mm": 0, "y_mm": 0}, {"x_mm": 1, "y_mm": 0}]}
    assert any(f["level"] == "unknown" for f in trace.check_traces(ir))
    ir2 = {"traces": [{"net": "N",
                       "points": [[0, 0], [float("nan"), 0]]}]}
    assert any(f["level"] == "unknown" for f in trace.check_traces(ir2))


# ---------------------------------------------------------- 账单
def test_billing_invalid_prices_unknown():
    for val in (-5, float("nan"), float("inf"), {"kind": "money",
                                                  "amount": -1},
                [float("nan"), 5], "100"):
        assert isinstance(billing._as_price(val), billing.UnknownPrice), val
    assert billing._as_price(0).amount == 0  # 0 是合法价格（免费）


def test_billing_snapshot_strict_verified():
    board = {"components": [{"name": "U1", "package": "QFN"}]}
    bill = billing.assess_smt(board, prices={
        "_snapshot": {"verified": "false"}})
    assert bill["snapshot_status"]["level"] == "unknown"
    bill = billing.assess_smt(board, prices={
        "_snapshot": {"verified": True, "effective_from": "2999-01-01"}})
    assert bill["snapshot_status"]["level"] == "unknown"


def test_billing_nan_pitch_not_economic():
    for val in (float("nan"), -0.4, "invalid", 15.7):
        bill = billing.assess_smt(
            {"components": [{"name": "U1", "bga_pitch_mm": val}]})
        assert bill["admission"] == "unknown", val
    bill = billing.assess_smt({"components": [42]})
    assert bill["admission"] == "unknown"
    # 与正式 checker 使用同一个数值解析器；有效数字字符串不应
    # 掩盖已知经济型服务红线，非法字符串仍灰。
    assert billing.assess_smt({"components": [{"bga_pitch_mm": "0.4"}]})["admission"] == "standard"


def test_billing_grey_smt_finding_not_swallowed():
    findings = [{"level": "unknown", "rule_id": "SMT-BGA-04",
                 "detail": "球距待确认"}]
    bill = billing.assess_smt(NORMAL, findings)
    assert bill["admission"] == "unknown"


# ---------------------------------------------------------- HTML XSS
def test_html_xss_escaped_everywhere():
    payload = '"><script>alert(1)</script>'
    findings = [{"level": "red", "rule_id": payload, "item": payload,
                 "detail": payload, "advice": payload},
                {"level": "unknown", "rule_id": payload, "item": payload,
                 "detail": payload, "advice": payload}]
    bill = {"admission_zh": payload,
            "lines": [{"item": payload, "rule_id": payload,
                       "detail": payload,
                       "price": {"kind": "unknown", "reason": payload}}],
            "total": {"kind": "unknown", "reason": payload},
            "snapshot_status": {"detail": payload}}
    out = html_report.render_html(findings, bill=bill,
                                  meta={"name": payload,
                                        "rules_version": payload})
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
    assert payload not in out


def test_html_invalid_price_not_rendered():
    out = html_report.render_html(
        [{"level": "green", "rule_id": "X", "item": "i", "detail": "d"}],
        bill={"lines": [{"item": "a", "rule_id": "R", "detail": "",
                         "price": {"kind": "money",
                                   "amount": float("nan")}}],
              "total": {"kind": "money", "amount": -5}})
    assert "nan" not in out.lower() and "-5" not in out


# ---------------------------------------------------------- DRC 桥
def test_dedupe_severity_not_whitewashed():
    own_red = {"level": "red", "rule_id": "DFM-TRC-001",
               "category": "acute-angle", "layer": "top",
               "x_mm": 1, "y_mm": 2}
    off_yellow = {"level": "yellow", "rule_id": "OFFICIAL-ACUTE-ANGLE",
                  "category": "acute-angle", "layer": "top",
                  "x_mm": 1, "y_mm": 2, "source": "official"}
    out = drc_bridge.dedupe_findings([own_red, off_yellow])
    assert len(out) == 1 and out[0]["level"] == "red"
    own_grey = dict(own_red, level="unknown")
    out = drc_bridge.dedupe_findings([own_grey, off_yellow])
    assert out[0]["level"] == "unknown"
    # 同级官方优先（既有设计）
    off_red = dict(off_yellow, level="red")
    out = drc_bridge.dedupe_findings([own_red, off_red])
    assert out[0]["source"] == "official"


def test_drc_malicious_strings_normalized_and_escaped():
    raw = [{"category": '"><script>alert(1)</script>',
            "severity": "error", "message": "<img src=x onerror=1>",
            "net": "A" * 5000}]
    findings = drc_bridge.normalize_official_findings(raw)
    assert findings[0]["level"] == "red"
    assert len(findings[0]["detail"]) < 2000
    out = html_report.render_html(findings)
    assert "<script>" not in out and "<img" not in out
    # 形态无法识别灰灯、空结果绿灯（既有设计证明）
    assert drc_bridge.normalize_official_findings(
        {"weird": 1})[0]["level"] == "unknown"
    assert drc_bridge.normalize_official_findings(
        [])[0]["level"] == "green"
    assert drc_bridge.normalize_official_findings(
        [42])[0]["level"] == "unknown"


# ---------------------------------------------------------- MCP
def _rpc(method, params, **kw):
    return mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        **kw)


def test_mcp_path_traversal_rejected(tmp_path):
    secret = tmp_path / "board.json"
    secret.write_text(json.dumps(NORMAL), encoding="utf-8")
    # 白名单外（tmp 不在 cwd/仓库目录内）拒绝
    resp = _rpc("tools/call", {"name": "check_board",
                               "arguments": {"path": str(secret)}})
    assert resp["result"]["isError"]
    assert "允许范围" in resp["result"]["content"][0]["text"]
    resp = _rpc("tools/call", {"name": "check_board",
                               "arguments": {"path": "/etc/hostname"}})
    assert resp["result"]["isError"]
    # 显式白名单后可读；符号链接指向白名单外仍拒绝
    resp = _rpc("tools/call", {"name": "check_board",
                               "arguments": {"path": str(secret)}},
                allowed_roots=[tmp_path])
    assert not resp["result"]["isError"]
    link = tmp_path / "link.json"
    link.symlink_to("/etc/hostname")
    resp = _rpc("tools/call", {"name": "check_board",
                               "arguments": {"path": str(link)}},
                allowed_roots=[tmp_path])
    assert resp["result"]["isError"]


def test_mcp_grey_state_not_lost():
    resp = _rpc("tools/call", {"name": "check_board", "arguments": {
        "board": dict(NORMAL, components=[])}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["has_red"] is False
    assert payload["has_unknown"] is True
    assert payload["verdict"] == "unknown"


def test_mcp_oversize_and_deep_request_lines():
    stdin = io.StringIO("x" * (mcp_server.MAX_REQUEST_CHARS + 100)
                        + "\n" + json.dumps(
                            {"jsonrpc": "2.0", "id": 9, "method": "ping"})
                        + "\n")
    stdout = io.StringIO()
    mcp_server.serve(stdin=stdin, stdout=stdout)
    lines = [json.loads(x) for x in stdout.getvalue().splitlines()]
    assert lines[0]["error"]["code"] == -32600
    assert lines[1]["id"] == 9  # 超长行后协议流恢复
    deep = "[" * 20000 + "]" * 20000 + "\n"
    stdout = io.StringIO()
    mcp_server.serve(stdin=io.StringIO(deep), stdout=stdout)
    assert json.loads(stdout.getvalue())["error"]["code"] == -32700


def test_mcp_checks_validated_upfront():
    resp = _rpc("tools/call", {"name": "check_board", "arguments": {
        "board": NORMAL, "checks": ["erc", "bogus"]}})
    assert resp["result"]["isError"]
    resp = _rpc("tools/call", {"name": "check_board", "arguments": {
        "board": NORMAL, "checks": ["dfm", "trace"]}})
    assert not resp["result"]["isError"]
