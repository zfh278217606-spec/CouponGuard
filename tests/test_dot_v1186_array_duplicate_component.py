"""v1.99.87：数组 PCB 原始 COMPONENT 同 id 重复时整批不输出源
PAD 绑定（保守拒绝），唯一 COMPONENT 的正控仍输出 generic binding。"""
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


def _ir(duplicate):
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", "GND", "e6", 0],
    ]
    if duplicate:
        board.insert(2, ["COMPONENT", "e2", 0, 1, 120, -60, 0,
                         {"Group ID": "", "Reuse Block": ""}, 0])
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "dup_arm.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        return parser.parse_project(path)


def test_duplicate_array_component_rejects_whole_batch():
    good = _ir(False)
    assert len(good.get("footprint_instance_pad_bindings", [])) >= 1
    assert good.get("geometry_complete") is False
    bad = _ir(True)
    assert bad.get("footprint_instance_pad_bindings", []) == []
    assert bad.get("geometry_complete") is False
