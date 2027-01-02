"""v1.99.80：DOCTYPE PCB 1.8 COMPONENT 第 9 字段仅许整数 0/1；
显式 bool/字符串/None 等形态保守 unknown，正常 0/1 行保持 extracted。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(tail):
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(["COMPONENT", "e1", 0, 1, 10, 20, 0,
                    {"Group ID": "", "Reuse Block": ""}, tail]),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "bad_tail.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_component_tail_must_be_int_zero_or_one():
    for good in (0, 1):
        ir = _ir(good)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "extracted"
        assert "malformed_component_tail" not in \
            c["component_unknown_reasons"]
    for bad in (True, "1", None, 2):
        ir = _ir(bad)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "unknown", bad
        assert "malformed_component_tail" in \
            c["component_unknown_reasons"], bad
        assert c["position_units"] == [10.0, 20.0]
        assert c["layer_code"] == 1
        assert ir.get("geometry_complete") is False
