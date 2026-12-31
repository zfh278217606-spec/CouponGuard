"""v1.52（dot 00:43 Q72 新边界）：R 矩形纳入统一拓扑、4 度顶点拒绝。

- R+R 重复、R+L 重复、R 与 POLY 相交/重叠 → 灰；
- 两三角形共顶点 4 条不同方向边（顶点度 >2）→ 灰；
- 合法 R / 合法 POLY 仍保留包围盒。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def _doc(paths):
    return [{"kind": "pcb", "path": "p", "format": "epru2-log",
             "_records": [{"type": "POLY", "line_no": 1,
                           "inner": {"layerId": 11, "path": p}}
                          for p in paths]}]


def test_r_and_shared_vertex_topologies_rejected():
    r = ["R", 0, 0, 1000, 1000, 0, 0]
    bads = [
        [r, r],  # R+R 重复
        [r, [0, 0, "L", 1000, 0]],  # R+L 边重复
        [r, [[500, 500], [1500, 500], [1500, 1500],
             [500, 1500], [500, 500]]],  # R 与 POLY 相交/重叠
        # 两三角形共顶点 4 条不同方向边（顶点度 4）
        [[[0, 0], [1000, 0], [500, 500], [0, 0]],
         [[500, 500], [0, 1000], [1000, 1000], [500, 500]]],
    ]
    for paths in bads:
        w = []
        assert eprj3_parser._extract_outline(_doc(paths), w) is None, paths
        assert any("板框" in x["message"] for x in w), (paths, w)


def test_valid_r_and_poly_controls():
    for paths in [
            [["R", 0, 0, 3000, 2000, 0, 0]],
            [[[0, 0], [3000, 0], [3000, 2000], [0, 2000], [0, 0]]],
            [[0, 0, "L", 3000, 0, "L", 3000, 2000, "L", 0, 2000,
              "L", 0, 0]]]:
        w = []
        o = eprj3_parser._extract_outline(_doc(paths), w)
        assert o is not None and o["width_mm"] == 76.2, (paths, w)
        assert o["height_mm"] == 50.8, (paths, o)
        assert not w, (paths, w)
