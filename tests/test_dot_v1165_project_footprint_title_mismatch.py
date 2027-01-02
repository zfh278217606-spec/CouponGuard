"""v1.99.65：project.json footprints title 与库 HEAD title 显式冲突时
库条目保守 unknown，不进入 join；一致时保持 extracted。"""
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


def _lib(ref, title):
    return [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["HEAD", {"editorVersion": "2.2.C", "importFlag": 0,
                  "uuid": ref, "title": title}],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]


def test_project_json_footprint_title_mismatch_unknown():
    pj = {"footprints": {
        REF_A: {"uuid": REF_A, "title": "PROJECT_TITLE_A"},
        REF_B: {"uuid": REF_B, "title": "SAME_TITLE_B"},
    }}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "fp_title_conflict.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "c" * 32 + ".epcb",
                       json.dumps(["DOCTYPE", "PCB", "1.8"]))
            z.writestr(f"FOOTPRINT/{REF_A}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_A, "HEAD_TITLE_A"))))
            z.writestr(f"FOOTPRINT/{REF_B}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_B, "SAME_TITLE_B"))))
            z.writestr("project.json", json.dumps(pj))
        ir = parser.parse_project(p)
    fps = {f["id"]: f for f in ir.get("footprints", [])}
    bad = fps[REF_A]
    assert bad["name"] == "HEAD_TITLE_A"
    assert bad["status"] == "unknown"
    assert "project_footprint_title_mismatch" in bad["unknown_reasons"]
    good = fps[REF_B]
    assert good["name"] == "SAME_TITLE_B"
    assert good["status"] == "extracted"
    assert "project_footprint_title_mismatch" not in good["unknown_reasons"]
    assert "_project_footprints" not in (ir.get("archive") or {})
    assert ir.get("geometry_complete") is False
