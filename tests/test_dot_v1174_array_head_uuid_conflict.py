"""v1.99.76：数组库多条 HEAD 仅 uuid 冲突（title 相同）同样拒绝，
库条目 unknown（name=null）不 join；单 HEAD 正常库不变。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

REF_A = "a" * 16
REF_B = "b" * 16
OTHER = "d" * 16


def _lib(ref, heads):
    rows = [["DOCTYPE", "FOOTPRINT", "1.8"]]
    for title, uuid in heads:
        rows.append(["HEAD", {"editorVersion": "2.2.C", "importFlag": 0,
                              "uuid": uuid, "title": title}])
    rows.append(["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
                 ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None,
                 None, None, 0])
    return rows


def test_array_head_uuid_only_conflict_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "head_uuid_conflict.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "c" * 32 + ".epcb",
                       json.dumps(["DOCTYPE", "PCB", "1.8"]))
            z.writestr(f"FOOTPRINT/{REF_A}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_A, [("SAME_TITLE", REF_A),
                                                  ("SAME_TITLE", OTHER)]))))
            z.writestr(f"FOOTPRINT/{REF_B}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_B, [("GOOD_TITLE", REF_B)]))))
        ir = parser.parse_project(p)
    fps = {f["id"]: f for f in ir.get("footprints", [])}
    bad = fps[REF_A]
    assert bad["name"] is None
    assert bad["status"] == "unknown"
    assert "missing_footprint_name" in bad["unknown_reasons"]
    assert any("HEAD 元数据冲突" in w["message"]
               for w in ir.get("warnings", []))
    good = fps[REF_B]
    assert good["name"] == "GOOD_TITLE"
    assert good["status"] == "extracted"
    assert ir.get("geometry_complete") is False
