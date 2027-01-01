"""v1.82（dot 22:18 后续）：批准 MPN 与实际料号三类匹配合成回归。

全部为匿名合成料号/厂商/功能封装元数据，不引用任何真实设计、料号或替代推荐。
"""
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


def test_carrier_purchase_difference_is_unknown_not_red():
    result = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1R")],
        "actual": [_entry("X1", "SYNTHREG-A1T")],
    })
    assert "MPN-PURCHASE-DIFF" in _rules(result)
    assert result["status"] == "unknown"
    assert result["release_allowed"] is False
    assert not any(f["level"] == "red" for f in result["findings"])
    assert not any(f["level"] == "green" for f in result["findings"])
    assert result["summary"]["purchase_diff"] == 1


def test_explicit_function_and_package_conflicts_are_red():
    function_conflict = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1",
                            function_class="constant_current")],
        "actual": [_entry("X1", "SYNTHREG-A1R",
                          function_class="latch_off")],
    })
    assert "MPN-FUNCTION-PACKAGE-CONFLICT" in _rules(function_conflict)
    assert function_conflict["status"] == "red"
    assert function_conflict["release_allowed"] is False

    package_conflict = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1R",
                            package="SOT-6")],
        "actual": [_entry("X1", "SYNTHREG-A1T",
                          package="WSON-6")],
    })
    assert "MPN-FUNCTION-PACKAGE-CONFLICT" in _rules(package_conflict)
    assert package_conflict["status"] == "red"
    # 不能因大小写/后缀前缀丢掉 -1 等功能后缀而误判相同。
    suffix = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1-1",
                            function_class="latch_off")],
        "actual": [_entry("X1", "SYNTHREG-A1",
                          function_class="constant_current")],
    })
    assert suffix["status"] == "red"
    assert "MPN-FUNCTION-PACKAGE-CONFLICT" in _rules(suffix)


def test_missing_or_placeholder_authority_stays_unknown():
    missing_class = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1R")],
        "actual": [{"ref": "X1", "mpn": "SYNTHREG-A1T",
                    "manufacturer": "SYNTHCO"}],
    })
    assert "MPN-CLASS-MISSING" in _rules(missing_class)
    assert missing_class["status"] == "unknown"
    assert missing_class["release_allowed"] is False

    missing_actual = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1R")],
        "actual": [],
    })
    assert "MPN-ACTUAL-MISSING" in _rules(missing_actual)
    assert missing_actual["status"] == "unknown"

    placeholder = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "TBD")],
        "actual": [_entry("X1", "SYNTHREG-A1T")],
    })
    assert "MPN-APPROVED-INVALID" in _rules(placeholder)
    assert placeholder["status"] == "unknown"
    assert not any(f["level"] in ("red", "green")
                   for f in placeholder["findings"])

    duplicate = mpn_review.review_mpn_identity({
        "approved": [_entry("X1", "SYNTHREG-A1R"),
                     _entry("X1", "SYNTHREG-A1T")],
        "actual": [_entry("X1", "SYNTHREG-A1R")],
    })
    assert "MPN-SOURCE-REF" in _rules(duplicate)
    assert duplicate["status"] == "unknown"
