"""v1.99.90：多条 HEAD 中任一缺 title 或 uuid（其他条完整）也属
元数据不完整/不一致，保守拒绝为 unknown；并列同名同 uuid 冲突规则不变。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

REF_A = "a" * 16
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


def test_multiple_head_with_missing_field_rejected():
    cases = [
        [("SAME_TITLE", None), ("SAME_TITLE", REF_A)],
        [(None, REF_A), ("SAME_TITLE", REF_A)],
        [(None, None), ("SAME_TITLE", REF_A)],
    ]
    for heads in cases:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "head_partial.epro"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("PCB/" + "c" * 32 + ".epcb",
                           json.dumps(["DOCTYPE", "PCB", "1.8"]))
                z.writestr(f"FOOTPRINT/{REF_A}.efoo",
                           "\n".join(map(json.dumps,
                                         _lib(REF_A, heads))))
                z.writestr(f"FOOTPRINT/{OTHER}.efoo",
                           "\n".join(map(json.dumps,
                                         _lib(OTHER,
                                              [("GOOD_TITLE", OTHER)]))))
            ir = parser.parse_project(p)
        fps = {f["id"]: f for f in ir.get("footprints", [])}
        bad = fps[REF_A]
        assert bad["name"] is None, heads
        assert bad["status"] == "unknown", heads
        assert "missing_footprint_name" in bad["unknown_reasons"], heads
        assert any("HEAD 元数据冲突" in w["message"]
                   for w in ir.get("warnings", [])), heads
        assert fps[OTHER]["status"] == "extracted", heads
        assert ir.get("geometry_complete") is False
