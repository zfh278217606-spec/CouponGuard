"""v1.99.68（dot 02:37）：DOCTYPE PCB 1.8 下畸形 COMPONENT 不得退回
旧 7 字段索引猜 x/y；直接 unknown，position_units=None。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_doctype18_malformed_component_no_old_layout_fallback():
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        # 1.8 布局：partition, layer, x, y, angle, meta；layer/x/y/angle 均畸形
        json.dumps(["COMPONENT", "e1", 0, 99, "bad", "bad", "bad",
                    {"META": 1}, 0]),
        json.dumps(["COMPONENT", "e2", "1", 1, 10.5, 20.5, -135,
                    {"META": 1}, 0]),
        json.dumps(["ATTR", "a1", 0, "e2", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e2", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "malformed_18.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        ir = parser.parse_project(p)
    comps = {c["id"]: c for c in ir["components"] if c.get("doc_kind") == "pcb"}
    bad = comps["e1"]
    assert bad["component_fields_status"] == "unknown"
    assert bad["component_unknown_reasons"]
    assert bad["position_units"] is None
    assert bad["position"] is None
    assert bad["layer_code"] is None
    assert bad["rotation_deg"] is None
    good = comps["e2"]
    assert good["position_units"] == [10.5, 20.5]
    assert good["layer_code"] == 1
    assert good["rotation_deg"] == 225.0
    assert good["component_fields_status"] == "extracted"
    assert ir.get("geometry_complete") is False
