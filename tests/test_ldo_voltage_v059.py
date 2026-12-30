"""v0.59 LDO 功耗 + 器件耐压（小红书 P1-7/P1-9）。

合成 BoardIR 正/反/灰例：声明值可红、网络名推断封顶黄、
Iout/额定/网络电压缺失灰，阈值未核对只黄提示。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import power


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _ldo_ir(decl=None, vin_net="5V", vout_net="3V3", extra_comps=(),
            extra_pins=(), **kw):
    ir = {"components": [{"designator": "U1", "device_name": "AMS1117-3.3"},
                         *extra_comps],
          "nets": [{"name": vin_net}, {"name": vout_net}, {"name": "GND"}],
          "pins": [{"component": "U1", "pin": "VIN", "net": vin_net},
                   {"component": "U1", "pin": "VOUT", "net": vout_net},
                   {"component": "U1", "pin": "GND", "net": "GND"},
                   *extra_pins]}
    if decl is not None:
        ir["power"] = {"ldo": decl}
    ir.update(kw)
    return ir


def test_no_ldo_green_and_empty_unknown():
    ir = {"components": [{"designator": "U1", "device_name": "ESP32-P4"}]}
    for rid in ("PWR-LDO-001", "PWR-LDO-002", "PWR-LDO-003",
                "PWR-VOLT-001", "PWR-VOLT-002"):
        assert _by(power.check_power(ir), rid)[0]["level"] == "green"
    findings = power.check_power({})
    assert len(findings) == 9  # v0.59 空 IR：4 旧 + LDO 3 + 耐压 2
    assert all(f["level"] == "unknown" for f in findings)


def test_weak_vin_vout_candidate_gray():
    ir = {"components": [{"designator": "U9", "device_name": "XYZ123"}],
          "pins": [{"component": "U9", "pin": "VIN", "net": "5V"},
                   {"component": "U9", "pin": "VOUT", "net": "3V3"}]}
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "unknown" and "未识别为 LDO" in f[0]["detail"]


def test_declared_over_power_limit_red_suggests_dcdc():
    ir = _ldo_ir(decl={"component": "U1", "vin_v": 12, "vout_v": 3.3,
                       "iout_a": 0.5, "max_power_w": 1.0})
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "red"
    assert "4.35W" in f[0]["detail"] and "DC-DC" in f[0]["advice"]


def test_name_inferred_voltage_capped_yellow():
    # 5V→3V3、0.8A：P=1.36W 超提示阈值，但电压靠网络名推断只黄
    ir = _ldo_ir(decl={"component": "U1", "iout_a": 0.8})
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "yellow"
    assert "1.36W" in f[0]["detail"] and "网络名推断" in f[0]["detail"]


def test_declared_small_power_green():
    ir = _ldo_ir(decl={"component": "U1", "vin_v": 5, "vout_v": 3.3,
                       "iout_a": 0.2})
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "green" and "0.34W" in f[0]["detail"]


def test_iout_missing_gray_and_loads_sum():
    f = _by(power.check_power(_ldo_ir()), "PWR-LDO-001")
    assert f[0]["level"] == "unknown" and "不猜" in f[0]["detail"]
    ir = _ldo_ir()
    ir["power"] = {"loads": [{"net": "3V3", "current_a": 0.3},
                             {"net": "3V3", "current_a": 0.2},
                             {"net": "5V", "current_a": 9}]}
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert "0.85W" in f[0]["detail"] and "求和" in f[0]["detail"]
    ir["power"]["loads"][0]["current_a"] = None
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "unknown"


def test_dropout_declared_red_and_headroom_hint_yellow():
    ir = _ldo_ir(decl={"component": "U1", "vin_v": 3.6, "vout_v": 3.3,
                       "iout_a": 0.1, "dropout_v": 1.0})
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "red" and "dropout" in f[0]["detail"]
    ir = _ldo_ir(decl={"component": "U1", "vin_v": 3.6, "vout_v": 3.3,
                       "iout_a": 0.1})
    f = _by(power.check_power(ir), "PWR-LDO-001")
    assert f[0]["level"] == "yellow" and "未核对" in f[0]["detail"]
    ir = _ldo_ir(decl={"component": "U1", "vin_v": 3.3, "vout_v": 5,
                       "iout_a": 0.1})
    assert _by(power.check_power(ir), "PWR-LDO-001")[0]["level"] == "red"


def test_ldo_caps_missing_yellow_present_green_no_pins_gray():
    f = _by(power.check_power(_ldo_ir()), "PWR-LDO-002")
    assert f[0]["level"] == "yellow" and "未检出电容" in f[0]["detail"]
    ir = _ldo_ir(extra_comps=[{"designator": "C1"}, {"designator": "C2"}],
                 extra_pins=[{"component": "C1", "pin": "1", "net": "5V"},
                             {"component": "C1", "pin": "2", "net": "GND"},
                             {"component": "C2", "pin": "1", "net": "3V3"},
                             {"component": "C2", "pin": "2", "net": "GND"}])
    assert _by(power.check_power(ir), "PWR-LDO-002")[0]["level"] == "green"
    ir = {"components": [{"designator": "U1", "device_name": "AMS1117"}]}
    assert _by(power.check_power(ir), "PWR-LDO-002")[0]["level"] == "unknown"
    ir = _ldo_ir(decl={"component": "U1", "input_cap": False,
                       "output_cap": True})
    f = _by(power.check_power(ir), "PWR-LDO-002")
    assert f[0]["level"] == "yellow" and "明确缺失" in f[0]["detail"]


def test_ldo_thermal_gray_without_pour_and_area_green():
    f = _by(power.check_power(_ldo_ir()), "PWR-LDO-003")
    assert f[0]["level"] == "unknown" and "POUR 未提取" in f[0]["detail"]
    ir = _ldo_ir(decl={"component": "U1", "copper_area_mm2": 400})
    f = _by(power.check_power(ir), "PWR-LDO-003")
    assert f[0]["level"] == "green" and "结温未校核" in f[0]["detail"]


def _volt_ir(comp, net="12V", net_decl=None, pins=True, **kw):
    nets = [{"name": net, **(net_decl or {})}, {"name": "GND"}]
    ir = {"components": [comp], "nets": nets, "pins": []}
    if pins:
        name = comp["designator"]
        ir["pins"] = [{"component": name, "pin": "1", "net": net},
                      {"component": name, "pin": "2", "net": "GND"}]
    ir.update(kw)
    return ir


def test_voltage_rating_red_yellow_green_declared_net():
    cap = {"designator": "C1", "voltage_rating": 6.3}
    ir = _volt_ir(cap, net_decl={"voltage_v": 12})
    f = _by(power.check_power(ir), "PWR-VOLT-001")
    assert f[0]["level"] == "red" and "超耐压" in f[0]["detail"]
    cap = {"designator": "C1", "voltage_rating": "14V"}  # <12×1.25
    f = _by(power.check_power(_volt_ir(cap, net_decl={"voltage_v": 12})),
            "PWR-VOLT-001")
    assert f[0]["level"] == "yellow" and "余量不足" in f[0]["detail"]
    cap = {"designator": "C1", "attributes": {"额定电压": "25V"}}
    f = _by(power.check_power(_volt_ir(cap, net_decl={"voltage_v": 12})),
            "PWR-VOLT-001")
    assert f[0]["level"] == "green"


def test_voltage_rating_missing_or_unknown_net_gray():
    f = _by(power.check_power(_volt_ir({"designator": "C1"})),
            "PWR-VOLT-001")
    assert f[0]["level"] == "unknown" and "属性缺失" in f[0]["detail"]
    cap = {"designator": "C1", "voltage_rating": 0}
    f = _by(power.check_power(_volt_ir(cap)), "PWR-VOLT-001")
    assert f[0]["level"] == "unknown" and "非法" in f[0]["detail"]
    cap = {"designator": "D1", "device_name": "TVS", "voltage_rating": 15}
    f = _by(power.check_power(_volt_ir(cap, net="VBUS")), "PWR-VOLT-001")
    assert f[0]["level"] == "unknown" and "无法确定" in f[0]["detail"]


def test_voltage_name_inferred_capped_yellow_and_mos_vds():
    cap = {"designator": "C1", "voltage_rating": 25}
    f = _by(power.check_power(_volt_ir(cap)), "PWR-VOLT-001")  # 网名 12V
    assert f[0]["level"] == "yellow" and "推断" in f[0]["detail"]
    mos = {"designator": "Q1", "device_name": "MOSFET", "vds_max": 30}
    ir = _volt_ir(mos, net_decl={"voltage_v": 12})
    assert _by(power.check_power(ir), "PWR-VOLT-001")[0]["level"] == "green"


def test_derating_config_override_and_invalid_gray():
    cap = {"designator": "C1", "voltage_rating": 14}
    ir = _volt_ir(cap, net_decl={"voltage_v": 12},
                  power={"voltage_derating_factor": 1.1})
    assert _by(power.check_power(ir), "PWR-VOLT-001")[0]["level"] == "green"
    ir = _volt_ir(cap, net_decl={"voltage_v": 12},
                  power={"voltage_derating_factor": 0.5})
    f = _by(power.check_power(ir), "PWR-VOLT-001")
    assert f[0]["level"] == "unknown" and "配置非法" in f[0]["detail"]


def test_flyback_loop_gray_explicit():
    ir = {"components": [{"designator": "U1", "device_name": "反激控制器"}]}
    f = _by(power.check_power(ir), "PWR-VOLT-002")
    assert f[0]["level"] == "unknown" and "查不了" in f[0]["detail"]
    ir = {"components": [{"designator": "U1", "device_name": "STM32"}],
          "power": {"flyback": True}}
    assert _by(power.check_power(ir), "PWR-VOLT-002")[0]["level"] == "unknown"
