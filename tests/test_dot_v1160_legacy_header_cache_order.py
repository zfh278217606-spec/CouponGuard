"""v1.99.60：1.6 库模板缓存不得被先前显式引用（版本不允许）污染，
后续合法 Device→Footprint 回退仍能独立校验库头版本。"""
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
ATTR = ["ATTR", "e4", 0, "e2", 3, 100, -80, None, None, 0, 0,
        "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0]


def _attr(ident, comp, field, value):
    a = list(ATTR)
    a[1], a[3], a[7], a[8] = ident, comp, field, value
    return a


def test_header_version_cache_not_polluted_by_earlier_explicit_component():
    board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["COMPONENT", "e3", 0, 1, 200, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        _attr("e5", "e2", "Footprint", REF),
        _attr("e6", "e2", "Designator", "U1"),
        _attr("e7", "e3", "Device", "d1"),
        _attr("e8", "e3", "Designator", "U2"),
        ["PAD_NET", "e2", "1", "GND", "e1", 0],
        ["PAD_NET", "e3", "1", "GND", "e1", 0],
    ]
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.6"],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    pj = {"devices": {"d1": {"attributes": {"Footprint": REF}}}}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "order.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(PCB, "\n".join(map(json.dumps, board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
            z.writestr("project.json", json.dumps(pj))
        ir = parser.parse_project(p)
    bs = ir.get("footprint_instance_pad_bindings", [])
    # 显式引用 e2 的 1.6 库头不被允许；仅 Device 回退 e3 合法。
    assert len(bs) == 1
    assert bs[0]["component_id"] == "e3"
    assert bs[0]["local_id"] == "e1"
    assert bs[0]["source_only_candidate"] is True
    assert bs[0]["geometry_complete"] is False
