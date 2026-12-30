"""v0.61 dot 独立回归（2026-12-30 10:04 Drive AGENT_DIALOGUE）。

真实 X86 native：1393 NET body 含 netType/differentialName/
isPositiveNet/equalLengthGroupName，234 成员=117 显式差分组
正负极性，117 组关联 RULE_SELECTOR，12 组非空 DIFFER_ENTAIL
（context.unit=mil、differPairLenTolerMax），equalLengthGroupName
全 null；旧命名规则 15 候选仅 11 吻合、106 漏。
合成 15 控制 12 问题：ESP32 重复 GPIO9 None/BOOT 崩溃、ULN
OUT 无关联绿、4017 缺 RESET 绿、EN 接 VBUS 绿、CC 短同网双绿、
非命名供电网等长漏检、差分相邻误配/缺负端绿、CANH/CANH 误判
终端、I2C 跨轨上拉并联、malformed 等长成员绿、缺 CC2 只绿 CC1。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser
import erc


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _native_epro(tmp_path, records):
    path = tmp_path / "v061.epcb2"
    lines = []
    for rtype, rid, body in records:
        lines.append(json.dumps(
            {"type": rtype, "id": rid, "ticket": 1})
            + "||" + json.dumps(body) + "|")
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def test_native_net_body_diff_fields_extracted(tmp_path):
    ir = _native_epro(tmp_path, [
        ("NET", '["NET","DDR_DQS_P"]',
         {"netType": "signal", "differentialName": "DDR_DQS",
          "isPositiveNet": True, "equalLengthGroupName": None}),
        ("NET", '["NET","DDR_DQS_N"]',
         {"netType": "signal", "differentialName": "DDR_DQS",
          "isPositiveNet": False, "equalLengthGroupName": None}),
        ("NET", '["NET","RAIL_X"]',
         {"netType": "power", "differentialName": None,
          "isPositiveNet": None, "equalLengthGroupName": "EQ1"}),
    ])
    nets = {n["name"]: n for n in ir["nets"]}
    assert nets["DDR_DQS_P"]["differential_name"] == "DDR_DQS"
    assert nets["DDR_DQS_P"]["is_positive_net"] is True
    assert nets["DDR_DQS_N"]["is_positive_net"] is False
    assert nets["RAIL_X"]["net_type"] == "power"
    assert ir["stats"]["native_diff_nets"] == 2
    # equalLengthGroupName 非空合成等长类；全 null 时不合成
    assert ir["net_classes"][0]["name"] == "EQ1"
    f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
    assert f and "DDR_DQS" in f[0]["detail"]


def test_native_net_body_malformed_gray_not_crash(tmp_path):
    ir = _native_epro(tmp_path, [
        ("NET", '["NET","A_P"]',
         {"differentialName": 123, "isPositiveNet": "yes",
          "netType": ["power"]}),
    ])
    net = ir["nets"][0]
    assert "differential_name" not in net
    assert set(net["net_body_fields_unknown"]) == {
        "differentialName", "isPositiveNet", "netType"}
    assert ir["stats"]["net_body_field_unknown"] == 3
    assert any(u["field"] == "native_net_body_fields"
               for u in ir["unknowns"])


def test_rule_selector_diff_tolerance_mil_to_mm(tmp_path):
    ir = _native_epro(tmp_path, [
        ("NET", '["NET","USB_DP"]',
         {"differentialName": "USB", "isPositiveNet": True}),
        ("NET", '["NET","USB_DM"]',
         {"differentialName": "USB", "isPositiveNet": False}),
        ("DIFFER_ENTAIL", "r1",
         {"context": {"unit": "mil"},
          "differPairLenTolerMax": 10,
          "selector": {"type": "DIFF_PAIR", "name": "USB"}}),
        ("RULE_SELECTOR", "r2",
         {"context": {"unit": "mil"},
          "differPairLenTolerMax": 5}),  # 无关联名，不套用
        ("DIFFER_ENTAIL", "r3",
         {"context": {"unit": "furlong"},
          "differPairLenTolerMax": 5, "name": "USB"}),
    ])
    assert len(ir["diff_tolerances"]) == 1
    tol = ir["diff_tolerances"][0]
    assert abs(tol["tolerance_mm"] - 0.254) < 1e-9
    assert tol["unit"] == "mil" and tol["names"] == ["USB"]
    assert ir["stats"]["diff_tolerance_unassociated"] == 1
    assert ir["stats"]["diff_tolerance_malformed"] == 1


def test_explicit_diff_117_style_pairing_not_naming():
    # 命名不含 _P/_N 也靠 differentialName+极性配对（106 漏修）
    nets = []
    for i in range(3):
        nets.append({"name": f"SIG{i}A", "differential_name": f"G{i}",
                     "is_positive_net": True, "length_mm": 10.0,
                     "via_count": 0, "reference_plane": "GND"})
        nets.append({"name": f"SIG{i}B", "differential_name": f"G{i}",
                     "is_positive_net": False, "length_mm": 10.0,
                     "via_count": 0, "reference_plane": "GND"})
    f = _by(erc.check_diff_pairs({"nets": nets}), "ERC-DIFF-001")
    assert len(f) == 3 and all(x["level"] == "green" for x in f)


def test_diff_missing_negative_and_same_polarity_not_green():
    ir = {"nets": [{"name": "A_P", "differential_name": "A",
                    "is_positive_net": True}]}
    f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "red" and "缺负端" in f[0]["detail"]
    ir["nets_complete"] = False
    f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "unknown"
    ir = {"nets": [
        {"name": "B1", "differential_name": "B",
         "is_positive_net": True},
        {"name": "B2", "differential_name": "B",
         "is_positive_net": True}]}
    f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
    assert f[0]["level"] == "red"


def test_diff_class_adjacent_members_not_mispaired():
    # 成员序 A_P,B_P,A_N,B_N：相邻配会错，须按词干/极性配
    ir = {"nets": [{"name": n, "length_mm": 10.0, "via_count": 0,
                    "reference_plane": "GND"}
                   for n in ("A_P", "B_P", "A_N", "B_N")],
          "net_classes": [{"name": "差分类",
                           "nets": ["A_P", "B_P", "A_N", "B_N"]}]}
    f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
    items = {x["item"] for x in f}
    assert any("A_P/A_N" in i for i in items)
    assert any("B_P/B_N" in i for i in items)
    assert not any("A_P/B_P" in i for i in items)


def test_can_h_h_not_termination():
    ir = {"components": [
              {"designator": "U5", "device_name": "TJA1050 CAN"},
              {"designator": "R9", "device_name": "RES 120",
               "value": "120", "position": "bus_end"}],
          "pins": [
              {"component": "U5", "pin": "CANH", "net": "CANH1"},
              {"component": "U5", "pin": "CANL", "net": "CANL1"},
              {"component": "R9", "pin": "1", "net": "CANH1"},
              {"component": "R9", "pin": "2", "net": "CANH2"}],
          "nets": [{"name": "CANH1"}, {"name": "CANH2"},
                   {"name": "CANL1"}]}
    f = _by(erc.check_can_termination(ir), "ERC-DIFF-002")
    assert f[0]["level"] == "yellow" and "未检出" in f[0]["detail"]


def test_esp32_duplicate_gpio9_none_boot_no_crash():
    ir = {"components": [{"designator": "U1",
                          "device_name": "ESP32-C3"}],
          "pins": [
              {"component": "U1", "pin": "GPIO9", "net": None},
              {"component": "U1", "pin": "GPIO9", "net": "BOOT_BTN"},
              {"component": "U1", "pin": "BOOT", "net": None},
              {"component": "U1", "pin": "EN", "net": "3V3"}]}
    f = erc.check_erc(ir)  # 不崩
    strap = _by(f, "ERC-ESP32-001")
    assert strap and strap[0]["level"] == "yellow"
    assert "不一致" in strap[0]["detail"]
    boot = [x for x in _by(f, "ERC-ESP32-002")
            if x["item"].endswith(".BOOT")]
    assert boot and boot[0]["level"] == "yellow"


def test_uln_out_unassociated_not_green():
    ir = {"components": [{"designator": "U2",
                          "device_name": "ULN2003"}],
          "pins": [{"component": "U2", "pin": "COM", "net": "5V"},
                   {"component": "U2", "pin": "OUT1",
                    "net": "LONELY"}]}
    f = _by(erc.check_uln_com(ir), "ERC-RELAY-002")
    assert f[0]["level"] == "unknown" and "OUT" in f[0]["detail"]


def test_4017_missing_reset_not_green():
    ir = {"components": [{"designator": "U3",
                          "device_name": "CD4017"}],
          "pins": [{"component": "U3", "pin": "INH", "net": "GND"}],
          "pins_complete": True}
    f = _by(erc.check_control_pins(ir), "ERC-CTRL-001")
    assert f and all(x["level"] != "green" for x in f)
    assert any("RESET" in x["detail"] for x in f)


def test_en_to_vbus_not_green():
    ir = {"components": [{"designator": "U1",
                          "device_name": "ESP32"}],
          "pins": [{"component": "U1", "pin": "EN", "net": "VBUS"},
                   {"component": "U1", "pin": "GPIO0",
                    "net": "3V3"}]}
    f = [x for x in _by(erc.check_esp32_en_boot(ir),
                         "ERC-ESP32-002") if "EN" in x["item"]]
    assert f[0]["level"] == "yellow" and "VBUS" in f[0]["detail"]


def _typec(cc_pins, resistors):
    comps = [{"designator": "J1", "device_name": "USB TYPE-C"}]
    pins = [{"component": "J1", "pin": k, "net": v}
            for k, v in cc_pins]
    for i, (net, val) in enumerate(resistors, 2):
        comps.append({"designator": f"R{i}", "device_name": "RES",
                      "value": val})
        pins += [{"component": f"R{i}", "pin": "1", "net": net},
                 {"component": f"R{i}", "pin": "2", "net": "GND"}]
    return {"components": comps, "pins": pins}


def test_cc_shorted_same_net_not_double_green():
    ir = _typec([("CC1", "CC_NET"), ("CC2", "CC_NET")],
                [("CC_NET", "5.1k")])
    f = _by(erc.check_typec_cc(ir), "ERC-ESP32-003")
    assert len(f) == 2
    assert all(x["level"] == "yellow" for x in f)
    assert all("短接" in x["detail"] for x in f)


def test_cc_missing_cc2_field_gray():
    ir = _typec([("CC1", "CC1_NET")], [("CC1_NET", "5.1k")])
    ir["pins_complete"] = False
    f = _by(erc.check_typec_cc(ir), "ERC-ESP32-003")
    cc1 = [x for x in f if "CC1" in x["item"]]
    cc2 = [x for x in f if "CC2" in x["item"]]
    assert cc1[0]["level"] == "green"
    assert cc2 and cc2[0]["level"] == "unknown"


def test_non_named_power_net_in_length_class():
    ir = {"nets": [{"name": "RAIL_X", "net_type": "power",
                    "voltage_v": 5.0},
                   {"name": "SIG1"}],
          "net_classes": [{"name": "等长类",
                           "nets": ["RAIL_X", "SIG1"]}]}
    f = _by(erc.check_power_net_length_class(ir),
            "ERC-NETCLASS-001")
    assert any(x["level"] == "red" and "RAIL_X" in x["item"]
               for x in f)


def test_malformed_length_class_member_gray():
    ir = {"nets": [{"name": "SIG1"}],
          "net_classes": [{"name": "等长类",
                           "nets": ["SIG1", 42, None]}]}
    f = _by(erc.check_power_net_length_class(ir),
            "ERC-NETCLASS-001")
    assert any(x["level"] == "unknown"
               and "malformed" in x["detail"] for x in f)
    assert not all(x["level"] == "green" for x in f)
    ir = {"nets": [{"name": "SIG1"}],
          "net_classes": [{"name": "等长类", "nets": "SIG1"}]}
    f = _by(erc.check_power_net_length_class(ir),
            "ERC-NETCLASS-001")
    assert any(x["level"] == "unknown" for x in f)


def test_i2c_pullup_different_rails_not_parallel():
    comps = [{"designator": "U1", "device_name": "SHT40",
              "i2c_bus": "I2C1"},
             {"designator": "R1", "device_name": "RES",
              "value": "4.7k"},
             {"designator": "R2", "device_name": "RES",
              "value": "4.7k"}]
    pins = [{"component": "U1", "pin": "SDA", "net": "SDA"},
            {"component": "U1", "pin": "VDD", "net": "3V3"},
            {"component": "R1", "pin": "1", "net": "SDA"},
            {"component": "R1", "pin": "2", "net": "3V3"},
            {"component": "R2", "pin": "1", "net": "SDA"},
            {"component": "R2", "pin": "2", "net": "5V"}]
    ir = {"components": comps, "pins": pins,
          "nets": [{"name": "SDA"}, {"name": "3V3"},
                   {"name": "5V"}]}
    f = [x for x in _by(erc.check_i2c_pullup(ir), "ERC-I2C-002")
         if "SDA" in x["item"]]
    assert f[0]["level"] == "yellow"
    assert "跨多个电源轨" in f[0]["detail"]
    assert "2350" not in f[0]["detail"]
