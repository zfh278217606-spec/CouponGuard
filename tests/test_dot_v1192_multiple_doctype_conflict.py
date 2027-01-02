"""v1.99.93：同一文档出现多条 PCB DOCTYPE（即使声明相同）或非 FOOTPRINT/PCB DOCTYPE 视为结构冲突，
不信任任何 position，组件 unknown（conflicting_doctype）；单 DOCTYPE 正常。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(doctypes):
    lines = [json.dumps(d) for d in doctypes]
    lines += [
        json.dumps(["COMPONENT", "e1", 0, 1, 10, 20, 0,
                    {"Group ID": "", "Reuse Block": ""}, 0]),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "doctype_conflict.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_multiple_doctype_records_reject_component():
    good = _ir([["DOCTYPE", "PCB", "1.8"]])
    c = next(x for x in good["components"] if x.get("id") == "e1")
    assert c["component_fields_status"] == "extracted"
    assert c["position"] is not None
    # 真实公开 .epcb 内嵌 FOOTPRINT 模板 DOCTYPE + PCB DOCTYPE 合法。
    mixed = _ir([["DOCTYPE", "FOOTPRINT", "1.8"],
                 ["DOCTYPE", "PCB", "1.8"]])
    c = next(x for x in mixed["components"] if x.get("id") == "e1")
    assert c["component_fields_status"] == "extracted"
    assert c["position"] is not None
    for docs in ([["DOCTYPE", "PCB", "1.8"], ["DOCTYPE", "PCB", "1.8"]],
                 [["DOCTYPE", "PCB", "1.8"], ["DOCTYPE", "PCB", "1.3"]],
                 [["DOCTYPE", "PCB", "1.8"], ["DOCTYPE", "SCH", "1.8"]]):
        ir = _ir(docs)
        c = next(x for x in ir["components"] if x.get("id") == "e1")
        assert c["component_fields_status"] == "unknown", docs
        assert "conflicting_doctype" in \
            c["component_unknown_reasons"], docs
        assert c["position"] is None, docs
        assert ir.get("geometry_complete") is not True, docs
