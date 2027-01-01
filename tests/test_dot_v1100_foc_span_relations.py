"""v1.99.1（Q141 旧缺口）：FOC 相关 4 层 via span 15 组孔关系合成回归。

覆盖 through/blind/buried 合法端点和矛盾端点；只用匿名合成数据，
不声称 FOC 实测准确率或物理板结论。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _span(kind, declared, start, end, **extra):
    sp = {"via_kind": kind, "declared": declared,
          "span_unknown": False,
          "start_layer_code": start, "end_layer_code": end}
    if "via_span" in extra:
        d = {"via_span": extra["via_span"]}
    else:
        sp.update(extra)
        d = {"via_span": sp}
    return via_in_pad._via_span_profile(d, layer_count=4)


def test_foc_15_hole_span_relations_synthetic():
    # 4 层物理序 Top1, Inner15, Inner16, Bottom2
    cases = [
        ("through", "through", None, None, "through", None),
        ("through", "through", 1, 2, "through", None),
        ("through", "through", 2, 1, "through", None),
        ("through", "through", 1, 16, "unknown", None),
        ("through", "through", 1, 2, "unknown", {"span_unknown": True}),
        ("blind", "blind", 1, 15, "blind", {1, 15}),
        ("blind", "blind", 2, 15, "blind", {15, 16, 2}),
        ("blind", "blind", 1, 16, "blind", {1, 15, 16}),
        ("blind", "blind", 1, 2, "unknown", None),
        ("blind", "blind", 15, 16, "unknown", None),
        ("buried", "buried", 15, 16, "buried", {15, 16}),
        ("buried", "buried", 1, 15, "unknown", None),
        ("buried", "buried", 2, 16, "unknown", None),
        ("buried", "buried", 15, 15, "unknown", None),
        ("blind", "through", 1, 15, "unknown", None),
        ("buried", "blind_via_rule", 15, 16, "buried", {15, 16}),
        ("blind", "blind_via_rule", 1, 15, "blind", {1, 15}),
        ("through", "through", 1.0, 2.0, "unknown", None),
    ]
    assert len(cases) >= 15
    for kind, declared, start, end, state, allowed in cases:
        extra = allowed if isinstance(allowed, dict) else None
        if extra is not None:
            allowed = None
        prof = _span(kind, declared, start, end, **(extra or {}))
        assert prof.get("state") == state, (kind, start, end, prof)
        if allowed is not None:
            assert prof.get("allowed") == allowed, (start, end, prof)
        # 额外冲突字段必须降灰。
    assert _span("through", "through", None, None,
                 via_span={"via_kind": "through", "declared": "through",
                           "span_unknown": False,
                           "lookup_failed": True}).get("state") == "unknown"
    assert _span("blind", "blind", 1, 15,
                 via_span={"via_kind": "blind", "declared": "blind",
                           "span_unknown": False,
                           "start_layer_code": 1, "end_layer_code": 15,
                           "span_issue": "x"}).get("state") == "unknown"
