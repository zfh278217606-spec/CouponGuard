"""v1.60：.epro2 拆段对照与 Q67 混合红保留。

- 同成员含两个 PCB DOCHEAD 段 vs ZIP 两个 .epru 成员：拆段一致
  （2 个 PCB 文档、多板灰、提取数一致），不按先到先得混包围盒；
- dedupe 混入正常红与 1e308 / 10**400 坐标红时，全部真实红保留。
"""
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
import drc_bridge  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'


def _poly(pid, path):
    return ('{"type":"POLY","ticket":2,"id":"' + pid + '"}||'
            + json.dumps({"layerId": 11, "path": path}) + "|\n")


def _section(size_mil):
    return (HEAD + "\n" + _poly("o" + str(size_mil),
                                ["R", 0, 0, size_mil, size_mil, 0, 0]))


def test_epro2_split_sections_match_two_members():
    a, b = _section(1000), _section(500)
    with tempfile.TemporaryDirectory() as td:
        p1 = Path(td) / "one_member.epro2"
        with zipfile.ZipFile(p1, "w") as z:
            z.writestr("board.epru", a + b)
        p2 = Path(td) / "two_members.epro2"
        with zipfile.ZipFile(p2, "w") as z:
            z.writestr("board1.epru", a)
            z.writestr("board2.epru", b)
        ir1, ir2 = eprj3_parser.parse_project(p1), \
            eprj3_parser.parse_project(p2)
        for ir in (ir1, ir2):
            assert len(ir["documents"]) == 2, ir["documents"]
            assert ir["board"]["width_mm"] is None, ir["board"]
            assert any("未明确选板" in w["message"]
                       or "多个 PCB 文档" in w["message"]
                       for w in ir["warnings"]), ir["warnings"]
        assert ir1["stats"]["records_resolved"] == \
            ir2["stats"]["records_resolved"]
        assert ir1["stats"]["components"] == ir2["stats"]["components"]


def test_dedupe_mixed_normal_and_extreme_red_preserved():
    fs = [
        {"level": "red", "rule_id": "N1", "category": "clearance",
         "x_mm": 1.0, "y_mm": 2.0},
        {"level": "red", "rule_id": "H1", "category": "clearance",
         "x_mm": 1e308, "y_mm": 1e308},
        {"level": "red", "rule_id": "H2", "category": "clearance",
         "x_mm": 10 ** 400, "y_mm": 0},
        {"level": "red", "rule_id": "N2", "category": "clearance",
         "x_mm": -5.0, "y_mm": 7.0},
    ]
    out = drc_bridge.dedupe_findings(fs)
    assert len(out) == 4, out
    assert [f["rule_id"] for f in out] == ["N1", "H1", "H2", "N2"]
