"""v0.57 ESP32 绑带/EN/BOOT/CC/去耦 + 电源网误入等长类。

合成 BoardIR 正/反/灰例；绑带 profile 未核对只黄/灰不假红，
网络类字段缺失灰灯待 dot 定版。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import erc


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _esp_ir(extra_comps=(), extra_pins=(), pins_complete=True):
    comps = [{"designator": "U1", "device_name": "ESP32-C3-MINI-1"},
             *extra_comps]
    pins = [
        {"component": "U1", "pin": "GPIO8", "net": "LED_DRV"},
        {"component": "U1", "pin": "GPIO9", "net": None},
        {"component": "U1", "pin": "EN", "net": "EN_NET"},
        {"component": "U1", "pin": "GPIO0", "net": "BOOT_NET"},
        {"component": "U1", "pin": "3V3", "net": "3V3"},
        {"component": "R1", "pin": "1", "net": "3V3"},
        {"component": "R1", "pin": "2", "net": "EN_NET"},
        {"component": "D2", "pin": "A", "net": "LED_DRV"},
        *extra_pins,
    ]
    comps.append({"designator": "R1", "device_name": "RES 10k",
                  "value": "10k"})
    comps.append({"designator": "D2", "device_name": "LED"})
    return {"components": comps, "pins": pins,
            "pins_complete": pins_complete}


def test_strapping_driven_and_floating_yellow_not_red():
    f = _by(erc.check_erc(_esp_ir()), "ERC-ESP32-001")
    assert f and all(x["level"] == "yellow" for x in f)
    assert any("GPIO8" in x["item"] and "外设" in x["detail"] for x in f)
    assert any("GPIO9" in x["item"] and "悬空" in x["detail"] for x in f)


def test_strapping_no_pins_unknown():
    ir = {"components": [{"designator": "U1",
                          "device_name": "ESP32-S3"}], "pins": []}
    f = _by(erc.check_erc(ir), "ERC-ESP32-001")
    assert f[0]["level"] == "unknown"


def test_no_esp32_green_and_unknown_parts_gray():
    ir = {"components": [{"designator": "U1", "device_name": "STM32F103"}],
          "pins": []}
    assert _by(erc.check_erc(ir), "ERC-ESP32-001")[0]["level"] == "green"
    ir2 = {"components": [{"designator": "U1"}], "pins": []}
    assert _by(erc.check_erc(ir2), "ERC-ESP32-001")[0]["level"] == "unknown"
    assert _by(erc.check_erc({}), "ERC-ESP32-001")[0]["level"] == "unknown"


def test_en_pullup_green_boot_connected_no_yellow():
    f = _by(erc.check_erc(_esp_ir()), "ERC-ESP32-002")
    assert any(x["level"] == "green" and "EN" in x["item"] for x in f)
    assert not any(x["level"] in ("red", "yellow") for x in f)


def test_en_floating_yellow_and_en_gnd_red():
    ir = _esp_ir()
    ir["pins"] = [dict(p, net=None) if p["pin"] == "EN" else p
                  for p in ir["pins"]]
    f = _by(erc.check_erc(ir), "ERC-ESP32-002")
    assert any(x["level"] == "yellow" and "EN" in x["item"] for x in f)
    ir["pins"] = [dict(p, net="GND") if p["pin"] == "EN" else p
                  for p in _esp_ir()["pins"]]
    f = _by(erc.check_erc(ir), "ERC-ESP32-002")
    assert any(x["level"] == "red" and "EN" in x["item"] for x in f)


def _typec_ir(cc2_resistor="5.1k", pins_complete=True):
    comps = [{"designator": "J1", "device_name": "USB TYPE-C 16P"},
             {"designator": "R2", "device_name": "RES", "value": "5.1k"}]
    pins = [{"component": "J1", "pin": "CC1", "net": "CC1_NET"},
            {"component": "J1", "pin": "CC2", "net": "CC2_NET"},
            {"component": "R2", "pin": "1", "net": "CC1_NET"},
            {"component": "R2", "pin": "2", "net": "GND"}]
    if cc2_resistor is not None:
        comps.append({"designator": "R3", "device_name": "RES",
                      "value": cc2_resistor})
        pins += [{"component": "R3", "pin": "1", "net": "CC2_NET"},
                 {"component": "R3", "pin": "2", "net": "GND"}]
    return {"components": comps, "pins": pins,
            "pins_complete": pins_complete}


def test_cc_both_5k1_green():
    f = _by(erc.check_erc(_typec_ir()), "ERC-ESP32-003")
    assert len(f) == 2 and all(x["level"] == "green" for x in f)


def test_cc_missing_pulldown_red_incomplete_unknown():
    f = _by(erc.check_erc(_typec_ir(cc2_resistor=None)), "ERC-ESP32-003")
    assert any(x["level"] == "red" and "CC2" in x["item"] for x in f)
    f = _by(erc.check_erc(_typec_ir(cc2_resistor=None,
                                    pins_complete=False)),
            "ERC-ESP32-003")
    assert any(x["level"] == "unknown" and "CC2" in x["item"] for x in f)


def test_cc_wrong_value_yellow_unknown_value_gray():
    f = _by(erc.check_erc(_typec_ir(cc2_resistor="100k")), "ERC-ESP32-003")
    assert any(x["level"] == "yellow" and "CC2" in x["item"] for x in f)
    f = _by(erc.check_erc(_typec_ir(cc2_resistor="未知")), "ERC-ESP32-003")
    assert any(x["level"] == "unknown" and "CC2" in x["item"] for x in f)


def test_decoupling_present_green_missing_yellow():
    ir = _esp_ir(extra_comps=[{"designator": "C1",
                               "device_name": "CAP 100nF"}],
                 extra_pins=[{"component": "C1", "pin": "1", "net": "3V3"},
                             {"component": "C1", "pin": "2", "net": "GND"}])
    f = _by(erc.check_erc(ir), "ERC-ESP32-004")
    assert f[0]["level"] == "green"
    f = _by(erc.check_erc(_esp_ir()), "ERC-ESP32-004")
    assert f[0]["level"] == "yellow"
    f = _by(erc.check_erc(_esp_ir(pins_complete=False)), "ERC-ESP32-004")
    assert f[0]["level"] == "unknown"


def test_netclass_field_missing_unknown():
    f = _by(erc.check_erc(_esp_ir()), "ERC-NETCLASS-001")
    assert f[0]["level"] == "unknown"
    assert "dot" in f[0]["detail"]


def test_power_net_in_length_class_red_multi_evidence():
    ir = {"components": [], "pins": [],
          "nets": [{"name": "GND", "kind": "ground"},
                   {"name": "DDR_D0"}],
          "net_classes": [{"name": "等长类1", "nets": ["GND", "DDR_D0"],
                           "tolerance_mm": 0.5}]}
    f = _by(erc.check_erc(ir), "ERC-NETCLASS-001")
    assert any(x["level"] == "red" and "GND" in x["item"] for x in f)


def test_power_name_only_yellow_not_red():
    ir = {"components": [], "pins": [],
          "net_classes": [{"name": "length_match", "nets": ["VBAT", "SIG1"]}]}
    f = _by(erc.check_erc(ir), "ERC-NETCLASS-001")
    assert any(x["level"] == "yellow" and "VBAT" in x["item"] for x in f)
    assert not any(x["level"] == "red" for x in f)


def test_length_class_clean_green_and_no_length_class_green():
    ir = {"components": [], "pins": [],
          "net_classes": [{"name": "等长", "nets": ["CLK_P", "CLK_N"]}]}
    assert _by(erc.check_erc(ir), "ERC-NETCLASS-001")[0]["level"] == "green"
    ir = {"components": [], "pins": [],
          "net_classes": [{"name": "普通类", "nets": ["GND"]}]}
    assert _by(erc.check_erc(ir), "ERC-NETCLASS-001")[0]["level"] == "green"


def test_net_class_via_net_fields():
    ir = {"components": [], "pins": [],
          "nets": [{"name": "+5V", "net_class": "公差类",
                    "length_tolerance_mm": 1.0, "voltage_v": 5.0}]}
    f = _by(erc.check_erc(ir), "ERC-NETCLASS-001")
    assert any(x["level"] == "red" for x in f)
