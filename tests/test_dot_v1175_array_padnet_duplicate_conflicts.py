"""v1.99.77：数组 PAD_NET 重复/冲突（同 local_id 重复行或不同网络/引脚）
必须保守拒绝该组件 source-only 绑定，不能后写胜覆盖物理网络。"""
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


def _ir(padnets):
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
    ] + padnets
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "padnet_dup.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        return parser.parse_project(path)


def test_duplicate_identical_padnet_rejected():
    ir = _ir([["PAD_NET", "e2", "1", "GND", "e6", 0],
              ["PAD_NET", "e2", "1", "GND", "e6", 0]])
    assert ir.get("footprint_instance_pad_bindings", []) == []
    assert ir.get("geometry_complete") is False


def test_conflicting_padnet_net_or_pin_rejected():
    ir1 = _ir([["PAD_NET", "e2", "1", "GND", "e6", 0],
               ["PAD_NET", "e2", "1", "VCC", "e6", 0]])
    assert ir1.get("footprint_instance_pad_bindings", []) == []
    ir2 = _ir([["PAD_NET", "e2", "1", "GND", "e6", 0],
               ["PAD_NET", "e2", "2", "GND", "e6", 0]])
    assert ir2.get("footprint_instance_pad_bindings", []) == []
    assert ir1.get("geometry_complete") is False
    assert ir2.get("geometry_complete") is False
