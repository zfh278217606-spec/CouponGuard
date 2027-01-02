"""v1.99.79（dot 02:37）：DOCTYPE PCB 1.8 下 COMPONENT 第 8 字段非 meta
dict 的行必须 unknown，不得因位置字段有效而 extracted；正常 dict 行不变。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_malformed_component_meta_tail_unknown():
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(["COMPONENT", "e1", 0, 1, 10, 20, 0, "notdict", 0]),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
        json.dumps(["COMPONENT", "e2", 0, 1, 30, 40, 0,
                    {"Group ID": "", "Reuse Block": ""}, 0]),
        json.dumps(["ATTR", "a3", 0, "e2", 4, 0, 0, "Designator", "C2"]),
        json.dumps(["ATTR", "a4", 0, "e2", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "bad_meta.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        ir = parser.parse_project(p)
    comps = {c["id"]: c for c in ir["components"]
             if c.get("doc_kind") == "pcb"}
    bad = comps["e1"]
    assert bad["component_fields_status"] == "unknown"
    assert "malformed_component_meta" in bad["component_unknown_reasons"]
    assert bad["position_units"] == [10.0, 20.0]
    assert bad["layer_code"] == 1
    good = comps["e2"]
    assert good["component_fields_status"] == "extracted"
    assert "malformed_component_meta" not in \
        good["component_unknown_reasons"]
    assert ir.get("geometry_complete") is False
