"""v1.99.85：真实 1.7/1.8 COMPONENT 为 9/10 字段；DOCTYPE 1.8 下
少于 9 字段的截断行必须保守 unknown，9 字段正常行保持 extracted。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(row):
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(row),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "truncated.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_doctype18_truncated_component_rows_are_unknown():
    good = ["COMPONENT", "e1", 0, 1, 10, 20, 0,
            {"Group ID": "", "Reuse Block": ""}, 0]
    ir = _ir(good)
    c = next(x for x in ir["components"] if x.get("doc_kind") == "pcb")
    assert c["component_fields_status"] == "extracted"
    assert "malformed_component_truncated" not in \
        c["component_unknown_reasons"]
    for row in (good[:8], good[:7], good[:2]):
        ir = _ir(row)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "unknown", len(row)
        assert "malformed_component_truncated" in \
            c["component_unknown_reasons"], len(row)
        assert ir.get("geometry_complete") is False
