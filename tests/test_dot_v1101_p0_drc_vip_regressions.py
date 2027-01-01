"""v1.99.2（dot 01:04 P0）：DRC 根索引包装不得吞 child31；VIP 原生 TopLayer/BottomLayer 合法哨兵。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import via_in_pad  # noqa: E402


def test_drc_status_ok_globalindex_wrapper_preserves_child_red():
    raw = {"status": "ok", "globalIndex": 7, "details": [{
        "severity": "error", "type": "clearance",
        "description": "anonymous actual clearance", "globalIndex": 31,
        "layer": "top", "net": "A"}]}
    rows = drc_bridge.normalize_official_findings(raw)
    reds = [f for f in rows if f["level"] == "red"]
    assert len(reds) == 1
    assert reds[0]["rule_id"] == "OFFICIAL-CLEARANCE"
    assert reds[0]["global_index"] == 31
    assert not any(f["level"] == "green" for f in rows)
    # 包装带索引但无 errorType/errorInfo 且含 details/checks 不得当叶。
    raw2 = {"status": "ok", "globalIndex": 7, "checks": [{
        "severity": "error", "type": "clearance",
        "description": "child", "globalIndex": 31}]}
    rows2 = drc_bridge.normalize_official_findings(raw2)
    assert any(f["level"] == "red" and f.get("global_index") == 31
               for f in rows2)


def _via():
    return {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": 1,
            "via_span": {"declared": "through", "via_kind": "through",
                         "span_unknown": False}}


def _pad(layer=None, code=None, **extra):
    p = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "hole_type": "ROUND",
         "hole_present": False, "no_hole_sentinel": True,
         "geometry_valid": True, "hole_classification_unknown": False}
    if layer is not None:
        p["layer"] = layer
    if code is not None:
        p["layer_code"] = code
    p.update(extra)
    return p


def test_vip_native_layer_names_valid_only_consistent_top_bottom():
    for layer, code in (("TopLayer", 1), ("BottomLayer", 2),
                        ("Top", 1), ("Bottom", 2),
                        ("ＢｏｔｔｏｍＬａｙｅｒ", 2)):
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[_pad(layer, code)], vias=[_via()],
            geometry_complete=True, layers=4))
        assert any(f["level"] == "red" for f in rows), (layer, code)

    for layer, code in (("TopLayer", 2), ("BottomLayer", 1),
                        ("MultiLayer", None), ("Inner1", 15)):
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[_pad(layer, code)], vias=[_via()],
            geometry_complete=True, layers=4))
        assert rows and all(f["level"] == "unknown" for f in rows), (layer, code)

    # 两个合法（TopLayer/BottomLayer）+ 一个非法 MultiLayer：保 2 红 + 1 孔灰。
    pads = [_pad("TopLayer", 1), _pad("BottomLayer", 2, x_mm=10.0),
            _pad("MultiLayer", None, x_mm=20.0)]
    vias = [dict(_via(), x_mm=0), dict(_via(), x_mm=10.0),
            dict(_via(), x_mm=20.0)]
    rows = via_in_pad.check_via_in_pad(dict(
        pads=pads, vias=vias, geometry_complete=True, layers=4))
    red = [f for f in rows if f["level"] == "red"]
    assert len(red) == 1 and "2" in red[0]["detail"]
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-HOLE-UNKNOWN"
               and f["level"] == "unknown" for f in rows)
