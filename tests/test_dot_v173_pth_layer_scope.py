"""v1.73（dot 21:07）：元件侧与有效焊盘物理层分开记录。

FOC 37 个 native footprint-instance ROUND PTH 原 pad.layerId=12，
应记 layer_code=12（MULTI，贯穿 Top/Bottom）+ component_layer_code=1，
不得把元件顶层 layer_code=1 当焊盘物理层；SMD 171 个仍 layer_code=1。
"""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
import via_in_pad  # noqa: E402


def test_simplefoc_instance_pth_layer_scope():
    path = next((ROOT / "benchmark/samples").rglob("SimpleFOCShield_v4.epro2"))
    ir = eprj3_parser.parse_project(path)
    inst = [p for p in ir["pads"]
            if p.get("layout") == "native-footprint-instance"]
    assert len(inst) == 208
    pth = [p for p in inst if p.get("hole_type") == "ROUND"]
    assert len(pth) == 37
    assert all(p["layer_code"] == 12 for p in pth)
    assert all(p["component_layer_code"] == 1 for p in pth)
    assert all(p["pad_layer_code"] == 12 for p in pth)
    assert all(p["pad_layer_source"] == "local_layerId" for p in pth)
    smd = [p for p in inst if not p.get("hole_type")]
    assert len(smd) == 171
    # dot 21:35：126 顶层 SMD 为 Top1，45 底层组件 local layerId1
    # 随安装面镜像为 Bottom2；不能再全部记 Top1。
    assert Counter(p["layer_code"] for p in smd) == {1: 126, 2: 45}
    assert all(p["component_layer_code"] == 1 for p in smd
               if p["layer_code"] == 1)
    assert all(p["component_layer_code"] == 2
               and p["pad_layer_source"] == "local_layerId_mirrored"
               for p in smd if p["layer_code"] == 2)
    assert Counter(p["component_layer_code"] for p in inst) == {1: 163, 2: 45}
    assert ir["geometry_complete"] is False
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    assert ir["board"]["via_in_pad"] is None


def test_layer12_treated_as_through_in_via_in_pad():
    assert via_in_pad._layer({"layer_code": 12}) is None
    assert via_in_pad._layer({"layer_code": 1}) == ("code", 1)
    assert via_in_pad._layer({"layer_code": 11}) is None


def test_pad_local_layer2_and_missing_layer_are_flagged_unverified():
    comp = {"x": 0, "y": 0, "angle": 0, "layerId": 1}
    base = {"centerX": 0, "centerY": 0, "padAngle": 0, "num": "1",
            "defaultPad": {"padType": "RECT", "width": 20, "height": 20},
            "hole": None, "plated": True, "padOffsetX": 0, "padOffsetY": 0}
    geom, err = eprj3_parser._native_pad_geometry(
        comp, dict(base, layerId=2))
    assert err is None and geom["layer_code"] == 1
    assert "pad_local_layer2_unverified" in geom["geometry_unverified"]
    assert geom["pad_layer_source"] == "local_layer2_unverified"
    geom2, err2 = eprj3_parser._native_pad_geometry(comp, dict(base))
    assert err2 is None and geom2["layer_code"] == 1
    assert "pad_layer_from_component" in geom2["geometry_unverified"]
    assert geom2["pad_layer_source"] == "component_layer_fallback"
