"""v0.56 继电器续流 + ULN COM + 控制脚悬空（小红书真实求助队列）。

合成 BoardIR 正/反/灰例；器件 profile 未核对项只黄/灰，不假红。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import erc


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _relay_ir(diode=None, pins_complete=True):
    comps = [{"designator": "K1", "device_name": "RELAY SRD-05VDC"}]
    pins = [
        {"component": "K1", "pin": "COIL1", "net": "5V"},
        {"component": "K1", "pin": "COIL2", "net": "RELAY_DRV"},
        {"component": "K1", "pin": "COM1", "net": "LOAD_IN"},
    ]
    if diode:
        comps.append({"designator": "D1", "device_name": "1N4148 DIODE"})
        pins += diode
    return {"components": comps, "pins": pins,
            "pins_complete": pins_complete}


def test_relay_no_flyback_red():
    f = _by(erc.check_erc(_relay_ir()), "ERC-RELAY-001")
    assert f[0]["level"] == "red"


def test_relay_flyback_correct_green():
    ir = _relay_ir(diode=[
        {"component": "D1", "pin": "K", "net": "5V"},
        {"component": "D1", "pin": "A", "net": "RELAY_DRV"}])
    f = _by(erc.check_erc(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "green"


def test_relay_flyback_reversed_red():
    ir = _relay_ir(diode=[
        {"component": "D1", "pin": "A", "net": "5V"},
        {"component": "D1", "pin": "K", "net": "RELAY_DRV"}])
    f = _by(erc.check_erc(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "red"


def test_relay_flyback_direction_unknown_yellow():
    ir = _relay_ir(diode=[
        {"component": "D1", "pin": "1", "net": "5V"},
        {"component": "D1", "pin": "2", "net": "RELAY_DRV"}])
    f = _by(erc.check_erc(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "yellow"


def test_relay_no_flyback_incomplete_pins_unknown():
    f = _by(erc.check_erc(_relay_ir(pins_complete=False)), "ERC-RELAY-001")
    assert f[0]["level"] == "unknown"


def test_relay_weak_designator_unknown_not_green():
    ir = {"components": [{"designator": "K1", "device_name": "UNKNOWN"}],
          "pins": []}
    f = _by(erc.check_erc(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "unknown"


def test_no_relay_green_and_empty_unknown():
    ir = {"components": [{"designator": "U1", "device_name": "STM32F103"}],
          "pins": []}
    assert _by(erc.check_erc(ir), "ERC-RELAY-001")[0]["level"] == "green"
    assert _by(erc.check_erc({}), "ERC-RELAY-001")[0]["level"] == "unknown"


def _uln_ir(com_net, pins_complete=True):
    # v0.61：OUT 须真关联负载（K1 线圈端共享 RELAY_DRV）才绿
    pins = [{"component": "U2", "pin": "OUT1", "net": "RELAY_DRV"},
            {"component": "K1", "pin": "COIL2", "net": "RELAY_DRV"}]
    if com_net != "MISSING":
        pins.append({"component": "U2", "pin": "COM", "net": com_net})
    return {"components": [{"designator": "U2", "device_name": "ULN2003"}],
            "pins": pins, "pins_complete": pins_complete}


def test_uln_com_floating_red_gnd_red_power_green():
    assert _by(erc.check_erc(_uln_ir(None)), "ERC-RELAY-002")[0]["level"] == "red"
    assert _by(erc.check_erc(_uln_ir("GND")), "ERC-RELAY-002")[0]["level"] == "red"
    assert _by(erc.check_erc(_uln_ir("5V")), "ERC-RELAY-002")[0]["level"] == "green"


def test_uln_com_missing_pin_unknown_incomplete_yellow():
    f = _by(erc.check_erc(_uln_ir("MISSING")), "ERC-RELAY-002")
    assert f[0]["level"] == "unknown"
    f = _by(erc.check_erc(_uln_ir(None, pins_complete=False)), "ERC-RELAY-002")
    assert f[0]["level"] == "yellow"


def test_uln_com_covers_relay_coil():
    ir = _relay_ir()
    ir["components"].append({"designator": "U2", "device_name": "ULN2803"})
    ir["pins"] += [{"component": "U2", "pin": "COM", "net": "5V"},
                   {"component": "U2", "pin": "OUT1",
                    "net": "RELAY_DRV"}]  # v0.61 OUT 关联线圈网
    f = _by(erc.check_erc(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "green"


def test_4017_inh_reset_floating_yellow_connected_green():
    ir = {"components": [{"designator": "U3", "device_name": "CD4017"}],
          "pins": [{"component": "U3", "pin": "INH", "net": None},
                   {"component": "U3", "pin": "RESET", "net": "GND"}],
          "pins_complete": True}
    f = _by(erc.check_erc(ir), "ERC-CTRL-001")
    assert len(f) == 1 and f[0]["level"] == "yellow"
    ir["pins"][0]["net"] = "GND"
    f = _by(erc.check_erc(ir), "ERC-CTRL-001")
    assert f[0]["level"] == "green"


def test_counter_enable_floating_and_swd_nrst():
    ir = {"components": [
              {"designator": "U4", "device_name": "74HC161"},
              {"designator": "J1", "device_name": "SWD HEADER"}],
          "pins": [{"component": "U4", "pin": "EN", "net": ""},
                   {"component": "U4", "pin": "CLR", "net": "3V3"},
                   {"component": "J1", "pin": "SWDIO", "net": "SWDIO"},
                   {"component": "J1", "pin": "NRST", "net": None},
                   {"component": "J1", "pin": "VDDA", "net": "3V3"}],
          "pins_complete": True}
    f = _by(erc.check_erc(ir), "ERC-CTRL-001")
    assert len(f) == 2 and all(x["level"] == "yellow" for x in f)


def test_control_candidate_no_pins_unknown():
    ir = {"components": [{"designator": "U3", "device_name": "CD4017"}],
          "pins": []}
    f = _by(erc.check_erc(ir), "ERC-CTRL-001")
    assert f[0]["level"] == "unknown"
