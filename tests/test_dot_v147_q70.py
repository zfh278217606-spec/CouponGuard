"""v1.47（dot 22:33 Q70 三项）：

① 同实例同 key 多个不同活跃 ATTR ID（Footprint/Device）不能后写胜；
   同 ID 高 ticket 合法更新仍应生效。
② 同一 JSON 对象重复 docType / META.Footprint 键被严格拒绝并灰标，
   malformed 文档不能给出肯定焊盘坐标。
③ 旧 array .epru DOCHEAD UUID 与新日志/native 同 UUID 时全格式冲突
   阻断绑定；混合工程 native 独有逻辑网保留、geometry_complete=false。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def _rec(rtype, rid, inner, ticket=1):
    head = {"type": rtype, "ticket": ticket}
    if rid is not None:
        head["id"] = rid
    return json.dumps(head) + "||" + json.dumps(inner) + "|"


def _dh(uuid, doc_type):
    return _rec("DOCHEAD", None, {"uuid": uuid, "docType": doc_type})


def _pad(num, u):
    return {"num": num, "centerX": u, "centerY": 0, "padAngle": 0,
            "defaultPad": {"padType": "RECT", "width": 40,
                           "height": 20},
            "hole": {"holeType": "ROUND", "width": 12, "height": 12},
            "plated": True, "padOffsetX": 0, "padOffsetY": 0,
            "layerId": 12}


def _board_lines(fp_attrs):
    lines = [_dh("pcb1", "PCB"),
             _rec("COMPONENT", "c1", {"x": 1000, "y": 0,
                                      "angle": 0, "layerId": 1}),
             _rec("ATTR", "a1", {"parentId": "c1",
                                 "key": "Designator", "value": "U1"})]
    lines.extend(fp_attrs)
    lines.extend([
        _rec("PAD_NET", '["PAD_NET","c1","1","p1"]',
             {"padNet": "LUX"}),
        _dh("fp1", "FOOTPRINT"), _rec("PAD", "p1", _pad("1", 0)),
        _dh("fp2", "FOOTPRINT"), _rec("PAD", "p1", _pad("1", 500))])
    return lines


def _write(tmp_path, name, lines):
    p = tmp_path / name
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def test_attr_distinct_ids_conflict_and_same_id_update(tmp_path):
    for order, attrs in (
            ("fp1_first", [_rec("ATTR", "a2", {"parentId": "c1",
                               "key": "Footprint", "value": "fp1"}),
                           _rec("ATTR", "a9", {"parentId": "c1",
                               "key": "Footprint", "value": "fp2"})]),
            ("fp2_first", [_rec("ATTR", "a9", {"parentId": "c1",
                               "key": "Footprint", "value": "fp2"}),
                           _rec("ATTR", "a2", {"parentId": "c1",
                               "key": "Footprint", "value": "fp1"})])):
        p = _write(tmp_path, order + ".epcb2", _board_lines(attrs))
        ir = eprj3_parser.parse_project(p)
        pins = ir.get("pins") or []
        assert pins and all(x["pad_geometry"] == "unresolved"
                            for x in pins), (order, pins)
        assert any("ATTR Footprint 引用冲突" in
                   (x.get("pad_geometry_reason") or "") for x in pins), pins
        assert ir["stats"]["native_pads"] == 0
        assert ir["stats"]["native_pad_geometry_unresolved"] >= 1
        assert not any("x_mm" in x for x in pins), pins
    # 同 ID 高 ticket 是合法日志更新：应使用 fp2 中心 500mil -> 1500mil
    attrs = [_rec("ATTR", "a2", {"parentId": "c1",
                                 "key": "Footprint", "value": "fp1"},
                  ticket=1),
             _rec("ATTR", "a2", {"parentId": "c1",
                                 "key": "Footprint", "value": "fp2"},
                  ticket=2)]
    ir = eprj3_parser.parse_project(
        _write(tmp_path, "update.epcb2", _board_lines(attrs)))
    pins = ir.get("pins") or []
    assert pins and pins[0]["pad_geometry"] == "extracted", pins
    pads = ir.get("pads") or []
    assert pads and pads[0]["x_mil"] == 1500.0, pads
    assert ir["stats"]["native_pads"] == 1
    # Device 同 key 不同活跃 ATTR ID 冲突同样阻断（正控 fp1 有效）
    lines = _board_lines([
        _rec("ATTR", "a2", {"parentId": "c1",
                            "key": "Footprint", "value": "fp1"}),
        _rec("ATTR", "a3", {"parentId": "c1",
                            "key": "Device", "value": "dev1"}),
        _rec("ATTR", "a4", {"parentId": "c1",
                            "key": "Device", "value": "dev2"})])
    meta = _rec("META", "m1", {"attributes": {"Footprint": "fp1"}})
    lines.extend([_dh("dev1", "DEVICE"), meta,
                  _dh("dev2", "DEVICE"), meta])
    ir_dev = eprj3_parser.parse_project(
        _write(tmp_path, "dev_conflict.epcb2", lines))
    pins_dev = ir_dev.get("pins") or []
    assert pins_dev and all(x["pad_geometry"] == "unresolved"
                            for x in pins_dev), pins_dev
    assert any("ATTR Device 引用冲突" in
               (x.get("pad_geometry_reason") or "")
               for x in pins_dev), pins_dev


def test_duplicate_json_keys_block_positive_geometry(tmp_path):
    # 重复 docType：整行严格解析失败，文档不得给肯定坐标
    dup_head = ('{"type":"DOCHEAD","ticket":1}||'
                '{"uuid":"pcb1","docType":"PCB","docType":"PCB"}|')
    lines = _board_lines([_rec("ATTR", "a2", {"parentId": "c1",
                                             "key": "Footprint",
                                             "value": "fp1"})])
    lines[0] = dup_head
    p = _write(tmp_path, "dup_head.epcb2", lines)
    ir = eprj3_parser.parse_project(p)
    pins = ir.get("pins") or []
    assert any(d.get("strict_json_errors", 0) >= 1
               for d in ir["documents"]), ir["documents"]
    assert pins and all(x["pad_geometry"] == "unresolved"
                        for x in pins), pins
    assert any("重复 JSON 键" in (x.get("pad_geometry_reason") or "")
               for x in pins), pins
    # 重复 META.Footprint 键：DEVICE META 行解析失败，阻断绑定
    dup_meta = ('{"type":"META","ticket":5,"id":"m1"}||'
                '{"attributes":{"Footprint":"fp1",'
                '"Footprint":"fp-other"}}|')
    lines = _board_lines([
        _rec("ATTR", "a2", {"parentId": "c1",
                            "key": "Footprint", "value": "fp1"}),
        _rec("ATTR", "a3", {"parentId": "c1",
                            "key": "Device", "value": "dev1"})])
    # 放在段末尾，避免把 PAD_NET 归入 DEVICE 段
    lines.extend([_dh("dev1", "DEVICE"), dup_meta])
    p2 = _write(tmp_path, "dup_meta.epcb2", lines)
    ir2 = eprj3_parser.parse_project(p2)
    pins2 = ir2.get("pins") or []
    assert any(d.get("strict_json_errors", 0) >= 1
               for d in ir2["documents"]), ir2["documents"]
    assert pins2 and all(x["pad_geometry"] == "unresolved"
                         for x in pins2), pins2
    assert any("重复 JSON 键" in (x.get("pad_geometry_reason") or "")
               for x in pins2), pins2


def test_cross_format_uuid_and_mixed_nets(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    lines = _board_lines([_rec("ATTR", "a2", {
        "parentId": "c1", "key": "Footprint", "value": "fp1"})])
    # native NET LUX（PAD_NET 已引用）在混合工程中不能丢
    lines.insert(4, _rec("NET", '["NET","LUX"]', {}))
    _write(d, "board.epcb2", lines)
    # 旧 array .epru：DOCHEAD uuid=fp1 与 native FOOTPRINT 同 UUID
    arr = (json.dumps({"type": "DOCHEAD", "uuid": "fp1",
                       "docType": "PCB"}) + "\n" +
           json.dumps(["NET", "n1", "GND"]) + "\n")
    (d / "old.epru").write_text(arr, encoding="utf-8")
    ir = eprj3_parser.parse_project(d)
    pins = ir.get("pins") or []
    assert pins and all(x["pad_geometry"] == "unresolved"
                        for x in pins), pins
    assert any("多段冲突" in (x.get("pad_geometry_reason") or "")
               for x in pins), pins
    names = {n["name"] for n in ir.get("nets") or []}
    assert {"LUX", "GND"} <= names, names
    assert ir.get("geometry_complete") is False
