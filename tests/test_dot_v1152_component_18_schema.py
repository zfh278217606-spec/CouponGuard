"""v1.99.52（dot 02:38 真实 940 件）：1.8 COMPONENT 9/10 字段按结构定类，
非整数 partition / signed angle / 非法 layer 不再回退旧索引读错 x/y。"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _parse(part, layer, x, y, angle):
    lines = [
        {"type": "DOCHEAD"}, {"type": "CANVAS"},
        ["COMPONENT", "e265", part, layer, x, y, angle,
         {"Unique ID": "u"}, 0],
        ["ATTR", "a1", "e265", "Designator", "U1"],
        ["ATTR", "a2", "e265", "Footprint",
         "830bc9be52a34115ae51e48811587019"],
    ]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.epru"
        p.write_text("\n".join(json.dumps(z) for z in lines),
                     encoding="utf-8")
        ir = parser.parse_project(p)
    return ir["components"][0]


def test_18_component_schema_by_structure_not_restrictive_values():
    c = _parse(0, 1, 100, 2, 45)
    assert c["component_fields_status"] == "extracted"
    assert c["position_units"] == [100.0, 2.0]
    assert c["position"] == [2.54, 0.0508]
    assert c["rotation"] == 45.0 and c["layer"] == "TopLayer"

    c = _parse("4", 1, 100, 1, 0)
    assert c["component_fields_status"] == "extracted"
    assert c["position_units"] == [100.0, 1.0]
    assert c["position"] == [2.54, 0.0254]
    assert c["rotation"] == 0.0 and c["layer"] == "TopLayer"

    c = _parse(0, 1, 100, 1, -90)
    assert c["component_fields_status"] == "extracted"
    assert c["rotation"] == 270.0

    c = _parse(0, 99, 100, 1, 0)
    assert c["component_fields_status"] == "unknown"
    assert "malformed_layer" in c["component_unknown_reasons"]
    assert c["position_units"] == [100.0, 1.0]
    assert c["position"] == [2.54, 0.0254]
    assert c["rotation"] == 0.0
    assert c["layer"] is None and c["layer_code"] is None
