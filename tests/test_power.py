"""电源静态校核测试：IPC 公式边界、压降、缺数据灰灯。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import power


def _by_rule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_ipc_width_2a_outer_1oz_range():
    width = power.required_width_mm(2.0, temp_rise_c=10, layer="outer",
                                    copper_oz=1.0)
    assert width is not None
    assert 0.6 < width < 1.0  # 量级断言：约 0.78mm


def test_ipc_width_inner_wider_than_outer():
    outer = power.required_width_mm(2.0, 10, "outer", 1.0)
    inner = power.required_width_mm(2.0, 10, "inner", 1.0)
    assert inner > outer * 1.5


def test_ipc_width_invalid_inputs_none():
    assert power.required_width_mm(0) is None
    assert power.required_width_mm(-2) is None
    assert power.required_width_mm("2A") is None
    assert power.required_width_mm(2, temp_rise_c=0) is None
    assert power.required_width_mm(2, layer="top") is None


def test_trace_width_red_yellow_green():
    def level(width):
        ir = {"power": {"traces": [{"name": "VBUS", "current_a": 2,
                                    "width_mm": width, "length_mm": 20,
                                    "voltage_v": 5}]}}
        return _by_rule(power.check_power(ir), "PWR-WIDTH-001")[0]["level"]
    assert level(0.3) == "red"      # 需求约 0.78mm
    assert level(0.85) == "yellow"  # 裕量不足 20%
    assert level(1.5) == "green"


def test_voltage_drop_levels():
    def level(length, width, voltage=3.3, current=2):
        ir = {"power": {"traces": [{"name": "3V3", "current_a": current,
                                    "width_mm": width,
                                    "length_mm": length,
                                    "voltage_v": voltage}]}}
        return _by_rule(power.check_power(ir), "PWR-DROP-001")[0]["level"]
    assert level(10, 2.0) == "green"
    assert level(100, 0.5) == "red"     # 压降约 192mV，占 3.3V 约 5.8%
    assert level(80, 0.5) == "yellow"   # 约 4.7%


def test_drop_invalid_inputs_unknown():
    ir = {"power": {"traces": [{"name": "3V3", "current_a": 0,
                                "width_mm": -1, "length_mm": 10,
                                "voltage_v": 3.3}]}}
    findings = power.check_power(ir)
    assert _by_rule(findings, "PWR-WIDTH-001")[0]["level"] == "unknown"
    assert _by_rule(findings, "PWR-DROP-001")[0]["level"] == "unknown"


def test_empty_ir_all_unknown():
    findings = power.check_power({})
    assert len(findings) == 9  # v0.59 +LDO 3 +耐压 2
    assert all(f["level"] == "unknown" for f in findings)


def test_decoupling_levels():
    def level(dec):
        ir = {"power": {"decoupling": dec}}
        return _by_rule(power.check_power(ir),
                        "PWR-DECOUPLE-001")[0]["level"]
    assert level([{"component": "C1", "distance_mm": 2}]) == "green"
    assert level([{"component": "C1", "distance_mm": 8}]) == "yellow"
    assert level([{"component": "C1"}]) == "unknown"
    assert level([]) == "red"
    assert level({"present": False}) == "red"


def test_bq25640_absent_green_and_unknown():
    ir = {"components": [{"designator": "U1", "device_name": "ESP32-P4"}]}
    assert _by_rule(power.check_power(ir),
                    "PWR-BQ25640-001")[0]["level"] == "green"
    assert _by_rule(power.check_power({}),
                    "PWR-BQ25640-001")[0]["level"] == "unknown"


def test_bq25640_missing_inductor_red_unknown_rest():
    ir = {"components": [{"designator": "U5", "device_name": "BQ25640"}],
          "power": {"bq25640": {"inductor": False}}}
    findings = _by_rule(power.check_power(ir), "PWR-BQ25640-001")
    assert any(f["level"] == "red" for f in findings)
    assert any(f["level"] == "unknown" for f in findings)


def test_bq25640_complete_green():
    ir = {"components": [{"designator": "U5", "device_name": "BQ25640"}],
          "power": {"bq25640": {"vbus": True, "pmid": True, "sw": True,
                                 "bat": True, "inductor": True,
                                 "capacitors": True, "ts": True}}}
    findings = _by_rule(power.check_power(ir), "PWR-BQ25640-001")
    assert findings[0]["level"] == "green"
