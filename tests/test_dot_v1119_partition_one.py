"""v1.99.21（dot 02:38 Origin）：真实 1.8 COMPONENT partition=1/'1' 三例位置/层不旧回退。"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_component_partition_one_keeps_18_position_layer_angle():
    for part in (1, "1"):
        lines = [{"type": "DOCHEAD"}, {"type": "CANVAS"},
                 ["COMPONENT", "e1", part, 2, 1.25, 2.5, 90],
                 ["ATTR", "a2", "e1", "Designator", "R1"]]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.epru"
            p.write_text("\n".join(json.dumps(x) for x in lines),
                         encoding="utf-8")
            ir = parser.parse_project(p)
        c = ir["components"][0]
        assert c["layer"] == "BottomLayer"
        assert c["rotation"] == 90
        assert c["position_units"] == [1.25, 2.5]
