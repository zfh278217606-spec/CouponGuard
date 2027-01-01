"""v1.78（dot 21:35 残留）：PTH 原孔内重复钻不得冒充盘中孔 VIP。

过孔钻完全落在 PTH 焊盘原孔内时，钻孔重合不等于盘中铜接触：
保持 unknown 灰灯；同一 PTH 焊盘上真正位于铜环内的过孔仍按
几何判 VIP（合成对照）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _pth_pad():
    return {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
            "layer_code": 12, "hole_type": "ROUND",
            "hole_diameter_mm": 0.8}


def _through_via(x=0):
    return {"x_mm": x, "y_mm": 0, "hole_diameter_mm": 0.4,
            "layer_code": 1,
            "via_span": {"declared": "through", "via_kind": "through",
                         "span_unknown": False,
                         "start_layer_code": 1, "end_layer_code": 2}}


def _run(via):
    return via_in_pad.check_via_in_pad(dict(
        pads=[_pth_pad()], vias=[via], geometry_complete=True, layers=4))


def test_pth_duplicate_drill_is_unknown_not_vip():
    rows = _run(_through_via(0))
    rules = {f["rule_id"]: f for f in rows}
    assert "PCB-VIA-IN-PAD" not in rules
    dup = rules["PCB-VIA-IN-PAD-DUPLICATE-DRILL"]
    assert dup["level"] == "unknown"
    assert dup["via_duplicate_hole_count"] == 1
    assert all(f["level"] != "green" for f in rows)


def test_true_via_in_pth_copper_ring_still_red_control():
    # 孔环内但不在原孔内：完整落入焊盘铜，按收费层数判红。
    rows = _run(_through_via(0.7))
    red = [f for f in rows if f["rule_id"] == "PCB-VIA-IN-PAD"
           and f["level"] == "red"]
    assert red and red[0]["via_in_pad_count"] == 1
    assert not any(f["rule_id"] == "PCB-VIA-IN-PAD-DUPLICATE-DRILL"
                   for f in rows)
