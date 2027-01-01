"""v1.99.11（dot 02:04 Kraken 根因）：1.8 COMPONENT 7 字段与 len22 ATTR XY=null 合法布局。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def test_epru_18_component_positional_and_len22_attr_null_xy(tmp_path):
    attr_fp = ["ATTR", "a1", 0, "e1", 4, None, None, "Footprint",
               "R0805"] + [0] * 13
    assert len(attr_fp) == 22
    lines = [
        {"type": "DOCHEAD"},
        {"type": "CANVAS"},
        ["COMPONENT", "e1", 0, 1, 0, 0, 0],
        attr_fp,
        ["ATTR", "a2", "e1", "Designator", "R1"],
        ["ATTR", "a3", "e1", "Value", "10k"],
    ]
    p = tmp_path / "k.epru"
    p.write_text("\n".join(json.dumps(x) for x in lines),
                 encoding="utf-8")
    ir = eprj3_parser.parse_project(p)
    comp = ir["components"][0]
    assert comp["layer"] == "TopLayer"
    assert comp["position"] == [0, 0]
    assert comp["position_units"] == [0, 0]
    assert comp["footprint"] == "R0805"
    assert comp["designator"] == "R1"
    assert comp["value"] == "10k"
    assert comp["footprint_ref"] == "R0805"
