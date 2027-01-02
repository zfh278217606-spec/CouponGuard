"""v1.99.82：公开 11 条 len10 真实 1.8 COMPONENT 第 10 字段均为 None；
显式非 None 的额外尾字段必须保守 unknown，None 保持 extracted。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(tenth):
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(["COMPONENT", "e1", 0, 1, 10, 20, 0,
                    {"Group ID": "", "Reuse Block": ""}, 0, tenth]),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "bad_tail10.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_component_tenth_field_must_be_none():
    ir = _ir(None)
    c = next(x for x in ir["components"] if x.get("doc_kind") == "pcb")
    assert c["component_fields_status"] == "extracted"
    assert "malformed_component_tail10" not in \
        c["component_unknown_reasons"]
    for bad in (0, 1, "x", True):
        ir = _ir(bad)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "unknown", bad
        assert "malformed_component_tail10" in \
            c["component_unknown_reasons"], bad
        assert c["position_units"] == [10.0, 20.0]
        assert c["layer_code"] == 1
        assert ir.get("geometry_complete") is False
