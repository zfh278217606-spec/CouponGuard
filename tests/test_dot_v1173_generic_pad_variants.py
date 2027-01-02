"""v1.99.73（dot 02:41 P1）：PAD 层候选/孔字段/坐标形态变化都只能
输出 generic epro-footprint-pad-binding；不得输出 PTH 类型或抄写层号。"""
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


def _build(pad_fields):
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
    ]
    lib = [["DOCTYPE", "FOOTPRINT", "1.8"], pad_fields]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "generic_pad.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        return parser.parse_project(path)


def test_pad_layer_hole_and_coordinate_variants_are_generic_only():
    # 层候选 1/2/12/99；孔 None/20/-1/"bad"；坐标一处 "bad"。
    cases = [
        [1, None, 0, 0],
        [2, None, 0, 0],
        [12, None, 0, 0],
        [99, None, 0, 0],
        [1, 20, 0, 0],
        [1, -1, 0, 0],
        [1, "bad", 0, 0],
        [1, None, "bad", 0],
    ]
    for layer, hole, px, py in cases:
        pad = ["PAD", "e6", 0, "", layer, "1", px, py, 0, hole,
               ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None,
               None, None, 0]
        ir = _build(pad)
        bs = ir.get("footprint_instance_pad_bindings") or []
        assert len(bs) == 1, (layer, hole, px, py)
        b = bs[0]
        assert b["layout"] == "epro-footprint-pad-binding"
        assert "kind" not in b
        assert "epro-footprint-pth-candidate" not in json.dumps(b)
        assert "layer_code" not in b and "layer" not in b
        assert b["source_only_candidate"] is True
        assert b["geometry_complete"] is False
        assert b["hole_classification_unknown"] is True
        assert b["number"] == "1" and b["net"] == "GND"
        if px == "bad":
            assert "local_x_units" not in b and "local_y_units" not in b
        else:
            assert b["local_x_units"] == px and b["local_y_units"] == py
        assert not ir.get("pads") and not ir.get("vias")
        assert ir.get("geometry_complete") is False
