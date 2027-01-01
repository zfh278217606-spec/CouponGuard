"""v1.99.16（dot 02:38 Origin）：.efoo 库 ID 用 bare UUID、读取 HEAD title/name，修复 join 0。"""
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


def test_efoo_bare_id_and_head_title_join():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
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
        path = Path(tmp) / "pth.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    fp = ir["footprints"][0]
    assert fp["id"] == REF
    assert fp["name"] == "Pkg_44"
    assert fp["status"] == "extracted"
    assert fp["document"] == LIB
    assert ir["components"][0]["footprint"] == REF
