"""v1.99.61：库内 PAD 局部坐标单位畸形时不写 local_x/y（不编造几何），
仍只保留 source-only 身份且 geometry_complete=false。"""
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


def test_malformed_pad_local_offset_omitted_not_fabricated():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e5", 0, "e2", 3, 100, -80, "Designator", "U1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e1", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e1", 0, "", 12, "1", "bad", 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "bad_local.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(p)
    bs = ir.get("footprint_instance_pad_bindings", [])
    assert len(bs) == 1
    b = bs[0]
    assert b["component_id"] == "e2" and b["local_id"] == "e1"
    assert b["number"] == "1" and b["net"] == "GND"
    assert "local_x_units" not in b and "local_y_units" not in b
    assert b["source_only_candidate"] is True
    assert b["geometry_complete"] is False
    assert "layer_code" not in b
