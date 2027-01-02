"""v1.99.86：同文档重复 COMPONENT id 归属分不清，全部标记
duplicate_component_id 并置 unknown；唯一 id 正常 extracted。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(second_id):
    rows = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e1", 0, 1, 10, 20, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"],
        ["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint", "b" * 16],
        ["COMPONENT", second_id, 0, 1, 30, 40, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "a3", 0, second_id, 4, 0, 0, "Designator", "C2"],
        ["ATTR", "a4", 0, second_id, 4, 0, 0, "Footprint", "b" * 16],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "dup_comp.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb",
                       "\n".join(json.dumps(r) for r in rows))
        return parser.parse_project(p)


def test_duplicate_component_id_all_unknown():
    ir = _ir("e1")
    comps = [c for c in ir["components"]
             if c.get("doc_kind") == "pcb"]
    assert len(comps) >= 1
    for c in comps:
        assert c["component_fields_status"] == "unknown"
        assert "duplicate_component_id" in \
            c["component_unknown_reasons"]
    assert ir.get("geometry_complete") is False
    ir2 = _ir("e2")
    comps2 = [c for c in ir2["components"]
              if c.get("doc_kind") == "pcb"]
    assert all(c["component_fields_status"] == "extracted"
               for c in comps2)
    assert all("duplicate_component_id" not in
               c["component_unknown_reasons"] for c in comps2)
