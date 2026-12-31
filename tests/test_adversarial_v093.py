"""v0.93：对抗硬化第十五轮——候选模块文本字符总量预算。

v0.92 之前总预算只计字段数：10000 条 × 10000 字符值（每个值
都在 _MAX_TEXT=10000 内）仍允许，规范化/正则各跑 7–19 秒
（panelization 18.68s、surface_finish 7.42s、solder_mask
7.37s、quantity 5.88s、board_thickness 5.82s）。现字符串字符
总数（含嵌套与 dict 键）计入预算（_MAX_TOTAL_TEXT=2000000），
超限快速灰灯；正常 10k 小 ATTR 记录候选不变。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import board_thickness  # noqa: E402
import panelization  # noqa: E402
import quantity  # noqa: E402
import solder_mask  # noqa: E402
import surface_finish  # noqa: E402


def _src(records):
    return {"source_complete": True, "records": records}


def _attack(mod, key, reason):
    s = "x" * 10_000
    start = time.time()
    cand = mod.candidate_from_geometry(_src([{key: s}] * 10_000))
    assert cand["status"] == "unknown"
    assert reason in cand["unknown_reasons"]
    assert time.time() - start < 5


def _normal(mod, attrs, **expect):
    cand = mod.candidate_from_geometry(_src([attrs] * 10_000))
    assert cand["status"] == "candidate", cand.get("unknown_reasons")
    assert cand["source_count"] == 10_000
    for k, v in expect.items():
        assert cand[k] == v, (k, cand.get(k), v)


def test_surface_finish_text_budget():
    _attack(surface_finish, "surface_finish", "too_many_finish_fields")
    _normal(surface_finish,
            ["ATTR", 0, 0, 0, 0, 0, 0, "SurfaceFinish", "ENIG"],
            finish="enig")


def test_solder_mask_text_budget():
    _attack(solder_mask, "solder_mask", "too_many_mask_fields")
    _normal(solder_mask,
            ["ATTR", 0, 0, 0, 0, 0, 0, "SolderMask", "green"],
            color="green")


def test_board_thickness_text_budget():
    _attack(board_thickness, "board_thickness",
            "too_many_thickness_fields")
    _normal(board_thickness,
            ["ATTR", 0, 0, 0, 0, 0, 0, "BoardThickness", "1.6mm"],
            thickness_mm=1.6)


def test_quantity_text_budget():
    _attack(quantity, "order_quantity", "too_many_quantity_fields")
    _normal(quantity,
            ["ATTR", 0, 0, 0, 0, 0, 0, "OrderQuantity", "5"],
            quantity=5)


def test_panelization_text_budget():
    _attack(panelization, "panelization",
            "too_many_panelization_fields")
    _normal(panelization,
            ["ATTR", 0, 0, 0, 0, 0, 0, "Panelization", "2x3"],
            rows=2, cols=3)
