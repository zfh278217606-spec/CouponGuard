"""v1.89（dot 23:04 MPN API 剩余）：超大 int 安全、重复矛盾顺序无关、跨 ref 同 MPN 元数据冲突。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import mpn_review  # noqa: E402


def _entry(ref, mpn, manufacturer="SYNTHCO",
           function_class="latch_off", package="SOT-6"):
    return {"ref": ref, "mpn": mpn, "manufacturer": manufacturer,
            "function_class": function_class, "package": package}


def _rules(result):
    return [f["rule_id"] for f in result["findings"]]


def test_huge_int_mpn_does_not_raise_and_independent_red_preserved():
    # approved X1 非法巨大 int 不崩；X2 独立功能冲突红仍须保留。
    huge = 10 ** 5000
    result = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", huge), _entry("X2", "SYNTH-A1",
                                               function_class="f1")],
        "actual": [_entry("X1", "SYNTH-A1"), _entry("X2", "SYNTH-A2",
                                                    function_class="f2")],
    })
    assert "MPN-APPROVED-INVALID" in _rules(result)
    assert "MPN-FUNCTION-PACKAGE-CONFLICT" in _rules(result)
    assert result["status"] == "red"
    assert result["release_allowed"] is False


def test_contradictory_duplicate_order_independent_and_cross_ref_metadata():
    rec_a = _entry("X1", "SYNTH-A1", function_class="f1")
    rec_b = _entry("X1", "SYNTH-B1", function_class="f2")
    actual = [_entry("X1", "SYNTH-A1", function_class="f1")]
    outcomes = []
    for approved in ([rec_a, rec_b], [rec_b, rec_a]):
        result = mpn_review.review_mpn_identity({
            "approved": approved, "actual": actual})
        outcomes.append((result["status"],
                         sorted(f["rule_id"] for f in result["findings"])))
        assert "MPN-DUPLICATE-CONFLICT" in _rules(result)
        assert result["status"] == "unknown"
    assert outcomes[0] == outcomes[1]

    result = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTH-A1"),
                     _entry("X2", "SYNTH-A1", package="WSON-6")],
        "actual": [_entry("X1", "SYNTH-A1"),
                   _entry("X2", "SYNTH-A1")],
    })
    assert "MPN-CROSS-REF-CLASS-CONFLICT" in _rules(result)
    assert result["status"] == "unknown"
