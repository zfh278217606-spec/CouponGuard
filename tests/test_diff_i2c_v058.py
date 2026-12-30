"""v0.58 差分对补强 + I2C/晶振核覆盖（小红书 P0-6/P1-8）。

合成 BoardIR 正/反/灰例；命名推断只黄、显式类数据完整可红、
长度/过孔/平面/坐标缺失灰，CL 估算标待核对。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import advanced
import erc


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _diff_ir(**kw):
    ir = {"components": [{"designator": "U1", "device_name": "STM32F103"}],
          "nets": [
              {"name": "USB_P", "length_mm": 30.0, "via_count": 2,
               "reference_plane": "GND"},
              {"name": "USB_N", "length_mm": 30.1, "via_count": 2,
               "reference_plane": "GND"}],
          "pins": []}
    ir.update(kw)
    return ir


def test_naming_pair_complete_green():
    f = _by(erc.check_erc(_diff_ir()), "ERC-DIFF-001")
    assert f[0]["level"] == "yellow"  # 无公差阈值只报实测
    assert "偏差 0.10mm" in f[0]["detail"] and "命名配对" in f[0]["detail"]


def test_explicit_class_over_tolerance_red():
    ir = _diff_ir(net_classes=[{"name": "USB差分", "nets": ["USB_P", "USB_N"],
                                "tolerance_mm": 0.05}])
    f = _by(erc.check_erc(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "red" and "超显式类公差" in f[0]["detail"]


def test_naming_over_tolerance_only_yellow():
    ir = _diff_ir()
    ir["nets"][1]["length_mm"] = 35.0
    ir["net_classes"] = [{"name": "等长类", "nets": ["USB_P", "USB_N"],
                          "tolerance_mm": 0.5}]
    f = _by(erc.check_erc(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "yellow" and "命名推断只黄" in f[0]["detail"]


def test_diff_missing_length_via_plane_gray():
    ir = {"components": [{"designator": "U1", "device_name": "STM32"}],
          "nets": [{"name": "ETH_P"}, {"name": "ETH_N"}], "pins": []}
    f = _by(erc.check_erc(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "unknown"
    assert "长度数据缺失" in f[0]["detail"]
    assert "参考平面数据缺失" in f[0]["detail"]


def test_diff_via_asymmetry_and_plane_mismatch_yellow():
    ir = _diff_ir()
    ir["nets"][1]["via_count"] = 0
    ir["nets"][1]["reference_plane"] = "PWR"
    ir["nets"][1]["length_mm"] = 30.0
    f = _by(erc.check_erc(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "yellow"
    assert "过孔不对称" in f[0]["detail"] and "跨分割" in f[0]["detail"]


def test_diff_plus_minus_naming_and_no_pair_green():
    ir = {"components": [{"designator": "U1", "device_name": "STM32"}],
          "nets": [{"name": "A+", "length_mm": 10, "via_count": 0,
                    "reference_plane": "GND"},
                   {"name": "A-", "length_mm": 10, "via_count": 0,
                    "reference_plane": "GND"}], "pins": []}
    assert _by(erc.check_erc(ir), "ERC-DIFF-001")[0]["level"] == "green"
    ir["nets"] = [{"name": "SDA"}, {"name": "SCL"}]
    assert _by(erc.check_erc(ir), "ERC-DIFF-001")[0]["level"] == "green"
    assert _by(erc.check_erc({}), "ERC-DIFF-001")[0]["level"] == "unknown"


def _can_ir(term=True, pins_complete=True):
    comps = [{"designator": "U5", "device_name": "TJA1050 CAN"}]
    pins = [{"component": "U5", "pin": "CANH", "net": "CANH"},
            {"component": "U5", "pin": "CANL", "net": "CANL"}]
    if term:
        comps.append({"designator": "R9", "device_name": "RES 120",
                      "value": "120"})
        pins += [{"component": "R9", "pin": "1", "net": "CANH"},
                 {"component": "R9", "pin": "2", "net": "CANL"}]
    return {"components": comps, "pins": pins,
            "nets": [{"name": "CANH"}, {"name": "CANL"}],
            "pins_complete": pins_complete}


def test_can_termination_present_position_yellow():
    f = _by(erc.check_erc(_can_ir()), "ERC-DIFF-002")
    assert f[0]["level"] == "yellow" and "端部" in f[0]["detail"]


def test_can_termination_missing_yellow_not_red_and_gray_incomplete():
    f = _by(erc.check_erc(_can_ir(term=False)), "ERC-DIFF-002")
    assert f[0]["level"] == "yellow" and "不假红" in f[0]["detail"]
    f = _by(erc.check_erc(_can_ir(term=False, pins_complete=False)),
            "ERC-DIFF-002")
    assert f[0]["level"] == "unknown"
    ir = {"components": [{"designator": "U1", "device_name": "STM32"}],
          "pins": []}
    assert _by(erc.check_erc(ir), "ERC-DIFF-002")[0]["level"] == "green"


def _i2c_ir(pullup_values=("4.7k", "4.7k"), pullup_rail="3V3",
            device_rail="3V3"):
    comps = [{"designator": "U1", "device_name": "SHT40", "i2c_bus": "I2C1"}]
    pins = [{"component": "U1", "pin": "SDA", "net": "SDA"},
            {"component": "U1", "pin": "SCL", "net": "SCL"},
            {"component": "U1", "pin": "VDD", "net": device_rail}]
    for i, v in enumerate(pullup_values, 1):
        comps.append({"designator": f"R{i}", "device_name": f"RES {v}",
                      "value": v})
        pins += [{"component": f"R{i}", "pin": "1", "net": "SDA"},
                 {"component": f"R{i}", "pin": "2", "net": pullup_rail}]
    return {"components": comps, "pins": pins,
            "nets": [{"name": "SDA"}, {"name": "SCL"},
                     {"name": pullup_rail}, {"name": device_rail}]}


def test_i2c_parallel_pullup_equivalent():
    f = _by(erc.check_erc(_i2c_ir()), "ERC-I2C-002")
    sda = [x for x in f if "SDA" in x["item"]][0]
    assert sda["level"] == "green" and "并联" in sda["detail"]
    assert "2350" in sda["detail"]  # 4.7k//4.7k
    f = _by(erc.check_erc(_i2c_ir(pullup_values=("1k", "1k", "1k"))),
            "ERC-I2C-002")
    sda = [x for x in f if "SDA" in x["item"] and x["level"] == "yellow"]
    assert sda and "并联" in sda[0]["detail"]  # 等效 333Ω 超范围


def test_i2c_pullup_wrong_rail_yellow():
    f = _by(erc.check_erc(_i2c_ir(pullup_values=("4.7k",),
                                   pullup_rail="5V")), "ERC-I2C-002")
    assert any(x["level"] == "yellow" and "拉错电源轨" in x["detail"]
               for x in f)


def test_i2c_address_pin_floating_yellow_connected_green():
    ir = {"components": [{"designator": "U2", "device_name": "BMP280",
                          "i2c_bus": "I2C1"}],
          "pins": [{"component": "U2", "pin": "SDO", "net": None},
                   {"component": "U2", "pin": "SDA", "net": "SDA"}]}
    f = _by(erc.check_erc(ir), "ERC-I2C-003")
    assert f[0]["level"] == "yellow" and "地址脚" in f[0]["detail"]
    ir["pins"][0]["net"] = "GND"
    assert _by(erc.check_erc(ir), "ERC-I2C-003")[0]["level"] == "green"
    ir["pins"] = [{"component": "U2", "pin": "SDA", "net": "SDA"}]
    assert _by(erc.check_erc(ir), "ERC-I2C-003")[0]["level"] == "unknown"


def test_crystal_cap_pair_symmetric_cl_estimate():
    ir = {"crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 3,
                       "load_cap1_pf": 22, "load_cap2_pf": 22,
                       "cap_distance_mm": 1.5, "cap_grounded": True,
                       "cl_pf": 16, "stray_pf": 5, "guard_ring": True}]}
    f = _by(advanced.check_advanced(ir), "ADV-002-CAP")
    assert "对称" in f[0]["detail"] and "CL 反推估算 16.0pF" in f[0]["detail"]
    assert "待数据手册核对" in f[0]["detail"]


def test_crystal_cap_asymmetric_and_missing_gray():
    ir = {"crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 3,
                       "load_cap1_pf": 22, "load_cap2_pf": 10,
                       "guard_ring": True}]}
    f = _by(advanced.check_advanced(ir), "ADV-002-CAP")
    assert f[0]["level"] == "unknown"  # 距离/接地缺失灰优先
    assert "不对称" in f[0]["detail"] and "坐标缺失" in f[0]["detail"]
    ir = {"crystal": [{"refdes": "Y1", "distance_to_mcu_mm": 3,
                       "load_cap_pf": 12, "guard_ring": True}]}
    f = _by(advanced.check_advanced(ir), "ADV-002-CAP")
    assert f[0]["level"] == "unknown" and "对称性待确认" in f[0]["detail"]


def test_empty_ir_counts_v058():
    findings = erc.check_erc({})
    assert len(findings) == 15
    assert all(f["level"] == "unknown" for f in findings)
