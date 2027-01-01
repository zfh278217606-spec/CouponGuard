"""v1.76（dot 21:35）：过孔 span 与层权威边界。

through span 优先于携带的具体 layer_code；blind/buried 仅配
span 覆盖的铜层；unknown span、无效 layer_code、Top1+MULTI
矛盾均不得假绿/假红，保持灰灯；旧无 via_span 输入兼容。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _pad(layer_code=1, **kw):
    base = {"x_mm": 0, "y_mm": 0, "radius_mm": 1,
            "layer_code": layer_code}
    base.update(kw)
    return base


def _via(layer_code=1, span=None, **kw):
    base = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": layer_code}
    if span is not None:
        base["via_span"] = span
    base.update(kw)
    return base


def _run(pads, vias):
    return via_in_pad.check_via_in_pad(dict(
        pads=pads, vias=vias, geometry_complete=True, layers=4))


def _counts(findings):
    return {f["rule_id"]: f for f in findings}


def test_span_and_layer_boundaries_do_not_false_green_or_red():
    through = {"declared": "through", "via_kind": "through",
               "span_unknown": False, "start_layer_code": 1,
               "end_layer_code": 2}
    # through span carries code1, bottom pad must still pair (was false green)
    rows = _run([_pad(2)], [_via(1, through)])
    red = [f for f in rows if f["level"] == "red"
           and f["rule_id"] == "PCB-VIA-IN-PAD"]
    assert red and red[0]["via_in_pad_count"] == 1

    # blind top-inner1 must pair Top pad, not Bottom SMD pad
    blind = {"declared": "blind", "via_kind": "blind",
             "span_unknown": False, "start_layer_code": 1,
             "end_layer_code": 15}
    assert not any(f["level"] == "red" for f in _run([_pad(2)], [_via(1, blind)]))
    red = [f for f in _run([_pad(1)], [_via(1, blind)]) if f["level"] == "red"]
    assert red and red[0]["via_in_pad_count"] == 1

    # buried inner1-inner2 must not pair outer Top pad, must pair inner15 pad
    buried = {"declared": "buried", "via_kind": "buried",
              "span_unknown": False, "start_layer_code": 15,
              "end_layer_code": 16}
    assert not any(f["level"] == "red" for f in _run([_pad(1)], [_via(15, buried)]))
    red = [f for f in _run([_pad(15)], [_via(15, buried)]) if f["level"] == "red"]
    assert red and red[0]["via_in_pad_count"] == 1

    # unknown span must be gray, never paired as any-layer or green
    rows = _run([_pad(1)], [_via(1, {"span_unknown": True})])
    assert rows and all(f["level"] == "unknown" for f in rows)
    assert not any(f["rule_id"] == "PCB-VIA-IN-PAD-FILL" for f in rows)

    # invalid layer code 99 must be gray, not valid pair/green
    rows = _run([_pad(1)], [_via(99, through)])
    assert rows and all(f["level"] == "unknown" for f in rows)
    rows = _run([_pad(99)], [_via(1, through)])
    assert rows and all(f["level"] == "unknown" for f in rows)

    # Top1 + MULTI name contradiction and code12 + MultiLayer conflict -> gray
    for pad in (_pad(1, layer="MULTI(多层,dot实测)"),
                _pad(12, layer="MultiLayer")):
        rows = _run([pad], [_via(1, through)])
        assert rows and all(f["level"] == "unknown" for f in rows), pad
