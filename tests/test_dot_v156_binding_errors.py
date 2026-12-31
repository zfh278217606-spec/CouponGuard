"""v1.56（dot 01:04）：库/绑定关键记录坏行保守阻断旧坐标。

- 高 ticket 坏语法/非对象 PAD、META、DOCHEAD 不再让低 ticket 旧有效
  PAD 坐标绑定；
- 低 ticket 坏行后合法更高 ticket 也保守灰（不猜）；
- 无关 TEXT 坏行不影响合法 PAD 绑定（负控保留）。
"""
import json
import sys
import tempfile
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


BASE = [
    _dh("pcb1", "PCB"),
    _rec("COMPONENT", "c1", {"x": 1000, "y": 0, "angle": 0,
                             "layerId": 1}),
    _rec("ATTR", "a1", {"parentId": "c1", "key": "Designator",
                        "value": "U1"}),
    _rec("ATTR", "a2", {"parentId": "c1", "key": "Footprint",
                        "value": "fp1"}),
    _rec("ATTR", "a3", {"parentId": "c1", "key": "Device",
                        "value": "dev1"}),
    _rec("PAD_NET", '["PAD_NET","c1","1","p1"]', {"padNet": "LUX"}),
    _dh("fp1", "FOOTPRINT"), _rec("PAD", "p1", _pad("1", 0)),
    _dh("dev1", "DEVICE"),
    _rec("META", "m1", {"attributes": {"Footprint": "fp1"}}),
]


def _parse(td, name, lines):
    p = Path(td) / f"{name}.epcb2"
    p.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(p)


def test_bad_pad_meta_dochead_block_old_coords():
    cases = {
        "bad_pad_high": BASE + [
            '{"type":"PAD","ticket":2,"id":"p1"}||{"centerX":0|'],
        "bad_meta": BASE + [
            '{"type":"META","ticket":2,"id":"m2"}||{bad|'],
        "bad_dochead": BASE + [
            '{"type":"DOCHEAD","ticket":9}||{"uuid":"fp1"|'],
        "bad_pad_low_then_valid": [
            '{"type":"PAD","ticket":0,"id":"p1"}||{bad|',
        ] + BASE,
    }
    with tempfile.TemporaryDirectory() as td:
        for name, lines in cases.items():
            ir = _parse(td, name, lines)
            pins = ir.get("pins") or []
            assert pins, (name, ir.get("warnings"))
            assert all(x["pad_geometry"] == "unresolved"
                       for x in pins), (name, pins)
            assert ir["stats"]["native_pads"] == 0, (name, ir["stats"])


def test_unrelated_bad_text_is_negative_control():
    lines = BASE + [
        '{"type":"TEXT","ticket":2,"id":"t1"}||{"x":|']
    with tempfile.TemporaryDirectory() as td:
        ir = _parse(td, "bad_text", lines)
        pins = ir.get("pins") or []
        assert pins and pins[0]["pad_geometry"] == "extracted", pins
        assert ir["stats"]["native_pads"] == 1, ir["stats"]
