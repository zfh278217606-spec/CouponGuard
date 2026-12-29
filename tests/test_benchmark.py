"""Benchmark 测试：变异确定性、metrics 公式、Wilson 边界、runner 冒烟。

合成口径：只验证 benchmark 自身逻辑，不宣称真实工程检出率。
"""
import copy
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from benchmark import metrics, mutators, runner  # noqa: E402


def _positive():
    return runner.load_positives()[0][1]


# ------------------------------------------------------------ 变异算子

def test_mutators_at_least_ten_with_expectations():
    mutants = mutators.apply_mutators(_positive())
    assert len(mutants) >= 10
    operators = [m["operator"] for m in mutants]
    assert len(set(operators)) == len(operators)
    for m in mutants:
        assert m["expected_rule_id"]
        assert m["expected_level"] in ("red", "yellow", "unknown")
        assert isinstance(m["board"], dict)


def test_mutators_deterministic_same_seed():
    board = _positive()
    first = mutators.apply_mutators(board)
    second = mutators.apply_mutators(board)
    assert json.dumps(first, sort_keys=True, ensure_ascii=False) == \
        json.dumps(second, sort_keys=True, ensure_ascii=False)
    assert mutators.SEED == 20270212


def test_mutators_do_not_modify_input():
    board = _positive()
    snapshot = copy.deepcopy(board)
    mutators.apply_mutators(board)
    assert board == snapshot


def test_mutators_reject_non_dict():
    try:
        mutators.apply_mutators([1, 2])
    except ValueError:
        return
    raise AssertionError("非 dict 输入应抛 ValueError")


def test_mutant_actually_differs_from_positive():
    board = _positive()
    for m in mutators.apply_mutators(board):
        assert m["board"] != board, m["operator"]


# ------------------------------------------------------------ Wilson CI

def test_wilson_zero_of_n():
    lo, hi = metrics.wilson_ci(0, 30)
    assert lo == 0.0
    assert 0.0 < hi < 0.2


def test_wilson_n_of_n():
    lo, hi = metrics.wilson_ci(34, 34)
    assert hi == 1.0
    assert 0.8 < lo < 1.0


def test_wilson_zero_total_no_information():
    assert metrics.wilson_ci(0, 0) == (0.0, 1.0)


def test_wilson_contains_point_estimate_and_shrinks():
    lo, hi = metrics.wilson_ci(50, 100)
    assert lo < 0.5 < hi
    lo2, hi2 = metrics.wilson_ci(500, 1000)
    assert (hi2 - lo2) < (hi - lo)


def test_wilson_rejects_illegal_counts():
    for k, n in [(-1, 10), (11, 10), (1.5, 10), (True, 10)]:
        try:
            metrics.wilson_ci(k, n)
        except ValueError:
            continue
        raise AssertionError(f"非法计数 {k}/{n} 应抛 ValueError")


# ------------------------------------------------------------ metrics 公式

def _finding(level):
    return {"level": level, "rule_id": "X"}


def test_metrics_strict_gray_not_tp():
    cases = [
        {"detected": True, "findings": [_finding("red")]},
        # 期望规则只报灰灯：runner 判定 detected=False，计 FN
        {"detected": False, "findings": [_finding("unknown")]},
        {"detected": False, "findings": [_finding("green")]},
    ]
    positives = [_finding("green")] * 8 + [_finding("yellow"),
                                           _finding("unknown")]
    m = metrics.compute_metrics(cases, positives)
    assert (m["tp"], m["fn"], m["fp"], m["tn"]) == (1, 2, 1, 8)
    assert m["precision"]["value"] == 0.5
    assert math.isclose(m["recall"]["value"], 1 / 3)
    assert math.isclose(m["miss_rate"]["value"], 2 / 3)
    assert math.isclose(m["fpr"]["value"], 1 / 9)
    assert math.isclose(m["f1"], 2 * 0.5 * (1 / 3) / (0.5 + 1 / 3))
    # GRAY：正样本 1 + 变异 1 = 2，总 Finding 10 + 3 = 13
    assert m["gray_findings"] == 2 and m["total_findings"] == 13
    assert math.isclose(m["gray_share"]["value"], 2 / 13)


def test_metrics_zero_denominators_are_none_not_fabricated():
    m = metrics.compute_metrics([], [])
    assert m["precision"]["value"] is None
    assert m["recall"]["value"] is None
    assert m["f1"] is None
    assert m["precision"]["wilson95"] is None


def test_metrics_perfect_score():
    cases = [{"detected": True, "findings": [_finding("red")]}] * 5
    m = metrics.compute_metrics(cases, [_finding("green")] * 5)
    assert m["precision"]["value"] == 1.0
    assert m["recall"]["value"] == 1.0
    assert m["f1"] == 1.0
    assert m["fpr"]["value"] == 0.0
    assert m["recall"]["wilson95"][1] == 1.0


# ------------------------------------------------------------ runner 冒烟

def test_runner_positives_baseline_all_green():
    for _name, board in runner.load_positives():
        findings = runner.run_checks(board)
        assert findings
        assert all(f["level"] == "green" for f in findings), findings


def test_runner_evaluate_synthetic_labelled():
    result = runner.evaluate()
    assert result["meta"]["sample_kind"] == "synthetic"
    assert result["meta"]["real_project_tested"] is False
    assert result["meta"]["strict_gray_counts_as_tp"] is False
    assert "不宣称真实工程检出率" in result["meta"]["disclaimer"]
    m = result["metrics"]
    assert m["mutant_cases"] == len(result["cases"]) >= 20
    assert m["tp"] + m["fn"] == m["mutant_cases"]
    # stub 阈值未核对：如实灰灯计漏检，不许假检出
    stub = [c for c in result["cases"] if c["operator"] == "stub_trace"]
    assert stub and all(not c["detected"] for c in stub)
    assert all(c["actual_levels"] == ["unknown"] for c in stub)
    json.dumps(result, ensure_ascii=False)  # 可序列化


def test_runner_markdown_has_disclaimer_and_empty_real_table():
    md = runner.render_markdown(runner.evaluate())
    assert "合成样本实测" in md
    assert "真实工程未测" in md
    assert "真实工程结果（空表模板，未测）" in md
    assert "Wilson" in md
