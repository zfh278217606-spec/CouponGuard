"""v1.99.20（dot 02:38 Origin）：重复 PAD ID 冲突先于 resolved，封装降 unknown。"""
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


def test_duplicate_pad_id_conflict_marks_footprint_unknown():
    board = [["DOCTYPE", "PCB", "1.8"]]
    pad = ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
           ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0]
    pad2 = list(pad)
    pad2[10] = ["RECT", 80, 40]
    lib = [["DOCTYPE", "FOOTPRINT", "1.8"],
           {"type": "HEAD", "title": "Pkg_44", "uuid": REF}, pad, pad2]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "duppad.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    fp = ir["footprints"][0]
    assert fp["status"] == "unknown"
    assert "duplicate_pad_id_conflict" in fp["unknown_reasons"]
