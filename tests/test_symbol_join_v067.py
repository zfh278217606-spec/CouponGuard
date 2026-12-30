"""v0.67 SYMBOL 引脚 join 骨架（合成样本）。

dot 2026-12-30 X86 实测 SYMBOL 库 4138 PIN 关联属性含
Pin Name/Pin Number、NAME/NUMBER、Pin Type，但记录布局
与符号→实例引用未逐字段定版。本版防御性提取：冲突/
重名/重号/多单元/隐藏脚一律 unknown 灰灯不猜，join 只
标 candidate_unverified，pins_complete 恒 false，PIN 进
提取率分母（只计 SYMBOL 文档/段）。以下均为合成构造，
非真实工程证据。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser


def _line(rtype, rid, body):
    return json.dumps({"type": rtype, "id": rid, "ticket": 1}) \
        + "||" + json.dumps(body) + "|"


def _attr(rid, parent, key, value):
    return _line("ATTR", rid, {"parentId": parent, "key": key,
                               "value": value})


def _project(tmp_path, symbol_records, comp_attrs=None,
             pad_nets=(("1", "VCC"), ("2", "GND"))):
    """PCB 段（COMPONENT c1 + PAD_NET）+ SYMBOL 段合成工程。"""
    lines = [_line("DOCHEAD", "head-pcb",
                   {"docType": "PCB", "uuid": "pcb-1"}),
             _line("COMPONENT", "c1", {}),
             _attr("a-des", "c1", "Designator", "U1")]
    for i, (key, value) in enumerate(comp_attrs or []):
        lines.append(_attr(f"a-comp-{i}", "c1", key, value))
    for pin, net in pad_nets:
        lines.append(_line(
            "PAD_NET", json.dumps(["PAD_NET", "c1", pin, f"pad{pin}"]),
            {"padNet": net}))
    lines.append(_line("DOCHEAD", "head-sym",
                       {"docType": "SYMBOL", "uuid": "sym-1"}))
    lines.extend(symbol_records)
    path = tmp_path / "v067.epcb2"
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def _pin(rid, name=None, number=None, ptype=None, extra=None,
         name_key="Pin Name", number_key="Pin Number"):
    lines = [_line("PIN", rid, extra or {})]
    if name is not None:
        lines.append(_attr(f"{rid}-n", rid, name_key, name))
    if number is not None:
        lines.append(_attr(f"{rid}-num", rid, number_key, number))
    if ptype is not None:
        lines.append(_attr(f"{rid}-t", rid, "Pin Type", ptype))
    return lines


def test_symbol_pin_extracted_and_joined_candidate(tmp_path):
    ir = _project(tmp_path,
                  _pin("p1", "VCC", "1", "power")
                  + _pin("p2", "GND", "2", "power"),
                  comp_attrs=[("Symbol", "sym-1")])
    pins = {p["pin_number"]: p for p in ir["symbol_pins"]}
    assert pins["1"]["status"] == "extracted"
    assert pins["1"]["pin_name"] == "VCC"
    assert pins["1"]["pin_type"] == "power"
    joined = {p["pin"]: p for p in ir["pins"]}
    assert joined["1"]["pin_name"] == "VCC"
    assert joined["1"]["symbol_join_status"] == \
        "candidate_unverified"
    # 布局未定版：join 不升级完整性
    assert ir["pins_complete"] is False
    assert ir["stats"]["symbol_join_joined"] == 2
    assert any(u["field"] == "symbol_pin_join"
               for u in ir["unknowns"])


def test_name_number_alias_keys(tmp_path):
    ir = _project(tmp_path,
                  _pin("p1", "SDA", 1, name_key="NAME",
                       number_key="NUMBER"),
                  comp_attrs=[("Symbol", "sym-1")],
                  pad_nets=(("1", "SDA"),))
    pin = ir["symbol_pins"][0]
    assert pin["status"] == "extracted"
    assert pin["pin_name"] == "SDA" and pin["pin_number"] == "1"


def test_duplicate_name_and_number_unknown(tmp_path):
    ir = _project(tmp_path,
                  _pin("p1", "IO", "1") + _pin("p2", "IO", "2")
                  + _pin("p3", "CLK", "2"),
                  comp_attrs=[("Symbol", "sym-1")])
    by_id = {p["id"]: p for p in ir["symbol_pins"]}
    assert "duplicate_pin_name" in by_id["p1"]["unknown_reasons"]
    assert "duplicate_pin_number" in by_id["p2"]["unknown_reasons"]
    assert all(p["status"] == "unknown"
               for p in ir["symbol_pins"])
    # unknown 脚不 join 出功能名
    assert all("pin_name" not in p for p in ir["pins"])
    assert ir["stats"]["symbol_join_unknown"] == 2


def test_multi_unit_and_hidden_power_unknown(tmp_path):
    records = _pin("p1", "OUT", "1",
                   extra={"Unit": "A"}) \
        + _pin("p2", "OUT2", "2", extra={"Unit": "B"})
    ir = _project(tmp_path, records,
                  comp_attrs=[("Symbol", "sym-1")])
    assert all("multi_unit_unverified" in p["unknown_reasons"]
               for p in ir["symbol_pins"])

    records = _pin("p1", "VCC", "1", "power",
                   extra={"hidden": True}) \
        + _pin("p2", "GND", "2", "power")
    ir = _project(tmp_path, records,
                  comp_attrs=[("Symbol", "sym-1")])
    by_id = {p["id"]: p for p in ir["symbol_pins"]}
    assert "hidden_power_pin" in by_id["p1"]["unknown_reasons"]
    assert by_id["p2"]["status"] == "extracted"


def test_conflicting_and_missing_fields_unknown(tmp_path):
    records = _pin("p1", "SDA", "1") \
        + [_attr("p1-alt", "p1", "NAME", "SCL")] \
        + _pin("p2", None, "2") + _pin("p3", "RST", None)
    ir = _project(tmp_path, records)
    by_id = {p["id"]: p for p in ir["symbol_pins"]}
    assert "conflicting_pin_name" in by_id["p1"]["unknown_reasons"]
    assert by_id["p1"]["pin_name"] is None
    assert "missing_pin_name" in by_id["p2"]["unknown_reasons"]
    assert "missing_pin_number" in by_id["p3"]["unknown_reasons"]
    assert ir["stats"]["symbol_pins_extracted"] == 0
    assert ir["stats"]["symbol_pins_unknown"] == 3


def test_unmatched_symbol_ref_not_guessed(tmp_path):
    ir = _project(tmp_path, _pin("p1", "VCC", "1"),
                  comp_attrs=[("Symbol", "no-such-symbol")],
                  pad_nets=(("1", "VCC"),))
    comp = [c for c in ir["components"] if c["id"] == "c1"][0]
    assert comp["symbol_join_status"] == "unknown"
    assert ir["stats"]["symbol_join_unmatched_refs"] == 1
    assert ir["stats"]["symbol_join_joined"] == 0
    assert "pin_name" not in ir["pins"][0]


def test_pin_in_extraction_denominator(tmp_path):
    ir = _project(tmp_path,
                  _pin("p1", "VCC", "1") + _pin("p2", None, "2"))
    by_type = ir["stats"]["extraction_by_type"]
    assert by_type["PIN"] == {"extracted": 1, "total": 2,
                              "rate": 0.5}
    assert "PIN" in ir["stats"]["extraction_denominator"]
    assert ir["stats"]["unextracted_records"]["PIN"] == 1


def test_epru_symbol_doc_pin_extracted(tmp_path):
    lines = [
        json.dumps({"type": "DOCHEAD", "docType": "SYMBOL",
                    "title": "DEMO"}),
        json.dumps(["PIN", "p1", 0, 0]),
        json.dumps(["ATTR", "a1", "p1", "Pin Name", "TX"]),
        json.dumps(["ATTR", "a2", "p1", "Pin Number", "1"]),
        json.dumps(["ATTR", "a3", "p1", "Pin Type", "output"]),
    ]
    path = tmp_path / "sym.epru"
    path.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    assert ir["symbol_pins"][0]["status"] == "extracted"
    assert ir["symbol_pins"][0]["pin_name"] == "TX"
    assert ir["stats"]["symbol_pins"] == 1


def test_no_symbol_no_symbol_pins_key(tmp_path):
    path = tmp_path / "plain.epcb2"
    path.write_text(_line("COMPONENT", "c1", {}),
                    encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    assert "symbol_pins" not in ir
    assert ir["stats"]["symbol_pins"] == 0
    assert "PIN" not in ir["stats"]["extraction_by_type"]
