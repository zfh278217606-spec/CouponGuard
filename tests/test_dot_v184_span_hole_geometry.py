"""v1.84（dot 22:36）：span 非法组合/非布尔/越界层与偏心圆孔/槽孔 capsule。

全部匿名合成几何，不含真实设计坐标/网名。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import via_in_pad  # noqa: E402


def _via(x=0.0, y=0.0, r=0.2, span=None, layer=1):
    return {"x_mm": x, "y_mm": y, "hole_diameter_mm": 2 * r,
            "layer_code": layer,
            "via_span": span or {
                "declared": "through", "via_kind": "through",
                "span_unknown": False,
                "start_layer_code": 1, "end_layer_code": 2}}


def _pad(x=0.0, y=0.0, r=1.0, layer=15, **extra):
    data = {"x_mm": x, "y_mm": y, "radius_mm": r,
            "layer_code": layer}
    data.update(extra)
    return data


def _rows(pad, via, layers=4):
    return via_in_pad.check_via_in_pad(dict(
        pads=[pad], vias=[via], geometry_complete=True, layers=layers))


def _levels(rows):
    return [f["level"] for f in rows]


def test_span_invalid_kinds_nonbool_and_layer46_stay_unknown():
    bad_spans = (
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 2},
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 15,
         "end_layer_code": 16},
        {"declared": "buried", "via_kind": "buried",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 15},
        {"declared": "buried", "via_kind": "buried",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 2},
    )
    for span in bad_spans:
        rows = _rows(_pad(layer=15), _via(span=span))
        assert rows and all(f["level"] == "unknown" for f in rows), span

    for nonbool in ("false", 0, None, 1):
        span = {"declared": "blind", "via_kind": "blind",
                "span_unknown": nonbool,
                "start_layer_code": 1, "end_layer_code": 15}
        rows = _rows(_pad(layer=15), _via(span=span))
        assert rows and all(f["level"] == "unknown" for f in rows), nonbool

    # 4 层明示叠层上的 46/carrier pad 不在实际铜层，不能参与配对。
    rows = _rows(_pad(layer=46), _via())
    assert rows and all(f["level"] == "unknown" for f in rows)


def test_eccentric_round_hole_uses_hole_center_and_partial_bite_gray():
    pad = _pad(r=1.016, layer=12, hole_type="ROUND",
               hole_diameter_mm=0.6096,
               hole_x_mm=0.508, hole_y_mm=0.0)
    # 孔心处：重复钻灰，不判盘中孔红。
    hole_center = _rows(pad, _via(x=0.508, r=0.1016))
    assert "PCB-VIA-IN-PAD-DUPLICATE-DRILL" in \
        {f["rule_id"] for f in hole_center}
    assert not any(f["level"] == "red" for f in hole_center)
    # 铜心处：真实铜环内，应判红，不能错当重复钻灰。
    copper_center = _rows(pad, _via(x=0.0, r=0.1016))
    red = [f for f in copper_center
           if f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"]
    assert red and red[0]["via_in_pad_count"] == 1
    assert not any(f["rule_id"] == "PCB-VIA-IN-PAD-DUPLICATE-DRILL"
                   for f in copper_center)
    # 内边相交/部分咬边：不判红，孔边界灰灯。
    bite = _rows(pad, _via(x=0.15, r=0.1016))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-OVERLAP"
               and f["level"] == "unknown" for f in bite)
    assert not any(f["level"] == "red" for f in bite)


def test_slot_capsule_center_endpoint_bite_and_missing_geometry():
    slot = _pad(r=1.0, layer=12, hole_type="SLOT",
                hole_x_mm=0.0, hole_y_mm=0.0,
                slot_length_mm=1.0, slot_width_mm=0.4,
                slot_endpoints_mm=[[-0.3, 0.0], [0.3, 0.0]])
    for x in (0.0, 0.3, -0.3):
        rows = _rows(slot, _via(x=x, y=0.0, r=0.1))
        assert any(f["rule_id"] == "PCB-VIA-IN-PAD-DUPLICATE-DRILL"
                   for f in rows), x
        assert not any(f["level"] == "red" for f in rows), x
    # capsule 外侧部分咬边：灰灯，不判红。
    bite = _rows(slot, _via(x=0.3, y=0.25, r=0.1))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-OVERLAP"
               for f in bite)
    assert not any(f["level"] == "red" for f in bite)
    # 铜环内且远离槽孔：真实盘中孔红。
    far = _rows(slot, _via(x=0.7, y=0.0, r=0.1))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD" and f["level"] == "red"
               for f in far)
    # 槽孔端点多缺失：几何不全灰，不判红/绿。
    missing = _pad(r=1.0, layer=12, hole_type="SLOT",
                   hole_x_mm=0.0, hole_y_mm=0.0,
                   slot_length_mm=1.0, slot_width_mm=0.4)
    rows = _rows(missing, _via(r=0.1))
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
               and f["level"] == "unknown" for f in rows)
    assert not any(f["level"] in ("red", "green") for f in rows)
