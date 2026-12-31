"""v1.55（dot 01:04）：旧 array 板框归属与 literal 坏 JSON 捕获。

- literal 数组坏 POLY 行（["POLY"...）即使无 dict type 也判板框失败；
- 旧 array ARC 层 7/11 在 _parse_arc_record 前按归属阻断；
- 旧 array LINE 层 11 纳入板框链，开放/混排不再局部绿。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

PCB_HEAD = {"type": "DOCHEAD", "docType": "PCB"}
SQUARE = ["POLY", "o1", 11, [[0, 0], [1000, 0], [1000, 1000],
                             [0, 1000], [0, 0]]]


def _project(td, name, lines):
    p = Path(td) / name
    p.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(p)


def test_literal_bad_poly_json_is_outline_error():
    with tempfile.TemporaryDirectory() as td:
        ir = _project(td, "badpoly.epru", [
            json.dumps(PCB_HEAD), json.dumps(SQUARE),
            '["POLY","o2",11,[[0,0],[1000,0]'])
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("板框" in w["message"] for w in ir["warnings"]), ir["warnings"]


def test_array_arc_layers_7_11_block_outline():
    with tempfile.TemporaryDirectory() as td:
        for layer in (7, 11):
            arc = ["ARC", "a1", 0, "", layer, 0, 0, 100, 0, 90, 10, 0]
            ir = _project(td, f"arc{layer}.epru", [
                json.dumps(PCB_HEAD), json.dumps(SQUARE),
                json.dumps(arc)])
            assert ir["board"]["width_mm"] is None, (layer, ir["board"])
            assert any("ARC" in w["message"] for w in ir["warnings"]), (
                layer, ir["warnings"])


def test_array_line_layer11_part_of_outline_chain():
    with tempfile.TemporaryDirectory() as td:
        # 层 11 的开放 LINE 与合法 POLY 混排：板框灰
        line = ["LINE", "l1", "NET", 11, 10, 0, 0, 500, 0]
        ir = _project(td, "line11.epru", [
            json.dumps(PCB_HEAD), json.dumps(SQUARE),
            json.dumps(line)])
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("板框" in w["message"] for w in ir["warnings"]), ir["warnings"]
