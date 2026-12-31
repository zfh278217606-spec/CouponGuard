"""v0.90：对抗硬化第十三轮——拼板候选嵌套字段预算（合成样本）。

v0.89 panelization 的记录字段总预算只计 len(entry)
顶层键，record 的嵌套 dict 值（如 panelization:
{999 键}）不计入预算：万级记录绕过
_MAX_TOTAL_FIELDS 逐键扫描十余秒，仍可能给出候选。
现嵌套字段一并计入总预算，超限快速灰灯不给残缺候选，
万级正常记录候选不变。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import panelization


def _src(records):
    return {"source_complete": True, "records": records}


def test_nested_dict_value_budget_and_perf():
    # v0.89：10000 × {"panelization": {990 键}} 只计
    # 10000 顶层字段，绕过 200000 总预算逐键扫描十余秒
    big = {("k%d" % i): 1 for i in range(990)}
    start = time.time()
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": big}] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_panelization_fields" \
        in cand["unknown_reasons"]
    assert time.time() - start < 5
    # 嵌套 dict 带合法行列同样不能绕预算拿候选
    nested = {"rows": 2, "cols": 3}
    nested.update({("k%d" % i): i for i in range(990)})
    start = time.time()
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": nested}] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_panelization_fields" \
        in cand["unknown_reasons"]
    assert time.time() - start < 5


def test_nested_list_values_counted_in_budget():
    # 嵌套 list 值同样计入；不因外层 dict 只有 1 个键
    # 就绕过预算
    big = [{"x": i} for i in range(1000)]
    start = time.time()
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": big}] * 10_000))
    assert cand["status"] == "unknown"
    assert "too_many_panelization_fields" \
        in cand["unknown_reasons"]
    assert time.time() - start < 5


def test_normal_records_still_candidate_and_small_nested_ok():
    # 万级正常记录候选不变且快（每条约 1-3 个字段）
    start = time.time()
    cand = panelization.candidate_from_geometry(
        _src([{"panelization": "2x3"}] * 10_000))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 10_000
    assert (cand["rows"], cand["cols"]) == (2, 3)
    assert time.time() - start < 5
    # 正常小块嵌套 dict 仍给候选（嵌套计数不误伤）
    cand = panelization.candidate_from_geometry(_src([
        {"panelization": {"rows": 2, "cols": 3,
                          "designs": 1}}]))
    assert cand["status"] == "candidate"
    assert (cand["rows"], cand["cols"],
            cand["designs"]) == (2, 3, 1)
