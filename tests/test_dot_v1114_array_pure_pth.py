"""v1.99.15（dot 02:04 Kraken）：纯 PTH 阵列库（无 VIA）source-only 44 类候选，不冒充几何/铜环。"""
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


def test_pure_pth_footprint_emits_source_only_candidates():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
        ["PAD_NET", "e2", "", "", "e99", 0],
        ["PAD_NET", "e2", "", "", "e98", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pth.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    pads = ir.get("footprint_instance_pad_bindings", [])
    assert len(pads) == 1
    p = pads[0]
    assert p["number"] == "1" and p["net"] == "GND"
    assert p["source_only_candidate"] is True
    assert p["layout"] == "epro-footprint-pad-binding"
    assert "kind" not in p
    assert "epro-footprint-pth-candidate" not in json.dumps(p)
    assert p["local_x_units"] == 0 and p["local_y_units"] == 0
    assert p["geometry_complete"] is False
    assert p["hole_classification_unknown"] is True
    assert "layer_code" not in p and "layer" not in p
    assert not ir["vias"]
    assert not ir["pads"]
    assert ir["geometry_complete"] is False



def test_nonempty_number_unmapped_placeholder_blocks_binding():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
        ["PAD_NET", "e2", "2", "", "e97", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pth_neg.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    assert ir.get("footprint_instance_pad_bindings", []) == []


def test_mixed_via_and_pad_footprint_emits_generic_pad_binding():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
        ["PAD_NET", "e2", "e7", "GND", "e7", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["VIA", "e7", 0, "", "", 0, 0, 20, 40, 0, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "mixed.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    pads = ir.get("footprint_instance_pad_bindings", [])
    assert len(pads) == 1
    assert pads[0]["local_id"] == "e6" and pads[0]["number"] == "1"
    assert pads[0]["source_only_candidate"] is True
    assert pads[0]["hole_classification_unknown"] is True
    assert ir["geometry_complete"] is False


def test_mixed_via_pad_missing_via_link_blocks_pad_binding():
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
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["VIA", "e7", 0, "", "", 0, 0, 20, 40, 0, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "mixed_neg.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    assert ir.get("footprint_instance_pad_bindings", []) == []
