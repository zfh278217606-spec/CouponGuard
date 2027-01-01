"""v1.99.62：重复 project.json 成员不得后写覆盖 Device→Footprint 映射；
发出重复成员警告并保持无 source-only 绑定（保灰）。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

REF = "a" * 32
PCB = "PCB/" + "b" * 32 + ".epcb"
LIB = f"FOOTPRINT/{REF}.efoo"


def test_duplicate_project_json_member_refuses_last_wins_mapping():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Device", "d1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e5", 0, "e2", 3, 100, -80, "Designator", "U1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e1", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    pj1 = {"devices": {"d1": {"attributes": {"Footprint": REF}}}}
    pj2 = {"devices": {"d1": {"attributes": {
        "Footprint": "c" * 32}}}}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "dup_project.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
            z.writestr("project.json", json.dumps(pj1))
            z.writestr("project.json", json.dumps(pj2))
        ir = parser.parse_project(p)
    assert ir.get("footprint_instance_pad_bindings", []) == []
    assert any("成员名重复" in w["message"] and "project.json" in w["message"]
               for w in ir.get("warnings", []))
    assert ir.get("geometry_complete") is False
