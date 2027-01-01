"""v0.53 dot 02:00 native 封装实例焊盘几何修复。

dot 2026-12-30 02:00 回报（b190714）：72×92 真板
FOOTPRINT 局部 PAD 独立 join 184/184，底层先镜像 Y
再 CCW 旋转中心误差 ≤0.1mil（不镜像仅 124/184、
最大 700mil），pad 角=(angle-β) mod 360；旧
400×100 顶层 40/40 无镜像（全 0°）。裸局部 id
跨封装复用（110 个（封装,id）只有 59 个裸 id），
不能裸 id 去重。样本为合成记录，不宣称真实提取率；
COMPONENT 几何字段名（x/y/angle/layerId）待 dot
复跑确认，缺失时 unresolved 灰灯不猜。
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def _rec(rtype, rid, inner, ticket=1):
    head = {"type": rtype, "ticket": ticket}
    if rid is not None:
        head["id"] = rid
    return json.dumps(head) + "||" + json.dumps(inner) + "|"


def _dochead(uuid, doc_type):
    return _rec("DOCHEAD", None, {"uuid": uuid, "docType": doc_type})


def _local_pad(num, u, v, beta=0, **kw):
    inner = {"num": num, "centerX": u, "centerY": v,
             "padAngle": beta,
             "defaultPad": {"padType": "RECT", "width": 40,
                            "height": 20},
             "hole": {"holeType": "ROUND", "width": 12,
                      "height": 12},
             "plated": True, "padOffsetX": 0, "padOffsetY": 0,
             "layerId": 12}
    inner.update(kw)
    return inner


def _board_lines(comp_inner, pads_by_fp, extra=(), *,
                 fp_type="FOOTPRINT", dev_type="DEVICE", dev_uuid="dev1"):
    """pads_by_fp: {fp_uuid: [(pad_id, inner), ...]}"""
    lines = [_dochead("pcb1", "PCB"),
             _rec("COMPONENT", "c1", comp_inner),
             _rec("ATTR", "a1", {"parentId": "c1",
                                 "key": "Designator",
                                 "value": "U3"}),
             _rec("ATTR", "a2", {"parentId": "c1",
                                 "key": "Footprint",
                                 "value": "fp1"}),
             _rec("ATTR", "a3", {"parentId": "c1",
                                 "key": "Device",
                                 "value": "dev1"}),
             _rec("NET", '["NET","LUX"]', {})]
    lines.extend(extra)
    for fp_uuid, pads in pads_by_fp.items():
        lines.append(_dochead(fp_uuid, fp_type))
        for pad_id, inner in pads:
            lines.append(_rec("PAD", pad_id, inner))
    lines.append(_dochead(dev_uuid, dev_type))
    lines.append(_rec("META", "m1",
                      {"attributes": {"Footprint": "fp1"}}))
    return lines


def _board(tmp_path, comp_inner, pads_by_fp, extra=()):
    lines = _board_lines(comp_inner, pads_by_fp, extra)
    doc = tmp_path / "b.epcb2"
    doc.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(doc)


def _pin_net(pin="1", pad_id="p1"):
    return _rec("PAD_NET", f'["PAD_NET","c1","{pin}","{pad_id}"]',
                {"padNet": "LUX"})


def test_bottom_mirror_y_then_rotate(tmp_path):
    # dot U3 pin1 例：底层 angle90，局部 (-300,-150)mil
    # -> 镜像 Y (-300,+150) -> CCW (-150,-300)mil
    ir = _board(
        tmp_path,
        {"x": 1000, "y": 2000, "angle": 90, "layerId": 2},
        {"fp1": [("p1", _local_pad("1", -300, -150))]},
        extra=[_pin_net()])
    assert len(ir["pads"]) == 1
    pad = ir["pads"][0]
    assert (pad["x_mil"], pad["y_mil"]) == (850.0, 1700.0)
    assert pad["angle"] == 90
    # v1.73：本地 PTH PAD.layerId=12（MULTI）为有效物理层，元件侧另记
    assert pad["layer_code"] == 12
    assert pad["component_layer_code"] == 2
    assert pad["pad_layer_code"] == 12
    assert pad["pad_layer_source"] == "local_layerId"
    assert pad["net"] == "LUX" and pad["designator"] == "U3"
    assert pad["hole_diameter_mm"] == round(12 * 0.0254, 6)
    assert pad["geometry_unverified"] == []
    assert ir["stats"]["native_pads"] == 1
    assert ir["stats"]["native_pad_geometry_unresolved"] == 0
    assert ir["geometry_complete"] is False  # LINE/VIA 仍未提取
    # 封装母版 PAD 不进提取率分母
    assert "PAD" not in ir["stats"]["extraction_by_type"]


def test_bottom_pad_angle_subtracts_beta(tmp_path):
    # dot Q1 例：底层 angle90、padAngle270 -> 180°
    ir = _board(
        tmp_path,
        {"x": 0, "y": 0, "angle": 90, "layerId": 2},
        {"fp1": [("p1", _local_pad("1", -100, 0, beta=270))]},
        extra=[_pin_net()])
    assert ir["pads"][0]["angle"] == 180


def test_top_no_mirror_and_nonzero_angle_flagged(tmp_path):
    ir = _board(
        tmp_path,
        {"x": 500, "y": 500, "angle": 0, "layerId": 1},
        {"fp1": [("p1", _local_pad("1", 0, -66.93))]},
        extra=[_pin_net()])
    pad = ir["pads"][0]
    assert (pad["x_mil"], pad["y_mil"]) == (500.0, 433.07)
    assert pad["geometry_unverified"] == []
    # 顶层非零角未实证：坐标照算但标未验证 + unknowns 灰项
    ir2 = _board(
        tmp_path,
        {"x": 500, "y": 500, "angle": 45, "layerId": 1},
        {"fp1": [("p1", _local_pad("1", 0, -66.93))]},
        extra=[_pin_net()])
    assert ir2["pads"][0]["geometry_unverified"] == [
        "top_nonzero_angle_unverified"]
    assert ir2["stats"]["native_pad_geometry_unverified"] == 1
    assert any(u["field"] == "native_pad_geometry"
               for u in ir2["unknowns"])


def test_bare_pad_id_reuse_across_footprints(tmp_path):
    # 同一裸 id "p1" 在两个封装段各一份，归约不互相覆盖；
    # 实例只认 ATTR 指向的 fp1 段
    ir = _board(
        tmp_path,
        {"x": 0, "y": 0, "angle": 0, "layerId": 2},
        {"fp1": [("p1", _local_pad("1", -300, -150))],
         "fp2": [("p1", _local_pad("1", 999, 999))]},
        extra=[_pin_net()])
    assert len(ir["pads"]) == 1
    assert (ir["pads"][0]["x_mil"],
            ir["pads"][0]["y_mil"]) == (-300.0, 150.0)


def test_unresolved_cases_stay_grey(tmp_path):
    # num 对不上 -> unresolved，不带 pads 键冒充查过
    ir = _board(
        tmp_path,
        {"x": 0, "y": 0, "angle": 0, "layerId": 2},
        {"fp1": [("p1", _local_pad("9", 0, 0))]},
        extra=[_pin_net()])
    assert "pads" not in ir
    assert ir["pins"][0]["pad_geometry"] == "unresolved"
    assert ir["stats"]["native_pad_geometry_unresolved"] == 1
    assert any(u["field"] == "native_pad_geometry"
               for u in ir["unknowns"])
    # COMPONENT 几何字段缺失 -> 同样 unresolved，不猜 0
    ir2 = _board(
        tmp_path, {},
        {"fp1": [("p1", _local_pad("1", 0, 0))]},
        extra=[_pin_net()])
    assert "pads" not in ir2
    assert ir2["stats"]["native_pad_geometry_unresolved"] == 1


def test_device_footprint_mismatch_blocks(tmp_path):
    lines = [_dochead("pcb1", "PCB"),
             _rec("COMPONENT", "c1",
                  {"x": 0, "y": 0, "angle": 0, "layerId": 2}),
             _rec("ATTR", "a2", {"parentId": "c1",
                                 "key": "Footprint",
                                 "value": "fp1"}),
             _rec("ATTR", "a3", {"parentId": "c1",
                                 "key": "Device",
                                 "value": "dev1"}),
             _rec("NET", '["NET","LUX"]', {}),
             _pin_net(),
             _dochead("fp1", "FOOTPRINT"),
             _rec("PAD", "p1", _local_pad("1", 0, 0)),
             _dochead("dev1", "DEVICE"),
             _rec("META", "m1",
                  {"attributes": {"Footprint": "fp-other"}})]
    doc = tmp_path / "b.epcb2"
    doc.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(doc)
    assert "pads" not in ir
    assert ir["stats"]["device_footprint_mismatch"] == 1
    assert ir["stats"]["native_pad_geometry_unresolved"] == 1


def _library_case(tmp_path, extra=(), packaged=False, **kwargs):
    """Q66 合成实例。让错误类型也带齐 PAD/META，以排除字段缺失的干扰。"""
    lines = _board_lines(
        {"x": 100, "y": 200, "angle": 0, "layerId": 1},
        {"fp1": [("p1", _local_pad("1", 10, 20))]}, extra=[_pin_net()],
        **kwargs)
    if packaged:
        doc = tmp_path / "b.epro2"
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("board.epru", "\n".join(lines))
            if extra:
                z.writestr("library.epru", "\n".join(extra))
    else:
        doc = tmp_path / "b.epcb2"
        doc.write_text("\n".join([*lines, *extra]), encoding="utf-8")
    return eprj3_parser.parse_project(doc)


def _assert_unbound(ir, role):
    assert ir["stats"]["native_pads"] == 0
    assert ir["stats"]["native_pad_geometry_unresolved"] == 1
    assert "pads" not in ir
    pin, = ir["pins"]
    assert pin["net"] == "LUX" and pin["pad_geometry"] == "unresolved"
    assert role in pin["pad_geometry_reason"]
    assert "x_mm" not in pin and "y_mm" not in pin
    assert any(u["field"] == "native_pad_geometry" for u in ir["unknowns"])
    assert ir["geometry_complete"] is False
    assert ir["extraction_completeness"]["geometry"] is False


def test_library_doc_type_must_match_role(tmp_path):
    for packaged in (False, True):
        for kind in ("SYMBOL", None, ["DEVICE"]):
            _assert_unbound(_library_case(tmp_path, fp_type=kind,
                                           packaged=packaged), "FOOTPRINT")
            _assert_unbound(_library_case(tmp_path, dev_type=kind,
                                           packaged=packaged), "DEVICE")


def test_duplicate_library_uuid_even_across_members(tmp_path):
    for packaged in (False, True):
        for uuid, role in (("dev1", "DEVICE"), ("fp1", "FOOTPRINT")):
            for kind in (role, "SYMBOL"):
                ir = _library_case(tmp_path, extra=[_dochead(uuid, kind)],
                                   packaged=packaged)
                _assert_unbound(ir, role)


def test_unrelated_duplicate_does_not_block_unique_library_pair(tmp_path):
    extra = [_dochead("other", "DEVICE"), _dochead("other", "SYMBOL")]
    ir = _library_case(tmp_path, extra=extra, packaged=True)
    assert ir["stats"]["native_pads"] == 1
    assert ir["stats"]["native_pad_geometry_unresolved"] == 0
    assert (ir["pads"][0]["x_mil"], ir["pads"][0]["y_mil"]) == (110, 220)
    assert ir["geometry_complete"] is False


def test_explicit_device_ref_cannot_fall_back_to_footprint(tmp_path):
    _assert_unbound(_library_case(tmp_path, dev_uuid="other"), "DEVICE")


def test_later_matching_meta_cannot_hide_device_conflict(tmp_path):
    conflict = _rec("META", "m2", {"attributes": {"Footprint": "other"}})
    matching = _rec("META", "m3", {"attributes": {"Footprint": "fp1"}})
    for extra in ([conflict, matching], [matching, conflict]):
        ir = _library_case(tmp_path, extra=extra)
        _assert_unbound(ir, "DEVICE")
        assert ir["stats"]["device_footprint_mismatch"] == 1


def test_unresolved_library_in_mixed_project_stays_incomplete(tmp_path):
    _library_case(tmp_path, dev_type="SYMBOL", packaged=True)
    doc = tmp_path / "b.epro2"
    with zipfile.ZipFile(doc, "a") as z:
        z.writestr("array.epru", '{"type":"DOCHEAD","docType":"PCB"}\n'
                                 '{"type":"CANVAS"}\n')
    _assert_unbound(eprj3_parser.parse_project(doc), "DEVICE")
