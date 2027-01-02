"""v1.99.84：公开 940 条真实 1.8 COMPONENT 最长 len10；len>10 的多余
字段即使为 None 也必须保守 unknown，len10 正常行保持 extracted。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(extra):
    row = ["COMPONENT", "e1", 0, 1, 10, 20, 0,
           {"Group ID": "", "Reuse Block": ""}, 0, None] + extra
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(row),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "extra.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_component_extra_fields_beyond_tenth_are_unknown():
    ir = _ir([])
    c = next(x for x in ir["components"] if x.get("doc_kind") == "pcb")
    assert c["component_fields_status"] == "extracted"
    assert "malformed_component_extra_fields" not in \
        c["component_unknown_reasons"]
    for extra in ([None], ["x"], [0, None]):
        ir = _ir(extra)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "unknown", extra
        assert "malformed_component_extra_fields" in \
            c["component_unknown_reasons"], extra
        assert c["position_units"] == [10.0, 20.0]
        assert c["layer_code"] == 1
        assert ir.get("geometry_complete") is False
