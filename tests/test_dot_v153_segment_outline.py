"""v1.53（dot 00:43）：板框只读 PCB 段记录，正常 LAYER 不误灰，
同文件多个显式 PCB 段按多板保守灰。

- LAYER layerId=11 是层定义，不再被当作板框层非 POLY 记录；
- 同文件内嵌 FOOTPRINT 库段的局部 POLY layer11 / LINE 不污染板框；
- 同文件两个显式 PCB DOCHEAD 段不合并包围盒，报多板段灰。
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


def _poly(rid, path, layer=11, ticket=2):
    return _rec("POLY", rid, {"layerId": layer, "path": path}, ticket)


SQUARE = [0, 0, "L", 1000, 0, "L", 1000, 1000, "L", 0, 1000,
          "L", 0, 0]


def test_normal_layer_layerid11_not_misgrey():
    lines = [_dh("pcb1", "PCB"),
             _rec("LAYER", "ly1", {"layerId": 11, "use": True,
                                   "name": "MultiLayer"}),
             _poly("o1", SQUARE)]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "layer11.epru"
        p.write_text("\n".join(lines), encoding="utf-8")
        ir = eprj3_parser.parse_project(p)
        assert abs(ir["board"]["width_mm"] - 25.4) < 1e-9, ir["board"]
        assert not any("非 POLY" in w["message"]
                       for w in ir["warnings"]), ir["warnings"]


def test_embedded_footprint_segment_does_not_pollute_outline():
    lines = [_dh("pcb1", "PCB"),
             _poly("o1", SQUARE),
             _dh("fp1", "FOOTPRINT"),
             # 库段局部板框层大 POLY 与 LINE 不得污染 PCB 板框
             _poly("libpoly", ["R", 0, 0, 9000, 9000, 0, 0]),
             _rec("LINE", "libline", {"layerId": 11, "startX": 0,
                                      "startY": 0, "endX": 9000,
                                      "endY": 0})]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "embedded.epcb2"
        p.write_text("\n".join(lines), encoding="utf-8")
        ir = eprj3_parser.parse_project(p)
        assert abs(ir["board"]["width_mm"] - 25.4) < 1e-9, ir["board"]
        assert abs(ir["board"]["height_mm"] - 25.4) < 1e-9, ir["board"]
        assert not any("板框" in w["message"]
                       for w in ir["warnings"]), ir["warnings"]


def test_two_explicit_pcb_segments_grey():
    lines = [_dh("pcb1", "PCB"),
             _poly("o1", ["R", 0, 0, 1000, 1000, 0, 0]),
             _dh("pcb2", "PCB"),
             _poly("o2", ["R", 0, 0, 2000, 2000, 0, 0])]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "twopcb.epru"
        p.write_text("\n".join(lines), encoding="utf-8")
        ir = eprj3_parser.parse_project(p)
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("未明确选板" in w["message"]
                   for w in ir["warnings"]), ir["warnings"]
