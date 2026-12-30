"""ERC 检查测试：合成 BoardIR 正/反/缺数据用例。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import erc


def _by_rule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _comp(desig, part, **kw):
    return {"designator": desig, "device_name": part, **kw}


def test_empty_ir_all_unknown():
    findings = erc.check_erc({})
    assert len(findings) == 12  # v0.57 +ESP32绑带/EN/CC/去耦+电源网等长类
    assert all(f["level"] == "unknown" for f in findings)


def test_i2c_fixed_conflict_same_bus_red():
    ir = {"components": [_comp("U1", "MAX17048", i2c_bus="I2C1"),
                         _comp("U2", "MAX17048", i2c_bus="I2C1")]}
    findings = _by_rule(erc.check_erc(ir), "ERC-I2C-001")
    assert findings[0]["level"] == "red"
    assert "0x36" in findings[0]["detail"]


def test_i2c_cross_bus_no_conflict():
    ir = {"components": [_comp("U1", "MAX17048", i2c_bus="I2C1"),
                         _comp("U2", "MAX17048", i2c_bus="I2C2")]}
    findings = _by_rule(erc.check_erc(ir), "ERC-I2C-001")
    assert findings[0]["level"] == "green"


def test_i2c_optional_address_unconfirmed_unknown():
    ir = {"components": [_comp("U1", "BMP280", i2c_bus="I2C1"),
                         _comp("U2", "BMP280", i2c_bus="I2C1")]}
    findings = _by_rule(erc.check_erc(ir), "ERC-I2C-001")
    assert findings[0]["level"] == "unknown"


def test_i2c_optional_confirmed_different_green():
    ir = {"components": [_comp("U1", "BMP280", i2c_bus="I2C1",
                               i2c_address=0x76),
                         _comp("U2", "BMP280", i2c_bus="I2C1",
                               i2c_address="0x77"),
                         _comp("U3", "SHT40", i2c_bus="I2C1"),
                         _comp("U4", "DS3231", i2c_bus="I2C1")]}
    findings = _by_rule(erc.check_erc(ir), "ERC-I2C-001")
    assert findings[0]["level"] == "green"


def test_i2c_bus_unknown_unknown_not_green():
    ir = {"components": [_comp("U1", "MAX17048"), _comp("U2", "MAX17048")]}
    findings = _by_rule(erc.check_erc(ir), "ERC-I2C-001")
    assert findings[0]["level"] == "unknown"


def _pullup_ir(sda_ohms="4.7k", scl_ohms="4.7k"):
    comps, nets = [], [{"name": "3V3", "voltage_v": 3.3, "pins": []},
                       {"name": "I2C_SDA", "pins": []},
                       {"name": "I2C_SCL", "pins": []}]
    for desig, ohms, net in (("R1", sda_ohms, "I2C_SDA"),
                             ("R2", scl_ohms, "I2C_SCL")):
        if ohms is not None:
            comps.append({"designator": desig, "value": ohms})
            nets[0]["pins"].append({"component": desig, "pin": "1"})
            for n in nets:
                if n["name"] == net:
                    n["pins"].append({"component": desig, "pin": "2"})
    return {"components": comps, "nets": nets}


def test_pullup_ok_green():
    findings = _by_rule(erc.check_erc(_pullup_ir()), "ERC-I2C-002")
    assert len(findings) == 2
    assert all(f["level"] == "green" for f in findings)


def test_pullup_missing_red():
    findings = _by_rule(erc.check_erc(_pullup_ir(sda_ohms=None)),
                         "ERC-I2C-002")
    levels = {f["item"]: f["level"] for f in findings}
    assert levels["I2C 上拉电阻 · I2C_SDA"] == "red"
    assert levels["I2C 上拉电阻 · I2C_SCL"] == "green"


def test_pullup_out_of_range_yellow():
    findings = _by_rule(erc.check_erc(_pullup_ir(sda_ohms="100k")),
                         "ERC-I2C-002")
    assert any(f["level"] == "yellow" for f in findings)


def test_power_short_gnd_red():
    ir = {"nets": [{"name": "GND", "aliases": ["3V3"]}]}
    findings = _by_rule(erc.check_erc(ir), "ERC-PWR-001")
    assert findings[0]["level"] == "red"


def test_power_short_multi_voltage_red():
    ir = {"nets": [{"name": "3V3", "connected_nets": ["5V"]}]}
    findings = _by_rule(erc.check_erc(ir), "ERC-PWR-001")
    assert findings[0]["level"] == "red"


def test_power_no_short_green():
    ir = {"nets": [{"name": "GND"}, {"name": "3V3", "voltage_v": 3.3},
                   {"name": "5V", "voltage_v": 5}]}
    findings = _by_rule(erc.check_erc(ir), "ERC-PWR-001")
    assert findings[0]["level"] == "green"


def test_floating_pins_levels():
    ir = {"pins": [
        {"component": "U1", "pin": "VDD", "pin_type": "power_in", "net": None},
        {"component": "U1", "pin": "GPIO1", "pin_type": "input", "net": ""},
        {"component": "U1", "pin": "NC1", "pin_type": "passive", "net": None},
        {"component": "U1", "pin": "NC2", "pin_type": "nc", "net": "NC"},
        {"component": "U1", "pin": "SDA", "pin_type": "bidirectional",
         "net": "I2C_SDA"},
    ]}
    findings = _by_rule(erc.check_erc(ir), "ERC-PIN-001")
    levels = [f["level"] for f in findings]
    assert levels.count("red") == 2
    assert levels.count("yellow") == 1


def test_floating_all_connected_green():
    ir = {"pins": [{"component": "U1", "pin": "VDD",
                    "pin_type": "power_in", "net": "3V3"}]}
    findings = _by_rule(erc.check_erc(ir), "ERC-PIN-001")
    assert findings[0]["level"] == "green"
