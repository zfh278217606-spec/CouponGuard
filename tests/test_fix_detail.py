"""v0.22 fix_detail 参数级改板建议测试（合成 findings）。"""
from cost_breakdown import build_cost_breakdown, format_cost_breakdown


def _f(rule_id, level="red", impact="voucher_void"):
    return {"rule_id": rule_id, "level": level, "item": "x",
            "detail": "d", "advice": "改一下", "coupon_impact": impact}


def test_known_rules_have_param_level_fix_detail():
    bd = build_cost_breakdown([_f("BRD-SIZE-100"),
                               _f("PCB-ENIG-FEE", "yellow",
                                  "surcharge")])
    for item in bd["non_free_items"]:
        fd = item["fix_detail"]
        assert set(fd) == {"target_param", "suggested",
                           "side_effects", "recheck_command"}
        assert all(fd.values())
        assert "couponguard.py" in fd["recheck_command"]
    assert "100" in bd["non_free_items"][0]["fix_detail"]["suggested"]


def test_unknown_rule_falls_back_without_inventing():
    bd = build_cost_breakdown([_f("XXX-999")])
    fd = bd["non_free_items"][0]["fix_detail"]
    assert "暂无参数级映射" in fd["target_param"]
    assert fd["suggested"] == "改一下"


def test_unknown_items_also_carry_fix_detail_and_cli_shows_it():
    bd = build_cost_breakdown([_f("ORDER-PARAMS", "unknown",
                                  "unknown")])
    assert bd["unknown_items"][0]["fix_detail"]["target_param"]
    text = format_cost_breakdown(build_cost_breakdown(
        [_f("SMT-BGA-04")]))
    assert "参数级：改" in text and "副作用" in text
    assert "复检" in text
