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


def _board(tmp_path, comp_inner, pads_by_fp, extra=()):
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
        lines.append(_dochead(fp_uuid, "FOOTPRINT"))
        for pad_id, inner in pads:
            lines.append(_rec("PAD", pad_id, inner))
    lines.append(_dochead("dev1", "DEVICE"))
    lines.append(_rec("META", "m1",
                      {"attributes": {"Footprint": "fp1"}}))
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
    assert pad["layer_code"] == 2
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
