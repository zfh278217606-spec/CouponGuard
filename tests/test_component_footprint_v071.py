"""v0.71 COMPONENT/FOOTPRINT 防御提取骨架（合成样本）。

native COMPONENT/FOOTPRINT 字段形态未逐字段定版（待 dot
真机样本）：位号/封装/符号引用/坐标/角度/层多形态兼容，
冲突/畸形/重名/重号一律 unknown 灰灯不猜；COMPONENT
提取率只计记录识别、字段完整性单列
component_fields_status，FOOTPRINT 进分母（段须
id+名称+焊盘、记录须 id+名称）；join 只标
candidate_unverified，geometry_complete 恒不升级。
以下均为合成构造，非真实工程证据。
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


def _write(tmp_path, lines, name="v071.epcb2"):
    path = tmp_path / name
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def _pcb_head():
    return _line("DOCHEAD", "head-pcb",
                 {"docType": "PCB", "uuid": "pcb-1"})


def _complete_comp(cid="c1", des="U1", fp="fp1"):
    return [
        _line("COMPONENT", cid,
              {"x": 1000, "y": 2000, "angle": 90, "layerId": 2}),
        _attr(f"{cid}-des", cid, "Designator", des),
        _attr(f"{cid}-fp", cid, "Footprint", fp),
        _attr(f"{cid}-sym", cid, "Symbol", "sym-1"),
    ]


def _footprint_segment(uuid="fp1", name="QFN-32", pads=("1", "2")):
    lines = [_line("DOCHEAD", f"head-{uuid}",
                   {"docType": "FOOTPRINT", "uuid": uuid}),
             _line("META", f"meta-{uuid}",
                   {"title": name,
                    "attributes": {"Name": name}})]
    for i, num in enumerate(pads):
        lines.append(_line("PAD", f"{uuid}-pad{i}",
                           {"num": num}))
    return lines


def test_native_component_and_footprint_extracted(tmp_path):
    ir = _write(tmp_path, [_pcb_head()] + _complete_comp()
                + _footprint_segment())
    comp = ir["components"][0]
    assert comp["designator"] == "U1"
    assert comp["footprint_ref"] == "fp1"
    assert comp["symbol_ref"] == "sym-1"
    assert comp["position_units"] == [1000.0, 2000.0]
    assert comp["rotation_deg"] == 90.0
    assert comp["layer_code"] == 2
    assert comp["component_fields_status"] == "extracted"
    assert comp["footprint_join_status"] == \
        "candidate_unverified"
    fp = ir["footprints"][0]
    assert fp["status"] == "extracted"
    assert fp["name"] == "QFN-32" and fp["pad_count"] == 2
    assert fp["layout_unverified"] is True
    by_type = ir["stats"]["extraction_by_type"]
    assert by_type["FOOTPRINT"] == {"extracted": 1, "total": 1,
                                    "rate": 1.0}
    assert "FOOTPRINT" in ir["stats"]["extraction_denominator"]
    assert ir["stats"]["components_fields_extracted"] == 1
    assert ir["stats"]["footprint_join_joined"] == 1
    assert any(u["field"] == "component_footprint_fields"
               for u in ir["unknowns"])
    # 字段形态未定版：不升级几何完整性
    assert ir["geometry_complete"] is False


def test_alias_field_forms(tmp_path):
    lines = [_pcb_head(),
             _line("COMPONENT", "c1",
                   {"positionX": 500, "positionY": 600,
                    "rotation": 450, "layer": "BottomLayer"}),
             _attr("a1", "c1", "RefDes", "R7"),
             _attr("a2", "c1", "Package", "R0805"),
             _attr("a3", "c1", "SymbolName", "RES")]
    ir = _write(tmp_path, lines)
    comp = ir["components"][0]
    assert comp["designator"] == "R7"
    assert comp["footprint_name"] == "R0805"
    assert comp["footprint"] == "R0805"
    assert comp["symbol_name"] == "RES"
    assert comp["rotation_deg"] == 90.0  # 450 mod 360
    assert comp["layer_code"] == 2
    assert comp["component_fields_status"] == "extracted"
    assert "footprints" not in ir
    assert ir["stats"]["footprints"] == 0
    assert "FOOTPRINT" not in \
        ir["stats"]["extraction_by_type"]


def test_conflicting_designator_and_footprint_unknown(tmp_path):
    lines = [_pcb_head(),
             _line("COMPONENT", "c1",
                   {"x": 0, "y": 0, "angle": 0, "layerId": 1}),
             _attr("a1", "c1", "Designator", "U1"),
             _attr("a2", "c1", "Designator", "U2"),
             _attr("a3", "c1", "FootprintName", "QFN-32"),
             _attr("a4", "c1", "Package", "QFN-48")]
    ir = _write(tmp_path, lines)
    comp = ir["components"][0]
    assert comp["designator"] is None
    assert comp["footprint"] is None
    assert "conflicting_designator" in \
        comp["component_unknown_reasons"]
    assert "conflicting_footprint_name" in \
        comp["component_unknown_reasons"]
    assert comp["component_fields_status"] == "unknown"
    assert ir["stats"]["components_fields_unknown"] == 1


def test_malformed_fields_unknown_no_crash(tmp_path):
    lines = [_pcb_head(),
             _line("COMPONENT", "c1",
                   {"x": "1000", "y": 10 ** 400,
                    "angle": True, "layerId": 99}),
             _attr("a1", "c1", "Designator", ["U1"]),
             _attr("a2", "c1", "Footprint", {"uuid": "fp1"})]
    ir = _write(tmp_path, lines)
    comp = ir["components"][0]
    reasons = comp["component_unknown_reasons"]
    assert "malformed_x" in reasons
    assert "malformed_y" in reasons
    assert "malformed_angle" in reasons
    assert "malformed_layer" in reasons
    assert "malformed_designator" in reasons
    assert "malformed_footprint_ref" in reasons
    assert comp["component_fields_status"] == "unknown"
    assert comp["position"] is None


def test_duplicate_designator_and_id_unknown(tmp_path):
    lines = [_pcb_head()] + _complete_comp("c1", "U1") \
        + _complete_comp("c2", "u1")
    ir = _write(tmp_path, lines)
    assert all("duplicate_designator" in
               c["component_unknown_reasons"]
               for c in ir["components"])
    assert ir["stats"]["components_fields_extracted"] == 0

    lines = [_pcb_head()] + _complete_comp("c1", "U1") \
        + [_line("DOCHEAD", "head-pcb2",
                 {"docType": "PCB", "uuid": "pcb-2"})] \
        + _complete_comp("c1", "U2")
    ir = _write(tmp_path, lines, name="dup.epcb2")
    assert all("duplicate_component_id" in
               c["component_unknown_reasons"]
               for c in ir["components"])


def test_bare_component_record_extracted_fields_unknown(tmp_path):
    # 记录识别与字段完整性分开：裸 COMPONENT 进分母算
    # 已提取（v0.48 口径），字段状态如实 unknown
    ir = _write(tmp_path, [_pcb_head(),
                           _line("COMPONENT", "c1", {})])
    by_type = ir["stats"]["extraction_by_type"]
    assert by_type["COMPONENT"] == {"extracted": 1, "total": 1,
                                    "rate": 1.0}
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    for reason in ("missing_designator", "missing_footprint",
                   "missing_position", "missing_angle",
                   "missing_layer"):
        assert reason in comp["component_unknown_reasons"]


def test_epru_component_positional_and_conflict(tmp_path):
    def epru(records, name):
        lines = [json.dumps({"type": "DOCHEAD",
                             "docType": "PCB"})] + \
            [json.dumps(r) for r in records]
        path = tmp_path / name
        path.write_text("\n".join(lines), encoding="utf-8")
        return eprj3_parser.parse_project(path)

    ir = epru([["COMPONENT", "c1", 1000, 2000, 0, 1],
               ["ATTR", "a1", "c1", "Designator", "C3"],
               ["ATTR", "a2", "c1", "FootprintName", "C0805"]],
              "ok.epru")
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "extracted"
    assert comp["position"] == [25.4, 50.8]
    assert comp["layer_code"] == 1

    ir = epru([["COMPONENT", "c1", 1000, 2000, 0, 1,
                {"angle": 90}],
               ["ATTR", "a1", "c1", "Designator", "C3"],
               ["ATTR", "a2", "c1", "FootprintName", "C0805"]],
              "conflict.epru")
    comp = ir["components"][0]
    assert "conflicting_angle" in \
        comp["component_unknown_reasons"]
    assert comp["rotation_deg"] is None
    # 组件字段 unknown：geometry_complete 不假完整
    assert ir["geometry_complete"] is False


def test_footprint_segment_unknown_variants(tmp_path):
    # 缺名称
    lines = [_pcb_head(),
             _line("DOCHEAD", "head-fp",
                   {"docType": "FOOTPRINT", "uuid": "fp1"}),
             _line("PAD", "p1", {"num": "1"})]
    ir = _write(tmp_path, lines)
    fp = ir["footprints"][0]
    assert "missing_footprint_name" in fp["unknown_reasons"]
    assert fp["status"] == "unknown"
    assert ir["stats"]["extraction_by_type"]["FOOTPRINT"] == \
        {"extracted": 0, "total": 1, "rate": 0.0}
    assert ir["stats"]["unextracted_records"]["FOOTPRINT"] == 1

    # 无焊盘 + 重复焊盘号
    ir = _write(tmp_path, [_pcb_head()]
                + _footprint_segment(pads=()), name="nopad.epcb2")
    assert "missing_pads" in \
        ir["footprints"][0]["unknown_reasons"]
    ir = _write(tmp_path, [_pcb_head()]
                + _footprint_segment(pads=("1", "1")),
                name="duppad.epcb2")
    assert "duplicate_pad_number" in \
        ir["footprints"][0]["unknown_reasons"]


def test_explicit_footprint_record_and_duplicate_name(tmp_path):
    lines = [_pcb_head(),
             _line("FOOTPRINT", "fp-a",
                   {"name": "SOT-23", "symbol": "sym-9",
                    "x": 0, "y": 0, "angle": 0, "layerId": 1}),
             _line("FOOTPRINT", "fp-b", {"name": "SOT-23"})]
    ir = _write(tmp_path, lines)
    assert len(ir["footprints"]) == 2
    assert all("duplicate_footprint_name" in
               e["unknown_reasons"] for e in ir["footprints"])
    assert ir["stats"]["footprints_extracted"] == 0
    assert ir["stats"]["footprints_unknown"] == 2

    lines = [_pcb_head(),
             _line("FOOTPRINT", "fp-a",
                   {"footprintName": "SOT-23"})]
    ir = _write(tmp_path, lines, name="one.epcb2")
    assert ir["footprints"][0]["status"] == "extracted"
    assert ir["footprints"][0]["name"] == "SOT-23"


def test_symbol_conflict_unknown_and_unmatched_footprint(tmp_path):
    lines = [_pcb_head()] + _complete_comp(fp="no-such-fp") \
        + [_attr("a-sym2", "c1", "SymbolId", "sym-2")] \
        + _footprint_segment()
    ir = _write(tmp_path, lines)
    comp = ir["components"][0]
    assert "conflicting_symbol_ref" in \
        comp["component_unknown_reasons"]
    assert comp["symbol_ref"] is None
    assert comp["component_fields_status"] == "unknown"
    # 有封装条目却对不上引用：join unknown 不猜
    assert comp["footprint_join_status"] == "unknown"
    assert ir["stats"]["footprint_join_unknown"] == 1
    assert ir["stats"]["footprint_join_joined"] == 0
