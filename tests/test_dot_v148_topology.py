"""v1.48（dot 23:34 旧 4 拓扑边界）：

往返重边、共线闭环、自交蝴蝶结、重复顶点/零长度边均不得给出
肯定板框尺寸；合法闭合方形/分段闭合矩形仍保留原包围盒。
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


def test_degenerate_topologies_rejected():
    bads = [
        # 往返同一对角线/原路折返
        [[0, 0, "L", 3000, 2000, "L", 0, 0]],
        [[0, 0, "L", 3000, 0, "L", 3000, 2000, "L", 0, 2000,
          "L", 3000, 0, "L", 0, 0]],
        # 共线闭环（水平与对角）
        [[0, 0, "L", 1000, 0, "L", 2000, 0, "L", 0, 0]],
        [[0, 0, "L", 1000, 1000, "L", 2000, 2000, "L", 0, 0]],
        # 自交蝴蝶结（非零面积）
        [[0, 0, "L", 1000, 1000, "L", 1000, 0, "L", 0, 1000,
          "L", 0, 0]],
        # 重复顶点退化（扁平 L 与二维点列）
        [[0, 0, "L", 1000, 0, "L", 1000, 0, "L", 1000, 1000,
          "L", 0, 1000, "L", 0, 0]],
        [[[0, 0], [1000, 0], [1000, 0], [1000, 1000],
          [0, 1000], [0, 0]]],
        # 4 度接触（8 字形共享顶点）
        [[0, 0, "L", 1000, 0, "L", 0, 1000, "L", 1000, 1000,
          "L", 0, 0]],
    ]
    for paths in bads:
        w = []
        assert eprj3_parser._extract_outline(_doc(paths), w) is None, paths
        assert any("板框" in x["message"] for x in w), (paths, w)


def test_valid_closed_outlines_still_accepted():
    good = [
        [[0, 0, "L", 3000, 0, "L", 3000, 2000, "L", 0, 2000,
          "L", 0, 0]],
        [[[0, 0], [3000, 0], [3000, 2000], [0, 2000], [0, 0]]],
        [[0, 0, "L", 3000, 0, "L", 3000, 2000],
         [0, 0, "L", 0, 2000, 3000.04, 2000]],
        [["R", 0, 0, 3000, 2000, 0, 0]],
    ]
    for paths in good:
        w = []
        o = eprj3_parser._extract_outline(_doc(paths), w)
        assert o is not None, (paths, w)
        assert o["width_mm"] in (76.2, 76.201) and o["height_mm"] == 50.8
        assert not w, w
