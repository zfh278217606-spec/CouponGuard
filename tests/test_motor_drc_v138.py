"""v1.38（dot 18:01 P1/安全假绿）：MOTOR proven 证据改为结构化声明，
不再由文本关键词+数字判绿；DRC 同一坐标对象/顶层多单位别名全量聚合，
unit:mm + units:mil 等显式冲突灰不写 mm。

六例 dot 反证全部转灰且不声称实测：
  示波器0-3ms SD=5.0V / 示波器 0-3ms SD>2.5V /
  示波器0-3ms VCC=12V，SD未测 / SD预计<0.1V，尚未实测 /
  实测 SD=0.05V（仅复位后） / multimeter motor 12V。
结构化必须明确 method、probe=SD、窗口覆盖 0–3ms、max_voltage_v、
low_threshold_v≤0.8V 且 max≤阈值、high_pulse=false 布尔。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import mcp_server  # noqa: E402
import motor  # noqa: E402

GOOD_EV = {"method": "oscilloscope", "probe": "SD",
           "window_start_ms": 0, "window_end_ms": 3,
           "max_voltage_v": 0.05, "low_threshold_v": 0.8,
           "high_pulse": False, "reset_or_power_up_ms": 3.0}


def _drv(**en):
    e = {"pin": "SD", "polarity": "active_low",
         "mcu_reset_pin_state": "high_z", "external_pull": "none"}
    e.update(en)
    return {"model": "IR2104", "assembly_verified": True, "enable": e}


def _en(ev, pull="pull_down"):
    f = [x for x in motor.check_motor({"motor_driver": _drv(
        proven_disable_during_reset=True, disable_evidence=ev,
        external_pull=pull)}) if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
    return f


def test_motor_six_text_false_greens_and_structured_schema():
    # dot 18:01 六例文本反证（含明确高/未测/其它测点/仅复位后）全部灰
    for txt in ("示波器0-3ms SD=5.0V", "示波器 0-3ms SD>2.5V",
                "示波器0-3ms VCC=12V，SD未测", "SD预计<0.1V，尚未实测",
                "实测 SD=0.05V（仅复位后）", "multimeter motor 12V",
                "示波器 0-3ms SD<0.1V", "declared", "unknown", "未测",
                10, True, None, []):
        f = _en(txt)
        assert f["level"] == "unknown", (txt, f["level"], f["detail"])
        assert "结构化" in f["detail"] or "disable_evidence" in f["detail"]
        assert "实测禁能" not in f["detail"] or "不声称" in f["detail"]
    # 结构合法正控
    f = _en(GOOD_EV)
    assert f["level"] == "green"
    assert "结构化证据" in f["detail"]
    assert "0.0–3.0ms" in f["detail"] and "high_pulse=false" in f["detail"]
    assert "非完整硬件安全认证" in f["detail"]
    # 逐字段反例：测点/窗口/阈值/最大电压/高脉冲/缺失/类型
    bads = [
        dict(GOOD_EV, probe="VCC"), dict(GOOD_EV, probe="motor"),
        dict(GOOD_EV, probe=None),
        dict(GOOD_EV, window_start_ms=1),
        dict(GOOD_EV, window_end_ms=2),
        dict(GOOD_EV, window_start_ms=3, window_end_ms=0),
        dict(GOOD_EV, window_start_ms=None),
        dict(GOOD_EV, max_voltage_v=5.0),
        dict(GOOD_EV, max_voltage_v=0.81),
        dict(GOOD_EV, max_voltage_v=-0.1),
        dict(GOOD_EV, low_threshold_v=1.0),
        dict(GOOD_EV, low_threshold_v=0),
        dict(GOOD_EV, high_pulse=True),
        dict(GOOD_EV, high_pulse="false"),
        {k: v for k, v in GOOD_EV.items() if k != "high_pulse"},
        {k: v for k, v in GOOD_EV.items() if k != "method"},
        {k: v for k, v in GOOD_EV.items() if k != "window_start_ms"},
    ]
    for ev in bads:
        f = _en(ev)
        assert f["level"] == "unknown", (ev, f["level"], f["detail"])
    # 明确高电平反证在 detail 中说明，不判绿
    f = _en(dict(GOOD_EV, max_voltage_v=5.0))
    assert "高电平" in f["detail"] or "超过低阈值" in f["detail"]
    f = _en(dict(GOOD_EV, high_pulse=True))
    assert "高脉冲" in f["detail"]
    # 静态 low+none 仍绿，但 detail 不冒称实测
    f = [x for x in motor.check_motor({"motor_driver": _drv(
        mcu_reset_pin_state="low", external_pull="none")})
        if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
    assert f["level"] == "green" and "实测" not in f["detail"]


def test_motor_structured_evidence_cli_mcp_agree():
    bad = {"motor_driver": _drv(
        proven_disable_during_reset=True,
        disable_evidence="示波器0-3ms SD=5.0V", external_pull="pull_down")}
    good = {"motor_driver": _drv(
        proven_disable_during_reset=True, disable_evidence=GOOD_EV,
        external_pull="pull_down")}
    for board, expect in ((bad, "unknown"), (good, "green")):
        res = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "check_board",
                       "arguments": {"board": board, "checks": ["motor"]}}})
        txt = res["result"]["content"][0]["text"]
        payload = json.loads(txt[txt.find("{"):])
        f = [x for x in payload["findings"]
             if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
        assert f["level"] == expect, (expect, f)
        with tempfile.TemporaryDirectory() as td:
            bp = Path(td) / "b.json"
            bp.write_text(json.dumps(board, ensure_ascii=False),
                          encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(bp),
                 "--checks", "motor", "--json"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=120)
            assert proc.returncode == 3, proc.stdout[-200:]
            i = proc.stdout.find('{\n  "findings"')
            p2 = json.loads(proc.stdout[i:])
            f2 = [x for x in p2["findings"]
                  if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
            assert f2["level"] == expect, (expect, f2)


def _enable_finding(findings):
    [f] = [row for row in findings if row["rule_id"] == "MOTOR-EN-DEFAULT"]
    return f


def _check_enable(**fields):
    return _enable_finding(motor.check_motor({"motor_driver": _drv(**fields)}))


def test_motor_evidence_has_one_authoritative_location():
    # v1.45.3：同级的复位/测量信息不能被内层看似完备的声明掩盖。
    proof = dict(proven_disable_during_reset=True,
                 disable_evidence=dict(GOOD_EV, measured=True))
    for key, value in (("actual_reset_ms", 100), ("power_up_only", True),
                       ("reset_or_power_up_ms", 100), ("measured", False),
                       ("window_start_ms", 1), ("max_voltage_v", 5),
                       ("high_pulse", True)):
        for fields in (proof, {}):
            f = _check_enable(**fields, **{key: value})
            assert f["level"] == "unknown" and key in f["detail"], f
    f = _check_enable(**proof)
    assert f["level"] == "green" and "非独立实测" in f["detail"]


def test_motor_counterevidence_blocks_static_green_with_any_proof_flag():
    for state in ("low", "high_z"):
        for pull in ("none", "pull_down"):
            for flag in ({}, {"proven_disable_during_reset": False},
                         {"proven_disable_during_reset": True}):
                for ev, reason in ((dict(GOOD_EV, max_voltage_v=5), "最大电压"),
                                   (dict(GOOD_EV, high_pulse=True), "高脉冲")):
                    f = _check_enable(mcu_reset_pin_state=state, external_pull=pull,
                                      disable_evidence=ev, **flag)
                    assert f["level"] == "unknown" and reason in f["detail"], f
                    assert "硬件禁能成立" not in f["detail"]


def test_motor_unpaired_declarations_and_static_controls():
    for flag in ({}, {"proven_disable_during_reset": False}):
        for ev in (GOOD_EV, None, {}, "SD=5V", dict(GOOD_EV, measured=False),
                   dict(GOOD_EV, max_voltage_v=10 ** 400)):
            f = _check_enable(disable_evidence=ev, **flag)
            assert f["level"] == "unknown" and "disable_evidence" in f["detail"]
        for state in ("low", "high_z"):
            assert _check_enable(mcu_reset_pin_state=state, **flag)["level"] == "green"
        # 明确的高电平或外部上拉风险仍要显示。
        for fields in ({"mcu_reset_pin_state": "high"}, {"external_pull": "pull_up"}):
            f = _check_enable(disable_evidence=dict(GOOD_EV, high_pulse=True),
                              **fields, **flag)
            assert f["level"] == "yellow" and "未证明硬件禁能" in f["detail"]
    assert _check_enable(proven_disable_during_reset=None)["level"] == "unknown"


def test_motor_conflicts_agree_in_cli_zipapp_and_mcp(tmp_path):
    bp = tmp_path / "motor.json"
    for fields in (dict(proven_disable_during_reset=True, measured=False,
                        disable_evidence=GOOD_EV),
                   dict(proven_disable_during_reset=False,
                        disable_evidence=dict(GOOD_EV, max_voltage_v=5)),
                   dict(mcu_reset_pin_state="low",
                        disable_evidence=dict(GOOD_EV, high_pulse=True))):
        board = {"motor_driver": _drv(**fields)}
        expected = _check_enable(**fields)
        assert expected["level"] == "unknown"
        bp.write_text(json.dumps(board), encoding="utf-8")
        for entry in ("couponguard.py", "dist/couponguard.pyz"):
            proc = subprocess.run(
                [sys.executable, str(ROOT / entry), str(bp), "--checks", "motor", "--json"],
                capture_output=True, text=True, encoding="utf-8", timeout=30)
            assert proc.returncode == 3, (entry, proc.stderr)
            start = proc.stdout.index('{\n  "findings"')
            assert _enable_finding(json.loads(proc.stdout[start:])["findings"]) == expected
        result = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "check_board",
                       "arguments": {"board": board, "checks": ["motor"]}}})["result"]
        assert not result["isError"]
        text = result["content"][0]["text"]
        assert _enable_finding(json.loads(text[text.index("{"):])["findings"]) == expected


def test_drc_same_object_and_entry_unit_alias_conflict():
    def first(leaf):
        return drc_bridge.normalize_official_findings(
            {"passed": False, "details": [
                {"name": "E", "count": 1, "list": [leaf]}]})[0]
    cases = [
        {"errorType": "Clearance",
         "pos": {"x": 2, "y": 3, "unit": "mm", "units": "mil"}},
        {"errorType": "Clearance",
         "pos": {"x": 2, "y": 3, "coord_unit": "mm",
                 "coordinate_unit": "mil"}},
        {"errorType": "Clearance", "pos": {"x": 2, "y": 3},
         "coord_unit": "mm", "coordinate_unit": "mil"},
        {"errorType": "Clearance", "pos": {"x": 2, "y": 3},
         "unit": "mm", "units": "mil"},
        {"errorType": "Clearance", "pos": {"x": 2, "y": 3},
         "unit": "mm", "pos_unit": "mil"},
    ]
    for leaf in cases:
        f = first(leaf)
        assert "x_mm" not in f and "y_mm" not in f, (leaf, f)
        assert f["coordinate_raw"]["unit"] == "conflict", (leaf, f)
        assert "单位声明冲突" in f["detail"], f["detail"]
    # 同对象同单位多别名不冲突，正常 mm
    f = first({"errorType": "Clearance",
               "pos": {"x": 2, "y": 3, "unit": "mm", "units": "mm"}})
    assert (f["x_mm"], f["y_mm"]) == (2, 3)
    # 跨容器单位仍不借
    f = first({"errorType": "Clearance", "pos": {"x": 2, "y": 3},
               "position": {"unit": "mm"}})
    assert "x_mm" not in f and f["coordinate_raw"]["unit"] == "unknown"
