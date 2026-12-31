"""v0.92：对抗硬化第十四轮——阻焊/表面处理/板厚候选 ATTR
超长数组未计入总预算。

v0.91 之前 surface_finish / solder_mask / board_thickness 的
记录总预算只累加 dict 记录：list/tuple 记录不计入，且
_entry_finishes / _entry_colors / _entry_values 对 list 记录
整数组复制、无长度上限。10000 条 × 100 万元素 ATTR 数组实测
各约 30 秒并仍给候选（绕过 _MAX_TOTAL_FIELDS=200000）。
现超长 ATTR 直接判畸形、list/tuple 记录计入总预算，超限快速
灰灯不给残缺候选，正常小 ATTR 记录候选不变。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import board_thickness
import solder_mask
import surface_finish


def _src(records):
    return {"source_complete": True, "records": records}


def test_surface_finish_attr_oversize_and_budget_perf():
    # 超长 ATTR 数组判畸形灰灯（修复前被接受并给候选）
    attrs = ["ATTR", 0, 0, 0, 0, 0, 0, "SurfaceFinish", "ENIG"]
    cand = surface_finish.candidate_from_geometry(
        _src([attrs + [0] * 992]))  # len=1001 > _MAX_ATTR_LEN
    assert cand["status"] == "unknown"
    assert "malformed_finish_record" in cand["unknown_reasons"]
    # 万级 × 百万长度 ATTR 数组：预算快速灰灯 <5s 不给残缺候选
    big = attrs + [0] * 1_000_000
    start = time.time()
    cand = surface_finish.candidate_from_geometry(
        _src([big] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_finish_fields" in cand["unknown_reasons"]
    assert time.time() - start < 5
    # 正常小 ATTR 记录候选不变
    cand = surface_finish.candidate_from_geometry(
        _src([attrs] * 100))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 100
    assert str(cand["finish"]).lower() == "enig"


def test_solder_mask_attr_oversize_and_budget_perf():
    attrs = ["ATTR", 0, 0, 0, 0, 0, 0, "SolderMask", "green"]
    cand = solder_mask.candidate_from_geometry(
        _src([attrs + [0] * 992]))
    assert cand["status"] == "unknown"
    assert "malformed_mask_record" in cand["unknown_reasons"]
    big = attrs + [0] * 1_000_000
    start = time.time()
    cand = solder_mask.candidate_from_geometry(
        _src([big] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_mask_fields" in cand["unknown_reasons"]
    assert time.time() - start < 5
    # tuple 记录也计入并仍可正常给候选
    cand = solder_mask.candidate_from_geometry(
        _src([tuple(attrs)] * 100))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 100
    assert cand["color"] == "green"


def test_board_thickness_attr_oversize_and_budget_perf():
    attrs = ["ATTR", 0, 0, 0, 0, 0, 0, "BoardThickness", "1.6mm"]
    cand = board_thickness.candidate_from_geometry(
        _src([attrs + [0] * 992]))
    assert cand["status"] == "unknown"
    assert "malformed_thickness_record" in cand["unknown_reasons"]
    big = attrs + [0] * 1_000_000
    start = time.time()
    cand = board_thickness.candidate_from_geometry(
        _src([big] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_thickness_fields" in cand["unknown_reasons"]
    assert time.time() - start < 5
    cand = board_thickness.candidate_from_geometry(
        _src([attrs] * 100))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 100
    assert cand["thickness_mm"] == 1.6
