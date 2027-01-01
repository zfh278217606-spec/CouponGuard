"""v1.99.56：legacy Device→Footprint 回退正向与保守负控（无显式引用才回退）。"""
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


def _run(extra_attr=None, padnet=None, lib=None, duplicate_device=False):
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Device", "d1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e5", 0, "e2", 3, 100, -80, "Designator", "U1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
    ]
    if duplicate_device:
        board.append(["ATTR", "e6", 0, "e2", 3, 100, -80, "Device", "d2",
                      0, 0, "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0])
    if extra_attr is not None:
        board.append(extra_attr)
    board.extend(padnet if padnet is not None else [
        ["PAD_NET", "e2", "1", "GND", "e1", 0]])
    lib = lib if lib is not None else [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    pj = {"devices": {"d1": {"attributes": {"Footprint": REF}},
                      "d2": {"attributes": {"Footprint": REF}}}}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
            z.writestr("project.json", json.dumps(pj))
        return parser.parse_project(p)


def test_device_unique_footprint_positive_source_only():
    ir = _run()
    bs = ir.get("footprint_instance_pad_bindings", [])
    assert len(bs) == 1
    assert bs[0]["footprint_document"] == LIB
    assert bs[0]["source_only_candidate"] is True
    assert bs[0]["geometry_complete"] is False
    assert "_project_devices" not in (ir.get("archive") or {})


def test_device_fallback_negative_controls_stay_empty():
    # 显式 Footprint 存在（即使坏引用）不得回退 Device 映射。
    explicit = _run(extra_attr=["ATTR", "e3", 0, "e2", 3, 100, -80,
                                  "Footprint", "f" * 32, 0, 0,
                                  "default", 45, 6, 0, 0, 3, 450,
                                  0, 0, 0, 0])
    assert explicit.get("footprint_instance_pad_bindings", []) == []
    # 重复 Device 引用 → 不回退。
    assert _run(duplicate_device=True).get(
        "footprint_instance_pad_bindings", []) == []
    # 缺 PAD_NET / 矛盾 PAD_NET → 不回退。
    assert _run(padnet=[]).get(
        "footprint_instance_pad_bindings", []) == []
    assert _run(padnet=[
        ["PAD_NET", "e2", "1", "GND", "e1", 0],
        ["PAD_NET", "e2", "1", "VCC", "e1", 0]]).get(
        "footprint_instance_pad_bindings", []) == []
    # 库内重复 PAD 本地 ID → 模板拒收。
    dup_lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    assert _run(lib=dup_lib).get(
        "footprint_instance_pad_bindings", []) == []
