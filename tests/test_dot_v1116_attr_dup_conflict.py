"""v1.99.18（dot 02:38 Origin）：重复 ATTR ID 不同 Footprint 不再后写胜，组件降 unknown。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

REF = "a" * 32
REF2 = "c" * 32
PCB = "PCB/" + "b" * 32 + ".epcb"
LIB = f"FOOTPRINT/{REF}.efoo"


def test_duplicate_attr_id_conflicting_footprint_not_last_wins():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF2, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        {"type": "HEAD", "title": "Pkg_44", "uuid": REF},
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "dup.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    assert comp["footprint"] is None
    assert any("footprint" in r for r in comp["component_unknown_reasons"])


def test_duplicate_attr_id_across_parents_marks_both_unknown():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["COMPONENT", "e3", 0, 1, 200, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e5", 0, "e2", 3, 100, -80, "Designator", "U1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e6", 0, "e3", 3, 200, -80, "Designator", "U2", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e4", 0, "e3", 3, 200, -80, "Footprint", REF2, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "dup_parents.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
        ir = parser.parse_project(path)
    assert len(ir["components"]) == 2
    for comp in ir["components"]:
        assert comp["component_fields_status"] == "unknown"
        assert comp["footprint"] is None
        assert any("footprint" in r for r in comp["component_unknown_reasons"])
