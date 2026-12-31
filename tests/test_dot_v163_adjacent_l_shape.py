"""v1.63：相邻矩形 union 扩展到异高/异宽 L/T 形，点接触仍灰。

- 两块轴对齐矩形沿共线边相邻且无面积重叠：同高并集矩形、异高
  并集 L/T 形均通过，共享内部边对消、共线中间顶点合并；
- 仅角点接触（无正长度共享边）不属于单连通简单轮廓，仍灰。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'


def _poly(pid, path):
    return ('{"type":"POLY","ticket":2,"id":"' + pid + '"}||'
            + json.dumps({"layerId": 11, "path": path}) + "|")


def _parse(td, name, lines):
    p = Path(td) / f"{name}.epru"
    p.write_text(HEAD + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return eprj3_parser.parse_project(p)


def test_l_and_t_shaped_adjacent_rectangles_accepted():
    with tempfile.TemporaryDirectory() as td:
        l_shape = _parse(td, "lshape", [
            _poly("o1", ["R", 0, 0, 1000, 1000, 0, 0]),
            _poly("o2", ["R", 1000, 0, 1000, 500, 0, 0])])
        b = l_shape["board"]
        assert abs(b["width_mm"] - 50.8) < 1e-9, b
        assert abs(b["height_mm"] - 25.4) < 1e-9, b
        t_shape = _parse(td, "tshape", [
            _poly("o1", ["R", 0, 0, 1000, 1000, 0, 0]),
            _poly("o2", ["R", 250, 1000, 500, 500, 0, 0])])
        b2 = t_shape["board"]
        assert abs(b2["width_mm"] - 25.4) < 1e-9, b2
        assert abs(b2["height_mm"] - 38.1) < 1e-9, b2


def test_corner_touch_only_still_grey():
    with tempfile.TemporaryDirectory() as td:
        ir = _parse(td, "corner", [
            _poly("o1", ["R", 0, 0, 1000, 1000, 0, 0]),
            _poly("o2", ["R", 1000, 1000, 1000, 1000, 0, 0])])
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("板框" in w["message"] for w in ir["warnings"]), \
            ir["warnings"]
