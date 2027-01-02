"""v1.99.64：.efoo 库 HEAD.uuid 与文件名不一致时保守 unknown，不 join。"""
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


def _lib(ref, head_uuid, title):
    return [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["HEAD", {"editorVersion": "2.2.C", "importFlag": 0,
                  "uuid": head_uuid, "title": title}],
        ["PAD", "e1", 0, "", 12, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]


def test_library_head_uuid_mismatch_is_unknown_conservative():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "head_mismatch.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "c" * 32 + ".epcb",
                       json.dumps(["DOCTYPE", "PCB", "1.8"]))
            z.writestr(f"FOOTPRINT/{REF_A}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_A, "d" * 16, "BAD_UUID"))))
            z.writestr(f"FOOTPRINT/{REF_B}.efoo",
                       "\n".join(map(json.dumps,
                                     _lib(REF_B, REF_B, "GOOD_TITLE"))))
        ir = parser.parse_project(p)
    fps = {f["id"]: f for f in ir.get("footprints", [])}
    bad = fps[REF_A]
    assert bad["name"] == "BAD_UUID"
    assert bad["status"] == "unknown"
    assert "head_uuid_filename_mismatch" in bad["unknown_reasons"]
    good = fps[REF_B]
    assert good["name"] == "GOOD_TITLE"
    assert good["status"] == "extracted"
    assert "head_uuid_filename_mismatch" not in good["unknown_reasons"]
    assert ir.get("geometry_complete") is False
