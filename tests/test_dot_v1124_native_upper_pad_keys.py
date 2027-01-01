"""v1.99.31：native epru2-log FOOTPRINT 大写 PAD 字段别名（Num/CenterX/CenterY）容错。"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _rec(rtype, rid, inner, ticket=1):
    head = {"type": rtype, "ticket": ticket}
    if rid is not None:
        head["id"] = rid
    return json.dumps(head) + "||" + json.dumps(inner) + "|"


def test_native_uppercase_pad_num_and_center_keys():
    lines = [
        _rec("DOCHEAD", None, {"uuid": "pcb1", "docType": "PCB"}),
        _rec("COMPONENT", "c1", {"x": 0, "y": 0}),
        _rec("ATTR", "a1", {"parentId": "c1", "key": "Designator", "value": "U1"}),
        _rec("ATTR", "a2", {"parentId": "c1", "key": "Footprint", "value": "fp1"}),
        _rec("DOCHEAD", None, {"uuid": "fp1", "docType": "FOOTPRINT"}),
        _rec("PAD", "p1", {"Num": "1", "CenterX": 0, "CenterY": 0}),
        _rec("PAD", "p2", {"Num": "2", "CenterX": 100, "CenterY": 0}),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "b.epcb2"
        doc.write_text("\n".join(lines), encoding="utf-8")
        ir = parser.parse_project(doc)
    fp = ir["footprints"][0]
    assert fp["id"] == "fp1"
    assert fp["pad_count"] == 2
    assert fp["pad_numbers"] == ["1", "2"]
    assert fp["status"] == "unknown" or fp["status"] == "extracted"
