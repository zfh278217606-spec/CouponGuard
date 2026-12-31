"""v1.45（dot 18:38 完整独审遗留修复）：

1. motor：结构化证据字段白名单；必须显式声明实际复位/上电时长
   reset_or_power_up_ms 且窗口覆盖；measured:false 拒绝；未知字段
   （如实际复位 100ms/仅开机后）拒绝灰灯。
2. 官方 DRC 真机裸 x/y：顶层 coordinate_unit:mm + unit:mil 两容器
   冲突不再静默写 mm，标 conflict 不换算。
3. epru2：多 PCB 文档未明确选板统一灰灯（顺序无关）；畸形点列表
   不跳过凑数；包内 UUID 无后缀 epru2 成员按内容嗅探解析。
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import eprj3_parser  # noqa: E402
import motor  # noqa: E402


def _en(ev):
    drv = {"model": "IR2104", "assembly_verified": True, "enable": {
        "pin": "SD", "polarity": "active_low",
        "mcu_reset_pin_state": "high_z", "external_pull": "pull_down",
        "proven_disable_during_reset": True, "disable_evidence": ev}}
    return [x for x in motor.check_motor({"motor_driver": drv})
            if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]


def test_motor_actual_reset_window_and_schema():
    good = {"method": "oscilloscope", "probe": "SD",
            "window_start_ms": 0, "window_end_ms": 3,
            "max_voltage_v": 0.05, "low_threshold_v": 0.8,
            "high_pulse": False, "reset_or_power_up_ms": 3.0}
    f = _en(good)
    assert f["level"] == "green", f["detail"]
    assert "声明复位/上电时长 3.0ms" in f["detail"]
    assert "非独立实测" in f["detail"]
    # 实际复位 100ms 但窗口仅 0–3ms（即使字段名不同）
    bads = [
        dict(good, reset_or_power_up_ms=100.0),
        {"method": "oscilloscope", "probe": "SD",
         "window_start_ms": 0, "window_end_ms": 3,
         "max_voltage_v": 0.05, "low_threshold_v": 0.8,
         "high_pulse": False, "actual_reset_ms": 100.0},
        {"method": "oscilloscope", "probe": "SD",
         "window_start_ms": 0, "window_end_ms": 3,
         "max_voltage_v": 0.05, "low_threshold_v": 0.8,
         "high_pulse": False},
        dict(good, window_start_ms=1.0),        # 仅开机后
        dict(good, measured=False),
        dict(good, measured=None),
        dict(good, reset_or_power_up_ms=0),
        dict(good, reset_or_power_up_ms=True),
        dict(good, power_up_only=True),
    ]
    for b in bads:
        f = _en(b)
        assert f["level"] == "unknown", (b, f["level"], f["detail"])
    # measured:true 仍按声明绿（非独立实测）
    assert _en(dict(good, measured=True))["level"] == "green"


def test_drc_bare_top_level_unit_conflict():
    def first(leaf):
        return drc_bridge.normalize_official_findings(
            {"passed": False, "details": [
                {"name": "E", "count": 1, "list": [leaf]}]})[0]
    for leaf in (
            {"errorType": "Clearance", "x": 2, "y": 3,
             "coordinate_unit": "mm", "unit": "mil"},
            {"errorType": "Clearance", "x": 2, "y": 3,
             "coordinate_unit": "mil", "unit": "mm"},
            {"errorType": "Clearance", "pos": {"x": 2, "y": 3},
             "coordinate_unit": "mm", "unit": "mil"}):
        f = first(leaf)
        assert "x_mm" not in f and "y_mm" not in f, (leaf, f)
        assert f["coordinate_raw"]["unit"] == "conflict", (leaf, f)
    ok = first({"errorType": "Clearance", "pos": {"x": 2, "y": 3},
                "coordinate_unit": "mm", "unit": "mm"})
    assert ok["x_mm"] == 2 and ok["y_mm"] == 3, ok


def _epru2_doc(paths, layer=11, fmt="epru2-log"):
    return {"kind": "pcb", "path": "p", "format": fmt,
            "_records": [{"type": "POLY", "line_no": 1,
                          "inner": {"layerId": layer, "path": p}}
                         for p in paths]}


def test_multipcb_order_malformed_and_uuid_epru2_member():
    a = _epru2_doc([["R", 0, 0, 1000, 1000, 0, 0]])
    b = _epru2_doc([["R", 0, 0, 5000, 5000, 0, 0]])
    for docs in ([a, b], [b, a]):
        w = []
        assert eprj3_parser._extract_outline(docs, w) is None
        assert any("未明确选板" in x["message"] for x in w), w
    # 畸形点列表：有非法项即拒，不跳过凑数
    w = []
    bad = _epru2_doc([[[0, 0], [1000, 0], ["x", 10], [0, 1000]]])
    assert eprj3_parser._extract_outline([bad], w) is None
    assert any("开放" in x["message"] or "待确认" in x["message"]
               for x in w)
    # 包内 UUID 无后缀成员（epru2 日志）：嗅探并解析
    head = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'
    rect = ('{"type":"POLY","ticket":2,"id":"o1"}||'
            '{"layerId":11,"path":["R",0,0,1000,1000,0,0]}|\n')
    with tempfile.TemporaryDirectory() as td:
        zp = Path(td) / "pkg.epro2"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("123e4567-e89b-12d3-a456-426614174000",
                       head + rect)
        ir = eprj3_parser.parse_project(zp)
        assert ir["stats"]["epru2_documents"] == 1, ir["stats"]
        assert ir["stats"]["documents"] == 1
        assert abs(ir["board"]["width_mm"] - 25.4) < 1e-9, ir["board"]
