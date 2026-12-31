"""v1.58（dot 01:04）：合法相邻共线矩形 union 通过，重复/重叠仍灰。

两块同高矩形共享完整竖边（或同宽共享完整横边）时并集是单个简单矩形，
共享边属内部边而非重复边；相同矩形叠放/半偏移重叠仍拒绝。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'


def _poly_line(pid, path):
    return ('{"type":"POLY","ticket":2,"id":"' + pid + '"}||'
            + json.dumps({"layerId": 11, "path": path}) + "|")


def _parse(td, name, lines):
    p = Path(td) / f"{name}.epru"
    p.write_text(HEAD + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return eprj3_parser.parse_project(p)


def test_adjacent_collinear_rectangles_union_accepted():
    with tempfile.TemporaryDirectory() as td:
        r1 = ["R", 0, 0, 1000, 1000, 0, 0]
        r2 = ["R", 1000, 0, 1000, 1000, 0, 0]
        ir = _parse(td, "side", [_poly_line("o1", r1),
                                 _poly_line("o2", r2)])
        b = ir["board"]
        assert abs(b["width_mm"] - 50.8) < 1e-9, b
        assert abs(b["height_mm"] - 25.4) < 1e-9, b
        assert not any("板框" in w["message"] for w in ir["warnings"]), \
            ir["warnings"]
        # 上下相邻同宽矩形同样通过
        ir2 = _parse(td, "stack", [
            _poly_line("o1", ["R", 0, 0, 1000, 1000, 0, 0]),
            _poly_line("o2", ["R", 0, 1000, 1000, 1000, 0, 0])])
        b2 = ir2["board"]
        assert abs(b2["width_mm"] - 25.4) < 1e-9, b2
        assert abs(b2["height_mm"] - 50.8) < 1e-9, b2


def test_duplicate_and_partial_overlap_rectangles_still_grey():
    with tempfile.TemporaryDirectory() as td:
        r = ["R", 0, 0, 1000, 1000, 0, 0]
        cases = {
            "duplicate": [_poly_line("o1", r), _poly_line("o2", r)],
            "overlap": [_poly_line("o1", r),
                        _poly_line("o2", ["R", 500, 0, 1000, 1000, 0, 0])],
        }
        for name, lines in cases.items():
            ir = _parse(td, name, lines)
            assert ir["board"]["width_mm"] is None, (name, ir["board"])
            assert any("板框" in w["message"] for w in ir["warnings"]), \
                (name, ir["warnings"])
