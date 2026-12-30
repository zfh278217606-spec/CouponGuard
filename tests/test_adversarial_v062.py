"""v0.62 对抗硬化（自构造畸形/边界输入猎杀假绿与崩溃）。

猎杀范围：差分显式字段、ESP32、继电器/ULN、等长类、I2C、
券判定、解析器畸形 .epro 记录。只修真实复现的问题：
1. BGA/WLCSP 只声明封装、无球距曾静默全绿（0.4mm 废券本体）
2. 捷配 board_category「开源复刻」/open-source 复合词绕过禁用
3. differential_name/diff_pair 空字符串被吞成未检出绿
4. 等长类负压轨漏检、voltage_v 畸形假绿
5. ULN COM 与线圈电源轨实证不同网仍绿
6. 垃圾 components/nets 条目被丢弃后「未检出」全绿
7. cost_breakdown 畸形 findings 假免费
8. 解析器 1e999 溢出 inf（ticket 永久胜出/inf 坐标）
"""
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cost_breakdown
import couponguard
import coupons
import eprj3_parser
import erc


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


_BASE = {"layers": 2, "width_mm": 50, "height_mm": 50, "quantity": 5,
         "solder_mask": "green", "surface_finish": "OSP",
         "via_in_pad": False}


def test_bga_package_without_pitch_gray_not_green():
    for pkg in ("BGA", "BGA-256", "FBGA", "WLCSP"):
        out = couponguard.check(
            {**_BASE, "components": [{"name": "U1", "package": pkg}]})
        f = _by(out, "SMT-BGA-04")
        assert f and f[0]["level"] == "unknown", pkg
    # 有合法球距 >0.4 不误报；0.4 本身仍红
    out = couponguard.check({**_BASE, "components": [
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.5}]})
    assert not _by(out, "SMT-BGA-04")
    out = couponguard.check({**_BASE, "components": [
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.4}]})
    assert _by(out, "SMT-BGA-04")[0]["level"] == "red"


_JIEPEI_OK = {"layers": 2, "width_mm": 300, "height_mm": 100,
              "quantity": 5, "board_category": "normal",
              "panelization": False, "material": "FR4",
              "coupons_used_this_month": 0, "enterprise": False,
              "order_amount_cny": 200, "expiry_date": "2027-01-31"}
_TODAY = datetime.date(2026, 12, 30)


def test_jiepei_banned_category_compound_words():
    ok = coupons.match_coupon(dict(_JIEPEI_OK), "jiepei240",
                              today=_TODAY)
    assert ok["level"] == "green"
    for cat in ("开源复刻", "开源板", "复刻板", "open-source",
                "opensource", "open_source_replica", "键盘板",
                "my-keyboard", "工艺品板", "洞洞板", "无电气连接"):
        r = coupons.match_coupon(
            {**_JIEPEI_OK, "board_category": cat}, "jiepei240",
            today=_TODAY)
        assert r["level"] == "red", cat


def test_diff_explicit_empty_field_not_green():
    for field in ("differential_name", "diff_pair"):
        ir = {"components": [], "pins": [], "pins_complete": True,
              "nets": [{"name": "A", field: "", "length_mm": 10},
                       {"name": "B", field: "", "length_mm": 10}]}
        f = _by(erc.check_diff_pairs(ir), "ERC-DIFF-001")
        assert f and all(x["level"] != "green" for x in f), field


def test_netclass_negative_rail_and_malformed_voltage():
    def run(net):
        ir = {"components": [], "nets": [net],
              "net_classes": [{"name": "EQ",
                               "members": [net["name"], "SIG"],
                               "tolerance_mm": 0.1}]}
        return _by(erc.check_power_net_length_class(ir),
                   "ERC-NETCLASS-001")
    # 负压轨是电源网：单路电压证据黄，不假绿
    f = run({"name": "VNEG", "voltage_v": -12})
    assert f and f[0]["level"] == "yellow"
    # voltage_v 畸形：灰，不假绿
    for v in ("3.3", float("nan"), float("inf"), True, [3.3]):
        f = run({"name": "RAIL", "voltage_v": v})
        assert f and all(x["level"] != "green" for x in f), v
    # 正常信号网仍绿
    f = run({"name": "SIG2"})
    assert f and f[0]["level"] == "green"


def test_uln_com_coil_rail_mismatch_yellow():
    def run(com_net, coil_rail):
        ir = {"components": [{"name": "U1", "part": "ULN2003"},
                             {"name": "K1", "part": "RELAY"}],
              "pins": [
                  {"component": "U1", "pin": "COM", "net": com_net},
                  {"component": "U1", "pin": "OUT1", "net": "DRV"},
                  {"component": "K1", "pin": "COIL1",
                   "net": coil_rail},
                  {"component": "K1", "pin": "COIL2", "net": "DRV"}],
              "nets": [], "pins_complete": True}
        return _by(erc.check_uln_com(ir), "ERC-RELAY-002")[0]
    assert run("VCC", "12V")["level"] == "yellow"
    assert run("VCC", "VCC")["level"] == "green"
    assert run("GND", "12V")["level"] == "red"


def test_junk_components_nets_not_all_green():
    ir = {"components": [None, 42, "R1", [],
                         {"name": 123, "part": None}],
          "nets": [None, 42, "GND", [], {"name": 123}]}
    out = erc.check_erc(ir)
    greens = [f for f in out if f["level"] == "green"]
    assert not greens, greens
    # components 形态整体畸形同样不假绿
    out = erc.check_erc({"components": "abc", "nets": {"a": 1}})
    assert not [f for f in out if f["level"] == "green"
                and "未检出" in f["detail"]]
    # 正常可识别元件清单未检出仍绿（不误伤）
    ir = {"components": [{"name": "R1", "part": "RES"}],
          "nets": [{"name": "GND"}], "pins": [],
          "pins_complete": True}
    f = _by(erc.check_relay_flyback(ir), "ERC-RELAY-001")
    assert f[0]["level"] == "green"


def test_cost_breakdown_malformed_findings_not_free():
    out = cost_breakdown.build_cost_breakdown(
        [None, 42, {"level": "bogus"},
         {"level": "green", "rule_id": "X",
          "coupon_impact": "none"}])
    assert out["free_possible"] is None
    assert out["unknown_count"] >= 1
    # 全绿合法 findings 仍可纯白嫖
    out = cost_breakdown.build_cost_breakdown(
        [{"level": "green", "rule_id": "X",
          "coupon_impact": "none"}])
    assert out["free_possible"] is True


def test_parser_overflow_float_rejected(tmp_path):
    # ticket=1e999 溢出 inf 曾永久胜过 ticket=2 的新记录
    p = tmp_path / "t.epcb2"
    p.write_text(
        '{"type":"NET","id":"[\\"NET\\",\\"A\\"]","ticket":1e999}'
        '||{"netType":"power"}|\n'
        '{"type":"NET","id":"[\\"NET\\",\\"A\\"]","ticket":2}'
        '||{"netType":"signal"}|\n', encoding="utf-8")
    ir = eprj3_parser.parse_project(p)
    nets = {n["name"]: n for n in ir["nets"]}
    assert nets["A"].get("net_type") == "signal"
    # 数组记录坐标 1e999 整行坏行跳过，不崩、inf 不进 IR
    p2 = tmp_path / "t2.epcb2"
    p2.write_text('["DOCHEAD",{"docType":"PCB"}]\n'
                  '["LINE",1,"GND",1,0,0,1e999,0,10]\n',
                  encoding="utf-8")
    ir2 = eprj3_parser.parse_project(p2)
    assert not ir2.get("traces")


def test_malformed_ir_no_crash():
    bad_irs = [None, [], "x", 42, {},
               {"components": None, "nets": None},
               {"components": [{"name": "U1", "part": "ESP32",
                                "pins": "nope"}], "nets": []},
               {"components": [{"name": "R1", "part": "RES",
                                "value": float("nan")}],
                "nets": [{"name": "SDA"}, {"name": "VCC"}],
                "pins": [{"component": "R1", "pin": "1",
                          "net": "SDA"},
                         {"component": "R1", "pin": "2",
                          "net": "VCC"}]}]
    for ir in bad_irs:
        out = erc.check_erc(ir)
        assert isinstance(out, list) and out
    for board, ctype in [(None, "osp"), ([], "osp"),
                         ({"layers": True}, "osp"),
                         ({"layers": 2, "width_mm": float("nan")},
                          "jiepei240")]:
        r = coupons.match_coupon(board, ctype)
        assert r["level"] != "green"
