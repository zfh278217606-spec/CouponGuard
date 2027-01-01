"""v1.77（dot 21:48）：匿名合成装配审查 A-E 验收。

全部使用匿名合成位号/型号/哈希，不包含任何真实设计、坐标或网名。
A 文本 DNP 与双 flag 拟装且 BOM/CPL 均有 -> unknown 阻断；
B 同文 flag DNP 且两输出缺失 -> 仅局部一致 unknown，不构成全板通过；
C 明确批准拟装清单与实际漏件/多装冲突 -> red；
D 空 MPN 而 Value 恰似型号 -> unknown 并请求权威映射；
E 来源 SHA/朝向/位置范围不明 -> unknown；重复 refs -> insufficient。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402

SHA = "ab" * 32
ITEMS = [
    {"ref": "R1", "mpn": "SYNTH-R-10K", "value": "10k"},
    {"ref": "C1", "mpn": "SYNTH-C-100N", "value": "100nF"},
    {"ref": "U1", "mpn": "SYNTH-U-1234", "value": "SYNTH-U-1234"},
]


def _base(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["R1", "C1", "U1"], "cpl": ["R1", "C1", "U1"],
        "approved_install": ["R1", "C1", "U1"],
        "bom_items": [dict(x) for x in ITEMS],
        "source_sha256": SHA,
        "conditions": {"side": "top", "variant": "A", "excluded": []},
        "orientation_complete": True,
        "placement_range_mm": {"x_min": 0, "x_max": 10,
                               "y_min": 0, "y_max": 10},
    }
    data.update(changes)
    return data


def _rules(result):
    return {f["rule_id"] for f in result["findings"]}


def test_a_text_dnp_vs_both_flags_installed_is_unknown_and_blocked():
    result = assembly_review.review_assembly(_base(text_dnp=["C1"]))
    assert result["status"] == "unknown"
    assert result["release_allowed"] is False
    assert "ASSY-DNP-INTENT" in _rules(result)
    assert not any(f["level"] == "green" for f in result["findings"])


def test_b_local_consistency_not_board_pass():
    result = assembly_review.review_assembly(_base(
        text_dnp=["C1"], schematic_dnp=["C1"], pcb_dnp=["C1"],
        bom=["R1", "U1"], cpl=["R1", "U1"], approved_install=["R1", "U1"],
        bom_items=[ITEMS[0], ITEMS[2]]))
    assert result["local_consistent"] is True
    assert result["status"] == "unknown"
    assert result["release_allowed"] is False
    assert "ASSY-DNP-LOCAL-CONSISTENT" in _rules(result)
    assert not any(f["level"] in ("green", "red") for f in result["findings"])


def test_c_approved_list_missing_or_extra_is_red():
    for changes in (
            {"bom": ["R1", "C1"], "cpl": ["R1", "C1"],
             "bom_items": [ITEMS[0], ITEMS[1]]},
            {"bom": ["R1", "C1", "U1", "C2"],
             "cpl": ["R1", "C1", "U1", "C2"],
             "approved_install": ["R1", "C1", "U1"],
             "bom_items": ITEMS + [{"ref": "C2", "mpn": "SYNTH-C-1U",
                                    "value": "1uF"}]}):
        result = assembly_review.review_assembly(_base(**changes))
        assert result["status"] == "red"
        assert result["release_allowed"] is False
        assert any(f["rule_id"] == "ASSY-APPROVED-MISMATCH"
                   and f["level"] == "red" and f["blocks_release"]
                   for f in result["findings"])


def test_d_empty_mpn_with_model_like_value_only_gray():
    items = [dict(x) for x in ITEMS]
    items[1]["mpn"] = ""
    items[1]["value"] = "SYNTH-MODEL-7788"
    result = assembly_review.review_assembly(_base(bom_items=items))
    assert result["status"] == "unknown"
    assert "ASSY-MPN-VALUE-MODEL" in _rules(result)
    assert not any(f["level"] in ("green", "red") for f in result["findings"])
    # 普通无源值不应被误当精确型号
    items2 = [dict(x) for x in ITEMS]
    items2[1]["mpn"] = ""
    items2[1]["value"] = "100nF"
    result2 = assembly_review.review_assembly(_base(bom_items=items2))
    assert "ASSY-MPN-VALUE-MODEL" not in _rules(result2)


def test_e_missing_source_hash_or_placement_is_unknown_and_duplicates_insufficient():
    data = _base()
    data.pop("source_sha256")
    data.pop("placement_range_mm")
    result = assembly_review.review_assembly(data)
    assert result["status"] == "unknown"
    assert {"ASSY-SOURCE-SHA", "ASSY-PLACEMENT"} <= _rules(result)
    assert all(f["level"] != "green" for f in result["findings"])

    dup = assembly_review.review_assembly(_base(bom=["R1", "C1", "U1", "R1"]))
    assert dup["status"] == "insufficient"
    assert dup["release_allowed"] is False
    assert "ASSY-SOURCE-REF" in _rules(dup)
